"""SSRF-hardened HTTP(S) fetcher (stdlib only).

The server fetches URLs that users type in, so every request goes through here:

* scheme must be http/https, no embedded credentials, ports limited to 80/443;
* the hostname is resolved ONCE and every returned address must be globally
  routable (loopback, private, link-local incl. cloud metadata 169.254.169.254,
  CGNAT, multicast, reserved, IPv4-mapped/6to4/Teredo/NAT64 forms are refused,
  so "2130706433", "0x7f.1", "[::ffff:127.0.0.1]" and similar tricks fail);
* the socket is then connected to that validated IP (not re-resolved), while TLS
  still verifies the certificate against the original hostname - this defeats
  DNS rebinding;
* redirects are followed manually (max 4) and each hop is revalidated;
* hard caps on response bytes and total wall-clock time.

TEST_ALLOW_IPS / TEST_ALLOW_PORTS exist only so the test-suite can reach a local
fixture server. They are plain module globals (empty by default), deliberately
not configurable from the environment.
"""
from __future__ import annotations

import http.client
import ipaddress
import socket
import ssl
import time
import urllib.parse
from dataclasses import dataclass, field
from typing import Dict, List, Optional

USER_AGENT = "CoreTextBot/1.0 (+https://coretext.vercel.app; content freshness check)"
ALLOWED_PORTS = {80, 443}
MAX_REDIRECTS = 4

# Test hooks only (see module docstring). Empty in production.
TEST_ALLOW_IPS: set = set()
TEST_ALLOW_PORTS: set = set()


class FetchError(Exception):
    """The fetch failed for a reason that is safe to show the user."""


class BlockedTarget(FetchError):
    """The URL or the address it resolves to is not allowed."""


@dataclass
class FetchResult:
    url: str                      # final URL after redirects
    status: int
    headers: Dict[str, str]       # lower-cased names
    body: bytes
    truncated: bool
    hops: List[str] = field(default_factory=list)   # every URL visited, in order


def _blocked_ip(ip: ipaddress._BaseAddress) -> bool:
    if str(ip) in TEST_ALLOW_IPS:
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return _blocked_ip(ip.ipv4_mapped)
        # Transitional forms can embed an IPv4 address that bypasses v4 checks.
        for net in ("2002::/16", "2001::/32", "64:ff9b::/96", "64:ff9b:1::/48", "100::/64"):
            if ip in ipaddress.ip_network(net):
                return True
    return not ip.is_global or ip.is_multicast


def parse_url(url: str):
    try:
        parts = urllib.parse.urlsplit(url.strip())
    except ValueError:
        raise BlockedTarget("That is not a valid URL.")
    if parts.scheme not in ("http", "https"):
        raise BlockedTarget("Only http and https URLs can be checked.")
    if parts.username or parts.password or "@" in (parts.netloc or ""):
        raise BlockedTarget("URLs with embedded credentials are not allowed.")
    host = (parts.hostname or "").strip(".").lower()
    if not host or len(host) > 253:
        raise BlockedTarget("That URL has no valid host.")
    try:
        port = parts.port or (443 if parts.scheme == "https" else 80)
    except ValueError:
        raise BlockedTarget("That URL has an invalid port.")
    if port not in ALLOWED_PORTS and port not in TEST_ALLOW_PORTS:
        raise BlockedTarget("Only the standard web ports (80, 443) can be checked.")
    return parts, host, port


def resolve_public(host: str, port: int) -> str:
    """Resolve host and return one validated address. ALL answers must be public."""
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError):
        raise FetchError("The host name could not be resolved.")
    addrs = []
    for info in infos:
        raw = info[4][0].split("%")[0]
        try:
            addrs.append(ipaddress.ip_address(raw))
        except ValueError:
            raise BlockedTarget("The host resolved to an unusable address.")
    if not addrs:
        raise FetchError("The host name could not be resolved.")
    if any(_blocked_ip(a) for a in addrs):
        raise BlockedTarget("That address is private or reserved and cannot be checked.")
    return str(addrs[0])


class _PinnedHTTP(http.client.HTTPConnection):
    def __init__(self, host, port, ip, timeout):
        super().__init__(host, port, timeout=timeout)
        self._ip = ip

    def connect(self):
        self.sock = socket.create_connection((self._ip, self.port), self.timeout)


class _PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, port, ip, timeout):
        super().__init__(host, port, timeout=timeout, context=ssl.create_default_context())
        self._ip = ip

    def connect(self):
        sock = socket.create_connection((self._ip, self.port), self.timeout)
        # Certificate and SNI are checked against the ORIGINAL hostname.
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


def fetch(url: str, *, method: str = "GET", max_bytes: int = 1_500_000,
          timeout: float = 8.0, deadline: Optional[float] = None) -> FetchResult:
    """Fetch url safely. `deadline` is an absolute time.monotonic() cutoff shared across a scan."""
    hops: List[str] = []
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        parts, host, port = parse_url(current)
        ip = resolve_public(host, port)
        hops.append(current)
        remaining = None if deadline is None else deadline - time.monotonic()
        if remaining is not None and remaining <= 0:
            raise FetchError("Time budget exhausted.")
        t = timeout if remaining is None else max(0.5, min(timeout, remaining))
        conn_cls = _PinnedHTTPS if parts.scheme == "https" else _PinnedHTTP
        conn = conn_cls(host, port, ip, t)
        try:
            path = urllib.parse.urlunsplit(("", "", parts.path or "/", parts.query, ""))
            conn.request(method, path, headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.5",
                "Accept-Encoding": "identity",
                "Connection": "close",
            })
            resp = conn.getresponse()
            headers = {k.lower(): v for k, v in resp.getheaders()}
            if resp.status in (301, 302, 303, 307, 308) and headers.get("location"):
                current = urllib.parse.urljoin(current, headers["location"])
                continue
            body = b""
            truncated = False
            if method != "HEAD" and max_bytes > 0:
                body = resp.read(max_bytes + 1)
                if len(body) > max_bytes:
                    body, truncated = body[:max_bytes], True
            return FetchResult(url=current, status=resp.status, headers=headers, body=body,
                               truncated=truncated, hops=hops)
        except (socket.timeout, TimeoutError):
            raise FetchError("The site took too long to respond.")
        except ssl.SSLError:
            raise FetchError("The site's TLS certificate could not be verified.")
        except (OSError, http.client.HTTPException):
            raise FetchError("The site could not be reached.")
        finally:
            try:
                conn.close()
            except Exception:
                pass
    raise FetchError("Too many redirects.")
