import { useEffect, useMemo, useState } from 'react';
import Editor from '@monaco-editor/react';
import {
  ArrowRight, CheckCircle2, Download, Info, Loader2, Repeat2, Save, ShieldAlert, Sparkles, XCircle,
} from 'lucide-react';
import { api, ApiError } from '../api';
import { useApp } from '../state';
import { languageToMonaco } from '../lib/format';
import type { ConversionResult } from '../types';

const SAMPLE = `{
  "name": "CodeDoctor",
  "version": "1.0.0",
  "features": ["scan", "fix", "convert", "preview", "build"],
  "limits": { "upload_mb": 50, "build_timeout": 1200 }
}`;

export function ConverterPage() {
  const { selectedId, meta, toast, refreshStats } = useApp();
  const [matrix, setMatrix] = useState<Array<{ source: string; target: string; mode: string; lossy: boolean }>>([]);
  const [targets, setTargets] = useState<string[]>([]);
  const [filename, setFilename] = useState('data.json');
  const [code, setCode] = useState(SAMPLE);
  const [target, setTarget] = useState('yaml');
  const [result, setResult] = useState<ConversionResult | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.matrix().then((data) => {
      setMatrix(data.pairs);
      setTargets(data.targets);
    }).catch(() => undefined);
  }, []);

  const targetOptions = useMemo(() => {
    const fromMatrix = matrix.filter((pair) => pair.source === 'json').map((pair) => pair.target);
    return [...new Set([...targets, ...fromMatrix])].sort();
  }, [matrix, targets]);

  const convert = async () => {
    if (!code.trim()) {
      toast('Paste some source code first', 'error');
      return;
    }
    setBusy(true);
    setError('');
    setResult(null);
    try {
      const response = await api.convert({ filename, code, target, project_id: selectedId || undefined });
      setResult(response);
      if (!response.verified) {
        toast('Conversion finished but validation reported problems', 'error');
      } else {
        toast(`Converted to ${response.target_language}`, 'success');
      }
      await refreshStats();
    } catch (err) {
      if (err instanceof ApiError) {
        const payload = err.payload as { hint?: string } | null;
        setError(err.message + (payload?.hint ? `\n\n${payload.hint}` : ''));
      } else {
        setError(err instanceof Error ? err.message : 'Conversion failed');
      }
    } finally {
      setBusy(false);
    }
  };

  const saveToProject = async () => {
    if (!selectedId || !result) return;
    try {
      await api.createFile(selectedId, result.filename, result.code);
      toast(`Saved ${result.filename} to project`, 'success');
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Could not save file', 'error');
    }
  };

  const download = () => {
    if (!result) return;
    const blob = new Blob([result.code], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = result.filename;
    anchor.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-5">
      <section className="panel p-5">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-end">
          <div className="flex-1">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-100"><Repeat2 size={17} className="text-brand-400" /> Universal code converter</h2>
            <p className="mt-1 max-w-2xl text-xs leading-5 text-slate-500">
              Deterministic converters handle data formats, markup and CSS with validation. Code-to-code translation needs semantic
              understanding, so it runs through your configured AI provider and always reports its limitations.
            </p>
          </div>
          <div className="grid flex-1 gap-2 sm:grid-cols-[1fr_auto_1fr_auto] sm:items-end">
            <label>
              <span className="label">Source file</span>
              <input className="input h-9 text-xs" value={filename} onChange={(event) => setFilename(event.target.value)} placeholder="app.py" />
            </label>
            <ArrowRight size={16} className="mb-2.5 hidden text-slate-600 sm:block" />
            <label>
              <span className="label">Target format</span>
              <select className="input h-9 text-xs" value={target} onChange={(event) => setTarget(event.target.value)}>
                {targetOptions.map((item) => <option key={item} value={item}>{item}</option>)}
              </select>
            </label>
            <button className="btn-primary h-9" onClick={convert} disabled={busy}>
              {busy ? <Loader2 size={15} className="animate-spin" /> : <Repeat2 size={15} />} Convert
            </button>
          </div>
        </div>
      </section>

      <div className="grid gap-4 xl:grid-cols-2">
        <section className="panel overflow-hidden">
          <div className="flex items-center justify-between border-b border-white/5 px-4 py-2.5">
            <span className="text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-500">Source</span>
            <span className="font-mono text-[11px] text-slate-500">{filename}</span>
          </div>
          <div className="h-[46vh] min-h-[340px]">
            <Editor
              language={languageToMonaco(detectFromName(filename))}
              value={code}
              onChange={(value) => setCode(value || '')}
              theme="codedoctor-dark"
              options={{ minimap: { enabled: false }, fontSize: 13, automaticLayout: true, wordWrap: 'on', scrollBeyondLastLine: false, padding: { top: 12, bottom: 12 } }}
            />
          </div>
        </section>

        <section className="panel overflow-hidden">
          <div className="flex flex-wrap items-center gap-2 border-b border-white/5 px-4 py-2.5">
            <span className="text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-500">Result</span>
            {result && (
              <>
                <span className="font-mono text-[11px] text-slate-400">{result.filename}</span>
                {result.verified
                  ? <span className="badge border-emerald-500/20 bg-emerald-500/10 text-emerald-300"><CheckCircle2 size={10} /> validated</span>
                  : <span className="badge border-rose-500/20 bg-rose-500/10 text-rose-300"><XCircle size={10} /> needs review</span>}
                <span className="badge border-white/10 bg-white/5 text-slate-400">{result.mode}</span>
              </>
            )}
            <div className="ml-auto flex gap-1.5">
              {result && <button className="btn-ghost h-7 px-2 text-[10px]" onClick={download}><Download size={12} /> Download</button>}
              {result && selectedId && <button className="btn-ghost h-7 px-2 text-[10px]" onClick={saveToProject}><Save size={12} /> Save to project</button>}
            </div>
          </div>
          <div className="h-[46vh] min-h-[340px]">
            {result ? (
              <Editor
                language={languageToMonaco(result.target_language)}
                value={result.code}
                theme="codedoctor-dark"
                options={{ readOnly: true, minimap: { enabled: false }, fontSize: 13, automaticLayout: true, wordWrap: 'on', scrollBeyondLastLine: false, padding: { top: 12, bottom: 12 } }}
              />
            ) : (
              <div className="flex h-full flex-col items-center justify-center gap-2 px-6 text-center">
                {busy ? <Loader2 size={22} className="animate-spin text-brand-400" /> : <Repeat2 size={24} className="text-slate-600" />}
                <div className="text-sm text-slate-400">{busy ? 'Converting and validating…' : 'Converted code appears here'}</div>
                <p className="max-w-xs text-xs text-slate-600">Pick a filename and target, then press Convert. Output is validated with a real parser when one exists.</p>
              </div>
            )}
          </div>
        </section>
      </div>

      {error && (
        <section className="rounded-2xl border border-rose-500/20 bg-rose-500/10 p-4 text-sm text-rose-200">
          <div className="flex items-start gap-2"><ShieldAlert size={16} className="mt-0.5 shrink-0" /><span className="whitespace-pre-wrap">{error}</span></div>
        </section>
      )}

      {result && (
        <section className="grid gap-4 lg:grid-cols-2">
          <div className="panel p-5">
            <h3 className="card-title mb-2">Conversion notes</h3>
            <p className="text-sm leading-6 text-slate-300">{result.notes || 'No additional notes.'}</p>
            {result.limitations.length > 0 && (
              <ul className="mt-3 space-y-1.5 text-[12px] text-amber-200/90">
                {result.limitations.map((item, index) => (
                  <li key={index} className="flex gap-2"><Info size={13} className="mt-0.5 shrink-0" /> {item}</li>
                ))}
              </ul>
            )}
          </div>
          <div className="panel p-5">
            <h3 className="card-title mb-2">Validation</h3>
            <div className="space-y-1.5 text-xs text-slate-400">
              <div className="flex justify-between"><span>Source detected</span><span className="font-mono text-slate-200">{result.source_language}</span></div>
              <div className="flex justify-between"><span>Target</span><span className="font-mono text-slate-200">{result.target_language}</span></div>
              <div className="flex justify-between"><span>Mode</span><span className="font-mono text-slate-200">{result.mode}</span></div>
              <div className="flex justify-between"><span>Validated</span><span className={result.verified ? 'text-emerald-300' : 'text-rose-300'}>{result.verified ? 'Yes' : 'No'}</span></div>
            </div>
            {result.verification && (
              <p className="mt-3 text-[11px] leading-5 text-slate-500">
                {result.verification.verified
                  ? `Checked by ${result.verification.checked_by || 'target parser'} with no blocking errors.`
                  : `Remaining issues: ${result.verification.remaining_issues ?? 0}. Review the output before using it.`}
              </p>
            )}
          </div>
        </section>
      )}

      <section className="panel p-5">
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <Sparkles size={15} className="text-brand-400" />
          <h3 className="text-sm font-semibold text-slate-100">Deterministic conversion matrix</h3>
          <span className="badge border-white/10 bg-white/5 text-slate-400">{matrix.length} pairs</span>
          <span className="ml-auto text-[11px] text-slate-500">Everything else requires an AI provider.</span>
        </div>
        <div className="grid gap-1.5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {matrix.map((pair) => (
            <button
              key={`${pair.source}-${pair.target}`}
              onClick={() => { setTarget(pair.target); }}
              className="flex items-center gap-2 rounded-lg border border-white/5 bg-ink-950/50 px-2.5 py-1.5 text-left text-[11px] text-slate-400 transition hover:border-brand-500/30 hover:text-slate-200"
            >
              <span className="font-mono text-slate-300">{pair.source}</span>
              <ArrowRight size={11} className="text-slate-600" />
              <span className="font-mono text-slate-300">{pair.target}</span>
              {pair.lossy && <span className="ml-auto rounded bg-amber-500/10 px-1 text-[9px] text-amber-300">lossy</span>}
            </button>
          ))}
          {matrix.length === 0 && <span className="text-xs text-slate-500">Loading matrix…</span>}
        </div>
        <p className="mt-3 text-[11px] leading-5 text-slate-500">
          Languages supported for analysis: {meta?.languages.map((item) => item.name).join(', ') || 'loading'}.
        </p>
      </section>
    </div>
  );
}

function detectFromName(name: string): string {
  const ext = name.split('.').pop()?.toLowerCase() || '';
  const map: Record<string, string> = {
    json: 'json', yaml: 'yaml', yml: 'yaml', xml: 'xml', toml: 'toml', csv: 'csv',
    ini: 'ini', md: 'markdown', markdown: 'markdown', html: 'html', htm: 'html',
    css: 'css', scss: 'scss', py: 'python', js: 'javascript', ts: 'typescript',
    java: 'java', kt: 'kotlin', dart: 'dart', go: 'go', rs: 'rust', php: 'php',
    rb: 'ruby', swift: 'swift', c: 'c', cpp: 'cpp', cs: 'csharp', sql: 'sql',
  };
  return map[ext] || 'plaintext';
}
