import { useEffect, useState } from 'react';
import { CheckCircle2, Cpu, ShieldAlert, Sparkles, XCircle } from 'lucide-react';
import { api, ApiError } from '../api';
import { useApp } from '../state';
import type { FixResult, Issue } from '../types';
import { Modal } from './Modal';
import { DiffViewer } from './DiffViewer';
import { severityStyle } from '../lib/format';

export function FixModal({ issue, initialMode, onClose, onApplied }: {
  issue: Issue;
  initialMode: 'deterministic' | 'ai';
  onClose: () => void;
  onApplied: () => void;
}) {
  const { toast, refreshStats, refreshAll } = useApp();
  const [mode, setMode] = useState<'deterministic' | 'ai'>(initialMode);
  const [instruction, setInstruction] = useState('');
  const [result, setResult] = useState<FixResult | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [applying, setApplying] = useState(false);

  useEffect(() => {
    if (initialMode === 'ai') return;
    runFix('deterministic');
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const runFix = async (selectedMode: 'deterministic' | 'ai') => {
    setMode(selectedMode);
    setBusy(true);
    setError('');
    setResult(null);
    try {
      const response = await api.fixIssue(issue.id, selectedMode, instruction);
      setResult(response);
    } catch (err) {
      if (err instanceof ApiError) {
        const detail = err.payload as { hint?: string } | null;
        setError(err.message + (detail?.hint ? `\n${detail.hint}` : ''));
      } else {
        setError(err instanceof Error ? err.message : 'Could not generate a fix');
      }
    } finally {
      setBusy(false);
    }
  };

  const apply = async () => {
    if (!result) return;
    if (!result.verification.verified) {
      const proceed = window.confirm('This fix did not pass re-analysis. Apply it anyway? It will be recorded as unverified.');
      if (!proceed) return;
    }
    setApplying(true);
    try {
      await api.acceptFix(issue.id, result.fixed_code);
      toast('Fix applied and re-analyzed', 'success');
      await Promise.all([refreshAll(), refreshStats()]);
      onApplied();
      onClose();
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Could not apply fix', 'error');
    } finally {
      setApplying(false);
    }
  };

  return (
    <Modal title={issue.title} subtitle={`${issue.file_path}:${issue.line}:${issue.column}`} onClose={onClose} wide>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <span className={`badge ${severityStyle[issue.severity].badge}`}>{severityStyle[issue.severity].label}</span>
        <span className="badge border-white/10 bg-white/5 text-slate-400">{issue.rule}</span>
        <span className="badge border-white/10 bg-white/5 text-slate-400">line {issue.line}</span>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <div className="rounded-xl border border-white/5 bg-ink-950/50 p-4">
          <h3 className="mb-2 text-xs font-semibold uppercase tracking-[0.16em] text-slate-500">Why it happens</h3>
          <p className="text-sm leading-6 text-slate-300">{issue.explanation}</p>
        </div>
        <div className="rounded-xl border border-white/5 bg-ink-950/50 p-4">
          <h3 className="mb-2 text-xs font-semibold uppercase tracking-[0.16em] text-slate-500">Recommended solution</h3>
          <p className="text-sm leading-6 text-slate-300">{issue.suggestion}</p>
        </div>
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <button className="btn-ghost text-xs" onClick={() => runFix('deterministic')} disabled={busy || !issue.autofixable}>
          <Cpu size={14} /> Deterministic fix
        </button>
        <button className="btn-primary text-xs" onClick={() => runFix('ai')} disabled={busy}>
          <Sparkles size={14} /> AI correction
        </button>
        <span className="text-[11px] text-slate-500">
          {issue.autofixable ? 'A safe built-in fix exists for this rule.' : 'This rule needs semantic reasoning — use AI.'}
        </span>
      </div>

      {mode === 'ai' && (
        <div className="mt-4">
          <label className="label">Extra instruction (optional)</label>
          <input className="input" value={instruction} onChange={(event) => setInstruction(event.target.value)} placeholder="e.g. keep the public API unchanged" />
        </div>
      )}

      {busy && (
        <div className="mt-5 flex items-center gap-3 rounded-xl border border-brand-500/20 bg-brand-500/5 px-4 py-3 text-sm text-brand-300">
          <span className="h-4 w-4 animate-spin rounded-full border-2 border-brand-400 border-t-transparent" />
          {mode === 'ai' ? 'Requesting AI correction…' : 'Applying deterministic fix and verifying…'}
        </div>
      )}

      {error && (
        <div className="mt-5 whitespace-pre-wrap rounded-xl border border-rose-500/20 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">{error}</div>
      )}

      {result && (
        <div className="mt-5 space-y-4">
          <div className="flex flex-wrap items-center gap-3 text-sm">
            {result.verification.verified ? (
              <span className="flex items-center gap-1.5 text-emerald-300"><CheckCircle2 size={16} /> Verified by re-analysis</span>
            ) : (
              <span className="flex items-center gap-1.5 text-amber-300"><XCircle size={16} /> Not verified ({result.verification.remaining_issues} issues remain)</span>
            )}
            <span className="text-slate-500">·</span>
            <span className="text-slate-400">{result.summary}</span>
          </div>
          {result.remaining_risks.length > 0 && (
            <div className="rounded-xl border border-amber-500/20 bg-amber-500/5 p-4 text-sm text-amber-200">
              <div className="mb-2 flex items-center gap-2 font-medium"><ShieldAlert size={15} /> Remaining risks</div>
              <ul className="list-inside list-disc space-y-1 text-amber-200/80">
                {result.remaining_risks.map((risk, index) => <li key={index}>{risk}</li>)}
              </ul>
            </div>
          )}
          <DiffViewer diff={result.diff} emptyLabel="The generated fix is identical to the current code." />
          <div className="flex items-center justify-between gap-3">
            <span className="text-[11px] text-slate-500">A restore point is created automatically before applying.</span>
            <div className="flex gap-2">
              <button className="btn-ghost text-xs" onClick={onClose}>Reject</button>
              <button className="btn-primary text-xs" onClick={apply} disabled={applying || !result.changed}>
                {applying ? 'Applying…' : 'Accept & apply fix'}
              </button>
            </div>
          </div>
        </div>
      )}
    </Modal>
  );
}
