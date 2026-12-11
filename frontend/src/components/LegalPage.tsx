import React, { useEffect } from 'react';
import { ArrowLeft } from 'lucide-react';
import './landing.css';
import { Mark } from './Mark';
import { CONTACT_EMAIL, CONTACT_HREF } from './contact';

export type LegalKind = 'privacy' | 'terms';

const UPDATED = 'December 11, 2026';

type Section = { h: string; p: (string | string[])[] };

const contactLine = CONTACT_EMAIL
  ? `Write to ${CONTACT_EMAIL}.`
  : 'Contact the workspace owner who invited you.';

const PRIVACY: Section[] = [
  { h: 'Who this covers', p: ['CoreText is a private, invitation-only workspace for managing a portfolio of websites. It is run by its owner (“we”). This policy explains what the service collects, why, and who else handles it.'] },
  { h: 'What we collect', p: [[
    'Account details: your email address, your name, your role, and a bcrypt hash of your password. We never store your password itself.',
    'Two-factor data, if you turn it on: an encrypted authenticator secret and hashed single-use backup codes.',
    'Workspace content you create: site names and figures, decisions, chat messages with the AI Co-Director, content you submit for atomization, and the monetization ledger.',
    'AI provider keys you save in Settings. They are encrypted at rest and are never displayed back to you.',
    'Invitation codes: stored only as a one-way hash, together with the role and whether the code has been used.',
    'Security records: an audit log of sensitive actions (the action, the account email, the item affected, a short detail such as a site ID or an amount, and the time), and short-lived rate-limit counters keyed by IP address and, for sign-in attempts, by account email. Expired counters are removed periodically.',
  ]] },
  { h: 'What we do not do', p: ['We do not run advertising or analytics trackers, we do not sell personal data, and we do not use cookies. Your sign-in token is kept in your browser’s local storage and is removed when you sign out.'] },
  { h: 'Why we use it', p: ['To run the service, authenticate you, keep accounts and workspaces separate, protect against abuse and brute-force attempts, and respond to your questions.'] },
  { h: 'Who else handles your data', p: [[
    'Vercel hosts the application and processes requests. Like any host, it keeps standard request logs (such as IP address, browser and time) under its own policy.',
    'Neon hosts the database where account and workspace data are stored.',
    'AI providers (OpenRouter, OpenAI or Anthropic, depending on the key configured) receive the prompts you send to the Co-Director and the content you submit for atomization. Their own terms and privacy policies apply to that content.',
    'When you run the Decay scanner, our servers request the public pages of the website URL you registered (identifying as CoreTextBot, honouring robots.txt) and store the results: page URLs, titles, dates and findings. If you generate a refresh brief, an excerpt of that page’s text (up to 6,000 characters) is sent to your configured AI provider.',
    'Google Fonts: when you load our pages, your browser requests typefaces from Google, which discloses your IP address to Google.',
  ]] },
  { h: 'Where data is processed', p: ['Our hosting and AI providers may process data in countries other than your own, including the United States. We do not control their locations; please check their policies if this matters to you.'] },
  { h: 'How long we keep it', p: ['Account and workspace data are kept while your account exists. When an account is removed, its personal data is deleted, but audit records that name the account email are kept for security and accountability and are not erased with it. Rate-limit counters are short-lived. To have your account and workspace data deleted, ask us using the contact below; sites a user owns are deleted first, then the account.'] },
  { h: 'Security', p: ['Access is by invitation, sign-in is throttled, two-factor authentication is available, roles are enforced on the server, and the site sets strict browser security headers. No system is perfectly secure, so please use a strong, unique password and enable two-factor authentication.'] },
  { h: 'If something goes wrong', p: ['If we learn that a security incident has exposed your personal data, we will tell the affected users by email without undue delay, as far as we are able and the law requires.'] },
  { h: 'Your choices', p: ['You can ask to see, correct or delete the personal data we hold about you, and, where the law that applies to you gives you further rights, to exercise them. You can change your password and manage two-factor authentication in Settings at any time. If you are unhappy with how we handle your data, tell us first; you may also contact your local data protection authority.'] },
  { h: 'Children', p: ['CoreText is for adults and is not directed at anyone under 18.'] },
  { h: 'Changes', p: ['If we change this policy, we will update the date at the top of this page. For material changes we will also tell users by email where we can.'] },
  { h: 'Contact', p: [contactLine] },
];

const TERMS: Section[] = [
  { h: 'Using CoreText', p: ['CoreText is a private workspace available by invitation. By signing in or registering with an invitation code, you agree to these terms. If you do not agree, do not use the service.'] },
  { h: 'Your account', p: ['Keep your credentials secure and use two-factor authentication where possible. You are responsible for activity under your account. Tell us promptly if you suspect unauthorised access.'] },
  { h: 'Your content', p: ['You keep ownership of the content you add. You give us permission to store and process it only to operate the service for you, including sending prompts you submit, and text excerpts of pages you ask us to analyse, to the AI provider whose key is configured. You confirm you may request the public pages of any website URL you register for scanning.'] },
  { h: 'AI output', p: ['AI-generated drafts and answers can be inaccurate, incomplete or out of date. Review everything before you rely on it or publish it. You are responsible for how you use it.'] },
  { h: 'What the features are', p: ['Several modules are trackers: you record and manage items inside CoreText, and nothing is sent to your websites, ad networks or other third-party systems. Figures such as revenue and asset value are entered by you, and asset value uses an assumed multiple, so treat them as your own bookkeeping. CoreText does not provide financial, tax, investment or legal advice.'] },
  { h: 'Acceptable use', p: [[
    'Do not attempt to access other accounts or data, or probe or disrupt the service.',
    'Do not use it to break the law or others’ rights, or to generate or distribute malware or spam.',
    'Do not store regulated or highly sensitive data (such as payment card numbers or health records).',
  ]] },
  { h: 'AI provider keys and costs', p: ['You supply your own AI provider keys. You are responsible for the usage costs and the provider’s terms.'] },
  { h: 'Third-party services', p: ['CoreText relies on services we do not control, including hosting, database and AI providers. We are not responsible for their availability, output or terms.'] },
  { h: 'Ending your access', p: ['You can stop using CoreText at any time and ask us to delete your account. We may suspend or end access if these terms are broken or to protect the service or other users. Sections that by their nature should survive, such as the disclaimers and the limit of liability, continue to apply after access ends.'] },
  { h: 'Availability and changes', p: ['We try to keep the service running but do not guarantee uninterrupted availability. We may change or remove features or shut the service down.'] },
  { h: 'No warranty', p: ['The service is provided “as is” and “as available”, without warranties of any kind, to the extent the law allows.'] },
  { h: 'Limit of liability', p: ['To the extent the law allows, we are not liable for indirect or consequential losses, lost profits or lost data arising from use of the service, and our total liability is limited to the amount you paid us for the service in the previous twelve months, which for invited users is typically nothing.'] },
  { h: 'Changes to these terms', p: ['We may update these terms and will change the date above when we do. Continuing to use the service after a change means you accept the updated terms.'] },
  { h: 'General', p: ['If any part of these terms is found unenforceable, the rest still applies. These terms and the privacy policy are the whole agreement between you and us about the service.'] },
  { h: 'Contact', p: [contactLine] },
];

const COPY: Record<LegalKind, { title: string; intro: string; sections: Section[]; other: [string, string] }> = {
  privacy: { title: 'Privacy policy', intro: 'What CoreText collects, why, and who else handles it.', sections: PRIVACY, other: ['/terms', 'Terms of use'] },
  terms: { title: 'Terms of use', intro: 'The ground rules for using CoreText.', sections: TERMS, other: ['/privacy', 'Privacy policy'] },
};

export const LegalPage: React.FC<{ kind: LegalKind }> = ({ kind }) => {
  const c = COPY[kind];
  useEffect(() => {
    document.title = `${c.title} — CoreText`;
    window.scrollTo(0, 0);
  }, [c.title]);

  return (
    <div className="lp">
      <a className="lp-skip" href="#main">Skip to content</a>
      <header className="lp-nav">
        <div className="lp-wrap lp-nav__in">
          <a className="lp-brand" href="/" aria-label="CoreText home">
            <Mark />
            <span className="lp-brand__name">CoreText</span>
          </a>
          <a className="lp-btn lp-btn--ghost lp-btn--sm" href="/"><ArrowLeft size={16} aria-hidden="true" /> Back to home</a>
        </div>
      </header>

      <main id="main" className="lp-section lp-legal">
        <div className="lp-wrap">
          <p className="lp-eyebrow lp-mono">Last updated {UPDATED}</p>
          <h1 className="lp-h2 lp-legal__title">{c.title}</h1>
          <p className="lp-legal__intro">{c.intro}</p>
          <div className="lp-legal__body">
            {c.sections.map((s) => (
              <section key={s.h} aria-labelledby={`h-${s.h.replace(/\W+/g, '-')}`}>
                <h2 id={`h-${s.h.replace(/\W+/g, '-')}`}>{s.h}</h2>
                {s.p.map((blk, i) =>
                  Array.isArray(blk) ? (
                    <ul key={i}>{blk.map((li) => <li key={li}>{li}</li>)}</ul>
                  ) : (
                    <p key={i}>
                      {blk}
                      {s.h === 'Contact' && CONTACT_HREF && <> <a href={CONTACT_HREF}>Email us</a>.</>}
                    </p>
                  ),
                )}
              </section>
            ))}
          </div>
        </div>
      </main>

      <footer className="lp-foot lp-night">
        <div className="lp-wrap lp-foot__in">
          <span className="lp-brand"><Mark size={24} /><span className="lp-brand__name">CoreText</span></span>
          <nav aria-label="Footer">
            <a href="/">Home</a>
            <a href={c.other[0]}>{c.other[1]}</a>
            {CONTACT_HREF && <a href={CONTACT_HREF}>Contact</a>}
          </nav>
          <span>© 2026 CoreText</span>
        </div>
      </footer>
    </div>
  );
};
