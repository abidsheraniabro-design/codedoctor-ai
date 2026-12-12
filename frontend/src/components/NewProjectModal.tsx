import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { UploadCloud } from 'lucide-react';
import { api } from '../api';
import { useApp } from '../state';
import { Modal } from './Modal';

const STARTERS: Record<string, string> = {
  'main.py': 'def greet(name: str) -> str:\n    return f"Hello, {name}!"\n\n\nprint(greet("CodeDoctor"))\n',
  'index.html': '<!doctype html>\n<html lang="en">\n<head>\n  <meta name="viewport" content="width=device-width, initial-scale=1">\n  <title>My app</title>\n</head>\n<body>\n  <h1>Hello from CodeDoctor AI</h1>\n</body>\n</html>\n',
  'app.js': 'const message = "Hello from CodeDoctor AI";\nconsole.log(message);\n',
  'Main.java': 'public class Main {\n  public static void main(String[] args) {\n    System.out.println("Hello from CodeDoctor AI");\n  }\n}\n',
};

export function NewProjectModal({ onClose }: { onClose: () => void }) {
  const { refreshProjects, selectProject, toast } = useApp();
  const navigate = useNavigate();
  const [tab, setTab] = useState<'starter' | 'upload'>('starter');
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [filename, setFilename] = useState('main.py');
  const [code, setCode] = useState(STARTERS['main.py']);
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    if (!name.trim()) {
      toast('Project name is required', 'error');
      return;
    }
    setBusy(true);
    try {
      let project;
      if (tab === 'upload') {
        if (!file) throw new Error('Choose a ZIP archive first');
        project = await api.importProject(name.trim(), file);
      } else {
        const files = code.trim() ? [{ path: filename.trim() || 'main.txt', content: code }] : [];
        project = await api.createProject({ name: name.trim(), description: description.trim(), files });
      }
      await refreshProjects();
      selectProject(project.id);
      toast('Project created', 'success');
      onClose();
      navigate(project.kind === 'web' ? '/editor' : '/editor');
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Could not create project', 'error');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title="New project" subtitle="Paste a file, start a project, or upload an entire source archive." onClose={onClose}>
      <div className="mb-5 grid grid-cols-2 gap-2 rounded-xl bg-ink-950/70 p-1">
        <button className={`tab ${tab === 'starter' ? 'tab-active' : ''}`} onClick={() => setTab('starter')}>Starter file</button>
        <button className={`tab ${tab === 'upload' ? 'tab-active' : ''}`} onClick={() => setTab('upload')}>Upload ZIP</button>
      </div>
      <div className="space-y-4">
        <label className="block">
          <span className="label">Project name</span>
          <input className="input" value={name} onChange={(event) => setName(event.target.value)} placeholder="My mobile app" autoFocus />
        </label>
        <label className="block">
          <span className="label">Description (optional)</span>
          <input className="input" value={description} onChange={(event) => setDescription(event.target.value)} placeholder="What are you building?" />
        </label>
        {tab === 'starter' ? (
          <>
            <label className="block">
              <span className="label">File name</span>
              <input className="input font-mono" value={filename} onChange={(event) => {
                const value = event.target.value;
                setFilename(value);
                if (STARTERS[value]) setCode(STARTERS[value]);
              }} placeholder="main.py" />
            </label>
            <label className="block">
              <span className="label">Paste code</span>
              <textarea className="input h-48 resize-y font-mono text-xs" value={code} onChange={(event) => setCode(event.target.value)} spellCheck={false} />
            </label>
          </>
        ) : (
          <label className="block">
            <span className="label">Source archive (.zip)</span>
            <div className="flex cursor-pointer flex-col items-center justify-center gap-3 rounded-xl border border-dashed border-white/10 bg-ink-950/50 p-8 text-center hover:border-brand-500/40">
              <UploadCloud size={30} className="text-brand-400" />
              <div className="text-sm text-slate-300">{file ? file.name : 'Click to choose a ZIP archive'}</div>
              <div className="text-xs text-slate-500">Source projects, static builds, Flutter, Android or React Native</div>
              <input type="file" accept=".zip" className="hidden" onChange={(event) => setFile(event.target.files?.[0] || null)} />
            </div>
          </label>
        )}
        <div className="flex justify-end gap-3 pt-2">
          <button className="btn-ghost" onClick={onClose}>Cancel</button>
          <button className="btn-primary" onClick={submit} disabled={busy || !name.trim()}>
            {busy ? 'Creating…' : 'Create project'}
          </button>
        </div>
      </div>
    </Modal>
  );
}
