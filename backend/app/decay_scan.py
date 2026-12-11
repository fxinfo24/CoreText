"""Content-decay scanner: measures real staleness signals on a site's public pages.

Nothing here is a prediction. The score is a transparent, additive heuristic
(see SIGNAL_POINTS) and every point is traceable to an observed signal that is
shown to the user. All network access goes through app.safe_fetch (SSRF guard).

Limits, stated honestly in the UI: it reads server-rendered HTML only (pure
client-side apps look empty), samples at most MAX_PAGES pages per scan, and
stops at SCAN_BUDGET_SEC so it fits a serverless request.
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.robotparser
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from typing import Dict, List, Optional, Tuple

from app import safe_fetch as sf

MAX_PAGES = 30
SCAN_BUDGET_SEC = 22.0
PAGE_BYTES = 1_000_000
THRESHOLD = 25                 # pages scoring below this are not reported
MAX_LINK_CHECKS = 40
MAX_LINKS_PER_PAGE = 8
UA_TOKEN = "CoreTextBot"

# Documented, additive, capped at 100.
SIGNAL_POINTS = {
    "gone": 95,            # HTTP 404/410
    "server_error": 60,    # HTTP 5xx
    "unreachable": 40,     # fetch failed (may be transient -> re-check)
    "moved_home": 40,      # redirects to the homepage (soft 404)
    "moved_domain": 30,    # redirects to another domain
    "age_24m": 50, "age_12m": 35, "age_6m": 15,
    "year_2plus": 35, "year_1": 25,
    "broken_links_per": 10, "broken_links_cap": 30,
}


# ---------------------------------------------------------------- html parsing
class _PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.h1 = ""
        self.meta: Dict[str, str] = {}
        self.jsonld: List[str] = []
        self.links: List[str] = []
        self.text_parts: List[str] = []
        self._in = None            # 'title' | 'h1' | 'ld' | 'skip'
        self._skip_depth = 0

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "title" and not self.title:
            self._in = "title"
        elif tag == "h1" and not self.h1:
            self._in = "h1"
        elif tag == "script" and "ld+json" in a.get("type", "").lower():
            self._in = "ld"
            self.jsonld.append("")
        elif tag in ("script", "style", "noscript", "template"):
            self._in = "skip"
            self._skip_depth += 1
        elif tag == "meta":
            key = (a.get("property") or a.get("name") or a.get("itemprop") or a.get("http-equiv") or "").lower()
            if key and a.get("content"):
                self.meta.setdefault(key, a["content"])
        elif tag == "a" and a.get("href") and len(self.links) < 400:
            self.links.append(a["href"])

    def handle_endtag(self, tag):
        if tag in ("title", "h1", "script", "style", "noscript", "template"):
            if tag in ("script", "style", "noscript", "template") and self._skip_depth:
                self._skip_depth -= 1
            self._in = None

    def handle_data(self, data):
        if self._in == "title":
            self.title += data
        elif self._in == "h1":
            self.h1 += data
        elif self._in == "ld" and self.jsonld:
            self.jsonld[-1] += data
        elif self._in != "skip" and not self._skip_depth and len(self.text_parts) < 4000:
            s = data.strip()
            if s:
                self.text_parts.append(s)


def parse_html(body: bytes) -> _PageParser:
    p = _PageParser()
    try:
        p.feed(body.decode("utf-8", errors="replace"))
        p.close()
    except Exception:
        pass
    p.title = " ".join(p.title.split())[:200]
    p.h1 = " ".join(p.h1.split())[:200]
    return p


def page_text(body: bytes, limit: int = 6000) -> str:
    """Visible text of a page, for the AI brief."""
    p = parse_html(body)
    return " ".join(p.text_parts)[:limit]


# --------------------------------------------------------------------- dates
def _parse_date(s: str) -> Optional[datetime]:
    if not s:
        return None
    s = s.strip()
    dt = None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
        if m:
            try:
                dt = datetime(int(m[1]), int(m[2]), int(m[3]))
            except ValueError:
                dt = None
        if dt is None:
            try:
                dt = parsedate_to_datetime(s)
            except (TypeError, ValueError):
                return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    if dt > now.replace(microsecond=0) and (dt - now).days > 1:
        return None   # future dates are not a freshness signal
    return dt.astimezone(timezone.utc)


def _walk_jsonld(node, out: Dict[str, List[str]]):
    if isinstance(node, dict):
        for k in ("dateModified", "datePublished"):
            v = node.get(k)
            if isinstance(v, str):
                out.setdefault(k, []).append(v)
        for v in node.values():
            _walk_jsonld(v, out)
    elif isinstance(node, list):
        for v in node[:50]:
            _walk_jsonld(v, out)


def best_modified(parsed: _PageParser, header_lm: str, sitemap_lastmod: Optional[datetime]) -> Tuple[Optional[datetime], str]:
    """Most trustworthy 'last updated' we can find, with where it came from."""
    ld: Dict[str, List[str]] = {}
    for raw in parsed.jsonld[:5]:
        try:
            _walk_jsonld(json.loads(raw), ld)
        except Exception:
            continue
    cands: List[Tuple[datetime, str]] = []
    for s in ld.get("dateModified", []):
        d = _parse_date(s)
        if d:
            cands.append((d, "page schema (dateModified)"))
    for key in ("article:modified_time", "og:updated_time", "datemodified", "last-modified"):
        d = _parse_date(parsed.meta.get(key, ""))
        if d:
            cands.append((d, f"page meta ({key})"))
    if sitemap_lastmod:
        cands.append((sitemap_lastmod, "sitemap lastmod"))
    if cands:
        return max(cands, key=lambda c: c[0])
    # Last-Modified is often "now" on dynamic pages, so only trust it when clearly old.
    d = _parse_date(header_lm)
    if d and (datetime.now(timezone.utc) - d).days > 30:
        return d, "Last-Modified header"
    pub: List[Tuple[datetime, str]] = []
    for s in ld.get("datePublished", []):
        pd = _parse_date(s)
        if pd:
            pub.append((pd, "publish date (no update date found)"))
    d = _parse_date(parsed.meta.get("article:published_time", ""))
    if d:
        pub.append((d, "publish date (no update date found)"))
    if pub:
        return max(pub, key=lambda c: c[0])
    return None, ""


# -------------------------------------------------------------------- scoring
def _months(dt: datetime) -> float:
    return (datetime.now(timezone.utc) - dt).days / 30.44


def score_page(a: dict, broken_links: int) -> Tuple[int, List[dict]]:
    """a = analysis dict from analyze_page. Returns (score 0-100, signals[])."""
    sig: List[dict] = []

    def add(code, points, text):
        sig.append({"code": code, "points": points, "text": text})

    status = a.get("status")
    if a.get("error"):
        add("unreachable", SIGNAL_POINTS["unreachable"], f"Could not be fetched: {a['error']}")
    elif status in (404, 410):
        add("gone", SIGNAL_POINTS["gone"], f"Returns HTTP {status}: the page no longer exists")
    elif status and status >= 500:
        add("server_error", SIGNAL_POINTS["server_error"], f"Returns HTTP {status}: server error")
    if a.get("moved_home"):
        add("moved_home", SIGNAL_POINTS["moved_home"], "Redirects to the homepage (looks like a soft 404)")
    elif a.get("moved_domain"):
        add("moved_domain", SIGNAL_POINTS["moved_domain"], f"Redirects to another domain ({a['moved_domain']})")

    mod = a.get("modified_at")
    if mod:
        m = _months(mod)
        src = a.get("modified_src", "")
        if m >= 24:
            add("age_24m", SIGNAL_POINTS["age_24m"], f"Last updated {int(m)} months ago ({src})")
        elif m >= 12:
            add("age_12m", SIGNAL_POINTS["age_12m"], f"Last updated {int(m)} months ago ({src})")
        elif m >= 6:
            add("age_6m", SIGNAL_POINTS["age_6m"], f"Last updated {int(m)} months ago ({src})")

    cy = datetime.now(timezone.utc).year
    years = [int(y) for y in re.findall(r"\b(20\d{2})\b", f"{a.get('title','')} {a.get('h1','')}")]
    old = [y for y in years if y < cy]
    if old:
        gap = cy - max(old)
        if gap >= 2:
            add("year_2plus", SIGNAL_POINTS["year_2plus"], f"Headline mentions {max(old)}, {gap} years ago")
        else:
            add("year_1", SIGNAL_POINTS["year_1"], f"Headline mentions {max(old)}, last year")

    if broken_links:
        pts = min(SIGNAL_POINTS["broken_links_cap"], SIGNAL_POINTS["broken_links_per"] * broken_links)
        add("broken_links", pts, f"{broken_links} outbound link(s) are broken (404/410 or unresolvable)")

    return min(100, sum(s["points"] for s in sig)), sig


def action_for(score: int, signals: List[dict]) -> str:
    codes = {s["code"] for s in signals}
    if codes & {"gone", "moved_home"}:
        return "Retire & Redirect"
    if "server_error" in codes or "unreachable" in codes:
        return "Fix Availability"
    if codes == {"broken_links"}:
        return "Fix Links"
    return "Full Rebuild" if score >= 70 else "Quick Refresh"


# ------------------------------------------------------------------ discovery
def _host(u: str) -> str:
    h = (urllib.parse.urlsplit(u).hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def normalize_site_url(raw: str) -> str:
    raw = (raw or "").strip()
    if not raw:
        raise sf.FetchError("This site has no URL yet. Add one first.")
    if "://" not in raw:
        raw = "https://" + raw
    parts, host, _ = sf.parse_url(raw)
    return f"{parts.scheme}://{parts.netloc}"


def _xml_locs(body: bytes) -> Tuple[str, List[Tuple[str, Optional[datetime]]]]:
    # Refuse DTDs outright (entity-expansion / external-entity tricks); real sitemaps never need one.
    low = body[:200_000].lower()
    if b"<!doctype" in low or b"<!entity" in low:
        return "bad", []
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        return "bad", []
    kind = "index" if root.tag.lower().endswith("sitemapindex") else "urlset"
    out: List[Tuple[str, Optional[datetime]]] = []
    for el in root:
        loc = lm = None
        for ch in el:
            t = ch.tag.rsplit("}", 1)[-1].lower()
            if t == "loc" and ch.text:
                loc = ch.text.strip()
            elif t == "lastmod" and ch.text:
                lm = _parse_date(ch.text)
        if loc:
            out.append((loc, lm))
    return kind, out


def discover(origin: str, deadline: float, warnings: List[str]):
    """Return (source, robots_parser|None, [(url, lastmod)]). Same-host URLs only."""
    rp = None
    sitemap_urls: List[str] = []
    try:
        r = sf.fetch(origin + "/robots.txt", max_bytes=200_000, timeout=6, deadline=deadline)
        if r.status == 200:
            text = r.body.decode("utf-8", errors="replace")
            rp = urllib.robotparser.RobotFileParser()
            rp.parse(text.splitlines())
            sitemap_urls = [ln.split(":", 1)[1].strip() for ln in text.splitlines() if ln.lower().startswith("sitemap:")][:3]
        elif r.status >= 500:
            warnings.append("robots.txt returned a server error; it could not be consulted.")
    except sf.FetchError:
        pass
    if not sitemap_urls:
        sitemap_urls = [origin + "/sitemap.xml"]

    found: Dict[str, Optional[datetime]] = {}
    queue = list(sitemap_urls)
    seen_maps = 0
    while queue and seen_maps < 4 and len(found) < 500:
        sm = queue.pop(0)
        seen_maps += 1
        if _host(sm) != _host(origin):
            continue
        try:
            r = sf.fetch(sm, max_bytes=2_000_000, timeout=8, deadline=deadline)
        except sf.FetchError:
            continue
        if r.status != 200:
            continue
        kind, locs = _xml_locs(r.body)
        if kind == "bad":
            warnings.append("A sitemap could not be read safely and was skipped.")
        elif kind == "index":
            queue.extend(u for u, _ in locs[:3])
        else:
            for u, lm in locs:
                if _host(u) == _host(origin) and u.startswith(("http://", "https://")):
                    found.setdefault(u, lm)
    if found:
        # Oldest lastmod first (most likely decayed), then pages with unknown age.
        items = sorted(found.items(), key=lambda kv: (kv[1] is None, kv[1] or datetime.max.replace(tzinfo=timezone.utc)))
        return "sitemap", rp, items

    warnings.append("No usable sitemap.xml found; checked the homepage and the pages it links to instead.")
    links: Dict[str, Optional[datetime]] = {origin + "/": None}
    try:
        r = sf.fetch(origin + "/", max_bytes=PAGE_BYTES, timeout=8, deadline=deadline)
        for h in parse_html(r.body).links:
            u = urllib.parse.urljoin(r.url, h.split("#")[0])
            if u.startswith(("http://", "https://")) and _host(u) == _host(origin):
                links.setdefault(u, None)
    except sf.FetchError:
        pass
    return "homepage", rp, list(links.items())


# ------------------------------------------------------------- page analysis
def analyze_page(url: str, sitemap_lastmod: Optional[datetime], deadline: float) -> dict:
    a: dict = {"url": url, "status": None, "title": "", "h1": "", "modified_at": None,
               "modified_src": "", "ext_links": [], "error": None, "moved_home": False, "moved_domain": ""}
    try:
        r = sf.fetch(url, max_bytes=PAGE_BYTES, timeout=8, deadline=deadline)
    except sf.BlockedTarget:
        a["error"] = "address not allowed"
        a["blocked"] = True
        return a
    except sf.FetchError as e:
        a["error"] = str(e).rstrip(".")
        return a
    a["status"] = r.status
    a["final_url"] = r.url
    if _host(r.url) != _host(url):
        a["moved_domain"] = urllib.parse.urlsplit(r.url).hostname or ""
    elif len(r.hops) > 1 and urllib.parse.urlsplit(r.url).path in ("", "/") and urllib.parse.urlsplit(url).path not in ("", "/"):
        a["moved_home"] = True
    ctype = r.headers.get("content-type", "").lower()
    if r.status == 200 and ("html" in ctype or not ctype):
        parsed = parse_html(r.body)
        a["title"], a["h1"] = parsed.title, parsed.h1
        a["modified_at"], a["modified_src"] = best_modified(parsed, r.headers.get("last-modified", ""), sitemap_lastmod)
        ext = []
        for h in parsed.links:
            u = urllib.parse.urljoin(r.url, h.split("#")[0])
            if u.startswith(("http://", "https://")) and _host(u) != _host(url) and u not in ext:
                ext.append(u)
        a["ext_links"] = ext[:MAX_LINKS_PER_PAGE]
    elif sitemap_lastmod:
        a["modified_at"], a["modified_src"] = sitemap_lastmod, "sitemap lastmod"
    return a


def check_links(urls: List[str], deadline: float) -> Dict[str, bool]:
    """url -> True if definitely broken (404/410 or the host does not resolve)."""
    broken: Dict[str, bool] = {}

    def one(u):
        try:
            r = sf.fetch(u, method="HEAD", timeout=5, deadline=deadline)
            if r.status in (403, 405, 501):
                r = sf.fetch(u, method="GET", max_bytes=1, timeout=5, deadline=deadline)
            return u, r.status in (404, 410)
        except sf.BlockedTarget:
            return u, False
        except sf.FetchError as e:
            return u, "could not be resolved" in str(e)

    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = [ex.submit(one, u) for u in urls]
        for f in futs:
            try:
                u, bad = f.result(timeout=max(0.1, deadline - time.monotonic()))
                broken[u] = bad
            except Exception:
                pass   # not checked in time: neither counted broken nor reported as checked
        ex.shutdown(wait=False, cancel_futures=True)
    return broken


# ------------------------------------------------------------------- the scan
def run_scan(site_url: str) -> dict:
    """Pure network/analysis step (no DB). Returns everything the router needs to persist."""
    t0 = time.monotonic()
    page_deadline = t0 + SCAN_BUDGET_SEC * 0.7
    link_deadline = t0 + SCAN_BUDGET_SEC
    warnings: List[str] = []
    origin = normalize_site_url(site_url)
    source, rp, entries = discover(origin, page_deadline, warnings)

    skipped_robots = 0
    allowed: List[Tuple[str, Optional[datetime]]] = []
    for u, lm in entries:
        if rp is not None and not rp.can_fetch(UA_TOKEN, u):
            skipped_robots += 1
        else:
            allowed.append((u, lm))
    discovered = len(entries)
    todo = allowed[:MAX_PAGES]
    if len(allowed) > MAX_PAGES:
        warnings.append(f"Found {len(allowed)} pages; scanned the {MAX_PAGES} most likely to be stale.")

    results: List[dict] = []
    ex = ThreadPoolExecutor(max_workers=5)
    futs = {ex.submit(analyze_page, u, lm, page_deadline): u for u, lm in todo}
    try:
        for f in as_completed(futs, timeout=max(1.0, page_deadline - time.monotonic() + 6)):
            try:
                res = f.result()
            except Exception:
                continue
            if not res.get("blocked"):
                results.append(res)
    except Exception:
        pass
    ex.shutdown(wait=False, cancel_futures=True)
    skipped_budget = max(0, len(todo) - len(results))
    if skipped_budget:
        warnings.append(f"{skipped_budget} page(s) were not checked because the scan ran out of time; run it again to continue.")

    # Outbound link check on the pages most likely to matter (already-suspect first).
    ranked = sorted((r for r in results if r.get("status") == 200), key=lambda r: r["modified_at"] or datetime.max.replace(tzinfo=timezone.utc))
    link_urls: List[str] = []
    for r in ranked:
        for u in r["ext_links"]:
            if u not in link_urls and len(link_urls) < MAX_LINK_CHECKS:
                link_urls.append(u)
    broken = check_links(link_urls, link_deadline) if link_urls and time.monotonic() < link_deadline else {}
    for r in results:
        r["broken_links"] = sum(1 for u in r["ext_links"] if broken.get(u))
        r["broken_urls"] = [u for u in r["ext_links"] if broken.get(u)]
        r["score"], r["signals"] = score_page(r, r["broken_links"])
        r["action"] = action_for(r["score"], r["signals"])

    return {
        "origin": origin, "discovery": source, "pages_discovered": discovered,
        "pages_scanned": len(results), "skipped_budget": skipped_budget,
        "skipped_robots": skipped_robots, "links_checked": len(broken),
        "warnings": warnings, "results": results,
    }


def human_age(dt: Optional[datetime], src: str) -> str:
    if not dt:
        return "Unknown (no update date found)"
    m = _months(dt)
    ago = "this month" if m < 1 else (f"{int(m)} month{'s' if int(m) != 1 else ''} ago")
    return f"{ago} ({src})" if src else ago
