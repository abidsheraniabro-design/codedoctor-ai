import { useCallback, useEffect, useMemo, useState } from 'react';
import Editor from '@monaco-editor/react';
import {
  Bug, CheckCircle2, Loader2, Save, Sparkles, Wand2, XCircle, ListChecks, PenLine,
} from 'lucide-react';
import { api, ApiError } from '../api';
import { useApp } from '../state';
import { languageToMonaco, severityStyle } from '../lib/format';
import type { Issue } from '../types';
import { DiffViewer } from '../components/DiffViewer';
import { FileTree } from '../components/FileTree';

type Mode = 'bugs' | 'edit' | 'ai' | 'auto';

const MODES: Array<{ id: Mode; label: string; icon: typeof Bug; hint: string }> = [
  { id: 'bugs', label: 'Find bugs', icon: Bug, hint: 'Run real analyzers on this buffer.' },
  { id: 'edit', label: 'Edit code', icon: PenLine, hint: 'Edit and save with a restore point.' },
  { id: 'ai', label: 'AI correction', icon: Sparkles, hint: 'Ask the configured model for a targeted fix.' },
  { id: 'auto', label: 'Auto correct all', icon: Wand2, hint: 'Apply every verified deterministic fix.' },
];

export function FixerPage() {
  const { selectedId, selectedProject, refreshStats, toast } = useApp();
  const [mode, setMode] = useState<Mode>('bugs');
  const [activePath, setActivePath] = useState('');
  const [code, setCode] = useState('');
  const [savedCode, setSavedCode] = useState('');
  const [language, setLanguage] = useState('python');
  const [issues, setIssues] = useState<Issue[]>([]);
  const [busy, setBusy] = useState(false);
  const [instruction, setInstruction] = useState('');
  const [aiResult, setAiResult] = useState<{ fixed_code: string; diff: string; summary: string; verification: { verified: boolean; remaining_issues: number }; remaining_risks: string[] } | null>(null);
  const [aiError, setAiError] = useState('');
  const [autoFiles, setAutoFiles] = useState<Array<{ path: string; diff: string; rules: string[]; issue_ids: number[] }> | null>(null);
  const [autoLog, setAutoLog] = useState('');

  const files = selectedProject?.files || [];
  const dirty = code !== savedCode;

  const open = useCallback(async (path: string) => {
    if (!selectedId) return;
    setBusy(true);
    setAiResult(null);
    setAiError('');
    try {
      const result = await api.file(selectedId, path);
      setActivePath(path);
      setCode(result.content);
      setSavedCode(result.content);
      setLanguage(result.language);
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Could not open file', 'error');
    } finally {
      setBusy(false);
    }
  }, [selectedId, toast]);

  useEffect(() => {
    setActivePath(''); setCode(''); setSavedCode(''); setIssues([]); setAiResult(null); setAutoFiles(null); setAutoLog('');
    const first = files.find((file) => /\.(py|js|ts|tsx|jsx|java|kt|dart|go|rs|php|rb|swift|c|cpp|cs|html|css)$/i.test(file.path)) || files[0];
    if (first && selectedId) void open(first.path);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedId]);

  const tree = useMemo(() => selectedProject?.tree || null, [selectedProject]);

  const runScan = async () => {
    if (!activePath) return;
    setBusy(true);
    try {
      const result = await api.scanInline(activePath, code);
      setIssues(result.issues as Issue[]);
      toast(`${result.total} issue(s) in buffer`, result.total ? 'info' : 'success');
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Scan failed', 'error');
    } finally {
      setBusy(false);
    }
  };

  const save = async () => {
    if (!selectedId || !activePath) return;
    setBusy(true);
    try {
      await api.saveFile(selectedId, activePath, code);
      setSavedCode(code);
      toast('File saved', 'success');
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Save failed', 'error');
    } finally {
      setBusy(false);
    }
  };

  const runAI = async () => {
    if (!activePath || !code.trim()) return;
    setBusy(true);
    setAiError('');
    setAiResult(null);
    try {
      const result = await api.aiFix({ filename: activePath, code, instruction, issues });
      setAiResult(result);
    } catch (error) {
      if (error instanceof ApiError && error.code === 'ai_not_configured') {
        setAiError('No AI provider is configured. Add one in Settings, then try again.');
      } else {
        setAiError(error instanceof Error ? error.message : 'AI request failed');
      }
    } finally {
      setBusy(false);
    }
  };

  const acceptAI = async () => {
    if (!selectedId || !activePath || !aiResult) return;
    if (!aiResult.verification.verified) {
      toast('This correction did not pass re-analysis. Review carefully before saving.', 'error');
    }
    setBusy(true);
    try {
      await api.saveFile(selectedId, activePath, aiResult.fixed_code);
      setCode(aiResult.fixed_code);
      setSavedCode(aiResult.fixed_code);
      setAiResult(null);
      await refreshStats();
      toast('Correction applied', 'success');
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Could not apply correction', 'error');
    } finally {
      setBusy(false);
    }
  };

  const previewAuto = async () => {
    if (!selectedId) return;
    setBusy(true);
    setAutoLog('');
    setAutoFiles(null);
    try {
      const result = await api.autofixPreview(selectedId);
      setAutoFiles(result.files as Array<{ path: string; diff: string; rules: string[]; issue_ids: number[] }>);
      setAutoLog(result.file_count ? `${result.file_count} file(s) ready.` : 'No verified deterministic fixes available.');
    } catch (error) {
      setAutoLog(error instanceof Error ? error.message : 'Preview failed');
    } finally {
      setBusy(false);
    }
  };

  const applyAuto = async () => {
    if (!selectedId || !autoFiles) return;
    setBusy(true);
    try {
      await api.autofixApply(selectedId, autoFiles as never);
      toast(`Applied fixes to ${autoFiles.length} file(s)`, 'success');
      setAutoFiles(null);
      await refreshStats();
      if (activePath) await open(activePath);
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Apply failed', 'error');
    } finally {
      setBusy(false);
    }
  };

  if (!selectedId || !selectedProject) {
    return (
      <div className="panel flex flex-col items-center justify-center gap-3 p-14 text-center">
        <Wand2 size={32} className="text-slate-600" />
        <h2 className="text-lg font-semibold text-white">Select a project to fix code</h2>
        <p className="max-w-md text-sm text-slate-500">Choose an active project in the sidebar or create a new one.</p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        {MODES.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            onClick={() => { setMode(id); if (id === 'auto' && !autoFiles) void previewAuto(); }}
            className={`inline-flex items-center gap-2 rounded-xl border px-3 py-2 text-xs font-medium transition ${
              mode === id ? 'border-brand-500/40 bg-brand-500/10 text-brand-300' : 'border-white/5 bg-white/[0.02] text-slate-400 hover:border-white/15 hover:text-slate-200'
            }`}
          >
            <Icon size={14} /> {label}
          </button>
        ))}
        <span className="ml-auto hidden text-[11px] text-slate-500 sm:block">{MODES.find((item) => item.id === mode)?.hint}</span>
      </div>

      <div className="grid gap-4 xl:grid-cols-[215px_minmax(0,1fr)]">
        <aside className="panel max-h-[74vh] overflow-auto">
          <div className="border-b border-white/5 px-3 py-2.5 text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-500">Files</div>
          <FileTree tree={tree} activePath={activePath} onOpen={open} />
        </aside>

        <div className="min-w-0 space-y-4">
          <div className="panel overflow-hidden">
            <div className="flex flex-wrap items-center gap-2 border-b border-white/5 px-3 py-2">
              <span className="truncate font-mono text-xs text-slate-300">{activePath || 'No file selected'}</span>
              {dirty && <span className="h-1.5 w-1.5 rounded-full bg-amber-300" />}
              <div className="ml-auto flex gap-1.5">
                {mode === 'bugs' && <button className="btn-ghost h-8 px-2.5 text-[11px]" onClick={runScan} disabled={busy || !activePath}><Bug size={13} /> Scan buffer</button>}
                {(mode === 'edit' || mode === 'ai') && <button className="btn-ghost h-8 px-2.5 text-[11px]" onClick={save} disabled={busy || !dirty}><Save size={13} /> Save</button>}
                {mode === 'ai' && <button className="btn-primary h-8 px-2.5 text-[11px]" onClick={runAI} disabled={busy || !activePath}><Sparkles size={13} /> Correct with AI</button>}
                {mode === 'auto' && <button className="btn-ghost h-8 px-2.5 text-[11px]" onClick={previewAuto} disabled={busy}><ListChecks size={13} /> Refresh preview</button>}
              </div>
            </div>
            <div className="h-[52vh] min-h-[380px] bg-ink-950">
              {activePath ? (
                <Editor
                  path={activePath}
                  language={languageToMonaco(language)}
                  value={code}
                  onChange={(value) => setCode(value || '')}
                  theme="codedoctor-dark"
                  options={{
                    minimap: { enabled: false }, fontSize: 13, automaticLayout: true, wordWrap: 'on',
                    scrollBeyondLastLine: false, padding: { top: 12, bottom: 12 },
                    readOnly: mode === 'bugs',
                  }}
                />
              ) : (
                <div className="flex h-full items-center justify-center text-sm text-slate-600">Select a file</div>
              )}
            </div>
          </div>

          {mode === 'bugs' && (
            <div className="panel p-4">
              <h3 className="mb-3 text-sm font-semibold text-slate-100">Buffer analysis</h3>
              {issues.length === 0 ? (
                <p className="text-xs text-slate-500">{busy ? 'Analyzing…' : 'Run a scan to see issues in this buffer. No rule matched means no known issue, not guaranteed correctness.'}</p>
              ) : (
                <div className="space-y-2">
                  {issues.map((issue, index) => (
                    <div key={index} className="rounded-xl border border-white/5 bg-ink-950/50 p-3">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className={`badge ${severityStyle[issue.severity].badge}`}>{issue.severity}</span>
                        <span className="text-[13px] text-slate-200">{issue.title}</span>
                        <span className="ml-auto font-mono text-[10px] text-slate-500">L{issue.line}:{issue.column}</span>
                      </div>
                      <p className="mt-1.5 text-[12px] leading-5 text-slate-400">{issue.explanation}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {mode === 'ai' && (
            <div className="panel p-4">
              <div className="grid gap-3 md:grid-cols-[1fr_auto] md:items-end">
                <label className="block">
                  <span className="label">Instruction (optional)</span>
                  <input className="input" value={instruction} onChange={(event) => setInstruction(event.target.value)} placeholder="Fix the bug but keep the public API unchanged" />
                </label>
                <button className="btn-primary" onClick={runAI} disabled={busy || !activePath}>
                  {busy ? <Loader2 size={15} className="animate-spin" /> : <Sparkles size={15} />} Request correction
                </button>
              </div>
              {aiError && <div className="mt-3 whitespace-pre-wrap rounded-xl border border-rose-500/20 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">{aiError}</div>}
              {aiResult && (
                <div className="mt-4 space-y-3">
                  <div className="flex flex-wrap items-center gap-3 text-sm">
                    {aiResult.verification.verified
                      ? <span className="flex items-center gap-1.5 text-emerald-300"><CheckCircle2 size={15} /> Verified by re-analysis</span>
                      : <span className="flex items-center gap-1.5 text-amber-300"><XCircle size={15} /> Not verified ({aiResult.verification.remaining_issues} issues remain)</span>}
                    <span className="text-slate-400">{aiResult.summary}</span>
                  </div>
                  {aiResult.remaining_risks.length > 0 && (
                    <div className="rounded-xl border border-amber-500/20 bg-amber-500/5 p-3 text-[12px] text-amber-200">
                      <div className="mb-1 font-semibold">Remaining risks</div>
                      <ul className="list-inside list-disc space-y-0.5">{aiResult.remaining_risks.map((risk, index) => <li key={index}>{risk}</li>)}</ul>
                    </div>
                  )}
                  <DiffViewer diff={aiResult.diff} />
                  <div className="flex justify-end gap-2">
                    <button className="btn-ghost text-xs" onClick={() => setAiResult(null)}>Reject</button>
                    <button className="btn-primary text-xs" onClick={acceptAI} disabled={busy}>Apply correction</button>
                  </div>
                </div>
              )}
            </div>
          )}

          {mode === 'auto' && (
            <div className="panel p-4">
              <h3 className="mb-2 text-sm font-semibold text-slate-100">Auto-correct preview</h3>
              <p className="text-xs text-slate-500">{autoLog || 'Checking for safe, verifiable fixes…'}</p>
              {autoFiles && autoFiles.length > 0 && (
                <div className="mt-3 space-y-3">
                  {autoFiles.map((file) => (
                    <div key={file.path} className="space-y-1.5">
                      <div className="font-mono text-xs text-slate-300">{file.path}</div>
                      <DiffViewer diff={file.diff} />
                    </div>
                  ))}
                  <div className="flex justify-end gap-2">
                    <button className="btn-ghost text-xs" onClick={() => setAutoFiles(null)}>Reject</button>
                    <button className="btn-primary text-xs" onClick={applyAuto} disabled={busy}>Accept all fixes</button>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
