import React, { useState } from 'react';
import { ShieldCheck, RefreshCw, ExternalLink, Check, Sparkles, Radar } from 'lucide-react';
import * as T from '../../types';

interface DecayTabProps {
  items: T.DecayItem[];
  scan: T.DecayScan | null;
  siteUrl: string;
  canEdit: boolean;
  onScan: () => Promise<void>;
  onRecheck: (id: string) => Promise<void>;
  onHandle: (id: string, note: string) => Promise<void>;
  onBrief: (id: string) => Promise<void>;
}

const DISCOVERY_LABEL: Record<string, string> = {
  sitemap: 'sitemap.xml',
  homepage: 'homepage links (no sitemap found)',
};

const scoreStyle = (n: number) =>
  n >= 70 ? 'bg-rose-500/20 text-rose-300 border-rose-500/30' : n >= 40 ? 'bg-amber-500/15 text-amber-300 border-amber-500/30' : 'bg-slate-800 text-slate-300 border-slate-700';

export const DecayTab: React.FC<DecayTabProps> = ({ items, scan, siteUrl, canEdit, onScan, onRecheck, onHandle, onBrief }) => {
  const [busy, setBusy] = useState<string | null>(null);
  const [noteFor, setNoteFor] = useState<string | null>(null);
  const [note, setNote] = useState('');

  const run = async (key: string, fn: () => Promise<void>) => {
    setBusy(key);
    try { await fn(); } finally { setBusy(null); }
  };

  const open = items.filter((i) => i.status === 'open');
  const closed = items.filter((i) => i.status !== 'open' && i.source === 'scan');
  const hasScanned = items.some((i) => i.source === 'scan') || !!scan;

  const btn = 'text-xs font-bold px-3.5 py-2 rounded-xl border border-slate-700 bg-slate-800 text-slate-200 hover:bg-slate-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-indigo-400';

  const renderItem = (item: T.DecayItem) => {
    const sample = item.source === 'sample';
    const isOpen = item.status === 'open';
    return (
      <div key={item.id} className={`bg-slate-900 border border-slate-800 rounded-3xl p-6 space-y-4 transition-colors ${sample ? 'opacity-80' : 'hover:border-slate-700'}`}>
        <div className="flex flex-wrap items-center gap-2">
          {sample ? (
            <span className="px-2.5 py-1 rounded-full text-[11px] font-extrabold border bg-slate-800 text-slate-400 border-slate-700">Sample · not measured</span>
          ) : (
            <span className={`px-2.5 py-1 rounded-full text-xs font-black font-mono border ${scoreStyle(item.score ?? 0)}`} title="Staleness score: a heuristic, not a prediction">
              Staleness {item.score}/100
            </span>
          )}
          <span className="px-3 py-1 rounded-full text-xs font-extrabold border bg-indigo-500/10 text-indigo-300 border-indigo-500/25">{item.action_type}</span>
          {!sample && !isOpen && (
            <span className={`px-2.5 py-1 rounded-full text-[11px] font-extrabold border ${item.status === 'resolved' ? 'bg-emerald-500/10 text-emerald-300 border-emerald-500/25' : 'bg-slate-800 text-slate-300 border-slate-700'}`}>
              {item.status === 'resolved' ? 'Verified resolved' : 'Marked handled'}
            </span>
          )}
          {sample && <span className="text-xs text-slate-500">Last refreshed: {item.last_updated}</span>}
        </div>

        <div>
          <h4 className="text-slate-100 font-black text-lg tracking-tight break-words">{item.title}</h4>
          {item.url && (
            <a href={item.url} target="_blank" rel="noopener noreferrer" className="text-xs text-indigo-300 hover:text-indigo-200 inline-flex items-center gap-1 break-all">
              {item.url} <ExternalLink className="w-3 h-3 shrink-0" aria-hidden />
            </a>
          )}
        </div>

        {sample ? (
          <p className="text-xs text-slate-400 leading-relaxed">{item.reason}</p>
        ) : (
          <ul className="flex flex-wrap gap-2" aria-label="Signals found">
            {item.signals.map((s) => (
              <li key={s.code} className="text-xs bg-slate-950 border border-slate-800 text-slate-300 rounded-xl px-3 py-1.5">
                <span className="font-mono text-rose-300 mr-1.5">+{s.points}</span>{s.text}
              </li>
            ))}
          </ul>
        )}

        {item.handled_note && <p className="text-xs text-slate-400"><strong className="text-slate-300">Note:</strong> {item.handled_note}</p>}

        {item.auto_refresh_brief && (
          <div className="bg-slate-950 p-4 rounded-2xl border border-slate-800/80 text-xs text-indigo-200 space-y-1">
            <strong className="text-indigo-400 block uppercase tracking-wider text-[10px] font-bold">{sample ? 'Example brief' : 'AI refresh brief'}</strong>
            <p className="leading-relaxed whitespace-pre-wrap">{item.auto_refresh_brief}</p>
          </div>
        )}

        {!sample && item.checked_at && <p className="text-[11px] text-slate-500">Checked {new Date(item.checked_at).toLocaleString()}</p>}

        {canEdit && !sample && (
          <div className="flex flex-wrap items-center gap-2 pt-1">
            <button className={btn} disabled={busy !== null} onClick={() => run('re' + item.id, () => onRecheck(item.id))}>
              <RefreshCw className={`w-3.5 h-3.5 inline mr-1.5 ${busy === 're' + item.id ? 'animate-spin' : ''}`} aria-hidden />
              {busy === 're' + item.id ? 'Checking…' : 'Re-check this page'}
            </button>
            {isOpen && (
              <button className={btn} disabled={busy !== null} onClick={() => run('br' + item.id, () => onBrief(item.id))}>
                <Sparkles className="w-3.5 h-3.5 inline mr-1.5" aria-hidden />
                {busy === 'br' + item.id ? 'Writing…' : item.auto_refresh_brief ? 'Regenerate brief' : 'Generate AI brief'}
              </button>
            )}
            {isOpen && noteFor !== item.id && (
              <button className={btn} disabled={busy !== null} onClick={() => { setNoteFor(item.id); setNote(''); }}>
                <Check className="w-3.5 h-3.5 inline mr-1.5" aria-hidden />Mark handled
              </button>
            )}
          </div>
        )}

        {canEdit && isOpen && noteFor === item.id && (
          <form
            className="flex flex-wrap items-center gap-2"
            onSubmit={(e) => { e.preventDefault(); run('h' + item.id, async () => { await onHandle(item.id, note.trim()); setNoteFor(null); }); }}
          >
            <label className="sr-only" htmlFor={`note-${item.id}`}>Note (optional)</label>
            <input
              id={`note-${item.id}`}
              value={note}
              maxLength={500}
              onChange={(e) => setNote(e.target.value)}
              placeholder="Optional note, e.g. refreshed in the CMS"
              className="flex-1 min-w-[200px] bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-slate-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-indigo-400"
            />
            <button type="submit" className={btn} disabled={busy !== null}>Confirm</button>
            <button type="button" className={btn} onClick={() => setNoteFor(null)}>Cancel</button>
            <p className="w-full text-[11px] text-slate-500">This records your decision only. It changes nothing on your website; re-scan to verify the fix.</p>
          </form>
        )}
      </div>
    );
  };

  return (
    <div className="space-y-8 animate-fadeIn text-left">
      <div className="border-b border-slate-800 pb-5 flex flex-wrap items-center justify-between gap-4">
        <div className="max-w-2xl">
          <h2 className="text-2xl font-extrabold text-slate-100 tracking-tight">Content Decay Scanner</h2>
          <p className="text-xs text-slate-400 font-medium mt-1 leading-relaxed">
            Fetches up to 30 public pages from {siteUrl ? <span className="font-mono text-slate-300">{siteUrl}</span> : 'your site'}, oldest first, and flags what looks stale: old modified dates, outdated years in headlines, dead pages and broken outbound links. Scores are heuristics, not ranking predictions.
          </p>
        </div>
        {canEdit && (
          <button
            onClick={() => run('scan', onScan)}
            disabled={busy !== null}
            className="bg-gradient-to-r from-indigo-600 to-violet-600 hover:from-indigo-500 hover:to-violet-500 disabled:opacity-60 text-white font-black text-sm px-6 py-3 rounded-2xl shadow-lg shadow-indigo-500/25 flex items-center gap-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-indigo-300"
          >
            <Radar className={`w-4 h-4 ${busy === 'scan' ? 'animate-pulse' : ''}`} aria-hidden />
            {busy === 'scan' ? 'Scanning… (up to ~25 s)' : scan ? 'Scan again' : 'Scan this site'}
          </button>
        )}
      </div>

      {scan && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 text-xs text-slate-300 space-y-1.5" role="status">
          <p>
            Last scan {scan.finished_at ? new Date(scan.finished_at).toLocaleString() : ''}: <strong className="text-slate-100">{scan.pages_scanned}</strong> of {scan.pages_discovered} pages checked via {DISCOVERY_LABEL[scan.discovery || ''] || scan.discovery || 'unknown'}; {scan.links_checked} outbound links checked.
            {scan.skipped_robots > 0 && ` ${scan.skipped_robots} skipped (robots.txt).`}
            {scan.skipped_budget > 0 && ` ${scan.skipped_budget} not reached within the time budget.`}
          </p>
          {scan.warnings.map((w, i) => <p key={i} className="text-amber-300">⚠ {w}</p>)}
          <p className="text-slate-500">Sites that render content with JavaScript, or block bots, scan poorly: the scanner only reads what a plain request returns.</p>
        </div>
      )}

      {!hasScanned && items.length > 0 && (
        <p className="text-xs text-slate-400">The items below are labelled samples. Run a scan to replace them with measurements from your site.</p>
      )}

      <div className="space-y-5">
        {open.length === 0 && hasScanned && (
          <div className="bg-slate-900 border border-slate-800 rounded-3xl p-8 text-center space-y-3">
            <ShieldCheck className="w-12 h-12 text-emerald-400 mx-auto" aria-hidden />
            <h4 className="text-lg font-extrabold text-slate-100">No open decay findings</h4>
            <p className="text-xs text-slate-400 max-w-md mx-auto leading-relaxed">
              Nothing in the scanned pages crossed the staleness threshold. A scan covers at most 30 pages, not necessarily your whole site.
            </p>
          </div>
        )}
        {open.map(renderItem)}
      </div>

      {closed.length > 0 && (
        <details>
          <summary className="cursor-pointer text-xs font-bold text-slate-400 hover:text-slate-200 mb-4">Handled and resolved ({closed.length})</summary>
          <div className="space-y-5">{closed.map(renderItem)}</div>
        </details>
      )}
    </div>
  );
};
