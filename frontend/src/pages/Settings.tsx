import { useEffect, useState } from 'react';
import {
  CheckCircle2, Cpu, Eye, EyeOff, KeyRound, Loader2, Lock, Save, Server, ShieldCheck,
  Sparkles, Trash2, XCircle,
} from 'lucide-react';
import { api, getToken, setToken } from '../api';
import { useApp } from '../state';
import type { AISettings } from '../types';

const PROVIDER_HINTS: Record<string, string> = {
  openai: 'Any OpenAI-compatible endpoint also works — set the base URL and model.',
  openrouter: 'OpenRouter proxies many models through one OpenAI-compatible API.',
  groq: 'Groq offers fast hosted inference through an OpenAI-compatible API.',
  ollama: 'Ollama runs models locally. No API key is required.',
  custom: 'Point CodeDoctor at any OpenAI-compatible /chat/completions endpoint.',
};

export function SettingsPage() {
  const { meta, toast, refreshAll, refreshStats } = useApp();
  const [settings, setSettings] = useState<AISettings | null>(null);
  const [provider, setProvider] = useState('custom');
  const [baseUrl, setBaseUrl] = useState('');
  const [model, setModel] = useState('');
  const [apiKey, setApiKey] = useState('');
  const [showKey, setShowKey] = useState(false);
  const [busy, setBusy] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<{ ok: boolean; latency_ms: number; models: string[] } | null>(null);
  const [token, setTokenValue] = useState(getToken());
  const [savedToken, setSavedToken] = useState(Boolean(getToken()));

  useEffect(() => {
    api.aiSettings().then((data) => {
      setSettings(data);
      setProvider(data.provider || 'custom');
      setBaseUrl(data.base_url || '');
      setModel(data.model || '');
    }).catch((error) => toast(error instanceof Error ? error.message : 'Could not load AI settings', 'error'));
  }, [toast]);

  const choosePreset = (id: string) => {
    setProvider(id);
    const preset = settings?.presets?.[id];
    if (preset) {
      setBaseUrl(preset.base_url);
      setModel(preset.model);
    }
    setTestResult(null);
  };

  const save = async () => {
    setBusy(true);
    try {
      const result = await api.saveAISettings({
        provider,
        base_url: baseUrl.trim(),
        model: model.trim(),
        api_key: apiKey.trim() || undefined,
      });
      setSettings(result);
      setApiKey('');
      toast('AI configuration saved', 'success');
      await refreshAll();
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Could not save settings', 'error');
    } finally {
      setBusy(false);
    }
  };

  const test = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      const result = await api.testAI();
      setTestResult(result);
      toast(`Connection OK (${result.latency_ms} ms)`, 'success');
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Connection test failed', 'error');
    } finally {
      setTesting(false);
    }
  };

  const clear = async () => {
    if (!window.confirm('Remove the saved provider and encrypted API key?')) return;
    try {
      await api.deleteAISettings();
      setSettings(await api.aiSettings());
      setApiKey('');
      setTestResult(null);
      toast('AI configuration cleared', 'success');
      await refreshAll();
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Could not clear settings', 'error');
    }
  };

  const applyToken = () => {
    setToken(token.trim());
    setSavedToken(Boolean(token.trim()));
    toast(token.trim() ? 'API token saved in this browser' : 'API token removed', 'success');
    void refreshAll();
    void refreshStats();
  };

  return (
    <div className="space-y-5">
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <section className="panel p-5">
          <div className="flex flex-wrap items-center gap-2">
            <Sparkles size={17} className="text-brand-400" />
            <h2 className="text-sm font-semibold text-slate-100">AI provider</h2>
            <span className={`badge ml-auto ${settings?.configured ? 'border-emerald-500/20 bg-emerald-500/10 text-emerald-300' : 'border-white/10 bg-white/5 text-slate-400'}`}>
              {settings?.configured ? 'configured' : 'not configured'}
            </span>
          </div>
          <p className="mt-1 text-xs leading-5 text-slate-500">
            The key is encrypted at rest with AES-GCM using your server secret. It is never returned to the browser after saving.
          </p>

          <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-3">
            {Object.entries(settings?.presets || {}).map(([id, preset]) => (
              <button
                key={id}
                onClick={() => choosePreset(id)}
                className={`rounded-xl border px-3 py-2 text-left text-[11px] transition ${
                  provider === id ? 'border-brand-500/40 bg-brand-500/10 text-brand-300' : 'border-white/5 bg-ink-950/50 text-slate-400 hover:text-slate-200'
                }`}
              >
                <div className="font-medium">{preset.label}</div>
                <div className="mt-0.5 truncate font-mono text-[9px] text-slate-500">{preset.model}</div>
              </button>
            ))}
          </div>
          {PROVIDER_HINTS[provider] && <p className="mt-2 text-[11px] text-slate-500">{PROVIDER_HINTS[provider]}</p>}

          <div className="mt-4 space-y-3">
            <label className="block">
              <span className="label">Base URL</span>
              <input className="input font-mono text-xs" value={baseUrl} onChange={(event) => setBaseUrl(event.target.value)} placeholder="https://api.openai.com/v1" />
            </label>
            <label className="block">
              <span className="label">Model</span>
              <input className="input font-mono text-xs" value={model} onChange={(event) => setModel(event.target.value)} placeholder="gpt-4o-mini" />
            </label>
            <label className="block">
              <span className="label">API key {settings?.has_key ? `· saved ${settings.masked_key}` : ''}</span>
              <div className="relative">
                <input
                  className="input pr-10 font-mono text-xs"
                  type={showKey ? 'text' : 'password'}
                  value={apiKey}
                  onChange={(event) => setApiKey(event.target.value)}
                  placeholder={settings?.has_key ? 'Leave blank to keep the saved key' : 'sk-…'}
                  autoComplete="off"
                />
                <button className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-500 hover:text-slate-300" onClick={() => setShowKey((value) => !value)} type="button">
                  {showKey ? <EyeOff size={15} /> : <Eye size={15} />}
                </button>
              </div>
            </label>
          </div>

          <div className="mt-4 flex flex-wrap gap-2">
            <button className="btn-primary h-9 px-3 text-xs" onClick={save} disabled={busy || (!baseUrl.trim() && provider === 'custom')}>
              {busy ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />} Save configuration
            </button>
            <button className="btn-ghost h-9 px-3 text-xs" onClick={test} disabled={testing || !settings?.configured}>
              {testing ? <Loader2 size={14} className="animate-spin" /> : <ShieldCheck size={14} />} Test connection
            </button>
            {settings?.configured && (
              <button className="btn-danger h-9 px-3 text-xs" onClick={clear}><Trash2 size={14} /> Clear</button>
            )}
          </div>

          {testResult && (
            <div className="mt-3 flex items-start gap-2 rounded-xl border border-emerald-500/20 bg-emerald-500/5 p-3 text-[12px] text-emerald-200">
              <CheckCircle2 size={15} className="mt-0.5 shrink-0" />
              <div>
                <div>Connected in {testResult.latency_ms} ms. {testResult.models.length} model(s) visible.</div>
                {testResult.models.length > 0 && <div className="mt-1 truncate font-mono text-[10px] text-emerald-300/70">{testResult.models.slice(0, 8).join(', ')}</div>}
              </div>
            </div>
          )}
        </section>

        <div className="space-y-5">
          <section className="panel p-5">
            <h3 className="card-title mb-3 flex items-center gap-2"><Lock size={15} className="text-brand-400" /> Server API token</h3>
            <p className="text-[11px] leading-5 text-slate-500">
              If the backend sets <span className="font-mono">CODEDOCTOR_API_TOKEN</span>, every API call needs a bearer token. It is stored only in this browser.
            </p>
            <div className="mt-3 flex gap-2">
              <input className="input text-xs" type="password" value={token} onChange={(event) => setTokenValue(event.target.value)} placeholder="Optional bearer token" autoComplete="off" />
              <button className="btn-ghost shrink-0 text-xs" onClick={applyToken}>{savedToken ? 'Update' : 'Save'}</button>
            </div>
            {savedToken && <div className="mt-2 flex items-center gap-1.5 text-[11px] text-emerald-300"><CheckCircle2 size={12} /> Token active in this browser</div>}
          </section>

          <section className="panel p-5">
            <h3 className="card-title mb-3 flex items-center gap-2"><Server size={15} className="text-brand-400" /> Environment</h3>
            <div className="space-y-1.5 text-[11px] text-slate-400">
              <div className="flex justify-between"><span>Version</span><span className="font-mono text-slate-200">{meta?.version || '—'}</span></div>
              <div className="flex justify-between"><span>Languages</span><span className="font-mono text-slate-200">{meta?.languages.length ?? '—'}</span></div>
              <div className="flex justify-between"><span>Upload limit</span><span className="font-mono text-slate-200">{meta ? `${meta.limits.upload_mb} MB` : '—'}</span></div>
              <div className="flex justify-between"><span>Project limit</span><span className="font-mono text-slate-200">{meta ? `${meta.limits.project_mb} MB` : '—'}</span></div>
              <div className="flex justify-between"><span>Build timeout</span><span className="font-mono text-slate-200">{meta ? `${Math.round(meta.limits.build_timeout / 60)} min` : '—'}</span></div>
            </div>
          </section>

          <section className="panel p-5">
            <h3 className="card-title mb-3 flex items-center gap-2"><Cpu size={15} className="text-brand-400" /> Android toolchain</h3>
            <div className="space-y-1.5 text-[11px] text-slate-400">
              <div className="flex justify-between"><span>Java</span><span className="truncate font-mono text-slate-200">{meta?.toolchain.java_version || 'missing'}</span></div>
              <div className="flex justify-between"><span>Gradle</span><span className="truncate font-mono text-slate-200">{meta?.toolchain.gradle || 'missing'}</span></div>
              <div className="flex justify-between"><span>SDK</span><span className="truncate font-mono text-slate-200">{meta?.toolchain.android_home || 'missing'}</span></div>
              <div className="flex justify-between"><span>Status</span>
                <span className={meta?.toolchain.android_ready ? 'text-emerald-300' : 'text-amber-300'}>{meta?.toolchain.android_ready ? 'Ready to build' : 'Not ready'}</span>
              </div>
            </div>
            {!meta?.toolchain.android_ready && meta?.toolchain.notes?.length ? (
              <div className="mt-3 rounded-xl border border-amber-500/20 bg-amber-500/5 p-3 text-[11px] leading-5 text-amber-200/90">
                {meta.toolchain.notes.map((note, index) => <p key={index}>{note}</p>)}
              </div>
            ) : null}
          </section>

          <section className="panel p-5">
            <h3 className="card-title mb-2 flex items-center gap-2"><KeyRound size={15} className="text-brand-400" /> Privacy</h3>
            <p className="text-[11px] leading-5 text-slate-500">
              Projects, scans, builds and screenshots stay on this server. AI calls send only the file you explicitly request, plus its issue list,
              to the provider you configure. Without a provider, all deterministic features still work.
            </p>
          </section>
        </div>
      </div>

      <p className="pb-4 text-center text-[11px] text-slate-600">
        CodeDoctor AI · open source under the MIT license · built by Ghazi Zubair Khan Developers Team
      </p>
    </div>
  );
}
