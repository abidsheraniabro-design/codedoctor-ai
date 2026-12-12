import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle, CheckCircle2, Cpu, Download, Hammer, Loader2, Package, Play, RefreshCw,
  ShieldCheck, Smartphone, Terminal as TerminalIcon, XCircle,
} from 'lucide-react';
import { api } from '../api';
import { useApp } from '../state';
import type { Build, Toolchain } from '../types';
import { formatBytes, timeAgo } from '../lib/format';
import { Terminal } from '../components/Terminal';

const ICONS: Record<string, typeof Package> = {
  web: Smartphone, 'android-java': Cpu, 'android-kotlin': Cpu, flutter: Smartphone, 'react-native': Smartphone,
};

export function BuilderPage() {
  const { selectedId, selectedProject, meta, toast } = useApp();
  const [toolchain, setToolchain] = useState<Toolchain | null>(meta?.toolchain ?? null);
  const [buildType, setBuildType] = useState('web');
  const [release, setRelease] = useState(false);
  const [build, setBuild] = useState<Build | null>(null);
  const [logs, setLogs] = useState('');
  const [starting, setStarting] = useState(false);
  const [history, setHistory] = useState<Build[]>([]);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const socketRef = useRef<WebSocket | null>(null);

  const types = useMemo(() => toolchain?.build_types ?? meta?.build_types ?? [], [toolchain, meta]);

  const loadToolchain = useCallback(async () => {
    try {
      setToolchain(await api.toolchain());
    } catch {
      /* meta already carries a snapshot */
    }
  }, []);

  const loadHistory = useCallback(async () => {
    if (!selectedId) return;
    setLoadingHistory(true);
    try {
      const result = await api.builds(selectedId);
      setHistory(result.builds);
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Could not load builds', 'error');
    } finally {
      setLoadingHistory(false);
    }
  }, [selectedId, toast]);

  useEffect(() => { void loadToolchain(); }, [loadToolchain]);
  useEffect(() => {
    setBuild(null);
    setLogs('');
    void loadHistory();
  }, [selectedId, loadHistory]);

  useEffect(() => () => socketRef.current?.close(), []);

  const watch = (buildId: string) => {
    socketRef.current?.close();
    const scheme = window.location.protocol === 'https:' ? 'wss' : 'ws';
    const token = localStorage.getItem('codedoctor_api_token') || '';
    const query = token ? `?access_token=${encodeURIComponent(token)}` : '';
    const socket = new WebSocket(`${scheme}://${window.location.host}/api/ws/builds/${buildId}${query}`);
    socketRef.current = socket;
    socket.onmessage = (event) => {
      const message = JSON.parse(event.data as string) as {
        type: string; chunk?: string; status?: Build['status']; progress?: number;
        error?: string; download_url?: string; apk_size?: number; message?: string;
      };
      if (message.type === 'log' && message.chunk) {
        setLogs((current) => current + message.chunk);
      }
      if (message.type === 'status') {
        setBuild((current) => ({
          ...(current || ({} as Build)),
          id: buildId,
          status: message.status || 'running',
          progress: message.progress ?? 0,
          error: message.error,
          download_url: message.download_url,
          apk_size: message.apk_size,
        }));
        if (message.status === 'success') toast('APK built successfully', 'success');
        if (message.status === 'failed') toast('Build failed — see the log for the reason', 'error');
      }
      if (message.type === 'error') {
        toast(message.message || 'Build stream error', 'error');
      }
    };
    socket.onclose = () => {
      // Reconcile final state in case the socket closed before the last status.
      api.build(buildId).then((result) => {
        setBuild(result);
        if (result.status === 'success' || result.status === 'failed') void loadHistory();
      }).catch(() => undefined);
    };
  };

  const start = async () => {
    if (!selectedId) return;
    setStarting(true);
    setLogs('');
    setBuild(null);
    try {
      const created = await api.startBuild(selectedId, buildType, release);
      setBuild(created);
      watch(created.id);
      await loadHistory();
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Could not start the build', 'error');
    } finally {
      setStarting(false);
    }
  };

  const openBuild = (item: Build) => {
    setBuild(item);
    setLogs('');
    api.buildLogs(item.id).then((result) => setLogs(result.logs)).catch(() => undefined);
    if (item.status === 'running' || item.status === 'queued') watch(item.id);
  };

  if (!selectedId || !selectedProject) {
    return (
      <div className="panel flex flex-col items-center justify-center gap-3 p-14 text-center">
        <Package size={32} className="text-slate-600" />
        <h2 className="text-lg font-semibold text-white">Select a project to build</h2>
        <p className="max-w-md text-sm text-slate-500">Only real builds are produced. If the server has no Android toolchain, the build fails with an explicit reason.</p>
      </div>
    );
  }

  const ready = toolchain?.android_ready;
  const active = build?.status === 'running' || build?.status === 'queued';

  return (
    <div className="space-y-4">
      <section className="panel p-5">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-100"><Hammer size={17} className="text-brand-400" /> Android build pipeline</h2>
            <p className="mt-1 max-w-2xl text-xs leading-5 text-slate-500">
              Gradle runs in a resource-limited subprocess. The result is only marked successful when an actual APK file exists and is downloadable.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <label className="flex cursor-pointer items-center gap-2 rounded-xl border border-white/10 bg-ink-950/60 px-3 py-2 text-[11px] text-slate-400">
              <input type="checkbox" checked={release} onChange={(event) => setRelease(event.target.checked)} className="accent-brand-500" />
              Release (requires signing)
            </label>
            <button className="btn-primary" onClick={start} disabled={starting || active || !ready}>
              {starting || active ? <Loader2 size={15} className="animate-spin" /> : <Play size={15} />}
              {active ? 'Building…' : `Build ${buildType}`}
            </button>
          </div>
        </div>

        <div className="mt-4 grid gap-2 sm:grid-cols-2 xl:grid-cols-5">
          {types.map((item) => {
            const Icon = ICONS[item.id] || Package;
            const selected = buildType === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setBuildType(item.id)}
                className={`rounded-xl border p-3 text-left transition ${
                  selected ? 'border-brand-500/40 bg-brand-500/10' : 'border-white/5 bg-ink-950/50 hover:border-white/15'
                }`}
              >
                <Icon size={16} className={selected ? 'text-brand-300' : 'text-slate-500'} />
                <div className="mt-2 text-[12px] font-medium text-slate-200">{item.name}</div>
                <div className="mt-0.5 font-mono text-[10px] text-slate-500">{item.needs}</div>
              </button>
            );
          })}
          {types.length === 0 && <span className="text-xs text-slate-500">Loading build types…</span>}
        </div>
      </section>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_340px]">
        <section className="space-y-4">
          {build && (
            <div className="panel p-5">
              <div className="flex flex-wrap items-center gap-3">
                {build.status === 'success' && <span className="flex items-center gap-1.5 text-sm text-emerald-300"><CheckCircle2 size={16} /> Build succeeded</span>}
                {build.status === 'failed' && <span className="flex items-center gap-1.5 text-sm text-rose-300"><XCircle size={16} /> Build failed</span>}
                {(build.status === 'running' || build.status === 'queued') && <span className="flex items-center gap-1.5 text-sm text-brand-300"><Loader2 size={15} className="animate-spin" /> {build.status}</span>}
                <span className="font-mono text-[11px] text-slate-500">{build.id}</span>
                <span className="ml-auto text-[11px] text-slate-500">{build.apk_size ? formatBytes(build.apk_size) : ''}</span>
                {build.status === 'success' && (
                  <a
                    className="btn-primary h-8 px-3 text-[11px]"
                    href={api.downloadUrl(`/api/builds/${build.id}/apk`)}
                    download
                  >
                    <Download size={13} /> Download APK
                  </a>
                )}
              </div>
              <div className="mt-3 h-2 overflow-hidden rounded-full bg-white/5">
                <div
                  className={`h-full rounded-full transition-all ${build.status === 'failed' ? 'bg-rose-400' : build.status === 'success' ? 'bg-emerald-400' : 'bg-brand-400'}`}
                  style={{ width: `${Math.max(3, build.progress || 0)}%` }}
                />
              </div>
              {build.error && (
                <div className="mt-3 whitespace-pre-wrap rounded-xl border border-rose-500/20 bg-rose-500/10 px-4 py-3 text-[12px] leading-5 text-rose-200">{build.error}</div>
              )}
            </div>
          )}

          <Terminal text={logs} title="gradle build log" height="h-[46vh]" placeholder="Start a build to stream Gradle output here." />

          <div className="panel overflow-hidden">
            <div className="flex items-center justify-between border-b border-white/5 px-4 py-2.5">
              <span className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-500"><TerminalIcon size={12} /> Build history</span>
              <button className="icon-btn h-7 w-7" onClick={loadHistory} title="Refresh history"><RefreshCw size={13} /></button>
            </div>
            {loadingHistory && <div className="p-4 text-xs text-slate-500">Loading…</div>}
            {!loadingHistory && history.length === 0 && <div className="p-4 text-xs text-slate-500">No builds for this project yet.</div>}
            <div className="divide-y divide-white/5">
              {history.map((item) => (
                <button key={item.id} onClick={() => openBuild(item)} className="flex w-full items-center gap-3 px-4 py-2.5 text-left transition hover:bg-white/[0.03]">
                  <span className={`h-2 w-2 rounded-full ${
                    item.status === 'success' ? 'bg-emerald-400' : item.status === 'failed' ? 'bg-rose-400' : item.status === 'running' ? 'bg-brand-400' : 'bg-slate-500'
                  }`} />
                  <span className="font-mono text-[11px] text-slate-300">{item.build_type}</span>
                  <span className="text-[11px] text-slate-500">{timeAgo(item.created_at)}</span>
                  <span className="ml-auto text-[11px] text-slate-400">{item.status}</span>
                  {item.apk_size ? <span className="text-[10px] text-slate-500">{formatBytes(item.apk_size)}</span> : null}
                </button>
              ))}
            </div>
          </div>
        </section>

        <aside className="space-y-4">
          <div className="panel p-5">
            <div className="mb-3 flex items-center justify-between">
              <h3 className="card-title">Toolchain</h3>
              <span className={`badge ${ready ? 'border-emerald-500/20 bg-emerald-500/10 text-emerald-300' : 'border-amber-500/20 bg-amber-500/10 text-amber-300'}`}>
                {ready ? 'ready' : 'not ready'}
              </span>
            </div>
            <div className="space-y-1.5 text-[11px] text-slate-400">
              <Row label="Java" value={toolchain?.java_version || toolchain?.java || 'missing'} ok={Boolean(toolchain?.java)} />
              <Row label="Gradle" value={toolchain?.gradle || 'missing'} ok={Boolean(toolchain?.gradle)} />
              <Row label="Android SDK" value={toolchain?.android_home || 'missing'} ok={Boolean(toolchain?.android_home)} />
              <Row label="Platforms" value={(toolchain?.platforms || []).join(', ') || 'none'} ok={Boolean(toolchain?.platforms?.length)} />
              <Row label="Build tools" value={(toolchain?.build_tools || []).join(', ') || 'none'} ok={Boolean(toolchain?.build_tools?.length)} />
              <Row label="Flutter" value={toolchain?.flutter || 'missing'} ok={Boolean(toolchain?.flutter)} />
              <Row label="Release signing" value={toolchain?.release_signing_configured ? 'configured' : 'not configured'} ok={Boolean(toolchain?.release_signing_configured)} />
            </div>
            {!ready && toolchain?.notes && (
              <div className="mt-3 space-y-1 rounded-xl border border-amber-500/20 bg-amber-500/5 p-3 text-[11px] leading-5 text-amber-200/90">
                {toolchain.notes.map((note, index) => <p key={index}>{note}</p>)}
              </div>
            )}
          </div>

          <div className="panel p-5">
            <h3 className="card-title mb-2 flex items-center gap-2"><ShieldCheck size={14} className="text-brand-400" /> Build safety</h3>
            <ul className="space-y-1.5 text-[11px] leading-5 text-slate-500">
              <li>· Builds run with CPU, file-size and file-descriptor limits.</li>
              <li>· Each build gets an isolated working copy.</li>
              <li>· Commands time out and the whole process group is killed.</li>
              <li>· No APK is offered unless it exists on disk.</li>
            </ul>
          </div>

          <div className="panel p-5">
            <h3 className="card-title mb-2 flex items-center gap-2"><AlertTriangle size={14} className="text-amber-300" /> Web wrapper</h3>
            <p className="text-[11px] leading-5 text-slate-500">
              The WebView build generates a real Android project around your static files, then compiles it with Gradle. It requires the
              project to contain a built <span className="font-mono">index.html</span>, not just React or Vite source.
            </p>
          </div>
        </aside>
      </div>
    </div>
  );
}

function Row({ label, value, ok }: { label: string; value: string; ok: boolean }) {
  return (
    <div className="flex items-start justify-between gap-3">
      <span className="shrink-0">{label}</span>
      <span className={`truncate text-right font-mono ${ok ? 'text-slate-200' : 'text-amber-300/80'}`} title={value}>{value}</span>
    </div>
  );
}
