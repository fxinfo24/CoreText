import React, { useState } from 'react';
import { DollarSign, TrendingUp, Plus, BookOpen } from 'lucide-react';
import * as T from '../../types';

interface MonetizationData {
  site_id: string;
  revenue_attribution: T.RevenueAttribution[];
  recommendations: T.MonetizationRecommendation[];
  radar: T.MonetizationRadar[];
  captures?: T.MonetizationCapture[];
  captured_monthly_total?: number;
  asset_multiple?: number;
}

interface MonetizationTabProps {
  data: MonetizationData | null;
  canEdit: boolean;
  onCaptureGap: (id: string, monthlyGain?: number) => void;
  onReverseCapture: (captureId: string) => void;
  onCreateOpportunity: (p: { rec_type: string; target_article: string; recommendation: string; projected_monthly_gain: number }) => Promise<void> | void;
}

const usd = (n: number) => `$${Math.max(0, Math.round(n)).toLocaleString()}`;
const projectedOf = (r: T.MonetizationRecommendation): number => {
  const m = /\$\s*([\d,]+)/.exec(r.value_creation || '');
  return m ? parseInt(m[1].replace(/,/g, ''), 10) || 0 : 0;
};
const inputCls = 'w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-emerald-500/60';

export const MonetizationTab: React.FC<MonetizationTabProps> = ({ data, canEdit, onCaptureGap, onReverseCapture, onCreateOpportunity }) => {
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState({ rec_type: '', target_article: '', recommendation: '', gain: '' });
  const [saving, setSaving] = useState(false);
  const [capturing, setCapturing] = useState<string | null>(null);
  const [amount, setAmount] = useState('');
  const [reversing, setReversing] = useState<string | null>(null);

  if (!data) return <div className="p-8 text-slate-500 animate-pulse font-bold" role="status">Loading monetization pipeline…</div>;

  const { revenue_attribution, recommendations, radar } = data;
  const captures = data.captures ?? [];
  const total = data.captured_monthly_total ?? 0;
  const multiple = data.asset_multiple ?? 36;

  const submitOpportunity = async (e: React.FormEvent) => {
    e.preventDefault();
    const gain = parseInt(form.gain.replace(/[^\d]/g, ''), 10);
    if (!form.rec_type.trim() || !form.target_article.trim() || !form.recommendation.trim() || Number.isNaN(gain)) return;
    setSaving(true);
    try {
      await onCreateOpportunity({ rec_type: form.rec_type.trim(), target_article: form.target_article.trim(), recommendation: form.recommendation.trim(), projected_monthly_gain: gain });
      setForm({ rec_type: '', target_article: '', recommendation: '', gain: '' });
      setShowForm(false);
    } finally {
      setSaving(false);
    }
  };

  const startCapture = (r: T.MonetizationRecommendation) => {
    setCapturing(r.id);
    setAmount(String(projectedOf(r) || ''));
  };

  const confirmCapture = (id: string) => {
    const gain = parseInt(amount.replace(/[^\d]/g, ''), 10);
    if (Number.isNaN(gain) || gain <= 0) return;
    onCaptureGap(id, gain);
    setCapturing(null);
  };

  return (
    <div className="space-y-8 animate-fadeIn text-left">
      <div className="border-b border-slate-800 pb-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-extrabold text-slate-100 tracking-tight">Monetization pipeline</h2>
          <p className="text-xs text-slate-400 font-medium mt-0.5 max-w-2xl">
            Track the revenue opportunities you are pursuing. When you take one, log the monthly gain you actually captured: your site&apos;s tracked revenue and asset value update, and the entry is saved to the ledger below.
          </p>
        </div>
        {canEdit && (
          <button
            type="button"
            onClick={() => setShowForm((v) => !v)}
            aria-expanded={showForm}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm font-bold bg-emerald-600 hover:bg-emerald-500 text-white transition-colors"
          >
            <Plus className="w-4 h-4" aria-hidden="true" /> Add opportunity
          </button>
        )}
      </div>

      {showForm && canEdit && (
        <form onSubmit={submitOpportunity} className="bg-slate-900 border border-slate-800 rounded-3xl p-6 grid gap-4 md:grid-cols-2" aria-label="Add a monetization opportunity">
          <label className="text-xs font-bold text-slate-300 space-y-1.5">
            <span>Type</span>
            <input className={inputCls} value={form.rec_type} onChange={(e) => setForm({ ...form, rec_type: e.target.value })} maxLength={80} placeholder="e.g. Affiliate injection" required />
          </label>
          <label className="text-xs font-bold text-slate-300 space-y-1.5">
            <span>Target article or page</span>
            <input className={inputCls} value={form.target_article} onChange={(e) => setForm({ ...form, target_article: e.target.value })} maxLength={200} placeholder="Which page does this apply to?" required />
          </label>
          <label className="text-xs font-bold text-slate-300 space-y-1.5 md:col-span-2">
            <span>What will you do?</span>
            <textarea className={inputCls} rows={2} value={form.recommendation} onChange={(e) => setForm({ ...form, recommendation: e.target.value })} maxLength={1000} placeholder="Describe the action in a sentence or two." required />
          </label>
          <label className="text-xs font-bold text-slate-300 space-y-1.5">
            <span>Projected monthly gain (USD)</span>
            <input className={inputCls} inputMode="numeric" value={form.gain} onChange={(e) => setForm({ ...form, gain: e.target.value })} placeholder="1500" required />
          </label>
          <div className="flex items-end justify-end gap-3">
            <button type="button" onClick={() => setShowForm(false)} className="px-4 py-2.5 rounded-xl text-sm font-bold text-slate-300 hover:text-white">Cancel</button>
            <button type="submit" disabled={saving} className="px-5 py-2.5 rounded-xl text-sm font-bold bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white">{saving ? 'Saving…' : 'Save opportunity'}</button>
          </div>
        </form>
      )}

      <div className="bg-gradient-to-br from-slate-900 via-emerald-950/30 to-slate-900 border-2 border-emerald-500/40 rounded-3xl p-6 shadow-2xl space-y-6">
        <div>
          <h3 className="text-xl font-extrabold text-emerald-400 tracking-tight">Opportunity pipeline</h3>
          <p className="text-xs text-emerald-200 font-medium mt-0.5">Opportunities you have recorded for this site and not yet captured.</p>
        </div>

        <div className="space-y-4">
          {recommendations.length === 0 ? (
            <p className="text-slate-400 text-sm italic font-semibold">
              {canEdit ? 'No open opportunities. Use “Add opportunity” to record one.' : 'No open opportunities for this site.'}
            </p>
          ) : (
            recommendations.map((r) => (
              <div key={r.id} className="bg-slate-900 border border-slate-800 rounded-3xl p-6 shadow-xl flex flex-col md:flex-row justify-between items-start md:items-center gap-6 hover:border-emerald-500/50 transition-all">
                <div className="space-y-2 flex-1">
                  <span className="inline-block px-3.5 py-1 rounded-full text-xs font-extrabold bg-emerald-500/10 text-emerald-400 border border-emerald-500/25">{r.rec_type}</span>
                  <h5 className="text-slate-100 font-extrabold text-lg tracking-tight">{r.target_article}</h5>
                  {(r.traffic || r.current_revenue) && (
                    <p className="text-xs text-slate-400 font-medium">
                      {r.traffic && <>Reach: {r.traffic}</>}{r.traffic && r.current_revenue && ' | '}{r.current_revenue && <>Current: {r.current_revenue}</>}
                    </p>
                  )}
                  <p className="text-sm text-slate-200 leading-relaxed font-semibold">{r.recommendation}</p>
                  <span className="inline-flex items-center text-xs font-black text-teal-300 bg-teal-500/10 px-3.5 py-1 rounded-xl border border-teal-500/20">
                    <TrendingUp className="w-4 h-4 mr-1.5 text-teal-400" aria-hidden="true" />
                    {r.value_creation}
                  </span>
                </div>

                {canEdit && (capturing === r.id ? (
                  <div className="w-full md:w-72 space-y-2 shrink-0">
                    <label className="text-xs font-bold text-slate-300 block">
                      Monthly gain you captured (USD)
                      <input
                        autoFocus
                        className={`${inputCls} mt-1.5`}
                        inputMode="numeric"
                        value={amount}
                        onChange={(e) => setAmount(e.target.value)}
                        onKeyDown={(e) => { if (e.key === 'Enter') confirmCapture(r.id); if (e.key === 'Escape') setCapturing(null); }}
                      />
                    </label>
                    <div className="flex gap-2">
                      <button type="button" onClick={() => confirmCapture(r.id)} className="flex-1 px-4 py-2.5 rounded-xl text-sm font-bold bg-emerald-600 hover:bg-emerald-500 text-white">Log capture</button>
                      <button type="button" onClick={() => setCapturing(null)} className="px-4 py-2.5 rounded-xl text-sm font-bold text-slate-300 hover:text-white">Cancel</button>
                    </div>
                  </div>
                ) : (
                  <button
                    type="button"
                    onClick={() => startCapture(r)}
                    className="w-full md:w-auto bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-500 hover:to-teal-500 text-white font-black text-sm px-8 py-4 rounded-2xl shadow-lg shadow-emerald-500/20 flex items-center justify-center gap-2.5 transition-all transform hover:-translate-y-0.5 shrink-0"
                  >
                    <DollarSign className="w-5 h-5 text-emerald-100" aria-hidden="true" />
                    Log as captured
                  </button>
                ))}
              </div>
            ))
          )}
        </div>
      </div>

      <div className="bg-slate-900 border border-slate-800 rounded-3xl p-6 shadow-xl space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h3 className="text-xl font-extrabold text-slate-100 tracking-tight flex items-center gap-2"><BookOpen className="w-5 h-5 text-emerald-400" aria-hidden="true" /> Capture ledger</h3>
            <p className="text-xs text-slate-400 font-medium mt-0.5">
              Each entry adds the monthly gain to tracked revenue and adds {multiple}× that gain to asset value. The multiple is a valuation assumption set by the workspace owner.
            </p>
          </div>
          <div className="text-right">
            <div className="text-2xl font-black text-emerald-400 font-mono">{usd(total)}<span className="text-sm text-slate-400"> /mo</span></div>
            <div className="text-[11px] uppercase tracking-widest text-slate-500 font-bold">Total captured</div>
          </div>
        </div>
        {captures.length === 0 ? (
          <p className="text-slate-500 text-sm italic">Nothing captured yet.</p>
        ) : (
          <ul className="divide-y divide-slate-800">
            {captures.map((c) => {
              const isReversed = !!c.reversed_at;
              return (
                <li key={c.id} className="py-3 flex flex-wrap items-center justify-between gap-3 text-sm">
                  <div className={isReversed ? 'opacity-60' : ''}>
                    <div className={`font-bold text-slate-100 ${isReversed ? 'line-through' : ''}`}>{c.target_article}</div>
                    <div className="text-xs text-slate-400">
                      {c.rec_type} · {new Date(c.captured_at).toLocaleDateString()}{c.captured_by ? ` · ${c.captured_by}` : ''}
                      {isReversed && <span className="ml-2 text-amber-400 font-bold">Reversed {new Date(c.reversed_at as string).toLocaleDateString()}</span>}
                    </div>
                  </div>
                  <div className="flex items-center gap-4">
                    <div className={`text-right font-mono ${isReversed ? 'opacity-50 line-through' : ''}`}>
                      <div className="text-emerald-400 font-black">+{usd(c.monthly_gain)}/mo</div>
                      <div className="text-xs text-slate-500">+{usd(c.asset_delta)} asset value</div>
                    </div>
                    {canEdit && !isReversed && (reversing === c.id ? (
                      <div className="flex items-center gap-2" role="group" aria-label={`Confirm reversing ${c.target_article}`}>
                        <button
                          type="button"
                          onClick={() => { onReverseCapture(c.id); setReversing(null); }}
                          className="px-3 py-1.5 rounded-lg text-xs font-bold bg-amber-600 hover:bg-amber-500 text-white"
                        >
                          Subtract {usd(c.monthly_gain)}/mo
                        </button>
                        <button type="button" onClick={() => setReversing(null)} className="px-2 py-1.5 text-xs font-bold text-slate-300 hover:text-white">Cancel</button>
                      </div>
                    ) : (
                      <button
                        type="button"
                        onClick={() => setReversing(c.id)}
                        aria-label={`Reverse capture ${c.target_article}`}
                        className="px-3 py-1.5 rounded-lg text-xs font-bold text-slate-300 border border-slate-700 hover:border-amber-500/60 hover:text-amber-300"
                      >
                        Reverse
                      </button>
                    ))}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {(radar.length > 0 || revenue_attribution.length > 0) && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
          <div className="lg:col-span-2 bg-slate-900 border border-slate-800 rounded-3xl p-6 shadow-xl overflow-x-auto space-y-4">
            <div>
              <h4 className="text-lg font-extrabold text-slate-100 tracking-tight">Per-article revenue notes</h4>
              <p className="text-xs text-slate-400 font-medium">Reference figures recorded for this site&apos;s key pages.</p>
            </div>
            {revenue_attribution.length === 0 ? (
              <p className="text-slate-500 text-sm italic">No article notes recorded.</p>
            ) : (
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-800 text-xs text-slate-400 uppercase font-black">
                    <th scope="col" className="py-3 px-3">Page</th>
                    <th scope="col" className="py-3 px-3">Reach</th>
                    <th scope="col" className="py-3 px-3">Return</th>
                    <th scope="col" className="py-3 px-3">RPM</th>
                    <th scope="col" className="py-3 px-3">Gap</th>
                  </tr>
                </thead>
                <tbody className="text-sm divide-y divide-slate-800/80 font-medium">
                  {revenue_attribution.map((a) => (
                    <tr key={a.id}>
                      <td className="py-3 px-3 font-bold text-slate-100">{a.title}</td>
                      <td className="py-3 px-3 text-slate-300">{a.visits}</td>
                      <td className="py-3 px-3 text-emerald-400 font-bold">{a.current_rev}</td>
                      <td className="py-3 px-3 font-mono text-indigo-300">{a.rpm}</td>
                      <td className="py-3 px-3 text-xs text-amber-300 leading-snug">{a.actionable_gap}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>

          <div className="bg-slate-900 border border-slate-800 rounded-3xl p-6 shadow-xl space-y-4">
            <div>
              <h4 className="text-lg font-extrabold text-slate-100 tracking-tight">Partner program watchlist</h4>
              <p className="text-xs text-slate-400 font-medium">Programs recorded for this niche. Entries are not detected automatically.</p>
            </div>
            <div className="space-y-3">
              {radar.length === 0 ? (
                <p className="text-slate-500 text-sm italic">Nothing on the watchlist.</p>
              ) : (
                radar.map((r) => (
                  <div key={r.id} className="bg-slate-950 p-4 rounded-2xl border border-slate-800 flex items-center justify-between gap-3">
                    <div className="space-y-0.5">
                      <h6 className="text-slate-100 font-extrabold text-sm tracking-tight">{r.program}</h6>
                      <p className="text-xs text-indigo-300 font-medium">{r.update}</p>
                    </div>
                    <span className="px-3 py-1 rounded-xl bg-indigo-500/20 text-indigo-300 text-xs font-bold font-mono shrink-0">Fit: {r.match_score}</span>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
