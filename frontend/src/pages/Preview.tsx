import { useCallback, useEffect, useRef, useState } from 'react';
import {
  BatteryFull, Camera, ExternalLink, Info, Monitor, Moon, RotateCw, Signal, Smartphone, Sun, Wifi,
} from 'lucide-react';
import { api, ApiError } from '../api';
import { useApp } from '../state';
import type { PreviewResult } from '../types';
import { captureFrame } from '../lib/screenshot';

type Preset = {
  id: string;
  label: string;
  width: number;
  height: number;
  platform: 'android' | 'iphone';
  note: string;
};

const PRESETS: Preset[] = [
  { id: 'small', label: 'Small Android', width: 360, height: 640, platform: 'android', note: '360 × 640 · 3x' },
  { id: 'standard', label: 'Standard Android', width: 393, height: 851, platform: 'android', note: '393 × 851 · 3x' },
  { id: 'large', label: 'Large Android', width: 412, height: 915, platform: 'android', note: '412 × 915 · 3x' },
  { id: 'iphone', label: 'iPhone', width: 390, height: 844, platform: 'iphone', note: '390 × 844 · 3x' },
];

const STATUS_HEIGHT = 28;

export function PreviewPage() {
  const { selectedId, selectedProject, toast, refreshStats } = useApp();
  const [preset, setPreset] = useState<Preset>(PRESETS[1]);
  const [theme, setTheme] = useState<'light' | 'dark'>('light');
  const [chrome, setChrome] = useState<'light' | 'dark'>('dark');
  const [reloadKey, setReloadKey] = useState(0);
  const [preview, setPreview] = useState<PreviewResult | null>(null);
  const [error, setError] = useState('');
  const [capturing, setCapturing] = useState(false);
  const [shot, setShot] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);
  const iframeRef = useRef<HTMLIFrameElement>(null);
  const shotUrl = useRef<string | null>(null);

  const load = useCallback(async () => {
    if (!selectedId) return;
    setError('');
    setPreview(null);
    try {
      setPreview(await api.preview(selectedId, theme));
    } catch (err) {
      if (err instanceof ApiError) setError(err.message);
      else setError(err instanceof Error ? err.message : 'Preview unavailable');
    }
  }, [selectedId, theme]);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => {
    setLoaded(false);
    return () => {
      if (shotUrl.current) URL.revokeObjectURL(shotUrl.current);
      shotUrl.current = null;
      setShot(null);
    };
  }, [selectedId, preset.id, theme, reloadKey]);

  const capture = async () => {
    setCapturing(true);
    try {
      const blob = await captureFrame(iframeRef.current);
      if (shotUrl.current) URL.revokeObjectURL(shotUrl.current);
      shotUrl.current = URL.createObjectURL(blob);
      setShot(shotUrl.current);
      const anchor = document.createElement('a');
      anchor.href = shotUrl.current;
      anchor.download = `${selectedProject?.name || 'preview'}-${preset.id}.png`.replace(/[^A-Za-z0-9_.-]+/g, '-');
      anchor.click();
      if (selectedId) {
        await api.uploadScreenshot(selectedId, blob, `${preset.label} ${theme}`);
        await refreshStats();
      }
      toast('Screenshot captured and saved to history', 'success');
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Screenshot failed', 'error');
    } finally {
      setCapturing(false);
    }
  };

  if (!selectedId || !selectedProject) {
    return (
      <div className="panel flex flex-col items-center justify-center gap-3 p-14 text-center">
        <Smartphone size={32} className="text-slate-600" />
        <h2 className="text-lg font-semibold text-white">Select a project to preview</h2>
        <p className="max-w-md text-sm text-slate-500">The preview renders real web output. Upload a static build or a single index.html file.</p>
      </div>
    );
  }

  const frameDark = chrome === 'dark';
  const src = api.downloadUrl(`/api/projects/${selectedId}/preview/html?theme=${theme}&v=${reloadKey}`);

  return (
    <div className="space-y-4">
      <section className="panel flex flex-wrap items-center gap-3 p-4">
        <div className="flex flex-wrap gap-1.5">
          {PRESETS.map((item) => (
            <button
              key={item.id}
              onClick={() => setPreset(item)}
              className={`rounded-xl border px-3 py-1.5 text-[11px] font-medium transition ${
                preset.id === item.id ? 'border-brand-500/40 bg-brand-500/10 text-brand-300' : 'border-white/5 bg-white/[0.02] text-slate-400 hover:text-slate-200'
              }`}
            >
              {item.label}
              <span className="ml-2 hidden font-mono text-[10px] text-slate-500 sm:inline">{item.note}</span>
            </button>
          ))}
        </div>
        <div className="ml-auto flex flex-wrap items-center gap-2">
          <div className="flex rounded-lg border border-white/10 bg-ink-950/60 p-0.5">
            <button onClick={() => setTheme('light')} className={`flex items-center gap-1 rounded-md px-2 py-1 text-[11px] ${theme === 'light' ? 'bg-white/10 text-white' : 'text-slate-500'}`}><Sun size={12} /> Light</button>
            <button onClick={() => setTheme('dark')} className={`flex items-center gap-1 rounded-md px-2 py-1 text-[11px] ${theme === 'dark' ? 'bg-white/10 text-white' : 'text-slate-500'}`}><Moon size={12} /> Dark</button>
          </div>
          <div className="flex rounded-lg border border-white/10 bg-ink-950/60 p-0.5">
            <button onClick={() => setChrome('light')} className={`flex items-center gap-1 rounded-md px-2 py-1 text-[11px] ${chrome === 'light' ? 'bg-white/10 text-white' : 'text-slate-500'}`}><Monitor size={12} /> Frame</button>
            <button onClick={() => setChrome('dark')} className={`flex items-center gap-1 rounded-md px-2 py-1 text-[11px] ${chrome === 'dark' ? 'bg-white/10 text-white' : 'text-slate-500'}`}><Moon size={12} /></button>
          </div>
          <button className="icon-btn" onClick={() => setReloadKey((value) => value + 1)} title="Reload preview"><RotateCw size={15} /></button>
          <button className="btn-primary h-9 px-3 text-xs" onClick={capture} disabled={capturing || !preview || !loaded}>
            <Camera size={14} /> {capturing ? 'Capturing…' : 'Screenshot PNG'}
          </button>
        </div>
      </section>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
        <section className="panel relative flex min-h-[620px] items-start justify-center overflow-auto p-6">
          <div className="pointer-events-none absolute inset-0 grid-lines opacity-40" />
          <div
            className="relative shrink-0 rounded-[2.2rem] p-2.5 device-shell"
            style={{ width: preset.width + 20 }}
          >
            {preset.platform === 'iphone' && (
              <div className={`absolute left-1/2 top-[14px] z-20 h-[18px] w-[78px] -translate-x-1/2 rounded-full ${frameDark ? 'bg-black' : 'bg-black'}`} />
            )}
            <div
              className={`relative overflow-hidden border ${frameDark ? 'border-white/10' : 'border-black/30'} ${
                preset.platform === 'iphone' ? 'rounded-[1.8rem]' : 'rounded-[1.5rem]'
              }`}
              style={{ width: preset.width, height: preset.height, backgroundColor: frameDark ? '#0b0b0d' : '#f4f5f7' }}
            >
              <div
                className={`relative z-10 flex items-center justify-between px-4 text-[11px] font-semibold ${
                  frameDark ? 'text-white' : 'text-slate-900'
                }`}
                style={{ height: STATUS_HEIGHT }}
              >
                <span>9:41</span>
                <div className="flex items-center gap-1.5">
                  <Signal size={12} />
                  <Wifi size={12} />
                  <BatteryFull size={14} />
                </div>
              </div>
              {error ? (
                <div className="flex h-[calc(100%-28px)] flex-col items-center justify-center gap-3 px-6 text-center">
                  <Info size={26} className="text-amber-300" />
                  <div className="text-sm font-medium text-slate-200">Preview not available</div>
                  <p className="text-xs leading-5 text-slate-500">{error}</p>
                </div>
              ) : preview ? (
                <iframe
                  key={`${preset.id}-${theme}-${reloadKey}`}
                  ref={iframeRef}
                  src={src}
                  title="Mobile preview"
                  onLoad={() => setLoaded(true)}
                  sandbox="allow-scripts allow-same-origin allow-forms allow-modals"
                  className="absolute left-0 bg-white"
                  style={{ top: STATUS_HEIGHT, width: preset.width, height: preset.height - STATUS_HEIGHT, border: 'none' }}
                />
              ) : (
                <div className="flex h-[calc(100%-28px)] items-center justify-center text-xs text-slate-500">Loading preview…</div>
              )}
            </div>
          </div>
        </section>

        <aside className="space-y-4">
          <div className="panel p-5">
            <h3 className="card-title mb-3">Device</h3>
            <div className="space-y-2 text-xs text-slate-400">
              <div className="flex justify-between"><span>Preset</span><span className="text-slate-200">{preset.label}</span></div>
              <div className="flex justify-between"><span>Viewport</span><span className="font-mono text-slate-200">{preset.width} × {preset.height}</span></div>
              <div className="flex justify-between"><span>Density</span><span className="font-mono text-slate-200">3x</span></div>
              <div className="flex justify-between"><span>Entry</span><span className="truncate font-mono text-slate-200">{preview?.entry || '—'}</span></div>
            </div>
            {preview && (
              <a
                href={src}
                target="_blank"
                rel="noreferrer"
                className="mt-4 inline-flex items-center gap-1.5 text-[11px] text-brand-300 hover:text-brand-200"
              >
                <ExternalLink size={12} /> Open preview in a new tab
              </a>
            )}
          </div>

          {preview && preview.warnings.length > 0 && (
            <div className="panel p-5">
              <h3 className="card-title mb-2">Notes</h3>
              <ul className="space-y-2 text-[11px] leading-5 text-amber-200/80">
                {preview.warnings.map((warning, index) => (
                  <li key={index} className="flex gap-2"><Info size={13} className="mt-0.5 shrink-0" /> {warning}</li>
                ))}
              </ul>
            </div>
          )}

          {shot && (
            <div className="panel overflow-hidden">
              <div className="border-b border-white/5 px-4 py-2.5 text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-500">Last screenshot</div>
              <img src={shot} alt="Preview screenshot" className="w-full" />
              <div className="flex items-center justify-between px-4 py-2 text-[11px] text-slate-500">
                Saved to history
                <a href={shot} download={`${preset.id}.png`} className="text-brand-300 hover:text-brand-200">Download again</a>
              </div>
            </div>
          )}

          <div className="panel p-5">
            <h3 className="card-title mb-2">How preview works</h3>
            <p className="text-[11px] leading-5 text-slate-500">
              The generated web build is served from your own server inside a sandboxed iframe. Scripts run in your browser, never on the
              backend. Projects that are not built web apps (Flutter, native Android) are not rendered — the builder explains that instead of showing a mockup.
            </p>
          </div>
        </aside>
      </div>
    </div>
  );
}
