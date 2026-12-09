import os
import html
import json
import logging
from typing import Dict, Any, List, Optional
from app import schemas

log = logging.getLogger(__name__)


def _esc(value) -> str:
    """Escape a value interpolated into server-built HTML (F-04)."""
    return html.escape(str(value), quote=True)


def sanitize_html(raw: str) -> str:
    """Strip everything except a small allow-list of formatting tags/classes
    from AI/LLM-produced HTML before it is stored and rendered (F-04).
    Server-side defense-in-depth; the frontend sanitizes again with DOMPurify."""
    if not raw:
        return raw
    try:
        import bleach
        return bleach.clean(
            raw,
            tags=["h4", "p", "ul", "ol", "li", "div", "span", "strong", "em", "code", "br"],
            attributes={"*": ["class"]},
            strip=True,
        )
    except Exception:
        # Never store the raw provider HTML if the sanitizer is unavailable:
        # escaping makes it inert (visible markup text, no execution).
        return html.escape(raw)


# ---------------------------------------------------------------------------
# Real LLM call. Priority: OpenRouter (selected model) -> OpenAI -> Anthropic.
# Graceful degradation: if no key is configured or the call fails, callers
# fall back to templates.
# ---------------------------------------------------------------------------
def _resolve_keys(openai_key, anthropic_key, openrouter_key):
    oai = (openai_key or os.getenv("OPENAI_API_KEY") or "").strip()
    ant = (anthropic_key or os.getenv("ANTHROPIC_API_KEY") or "").strip()
    orr = (openrouter_key or os.getenv("OPENROUTER_API_KEY") or "").strip()
    return oai, ant, orr


def _safe_err(e: Exception) -> str:
    """Sanitize an LLM provider exception into a user-safe message.
    Never echo secrets (API keys) — only status codes + provider messages."""
    msg = str(e)
    # Strip anything that looks like a bearer token / long alphanumeric secret.
    import re
    msg = re.sub(r"sk-[A-Za-z0-9_\-]{8,}", "<redacted-key>", msg)
    msg = re.sub(r"Bearer [A-Za-z0-9_\-\.]{8,}", "Bearer <redacted-key>", msg)
    return msg


def _chat_via_openrouter(api_key: str, model: str, system: str, user: str,
                         max_tokens: int = 1200):
    try:
        from openai import OpenAI
        # OpenRouter is OpenAI-compatible; route through its base_url.
        client = OpenAI(api_key=api_key, base_url="https://openrouter.ai/api/v1")
        # OpenRouter requires referer/title headers for some routing tiers; harmless otherwise.
        extra_headers = {
            "HTTP-Referer": "https://coretext-eight.vercel.app",
            "X-Title": "CoreText Executive OS",
        }
        resp = client.chat.completions.create(
            model=model or "openai/gpt-4o-mini",
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            max_tokens=max_tokens,
            temperature=0.7,
            timeout=30,
            extra_headers=extra_headers,
        )
        return resp.choices[0].message.content.strip(), None
    except Exception as e:
        log.warning("OpenRouter call failed: %s: %s", type(e).__name__, _safe_err(e))
        return None, f"{type(e).__name__}: {_safe_err(e)}"


def _chat_via_openai(api_key: str, system: str, user: str, max_tokens: int = 1200):
    try:
        from openai import OpenAI
        client = OpenAI(api_key=api_key)
        resp = client.chat.completions.create(
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            max_tokens=max_tokens,
            temperature=0.7,
            timeout=30,
        )
        return resp.choices[0].message.content.strip(), None
    except Exception as e:
        log.warning("OpenAI call failed: %s", _safe_err(e))
        return None, f"{type(e).__name__}: {_safe_err(e)}"


def _chat_via_anthropic(api_key: str, system: str, user: str, max_tokens: int = 1200):
    try:
        import anthropic
        client = anthropic.Anthropic(api_key=api_key)
        resp = client.messages.create(
            model=os.getenv("ANTHROPIC_MODEL", "claude-3-5-haiku-latest"),
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
            timeout=30,
        )
        return resp.content[0].text.strip(), None
    except Exception as e:
        log.warning("Anthropic call failed: %s", _safe_err(e))
        return None, f"{type(e).__name__}: {_safe_err(e)}"


def _llm_text(system: str, user: str, openai_key, anthropic_key, openrouter_key=None,
             llm_model: str = "openai/gpt-4o-mini", max_tokens: int = 1200):
    oai, ant, orr = _resolve_keys(openai_key, anthropic_key, openrouter_key)
    last_err = None
    # 1) OpenRouter (selected model) — preferred when a key is set.
    if orr:
        out, err = _chat_via_openrouter(orr, llm_model, system, user, max_tokens)
        if out:
            return out, None
        last_err = err
    # 2) Direct OpenAI
    if oai:
        out, err = _chat_via_openai(oai, system, user, max_tokens)
        if out:
            return out, None
        last_err = err or last_err
    # 3) Anthropic
    if ant:
        out, err = _chat_via_anthropic(ant, system, user, max_tokens)
        if out:
            return out, None
        last_err = err or last_err
    return None, last_err


SYSTEM_CHAT = (
    "You are the CoreText Conversational Co-Director AI for an Executive OS that helps "
    "shareholders compound digital asset value. You give sharp, specific, actionable strategic "
    "advice about content, SEO/GEO, monetization, and competitive interception for a website. "
    "Respond in clean HTML (h4 headings, p, ul/li, div cards) styled for a dark slate UI — "
    "do NOT use markdown fences. Be concrete and avoid hype. Keep it under ~250 words."
)


def generate_chat_reply(site_name: str, user_query: str,
                        openai_key: str = None, anthropic_key: str = None,
                        openrouter_key: str = None, llm_model: str = "openai/gpt-4o-mini") -> str:
    has_key = any((openrouter_key, openai_key, anthropic_key))
    # Try the real LLM first (OpenRouter preferred). Returns (text, error).
    llm, err = _llm_text(
        SYSTEM_CHAT,
        f"Site: {site_name}\nShareholder question: {user_query}",
        openai_key, anthropic_key, openrouter_key, llm_model,
    )
    if llm:
        return sanitize_html(llm)
    # No real reply obtained. If a key was configured we want to be honest about
    # the failure and show the actual provider error (never the secret key).
    if has_key:
        err_detail = err or "provider returned no content and no error"
        return (
            f"<h4 class='text-base font-bold text-rose-400 border-b border-slate-800 pb-2'>"
            f"Co-Director Offline — LLM Call Failed</h4>"
            f"<p class='text-slate-300'>A model key was configured (model: <code>{_esc(llm_model)}</code>) "
            f"but the provider did not return a reply.</p>"
            f"<p class='text-xs text-slate-400 mt-2 font-mono'>{_esc(err_detail)}</p>"
            f"<p class='text-xs text-slate-400 mt-2'>Common causes: invalid/revoked key, "
            f"model unavailable on your tier, or rate limit (free tier: 20 RPM). "
            f"Re-check the key in Settings and Save again.</p>"
        )
    # Graceful fallback to the templated reply (no key configured at all).
    return _templated_chat_reply(site_name, user_query)


def _templated_chat_reply(site_name: str, user_query: str) -> str:
    lower = user_query.lower()
    if "transition" in lower or "product reviews" in lower:
        return (
            f"<h4 class='text-base font-bold text-slate-100 border-b border-slate-800 pb-2'>6-Month Strategic Transition Roadmap: Informational to Product Reviews</h4>"
            f"<p class='text-slate-300'>To maximize revenue compounding on <strong>{_esc(site_name)}</strong> without diluting existing topical authority moats, we must deploy a disciplined three-phase institutional pivot:</p>"
            f"<div class='space-y-2 mt-3'>"
            f"  <div class='p-3 bg-slate-950 rounded-xl border border-slate-800'>"
            f"    <strong class='text-emerald-400 block text-xs'>Phase 1 (Months 1-2): Inject Comparison Blocks in Existing Pillars</strong>"
            f"    <span class='text-xs text-slate-300'>Rather than publishing brand new posts entirely, we autonomously weave 3-column 'Product Review Alpha Tables' into our 15 highest-traffic informational posts. Immediate ROI lift.</span>"
            f"  </div>"
            f"  <div class='p-3 bg-slate-950 rounded-xl border border-slate-800'>"
            f"    <strong class='text-indigo-400 block text-xs'>Phase 2 (Months 3-4): Launch 'X vs Y' Multi-Agent Hub</strong>"
            f"    <span class='text-xs text-slate-300'>Deploy 20 highly citable 'X vs Y vs Z' institutional review clusters specifically formatted with our GEO answer modules for ChatGPT and Perplexity discovery.</span>"
            f"  </div>"
            f"  <div class='p-3 bg-slate-950 rounded-xl border border-slate-800'>"
            f"    <strong class='text-violet-400 block text-xs'>Phase 3 (Months 5-6): Custom Interactive ROI Calculation Widgets</strong>"
            f"    <span class='text-xs text-slate-300'>Build embeddable JavaScript cost calculators to solidify our EEAT 2.0 institutional moat.</span>"
            f"  </div>"
            f"</div>"
        )
    elif "competitor" in lower or "40 articles" in lower:
        return (
            f"<h4 class='text-base font-bold text-rose-400 border-b border-slate-800 pb-2'>Competitor Interception Analysis: Preemptive Counter-Offensive</h4>"
            f"<p class='text-slate-300'>We detected this exact content velocity spike from your market sector competitors. While they are executing uniform, flat text articles, we can intercept their organic reach by leveraging <strong>Layer 2 Niche & GEO Intelligence</strong>:</p>"
            f"<ul class='list-disc list-inside text-xs space-y-2 text-slate-300 mt-3'>"
            f"  <li><strong>The Flaw in Their Playbook:</strong> Their 40 articles completely lack interactive schemas, verifiable clinical/financial author review badges, and custom JavaScript calculators.</li>"
            f"  <li><strong>Our Superior Execution:</strong> We will instantly draft 10 'Alpha Review Pillars' that consolidate their 40 superficial topics into definitive, multi-format master guides.</li>"
            f"  <li><strong>Immediate Atomization:</strong> We will simultaneously push video outlines and LinkedIn B2B threads to ensure we capture the multi-channel audience before they rank.</li>"
            f"</ul>"
        )
    elif "october" in lower or "digital product" in lower:
        return (
            f"<h4 class='text-base font-bold text-purple-400 border-b border-slate-800 pb-2'>October Digital Product Launch Blueprint: Compound Pure Margin</h4>"
            f"<p class='text-slate-300'>Launching a proprietary digital asset by October 2026 is the ultimate Shareholder move. Here is your reverse-engineered 99-day demand buildup sequence for <strong>{_esc(site_name)}</strong>:</p>"
            f"<div class='space-y-2 mt-3'>"
            f"  <div class='p-3 bg-slate-950 rounded-xl border border-slate-800'>"
            f"    <strong class='text-amber-400 block text-xs'>July Sprint (Audience Validation & Email Magnets)</strong>"
            f"    <span class='text-xs text-slate-300'>Deploy 4 free downloadable interactive cheat sheets across our top 10 informational pillars to build an active pre-launch waitlist of 2,500 highly segmented buyers.</span>"
            f"  </div>"
            f"  <div class='p-3 bg-slate-950 rounded-xl border border-slate-800'>"
            f"    <strong class='text-emerald-400 block text-xs'>August Sprint (The 'Why Now' Content Cluster)</strong>"
            f"    <span class='text-xs text-slate-300'>Publish 6 highly authoritative case studies highlighting the exact problem your October digital product solves. Inject GEO Answer Baits so LLMs cite your upcoming solution.</span>"
            f"  </div>"
            f"  <div class='p-3 bg-slate-950 rounded-xl border border-slate-800'>"
            f"    <strong class='text-purple-400 block text-xs'>September Sprint (Atomized Social & Video Teasers)</strong>"
            f"    <span class='text-xs text-slate-300'>Auto-atomize the core case studies into 15 high-converting LinkedIn carousels and Twitter/X threads to maximize presale momentum.</span>"
            f"  </div>"
            f"</div>"
        )
    else:
        return (
            f"<h4 class='text-base font-bold text-slate-100 border-b border-slate-800 pb-2'>Shareholder Strategic Synthesis</h4>"
            f"<p class='text-slate-300'>I have ingested your directive regarding: <em class='text-indigo-300'>\"{_esc(user_query)}\"</em> for <strong>{_esc(site_name)}</strong>.</p>"
            f"<p class='text-xs text-slate-400 mt-2'>Based on our active Layer 3 Site Posture and Layer 2 Niche Velocity, this represents an exceptional compounding opportunity. I have drafted a custom 5-article structural brief and queued the necessary Tier 1 autonomous sitemap webhooks to execute this with zero operational friction.</p>"
        )


SYSTEM_ATOMIZE = (
    "You are the CoreText Atomization engine. Given a core asset title and a niche cluster, "
    "produce a full multi-channel content atomization blueprint. Return ONLY a JSON object with "
    "exactly these keys: newsletter, linkedin, twitter, youtube, podcast. Each value is a string "
    "with concrete, specific copy (no placeholders). Keep each section focused and professional."
)


def atomize_brief(core_title: str, cluster: str,
                  openai_key: str = None, anthropic_key: str = None,
                  openrouter_key: str = None, llm_model: str = "openai/gpt-4o-mini") -> schemas.AtomizationResponse:
    prefix = core_title.split(":")[0] if ":" in core_title else core_title
    prompt = f"Core asset title: {core_title}\nNiche cluster: {cluster}\nProduce the atomization blueprint."
    llm, _err = _llm_text(SYSTEM_ATOMIZE, prompt, openai_key, anthropic_key, openrouter_key, llm_model, max_tokens=2000)
    if llm:
        try:
            # Strip markdown fences if the model added them.
            cleaned = llm.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.split("```", 2)[1]
                if cleaned.startswith("json"):
                    cleaned = cleaned[4:]
            data = json.loads(cleaned)
            return schemas.AtomizationResponse(
                core_title=core_title,
                cluster=cluster,
                newsletter=data.get("newsletter", ""),
                linkedin=data.get("linkedin", ""),
                twitter=data.get("twitter", ""),
                youtube=data.get("youtube", ""),
                podcast=data.get("podcast", ""),
            )
        except Exception as e:
            log.warning("atomize JSON parse failed: %s; using template", _safe_err(e))
    # Fallback to templated blueprint.
    return _templated_atomize(core_title, cluster, prefix)


def _templated_atomize(core_title: str, cluster: str, prefix: str) -> schemas.AtomizationResponse:
    newsletter = (
        f"Subject: Why {prefix} is our definitive asset compounding play for 2026.\n\n"
        f"Executive Shareholder Summary:\n"
        f"Over the last 90 days, institutional algorithm shifts have created a completely unaddressed window in the '{cluster}' sector.\n"
        f"By structuring our knowledge data to align with Tier 1 GEO Answer parameters, we bypass traditional reactive SEO competition entirely.\n\n"
        f"Here is the exact mathematical blueprint we are deploying to capture institutional RevShare alpha..."
    )
    linkedin = (
        f"🚨 The industry has completely flipped its playbook on {cluster}.\n\n"
        f"If you're still relying on reactive 2025 keyword tools, you're leaving thousands in monthly digital equity on the table.\n\n"
        f"We just executed a collective 3-Layer Niche Analysis across 4,000 live publishing assets. Here are the 3 non-negotiable takeaways:\n\n"
        f"1. Stop publishing flat, unstructured text tables.\n"
        f"2. Weave verified dynamic JavaScript validation widgets into all review pillars.\n"
        f"3. Institutional RevShare moats have completely replaced one-off CPA transactions.\n\n"
        f"Full structural breakdown detailed below 👇"
    )
    twitter = (
        f"1/7 We just finalized our complete 2026 content investment portfolio for {cluster}.\n\n"
        f"Here is exactly how we reverse-engineered a $3,200/mo net return using automated Layer 2 Niche signals before competitor saturation occurs.\n\n"
        f"🧵 Thread below..."
    )
    youtube = (
        f"[0:00 - The Institutional Hook]: 'If you open your digital portfolio today and still see standard advisory writing wrappers, shut them down immediately.'\n"
        f"[1:15 - The Core Compounding Mechanism]: Display our active comparative chart. Highlight the exact 18.4% tax and yield harvesting alpha.\n"
        f"[4:30 - Autonomous Execution Action]: Showcase exactly how to deploy our pre-configured Webhook distribution pipelines."
    )
    podcast = (
        f"Topic 1: The structural migration from reactive single-site SEO tools to fully predictive Shareholder OS platforms.\n"
        f"Topic 2: Unpacking the exact mechanics of {core_title}.\n"
        f"Talking Point: Why human approval bottlenecks must be strictly proportional to decision significance (Tier 1 vs. Tier 4)."
    )
    return schemas.AtomizationResponse(
        core_title=core_title,
        cluster=cluster,
        newsletter=newsletter,
        linkedin=linkedin,
        twitter=twitter,
        youtube=youtube,
        podcast=podcast,
    )
