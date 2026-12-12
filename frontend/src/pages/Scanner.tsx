import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle, Bug, CheckCircle2, ChevronDown, ChevronRight, Filter, Loader2,
  ShieldCheck, Sparkles, Wand2, XCircle,
} from 'lucide-react';
import { api } from '../api';
import { useApp } from '../state';
import type { DiffFile, Issue, Severity } from '../types';
import { severityOrder, severityStyle } from '../lib/format';
import { FixModal } from '../components/FixModal';
import { DiffViewer } from '../components/DiffViewer';
import { Modal } from '../components/Modal';
import { Terminal } from '../components/Terminal';

export function ScannerPage() {
  const { selectedId, selectedProject, refreshStats, toast } = useApp();
  const [issues, setIssues] = useState<Issue[]>([]);
  const [scanning, setScanning] = useState(false);
  const [scanned, setScanned] = useState(false);
  const [filter, setFilter] = useState<Severity | 'all'>('all');
  const [query, setQuery] = useState('');
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});
  const [fixTarget, setFixTarget] = useState<{ issue: Issue; mode: 'deterministic' | 'ai' } | null>(null);
  const [autoOpen, setAutoOpen] = useState(false);
  const [autoBusy, setAutoBusy] = useState(false);
  const [autoFiles, setAutoFiles] = useState<DiffFile[] | null>(null);
  const [autoLog, setAutoLog] = useState('');
  const [applying, setApplying] = useState(false);

  const loadIssues = useCallback(async () => {
    if (!selectedId) return;
    try {
      const result = await api.issues(selectedId);
      setIssues(result.issues);
      setScanned(true);
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Could not load issues', 'error');
    }
  }, [selectedId, toast]);

  useEffect(() => {
    setIssues([]);
    setScanned(false);
    setAutoFiles(null);
    setAutoLog('');
    if (selectedId) void loadIssues();
  }, [selectedId, loadIssues]);

  const runScan = async () => {
    if (!selectedId) return;
    setScanning(true);
    try {
      const result = await api.scan(selectedId);
      setIssues(result.issues);
      setScanned(true);
      setAutoLog(`Scanned ${result.scanned_files} files and skipped ${result.skipped_files}.\nFound ${result.total} issue(s): ${severityOrder.map((key) => `${key} ${result.counts[key] ?? 0}`).join(', ')}`);
      await refreshStats();
      toast(`Scan finished: ${result.total} issue(s)`, result.total ? 'info' : 'success');
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Scan failed', 'error');
    } finally {
      setScanning(false);
    }
  };

  const counts = useMemo(() => {
    const base: Record<Severity, number> = { critical: 0, high: 0, medium: 0, low: 0 };
    issues.forEach((issue) => { base[issue.severity] += 1; });
    return base;
  }, [issues]);

  const visible = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return issues.filter((issue) => {
      if (filter !== 'all' && issue.severity !== filter) return false;
      if (!needle) return true;
      return `${issue.title} ${issue.file_path} ${issue.rule} ${issue.explanation}`.toLowerCase().includes(needle);
    });
  }, [issues, filter, query]);

  const grouped = useMemo(() => {
    const map = new Map<string, Issue[]>();
    visible.forEach((issue) => {
      const list = map.get(issue.file_path) || [];
      list.push(issue);
      map.set(issue.file_path, list);
    });
    return [...map.entries()].sort((a, b) => a[0].localeCompare(b[0]));
  }, [visible]);

  const previewAutofix = async () => {
    if (!selectedId) return;
    setAutoOpen(true);
    setAutoBusy(true);
    setAutoFiles(null);
    setAutoLog('');
    try {
      const result = await api.autofixPreview(selectedId);
      setAutoFiles(result.files);
      if (result.file_count === 0) {
        setAutoLog('No deterministic fixes could be verified for the current issues. Use AI correction for semantic rules.');
      } else {
        setAutoLog(`${result.file_count} file(s) have safe, re-analyzed fixes ready.`);
      }
    } catch (error) {
      setAutoLog(error instanceof Error ? error.message : 'Auto-correct preview failed');
    } finally {
      setAutoBusy(false);
    }
  };

  const applyAutofix = async () => {
    if (!selectedId || !autoFiles) return;
    setApplying(true);
    try {
      const result = await api.autofixApply(selectedId, autoFiles);
      toast(`Auto-correct applied to ${result.count} file(s)`, 'success');
      setAutoOpen(false);
      setAutoFiles(null);
      await Promise.all([loadIssues(), refreshStats()]);
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Could not apply fixes', 'error');
    } finally {
      setApplying(false);
    }
  };

  if (!selectedId || !selectedProject) {
    return (
      <div className="panel flex flex-col items-center justify-center gap-3 p-14 text-center">
        <Bug size={32} className="text-slate-600" />
        <h2 className="text-lg font-semibold text-white">Select a project to scan</h2>
        <p className="max-w-md text-sm text-slate-500">Choose an active project in the sidebar or create a new one.</p>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <section className="panel p-5">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-100"><ShieldCheck size={17} className="text-brand-400" /> Static analysis engine</div>
            <p className="mt-1 max-w-2xl text-xs leading-5 text-slate-500">
              Real parsers and diagnostics for Python, JS/TS, C-family, HTML, CSS and SQL, plus secret scanning and data-format validation.
              Nothing is uploaded anywhere — analysis runs on your server.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button className="btn-ghost" onClick={previewAutofix} disabled={!issues.length}>
              <Wand2 size={15} /> Auto-correct all
            </button>
            <button className="btn-primary" onClick={runScan} disabled={scanning}>
              {scanning ? <Loader2 size={16} className="animate-spin" /> : <Bug size={16} />}
              {scanning ? 'Scanning…' : 'Run full scan'}
            </button>
          </div>
        </div>
        {scanned && (
          <div className="mt-4 grid gap-2 sm:grid-cols-4">
            {severityOrder.map((severity) => (
              <button
                key={severity}
                onClick={() => setFilter(filter === severity ? 'all' : severity)}
                className={`rounded-xl border p-3 text-left transition ${
                  filter === severity ? 'border-brand-500/40 bg-brand-500/10' : 'border-white/5 bg-ink-950/50 hover:border-white/15'
                }`}
              >
                <div className={`text-[10px] font-semibold uppercase tracking-[0.16em] ${severityStyle[severity].text}`}>{severityStyle[severity].label}</div>
                <div className="mt-1 text-2xl font-bold text-white">{counts[severity]}</div>
              </button>
            ))}
          </div>
        )}
      </section>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_380px]">
        <section className="panel overflow-hidden">
          <div className="flex flex-wrap items-center gap-2 border-b border-white/5 px-4 py-3">
            <Filter size={14} className="text-slate-500" />
            <span className="text-xs font-semibold text-slate-300">Issues</span>
            <span className="badge border-white/10 bg-white/5 text-slate-400">{visible.length}</span>
            <input
              className="input ml-auto h-8 max-w-[220px] px-2.5 text-xs"
              placeholder="Filter by file, rule or text…"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
          </div>
          {visible.length === 0 ? (
            <div className="flex flex-col items-center justify-center gap-2 px-6 py-16 text-center">
              {scanned ? <CheckCircle2 size={28} className="text-emerald-400" /> : <Bug size={28} className="text-slate-600" />}
              <div className="text-sm text-slate-300">{scanned ? 'No issues match this filter' : 'No scan results yet'}</div>
              <p className="max-w-sm text-xs text-slate-500">{scanned ? 'Clear the filter or run another scan.' : 'Run a full scan to analyze every supported file in the project.'}</p>
              {!scanned && <button className="btn-primary mt-2 text-xs" onClick={runScan} disabled={scanning}><Bug size={14} /> Run scan</button>}
            </div>
          ) : (
            <div className="max-h-[66vh] overflow-y-auto">
              {grouped.map(([path, items]) => {
                const isCollapsed = collapsed[path];
                return (
                  <div key={path} className="border-b border-white/5 last:border-0">
                    <button
                      className="flex w-full items-center gap-2 bg-white/[0.02] px-4 py-2.5 text-left"
                      onClick={() => setCollapsed((current) => ({ ...current, [path]: !current[path] }))}
                    >
                      {isCollapsed ? <ChevronRight size={14} className="text-slate-500" /> : <ChevronDown size={14} className="text-slate-500" />}
                      <span className="truncate font-mono text-xs text-slate-300">{path}</span>
                      <span className="ml-auto badge border-white/10 bg-white/5 text-slate-400">{items.length}</span>
                    </button>
                    {!isCollapsed && (
                      <div className="divide-y divide-white/5">
                        {items.map((issue) => (
                          <div key={issue.id || `${issue.rule}-${issue.line}`} className="px-4 py-3">
                            <div className="flex flex-wrap items-start gap-2">
                              <span className={`badge ${severityStyle[issue.severity].badge}`}>{severityStyle[issue.severity].label}</span>
                              <span className="text-[13px] font-medium text-slate-200">{issue.title}</span>
                              <span className="ml-auto font-mono text-[10px] text-slate-500">L{issue.line}:{issue.column}</span>
                            </div>
                            <p className="mt-1.5 text-[12px] leading-5 text-slate-400">{issue.explanation}</p>
                            <div className="mt-1.5 rounded-lg border border-white/5 bg-ink-950/50 px-2.5 py-1.5 text-[11px] text-emerald-200/80">
                              <span className="mr-1 font-semibold text-emerald-300">Suggested:</span>{issue.suggestion}
                            </div>
                            <div className="mt-2 flex flex-wrap items-center gap-1.5">
                              <span className="rounded bg-white/5 px-1.5 py-0.5 font-mono text-[10px] text-slate-500">{issue.rule}</span>
                              {issue.status === 'fixed' && <span className="badge border-emerald-500/20 bg-emerald-500/10 text-emerald-300"><CheckCircle2 size={10} /> fixed</span>}
                              {issue.status === 'proposed' && <span className="badge border-amber-500/20 bg-amber-500/10 text-amber-300">fix ready</span>}
                              <div className="ml-auto flex gap-1.5">
                                {Boolean(issue.autofixable) && issue.id && (
                                  <button className="btn-ghost h-7 px-2 text-[10px]" onClick={() => setFixTarget({ issue, mode: 'deterministic' })}><Wand2 size={11} /> Auto fix</button>
                                )}
                                {issue.id && (
                                  <button className="btn-primary h-7 px-2 text-[10px]" onClick={() => setFixTarget({ issue, mode: 'ai' })}><Sparkles size={11} /> AI fix</button>
                                )}
                              </div>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </section>

        <aside className="space-y-4">
          <div className="panel p-5">
            <h3 className="card-title mb-3">Scan summary</h3>
            <div className="space-y-2 text-xs">
              <div className="flex justify-between text-slate-400"><span>Project</span><span className="truncate font-mono text-slate-200">{selectedProject.name}</span></div>
              <div className="flex justify-between text-slate-400"><span>Files</span><span className="font-mono text-slate-200">{selectedProject.files?.length ?? 0}</span></div>
              <div className="flex justify-between text-slate-400"><span>Open issues</span><span className="font-mono text-slate-200">{issues.filter((item) => item.status !== 'fixed').length}</span></div>
              <div className="flex justify-between text-slate-400"><span>Fixable automatically</span><span className="font-mono text-slate-200">{issues.filter((item) => item.autofixable).length}</span></div>
            </div>
            <div className="mt-4 rounded-xl border border-white/5 bg-ink-950/60 p-3 text-[11px] leading-5 text-slate-500">
              Deterministic fixes are applied and then re-analyzed. If a rule still fires, the fix is reported as unverified instead of being presented as a success.
            </div>
          </div>
          <Terminal text={autoLog} title="scan output" height="h-40" placeholder="Run a scan to see a summary." />
          <div className="panel p-5">
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-200"><AlertTriangle size={15} className="text-amber-300" /> Honest results</div>
            <p className="mt-2 text-[11px] leading-5 text-slate-500">
              A clean scan means no rule matched, not that the code is provably correct. Use AI correction for semantic issues such as logic errors and bad architecture.
            </p>
          </div>
        </aside>
      </div>

      {fixTarget && (
        <FixModal
          issue={fixTarget.issue}
          initialMode={fixTarget.mode}
          onClose={() => setFixTarget(null)}
          onApplied={loadIssues}
        />
      )}

      {autoOpen && (
        <Modal title="Auto-correct all" subtitle="Only deterministic fixes that pass re-analysis are included." onClose={() => setAutoOpen(false)} wide>
          {autoBusy && (
            <div className="flex items-center gap-3 rounded-xl border border-brand-500/20 bg-brand-500/5 px-4 py-3 text-sm text-brand-300">
              <Loader2 size={16} className="animate-spin" /> Applying and verifying fixes…
            </div>
          )}
          {!autoBusy && autoFiles && autoFiles.length === 0 && (
            <div className="rounded-xl border border-white/5 bg-ink-950/60 p-5 text-sm text-slate-400">{autoLog}</div>
          )}
          {!autoBusy && autoFiles && autoFiles.length > 0 && (
            <div className="space-y-4">
              <div className="rounded-xl border border-white/5 bg-ink-950/60 p-4 text-sm text-slate-300">{autoLog}</div>
              {autoFiles.map((file) => (
                <div key={file.path} className="space-y-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs text-slate-200">{file.path}</span>
                    {file.rules.map((rule) => <span key={rule} className="rounded bg-white/5 px-1.5 py-0.5 font-mono text-[10px] text-slate-500">{rule}</span>)}
                  </div>
                  <DiffViewer diff={file.diff} />
                  {file.skipped.length > 0 && (
                    <div className="rounded-lg border border-amber-500/20 bg-amber-500/5 p-2.5 text-[11px] text-amber-200">
                      Skipped: {file.skipped.map((item) => `${item.rule} (${item.reason})`).join(', ')}
                    </div>
                  )}
                </div>
              ))}
              <div className="flex items-center justify-between gap-3">
                <span className="text-[11px] text-slate-500">A restore point is created before applying.</span>
                <div className="flex gap-2">
                  <button className="btn-ghost text-xs" onClick={() => setAutoOpen(false)}><XCircle size={13} /> Reject</button>
                  <button className="btn-primary text-xs" onClick={applyAutofix} disabled={applying}>
                    <CheckCircle2 size={13} /> {applying ? 'Applying…' : 'Accept all'}
                  </button>
                </div>
              </div>
            </div>
          )}
        </Modal>
      )}
    </div>
  );
}
