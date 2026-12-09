import React, { useEffect, useMemo } from 'react';
import { ArrowRight, Check, Minus } from 'lucide-react';
import './landing.css';

interface LandingProps {
  onEnterApp: () => void;
}

/** Optional public contact for access requests. Set VITE_CONTACT_EMAIL at build time; when absent the
 *  "Request access" button is simply not rendered (no address is hard-coded in the bundle). */
const CONTACT_EMAIL: string = (import.meta.env.VITE_CONTACT_EMAIL as string | undefined)?.trim() ?? '';
const REQUEST_HREF = CONTACT_EMAIL
  ? `mailto:${CONTACT_EMAIL}?subject=${encodeURIComponent('CoreText access request')}`
  : '';

const Mark: React.FC<{ size?: number }> = ({ size = 30 }) => (
  <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" focusable="false">
    <rect width="32" height="32" rx="8" fill="currentColor" />
    <path d="M7 22 L13 17 L18 19.5 L25 9" fill="none" stroke="oklch(96.5% 0.012 88)" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
    <circle cx="25" cy="9" r="3" fill="oklch(73% 0.17 40)" />
  </svg>
);

/** Illustrative compounding curve: 12 months at ~8.5% monthly growth. */
function useCurve() {
  return useMemo(() => {
    const W = 480, H = 150, PAD = 10;
    const vals = Array.from({ length: 13 }, (_, i) => Math.pow(1.085, i));
    const max = vals[vals.length - 1];
    const pts = vals.map((v, i) => {
      const x = (i / 12) * W;
      const y = H - PAD - ((v - 1) / (max - 1)) * (H - PAD * 2);
      return [x, y] as const;
    });
    const line = pts.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`).join(' ');
    const area = `${line} L${W},${H} L0,${H} Z`;
    const last = pts[pts.length - 1];
    return { W, H, line, area, last };
  }, []);
}

function useReveal() {
  useEffect(() => {
    const els = Array.from(document.querySelectorAll<HTMLElement>('.lp [data-reveal]'));
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduce || !('IntersectionObserver' in window)) {
      els.forEach((e) => e.classList.add('is-in'));
      return;
    }
    const io = new IntersectionObserver(
      (entries) =>
        entries.forEach((en) => {
          if (en.isIntersecting) {
            en.target.classList.add('is-in');
            io.unobserve(en.target);
          }
        }),
      { rootMargin: '0px 0px -8% 0px', threshold: 0.08 },
    );
    els.forEach((e) => io.observe(e));
    return () => io.disconnect();
  }, []);
}

type Status = 'live' | 'sim';
const MODULES: { n: string; title: string; body: string; status: Status }[] = [
  { n: '01', title: 'Command deck', body: 'One view of every site you own: asset value, monthly revenue, authority and health. You record the figures; CoreText keeps them side by side and comparable.', status: 'live' },
  { n: '02', title: 'AI Co-Director', body: 'Ask a strategist about any site in plain language. Runs on your own OpenRouter, OpenAI or Anthropic key, so you choose the model and you own the bill.', status: 'live' },
  { n: '03', title: 'Atomization studio', body: 'Paste one article, get channel-ready drafts: newsletter, social posts, a video script and a podcast outline. You review and publish them yourself.', status: 'live' },
  { n: '04', title: 'Decision queue', body: 'A daily briefing of what needs a call, with an approve-and-track workflow so nothing sits in your head.', status: 'live' },
  { n: '05', title: 'Monetization radar', body: 'Spot revenue opportunities per site and log the ones you take. Captured items update your tracked figures inside CoreText.', status: 'sim' },
  { n: '06', title: 'AI-search visibility', body: 'Plan and track how ChatGPT, Perplexity and Claude cite each asset, and queue the fixes. Audits run as in-app simulations today.', status: 'sim' },
  { n: '07', title: 'Decay shields', body: 'Flag pages likely to slide in rankings and schedule a refresh before traffic drops. Tracked in-app; no external publishing.', status: 'sim' },
  { n: '08', title: 'Competitor intercepts', body: 'Keep rivals and trending topics on one board, and decide which to answer. Actions are logged in CoreText only.', status: 'sim' },
  { n: '09', title: 'Hive learnings', body: 'Carry what worked on one site to the others as a recorded learning, so the whole portfolio benefits from each win.', status: 'sim' },
];

const FAQ: { q: string; a: string }[] = [
  { q: 'Can I sign up?', a: 'Not openly. Access is by single-use invitation code issued by the workspace owner. If you have a code, sign in and register; if you do not, ask whoever invited you.' },
  { q: 'Do I need an AI API key?', a: 'The workspace runs without one, but the Co-Director and the atomization studio need a key to produce real model output. Without it you get clearly templated fallbacks. Keys are write-only in the interface, so they are never shown back to users.' },
  { q: 'Does CoreText publish to my websites or social accounts?', a: 'No. Nothing is pushed to external systems today. Drafts and decisions live in CoreText for you to act on. The modules marked Simulated record and track actions inside the app.' },
  { q: 'Does it pull my analytics and revenue automatically?', a: 'Not yet. You record each site’s figures and CoreText keeps them organized. Live data connections are not part of what ships today.' },
  { q: 'Is my data separate from other customers’ data?', a: 'A deployment is a single shared workspace for the people the owner invites, with owner, admin and viewer roles. Per-user tenant isolation is not built, so treat it as a private team tool, not a multi-customer platform.' },
  { q: 'What does it cost?', a: 'Pricing is not published. Access is invitation-only for now; the owner can tell you the terms.' },
];

export const Landing: React.FC<LandingProps> = ({ onEnterApp }) => {
  const c = useCurve();
  useReveal();

  const SignIn = ({ cls = 'lp-btn' }: { cls?: string }) => (
    <button type="button" className={cls} onClick={onEnterApp}>
      Sign in <ArrowRight size={17} aria-hidden="true" />
    </button>
  );

  return (
    <div className="lp">
      <a className="lp-skip" href="#main">Skip to content</a>

      <header className="lp-nav">
        <div className="lp-wrap lp-nav__in">
          <a className="lp-brand" href="#top" aria-label="CoreText home">
            <Mark />
            <span className="lp-brand__name">CoreText</span>
          </a>
          <nav className="lp-nav__links" aria-label="Primary">
            <a href="#inside">What’s inside</a>
            <a href="#how">How it works</a>
            <a href="#trust">Security</a>
            <a href="#faq">FAQ</a>
          </nav>
          <div className="lp-nav__cta">
            {REQUEST_HREF && <a className="lp-btn lp-btn--ghost lp-btn--sm" href={REQUEST_HREF}>Request access</a>}
            <button type="button" className="lp-btn lp-btn--sm" onClick={onEnterApp}>Sign in</button>
          </div>
        </div>
      </header>

      <main id="main">
        {/* ------------------------------------------------ Hero */}
        <section className="lp-hero" id="top" aria-labelledby="hero-title">
          <div className="lp-wrap lp-hero__grid">
            <div>
              <p className="lp-eyebrow lp-mono lp-rise lp-d1">The executive OS for website owners</p>
              <h1 id="hero-title" className="lp-h1 lp-rise lp-d2">
                Run your websites like a <em>portfolio</em>, not a to-do list.
              </h1>
              <p className="lp-lede lp-rise lp-d3">
                CoreText is one command center for every site you own. See what each is worth, work a daily
                decision queue, put an AI co-director on call, and turn a single article into drafts for every channel.
              </p>
              <div className="lp-actions lp-rise lp-d4">
                <SignIn cls="lp-btn lp-btn--accent" />
                {REQUEST_HREF && <a className="lp-btn lp-btn--ghost" href={REQUEST_HREF}>Request access</a>}
                <a className="lp-btn lp-btn--ghost" href="#inside">See what’s inside</a>
              </div>
              <p className="lp-fine lp-rise lp-d5">Invitation-only · Bring your own AI key · 2FA available</p>
            </div>

            <figure className="lp-panel-wrap lp-rise lp-d4" aria-label="Illustration of the portfolio ledger, using sample data">
              <div className="lp-panel">
                <div className="lp-panel__top lp-mono">
                  <span>Portfolio ledger</span>
                  <span className="lp-chip-sample">Sample data</span>
                </div>
                <div className="lp-panel__big">
                  <span className="lp-panel__fig">$1,284,500</span>
                  <span className="lp-gain">▲ 18.4% · 12 mo</span>
                </div>
                <p className="lp-panel__sub">Combined asset value across 3 sites</p>

                <svg className="lp-chart" viewBox={`0 0 ${c.W} ${c.H}`} role="img" aria-label="Illustrative rising line chart of combined asset value over twelve months">
                  <defs>
                    <linearGradient id="lp-area" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0" stopColor="oklch(73% 0.17 40)" stopOpacity="0.35" />
                      <stop offset="1" stopColor="oklch(73% 0.17 40)" stopOpacity="0" />
                    </linearGradient>
                  </defs>
                  {[0.25, 0.5, 0.75].map((t) => (
                    <line key={t} x1="0" x2={c.W} y1={c.H * t} y2={c.H * t} stroke="oklch(33% 0.03 262)" strokeWidth="1" strokeDasharray="2 5" />
                  ))}
                  <path className="lp-chart__area" d={c.area} fill="url(#lp-area)" />
                  <path className="lp-chart__line" d={c.line} pathLength={1} fill="none" stroke="oklch(94% 0.01 88)" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
                  <circle className="lp-chart__dot" cx={c.last[0] - 3} cy={c.last[1]} r="5" fill="oklch(73% 0.17 40)" />
                </svg>

                <div className="lp-rows" role="table" aria-label="Sample sites">
                  <div className="lp-row lp-row--head" role="row">
                    <span role="columnheader">Site</span><span className="num" role="columnheader">Revenue / mo</span><span className="num" role="columnheader">Health</span>
                  </div>
                  <div className="lp-row" role="row"><span role="cell">Harbor Finance Guide</span><span className="num" role="cell"><b>$14,200</b></span><span className="num" role="cell"><b>92</b></span></div>
                  <div className="lp-row" role="row"><span role="cell">Fieldnotes Gear</span><span className="num" role="cell"><b>$9,850</b></span><span className="num" role="cell"><b>87</b></span></div>
                  <div className="lp-row" role="row"><span role="cell">Kiln &amp; Co. Recipes</span><span className="num" role="cell"><b>$6,700</b></span><span className="num" role="cell"><b>74</b></span></div>
                </div>

                <div className="lp-queue">
                  <span className="lp-queue__dot" aria-hidden="true" />
                  <div>
                    Refresh “Index funds for beginners”
                    <small>Rank decay predicted · awaiting your approval</small>
                  </div>
                </div>
              </div>
              <figcaption className="lp-caption">Illustrative sample data, not real customer figures.</figcaption>
            </figure>
          </div>
        </section>

        {/* ------------------------------------------------ Facts strip */}
        <section className="lp-facts" aria-label="At a glance">
          <div className="lp-wrap lp-facts__grid">
            {[
              ['Access', 'Invitation-only'],
              ['Roles', 'Owner, admin, viewer'],
              ['Sign-in', 'Password + TOTP 2FA'],
              ['AI', 'Your key, your model'],
            ].map(([k, v]) => (
              <div className="lp-fact" key={k}>
                <div className="lp-fact__k lp-mono">{k}</div>
                <div className="lp-fact__v">{v}</div>
              </div>
            ))}
          </div>
        </section>

        {/* ------------------------------------------------ Modules */}
        <section className="lp-section" id="inside" aria-labelledby="inside-title">
          <div className="lp-wrap">
            <div className="lp-sec-head" data-reveal>
              <div>
                <span className="lp-num lp-mono">§ 01 — What’s inside</span>
                <h2 id="inside-title" className="lp-h2">Nine modules. <em>Honestly labeled.</em></h2>
              </div>
              <p>
                Four modules work against real data and real models today. Five are planning tools that record and track
                decisions inside CoreText without touching your live sites. We mark which is which, so you never act on a
                result that was only simulated.
              </p>
            </div>
            <div className="lp-legend" data-reveal>
              <span><i className="lp-tag lp-tag--live">Live</i> Works on your data or your AI key</span>
              <span><i className="lp-tag lp-tag--sim">Simulated</i> Tracked in-app; nothing is sent outside</span>
            </div>
            <ul className="lp-mods">
              {MODULES.map((m, i) => (
                <li key={m.n} className="lp-mod" data-reveal style={{ ['--d' as string]: `${(i % 3) * 90}ms` }}>
                  <div className="lp-mod__top lp-mono">
                    <span>{m.n}</span>
                    <span className={`lp-tag ${m.status === 'live' ? 'lp-tag--live' : 'lp-tag--sim'}`}>{m.status === 'live' ? 'Live' : 'Simulated'}</span>
                  </div>
                  <h3>{m.title}</h3>
                  <p>{m.body}</p>
                </li>
              ))}
            </ul>
          </div>
        </section>

        {/* ------------------------------------------------ How it works */}
        <section className="lp-section lp-section--tint" id="how" aria-labelledby="how-title">
          <div className="lp-wrap">
            <div className="lp-sec-head" data-reveal>
              <div>
                <span className="lp-num lp-mono">§ 02 — How it works</span>
                <h2 id="how-title" className="lp-h2">From scattered tabs to <em>one morning routine.</em></h2>
              </div>
              <p>No integrations to wire up and no agent to babysit. You bring the sites and the judgment; CoreText brings structure and a strategist.</p>
            </div>
            <ol className="lp-steps">
              {[
                ['1', 'Add your sites', 'Register each site with its niche, revenue and value. They sit side by side in the command deck, so the weakest and strongest assets are obvious at a glance.'],
                ['2', 'Work the queue', 'Open the daily briefing, approve or pass on each decision, and keep a record of what you chose and why.'],
                ['3', 'Ask and atomize', 'Talk a strategy through with the Co-Director, then turn the winning article into drafts for every channel and ship them yourself.'],
              ].map(([n, t, b], i) => (
                <li className="lp-step" key={n} data-reveal style={{ ['--d' as string]: `${i * 90}ms` }}>
                  <span className="lp-step__n" aria-hidden="true">{n}</span>
                  <h3>{t}</h3>
                  <p>{b}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* ------------------------------------------------ Trust */}
        <section className="lp-section lp-night" id="trust" aria-labelledby="trust-title">
          <div className="lp-wrap">
            <div className="lp-sec-head" data-reveal>
              <div>
                <span className="lp-num lp-mono">§ 03 — Security &amp; straight talk</span>
                <h2 id="trust-title" className="lp-h2">Built carefully. <em>Described plainly.</em></h2>
              </div>
              <p>Your site data and AI keys are sensitive. Here is what protects them, and the limits we would rather tell you about up front.</p>
            </div>
            <div className="lp-cols">
              <div className="lp-col" data-reveal>
                <h3>What’s in place</h3>
                <ul className="lp-list">
                  {[
                    ['Invitation-only registration', 'Single-use, hashed codes; disposable-email domains are blocked.'],
                    ['Hardened sign-in', 'bcrypt passwords, throttled attempts, optional TOTP two-factor with single-use backup codes.'],
                    ['Role-based access', 'Owner, admin and viewer roles enforced on the server, with an audit trail for sensitive actions.'],
                    ['Write-only AI keys', 'Provider keys are never displayed back to users once saved.'],
                    ['Strict browser protections', 'Content-Security-Policy, frame blocking and other security headers on every response.'],
                  ].map(([t, d]) => (
                    <li key={t}><Check size={17} aria-hidden="true" /><div>{t}<span>{d}</span></div></li>
                  ))}
                </ul>
              </div>
              <div className="lp-col" data-reveal style={{ ['--d' as string]: '120ms' }}>
                <h3>What it isn’t, yet</h3>
                <ul className="lp-list lp-list--no">
                  {[
                    ['No external publishing', 'It does not post to your sites or social accounts.'],
                    ['No automatic analytics sync', 'Figures are recorded by you, not pulled from other tools.'],
                    ['One shared workspace', 'Per-user tenant isolation is not built, so it is a private team tool.'],
                    ['No compliance certifications', 'No SOC 2 or similar claims; do not store regulated data.'],
                  ].map(([t, d]) => (
                    <li key={t}><Minus size={17} aria-hidden="true" /><div>{t}<span>{d}</span></div></li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        </section>

        {/* ------------------------------------------------ FAQ */}
        <section className="lp-section" id="faq" aria-labelledby="faq-title">
          <div className="lp-wrap">
            <div className="lp-sec-head" data-reveal>
              <div>
                <span className="lp-num lp-mono">§ 04 — Questions</span>
                <h2 id="faq-title" className="lp-h2">Before you <em>ask.</em></h2>
              </div>
            </div>
            <div className="lp-faq" data-reveal>
              {FAQ.map((f) => (
                <details key={f.q}>
                  <summary>{f.q}</summary>
                  <div>{f.a}</div>
                </details>
              ))}
            </div>
          </div>
        </section>

        {/* ------------------------------------------------ Final CTA */}
        <section className="lp-section lp-night lp-cta" aria-labelledby="cta-title">
          <div className="lp-wrap" data-reveal>
            <h2 id="cta-title" className="lp-h2">Bring your sites <em>under one roof.</em></h2>
            <p>Have an invitation? Sign in and open the command deck.{REQUEST_HREF ? ' No invitation yet? Ask for access.' : ' No invitation? Ask the workspace owner for a code.'}</p>
            <div className="lp-actions">
              <SignIn cls="lp-btn lp-btn--light" />
              {REQUEST_HREF && <a className="lp-btn lp-btn--outline-light" href={REQUEST_HREF}>Request access</a>}
            </div>
          </div>
        </section>
      </main>

      <footer className="lp-foot lp-night">
        <div className="lp-wrap lp-foot__in">
          <span className="lp-brand"><Mark size={24} /><span className="lp-brand__name">CoreText</span></span>
          <nav aria-label="Footer">
            <a href="#inside">What’s inside</a>
            <a href="#trust">Security</a>
            <a href="#faq">FAQ</a>
            <a href="#top">Back to top</a>
          </nav>
          <span>© 2026 CoreText</span>
        </div>
      </footer>
    </div>
  );
};
