import { useCallback, useEffect, useState } from 'react';
import { Camera, Download, GitBranch, History as HistoryIcon, Package, Repeat2, RotateCcw, Trash2 } from 'lucide-react';
import { api } from '../api';
import { useApp } from '../state';
import type { History } from '../types';
import { formatBytes, timeAgo } from '../lib/format';

type Tab = 'versions' | 'builds' | 'conversions' | 'screenshots';

const TABS: Array<{ id: Tab; label: string; icon: typeof HistoryIcon }> = [
  { id: 'versions', label: 'Restore points', icon: GitBranch },
  { id: 'builds', label: 'Builds', icon: Package },
  { id: 'conversions', label: 'Conversions', icon: Repeat2 },
  { id: 'screenshots', label: 'Screenshots', icon: Camera },
];

export function HistoryPage() {
  const { selectedId, selectedProject, refreshAll, toast } = useApp();
  const [history, setHistory] = useState<History | null>(null);
  const [tab, setTab] = useState<Tab>('versions');
  const [loading, setLoading] = useState(false);
  const [restoring, setRestoring] = useState<number | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setHistory(await api.history(selectedId || undefined));
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Could not load history', 'error');
    } finally {
      setLoading(false);
    }
  }, [selectedId, toast]);

  useEffect(() => { void load(); }, [load]);

  const restore = async (versionId: number) => {
    if (!selectedId) return;
    if (!window.confirm('Restore this snapshot? Current files are snapshotted first, so nothing is lost.')) return;
    setRestoring(versionId);
    try {
      await api.restore(selectedId, versionId);
      toast('Project restored', 'success');
      await Promise.all([load(), refreshAll()]);
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Restore failed', 'error');
    } finally {
      setRestoring(null);
    }
  };

  return (
    <div className="space-y-5">
      <section className="panel p-5">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-100"><HistoryIcon size={17} className="text-brand-400" /> Project history</h2>
            <p className="mt-1 text-xs text-slate-500">
              {selectedProject ? `Everything recorded for ${selectedProject.name}.` : 'Recent activity across all projects.'}
            </p>
          </div>
          <button className="btn-ghost h-9 px-3 text-xs" onClick={load} disabled={loading}>Refresh</button>
        </div>
        <div className="mt-4 flex flex-wrap gap-1.5">
          {TABS.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              onClick={() => setTab(id)}
              className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-[11px] font-medium transition ${
                tab === id ? 'border-brand-500/40 bg-brand-500/10 text-brand-300' : 'border-white/5 bg-white/[0.02] text-slate-400 hover:text-slate-200'
              }`}
            >
              <Icon size={13} /> {label}
            </button>
          ))}
        </div>
      </section>

      {!history || (loading && !history) ? (
        <div className="panel p-10 text-center text-sm text-slate-500">Loading history…</div>
      ) : (
        <section className="panel overflow-hidden">
          {tab === 'versions' && (
            <div className="divide-y divide-white/5">
              {history.versions.length === 0 && <Empty text={selectedId ? 'No restore points yet. Saving a file creates one automatically.' : 'Select a project to see its restore points.'} />}
              {history.versions.map((version) => (
                <div key={version.id} className="flex items-center gap-3 px-5 py-3">
                  <span className="flex h-8 w-8 items-center justify-center rounded-lg border border-white/5 bg-ink-950 text-brand-300"><GitBranch size={14} /></span>
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-[13px] text-slate-200">{version.label}</div>
                    <div className="text-[11px] text-slate-500">{version.kind} · {timeAgo(version.created_at)}</div>
                  </div>
                  <button
                    className="btn-ghost h-8 px-2.5 text-[11px]"
                    onClick={() => restore(version.id)}
                    disabled={!selectedId || restoring === version.id}
                  >
                    <RotateCcw size={12} /> {restoring === version.id ? 'Restoring…' : 'Restore'}
                  </button>
                </div>
              ))}
            </div>
          )}

          {tab === 'builds' && (
            <div className="divide-y divide-white/5">
              {history.builds.length === 0 && <Empty text="No builds yet." />}
              {history.builds.map((build) => (
                <div key={build.id} className="flex items-center gap-3 px-5 py-3">
                  <span className={`h-2 w-2 rounded-full ${build.status === 'success' ? 'bg-emerald-400' : build.status === 'failed' ? 'bg-rose-400' : 'bg-slate-500'}`} />
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-[13px] text-slate-200">{build.build_type}</div>
                    <div className="text-[11px] text-slate-500">{build.status} · {timeAgo(build.created_at)} {build.apk_size ? `· ${formatBytes(build.apk_size)}` : ''}</div>
                  </div>
                  {build.status === 'success' && (
                    <a className="btn-ghost h-8 px-2.5 text-[11px]" href={api.downloadUrl(`/api/builds/${build.id}/apk`)} download>
                      <Download size={12} /> APK
                    </a>
                  )}
                </div>
              ))}
            </div>
          )}

          {tab === 'conversions' && (
            <div className="divide-y divide-white/5">
              {history.conversions.length === 0 && <Empty text="No conversions yet." />}
              {history.conversions.map((entry) => {
                const item = entry as { id: number; source_name: string; source_lang: string; target_lang: string; verified: number; created_at: string };
                return (
                  <div key={item.id} className="flex items-center gap-3 px-5 py-3">
                    <span className="flex h-8 w-8 items-center justify-center rounded-lg border border-white/5 bg-ink-950 text-brand-300"><Repeat2 size={14} /></span>
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-[13px] text-slate-200">{item.source_name}</div>
                      <div className="text-[11px] text-slate-500">{item.source_lang} → {item.target_lang} · {timeAgo(item.created_at)}</div>
                    </div>
                    <span className={`badge ${item.verified ? 'border-emerald-500/20 bg-emerald-500/10 text-emerald-300' : 'border-amber-500/20 bg-amber-500/10 text-amber-300'}`}>
                      {item.verified ? 'validated' : 'review'}
                    </span>
                  </div>
                );
              })}
            </div>
          )}

          {tab === 'screenshots' && (
            <div className="p-5">
              {history.screenshots.length === 0 ? (
                <Empty text="No screenshots yet. Capture one from Mobile Preview." />
              ) : (
                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
                  {history.screenshots.map((shot) => (
                    <a key={shot.id} href={api.downloadUrl(shot.url)} target="_blank" rel="noreferrer" className="group overflow-hidden rounded-xl border border-white/5 bg-ink-950/60">
                      <img src={api.downloadUrl(shot.url)} alt={shot.label} className="aspect-[9/19] w-full object-cover" loading="lazy" />
                      <div className="flex items-center justify-between px-3 py-2 text-[11px] text-slate-400">
                        <span className="truncate">{shot.label}</span>
                        <span className="text-slate-600">{timeAgo(shot.created_at)}</span>
                      </div>
                    </a>
                  ))}
                </div>
              )}
            </div>
          )}
        </section>
      )}
    </div>
  );
}

function Empty({ text }: { text: string }) {
  return <div className="px-5 py-12 text-center text-sm text-slate-500">{text}</div>;
}
