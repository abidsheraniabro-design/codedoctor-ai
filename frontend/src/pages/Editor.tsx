import { useCallback, useEffect, useRef, useState } from 'react';
import Editor from '@monaco-editor/react';
import {
  Bot, Bug, Check, FilePlus2, FolderOpen, Play, RefreshCw, Save, Sparkles, Trash2,
} from 'lucide-react';
import { api } from '../api';
import { useApp } from '../state';
import { languageToMonaco, severityStyle } from '../lib/format';
import type { Issue, TreeNode } from '../types';
import { FileTree } from '../components/FileTree';
import { Modal } from '../components/Modal';
import { Terminal } from '../components/Terminal';
import { FixModal } from '../components/FixModal';

export function EditorPage() {
  const { selectedId, selectedProject, refreshProjects, refreshStats, toast } = useApp();
  const [tree, setTree] = useState<TreeNode | null>(null);
  const [activePath, setActivePath] = useState('');
  const [content, setContent] = useState('');
  const [savedContent, setSavedContent] = useState('');
  const [language, setLanguage] = useState('python');
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [scanning, setScanning] = useState(false);
  const [issues, setIssues] = useState<Issue[]>([]);
  const [scanText, setScanText] = useState('');
  const [terminal, setTerminal] = useState('');
  const [fixTarget, setFixTarget] = useState<{ issue: Issue; mode: 'deterministic' | 'ai' } | null>(null);
  const [newFileOpen, setNewFileOpen] = useState(false);
  const [newFileName, setNewFileName] = useState('src/component.ts');
  const loadedProject = useRef('');

  const dirty = content !== savedContent;

  const loadFile = useCallback(async (path: string) => {
    if (!selectedId) return;
    setLoading(true);
    try {
      const result = await api.file(selectedId, path);
      setActivePath(path);
      setContent(result.content);
      setSavedContent(result.content);
      setLanguage(result.language);
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Could not open file', 'error');
    } finally {
      setLoading(false);
    }
  }, [selectedId, toast]);

  const reloadTree = useCallback(async (projectId = selectedId) => {
    if (!projectId) return;
    const project = await api.project(projectId);
    setTree(project.tree || null);
    return project;
  }, [selectedId]);

  useEffect(() => {
    if (!selectedId) {
      setTree(null); setActivePath(''); setContent(''); setSavedContent(''); setIssues([]);
      loadedProject.current = '';
      return;
    }
    if (loadedProject.current === selectedId) return;
    loadedProject.current = selectedId;
    setIssues([]); setTerminal(''); setScanText('');
    (async () => {
      try {
        const project = await api.project(selectedId);
        setTree(project.tree || null);
        const first = project.files.find((file) => /\.(py|js|ts|tsx|jsx|java|kt|html|css|json|md|dart|go|rs|php|rb|swift|c|cpp|cs|sql|yaml|yml|xml)$/i.test(file.path)) || project.files[0];
        if (first) await loadFile(first.path);
      } catch (error) {
        toast(error instanceof Error ? error.message : 'Could not load project', 'error');
      }
    })();
  }, [selectedId, loadFile, toast]);

  const save = useCallback(async () => {
    if (!selectedId || !activePath || !dirty) return;
    setSaving(true);
    try {
      await api.saveFile(selectedId, activePath, content);
      setSavedContent(content);
      await Promise.all([refreshProjects(), reloadTree()]);
      setTerminal((current) => `${current}\nSaved ${activePath} (${content.length} bytes)\n`);
      toast('File saved', 'success');
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Save failed', 'error');
    } finally {
      setSaving(false);
    }
  }, [selectedId, activePath, dirty, content, refreshProjects, reloadTree, toast]);

  useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 's') {
        event.preventDefault();
        void save();
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [save]);

  const scanFile = async () => {
    if (!activePath) return;
    setScanning(true);
    try {
      const result = await api.scanInline(activePath, content);
      setScanText(`${activePath}: ${result.total} issue(s) — ${Object.entries(result.counts).map(([key, value]) => `${key} ${value}`).join(', ')}`);
      setIssues(result.issues as Issue[]);
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Scan failed', 'error');
    } finally {
      setScanning(false);
    }
  };

  const scanProject = async () => {
    if (!selectedId) return;
    setScanning(true);
    try {
      const result = await api.scan(selectedId);
      setScanText(`Project scan: ${result.total} issue(s) in ${result.scanned_files} files`);
      setIssues(result.issues.filter((item) => item.file_path === activePath));
      await refreshStats();
      setTerminal((current) => `${current}\nScan complete: ${result.total} issues — ${Object.entries(result.counts).map(([key, value]) => `${key}:${value}`).join(' ')}\n`);
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Scan failed', 'error');
    } finally {
      setScanning(false);
    }
  };

  const createFile = async () => {
    if (!selectedId || !newFileName.trim()) return;
    try {
      await api.createFile(selectedId, newFileName.trim(), '');
      await reloadTree();
      await loadFile(newFileName.trim());
      setNewFileOpen(false);
      toast('File created', 'success');
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Could not create file', 'error');
    }
  };

  const deleteFile = async () => {
    if (!selectedId || !activePath) return;
    if (!window.confirm(`Delete ${activePath}? A restore point is created first.`)) return;
    try {
      await api.deleteFile(selectedId, activePath);
      await reloadTree();
      setActivePath(''); setContent(''); setSavedContent(''); setIssues([]);
      toast('File deleted', 'success');
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Delete failed', 'error');
    }
  };

  if (!selectedId || !selectedProject) {
    return (
      <div className="panel flex flex-col items-center justify-center gap-3 p-14 text-center">
        <FolderOpen size={32} className="text-slate-600" />
        <h2 className="text-lg font-semibold text-white">No project selected</h2>
        <p className="max-w-md text-sm text-slate-500">Create a project or select one from the sidebar to open the editor.</p>
        <button className="btn-primary mt-2" onClick={() => window.dispatchEvent(new Event('codedoctor:new-project'))}>New project</button>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="grid gap-4 xl:grid-cols-[225px_minmax(0,1fr)_340px]">
        <aside className="panel max-h-[72vh] overflow-auto">
          <div className="flex items-center justify-between border-b border-white/5 px-3 py-2.5">
            <span className="text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-500">Files</span>
            <div className="flex gap-1">
              <button className="icon-btn h-7 w-7" onClick={() => setNewFileOpen(true)} title="New file"><FilePlus2 size={14} /></button>
              <button className="icon-btn h-7 w-7" onClick={() => reloadTree()} title="Refresh tree"><RefreshCw size={14} /></button>
            </div>
          </div>
          <FileTree tree={tree} activePath={activePath} onOpen={loadFile} />
        </aside>

        <div className="min-w-0 space-y-4">
          <div className="panel overflow-hidden">
            <div className="flex flex-wrap items-center gap-2 border-b border-white/5 px-3 py-2">
              <div className="flex min-w-0 items-center gap-2">
                <span className="truncate font-mono text-xs text-slate-300">{activePath || 'No file selected'}</span>
                {dirty && <span className="h-1.5 w-1.5 rounded-full bg-amber-300" title="Unsaved changes" />}
              </div>
              <div className="ml-auto flex items-center gap-1.5">
                <button className="btn-ghost h-8 px-2.5 text-[11px]" onClick={scanFile} disabled={!activePath || scanning}>
                  <Bug size={13} /> Scan file
                </button>
                <button className="btn-ghost h-8 px-2.5 text-[11px]" onClick={scanProject} disabled={scanning}>
                  <Play size={13} /> Scan all
                </button>
                <button className="btn-primary h-8 px-2.5 text-[11px]" onClick={save} disabled={!dirty || saving}>
                  <Save size={13} /> {saving ? 'Saving…' : 'Save'}
                </button>
                {activePath && (
                  <button className="icon-btn h-8 w-8 text-rose-300/80 hover:text-rose-300" onClick={deleteFile} title="Delete file"><Trash2 size={14} /></button>
                )}
              </div>
            </div>
            <div className="h-[56vh] min-h-[420px] bg-ink-950">
              {activePath ? (
                <Editor
                  path={activePath}
                  language={languageToMonaco(language)}
                  value={content}
                  onChange={(value) => setContent(value || '')}
                  theme="codedoctor-dark"
                  loading={<div className="flex h-full items-center justify-center text-sm text-slate-500">Loading editor…</div>}
                  options={{
                    minimap: { enabled: false },
                    fontSize: 13,
                    fontFamily: 'JetBrains Mono, ui-monospace, SFMono-Regular, monospace',
                    lineNumbers: 'on',
                    wordWrap: 'on',
                    automaticLayout: true,
                    scrollBeyondLastLine: false,
                    renderLineHighlight: 'all',
                    padding: { top: 12, bottom: 12 },
                    smoothScrolling: true,
                    cursorBlinking: 'smooth',
                  }}
                />
              ) : (
                <div className="flex h-full flex-col items-center justify-center gap-2 text-sm text-slate-600">
                  {loading ? 'Loading file…' : 'Select a file from the tree'}
                </div>
              )}
            </div>
          </div>
          <Terminal text={terminal || scanText} title="scan & save log" height="h-32" placeholder="Save a file or run a scan to see output." />
        </div>

        <aside className="space-y-4">
          <div className="panel p-4">
            <div className="mb-3 flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-200"><Bot size={16} className="text-brand-400" /> AI assistant</div>
              <span className="badge border-white/10 bg-white/5 text-slate-500">{issues.length} issues</span>
            </div>
            <p className="text-[11px] leading-5 text-slate-500">
              Scan the editor buffer or the whole project. Every correction shows a diff and is re-analyzed before applying.
            </p>
            <div className="mt-3 grid grid-cols-2 gap-2">
              <button className="btn-ghost text-[11px]" onClick={scanFile} disabled={!activePath || scanning}><Bug size={13} /> Find bugs</button>
              <button className="btn-ghost text-[11px]" onClick={scanProject} disabled={scanning}><Sparkles size={13} /> Project scan</button>
            </div>
            {scanText && <div className="mt-3 rounded-lg border border-white/5 bg-ink-950/60 p-2.5 text-[11px] text-slate-400">{scanText}</div>}
          </div>

          <div className="panel flex max-h-[54vh] flex-col overflow-hidden">
            <div className="border-b border-white/5 px-4 py-2.5 text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-500">
              Issues in {activePath ? activePath.split('/').pop() : 'file'}
            </div>
            <div className="flex-1 space-y-2 overflow-y-auto p-2.5">
              {issues.length === 0 && (
                <div className="p-4 text-center text-xs text-slate-600">No issues loaded. Run a scan to analyze the current buffer.</div>
              )}
              {issues.map((issue) => (
                <div key={issue.id || `${issue.rule}-${issue.line}-${issue.column}`} className="rounded-xl border border-white/5 bg-ink-950/50 p-3">
                  <div className="flex items-start gap-2">
                    <span className={`mt-1 h-1.5 w-1.5 shrink-0 rounded-full ${severityStyle[issue.severity].dot}`} />
                    <div className="min-w-0 flex-1">
                      <div className="text-[12px] font-medium leading-5 text-slate-200">{issue.title}</div>
                      <div className="mt-0.5 font-mono text-[10px] text-slate-500">{issue.file_path}:{issue.line}:{issue.column} · {issue.rule}</div>
                    </div>
                    {issue.status === 'fixed' && <Check size={13} className="text-emerald-400" />}
                  </div>
                  <p className="mt-2 line-clamp-3 text-[11px] leading-5 text-slate-500">{issue.explanation}</p>
                  <div className="mt-2 flex gap-1.5">
                    {Boolean(issue.autofixable) && issue.id && (
                      <button className="btn-ghost h-7 px-2 text-[10px]" onClick={() => setFixTarget({ issue, mode: 'deterministic' })}>Auto fix</button>
                    )}
                    {issue.id && (
                      <button className="btn-primary h-7 px-2 text-[10px]" onClick={() => setFixTarget({ issue, mode: 'ai' })}>
                        <Sparkles size={11} /> AI fix
                      </button>
                    )}
                    <button className="btn-ghost h-7 px-2 text-[10px]" onClick={() => loadFile(issue.file_path)}>Open</button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </aside>
      </div>

      {fixTarget && (
        <FixModal
          issue={fixTarget.issue}
          initialMode={fixTarget.mode}
          onClose={() => setFixTarget(null)}
          onApplied={() => { if (activePath) loadFile(activePath); }}
        />
      )}

      {newFileOpen && (
        <Modal title="Create file" subtitle="Use a relative path such as src/index.ts." onClose={() => setNewFileOpen(false)}>
          <label className="label">File path</label>
          <input className="input font-mono" value={newFileName} onChange={(event) => setNewFileName(event.target.value)} autoFocus />
          <div className="mt-4 flex justify-end gap-2">
            <button className="btn-ghost" onClick={() => setNewFileOpen(false)}>Cancel</button>
            <button className="btn-primary" onClick={createFile}>Create</button>
          </div>
        </Modal>
      )}
    </div>
  );
}
