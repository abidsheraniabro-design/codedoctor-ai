import { useEffect, useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import {
  Activity, AlertTriangle, Bug, CheckCircle2, Code2, Github, History, LayoutDashboard,
  Menu, Package, Plus, Repeat2, Settings, Smartphone, Sparkles, Wand2, X,
} from 'lucide-react';
import { useApp } from '../state';
import { NewProjectModal } from './NewProjectModal';
import { kindLabel } from '../lib/format';

const NAV = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/editor', label: 'Code Editor', icon: Code2 },
  { to: '/scanner', label: 'Bug Scanner', icon: Bug },
  { to: '/fixer', label: 'AI Fixer', icon: Wand2 },
  { to: '/converter', label: 'Code Converter', icon: Repeat2 },
  { to: '/preview', label: 'Mobile Preview', icon: Smartphone },
  { to: '/builder', label: 'APK Builder', icon: Package },
  { to: '/history', label: 'Project History', icon: History },
  { to: '/settings', label: 'Settings', icon: Settings },
];

const TITLES: Record<string, string> = {
  '/': 'Developer dashboard',
  '/editor': 'Code editor',
  '/scanner': 'Bug scanner',
  '/fixer': 'AI fixer',
  '/converter': 'Universal converter',
  '/preview': 'Mobile preview',
  '/builder': 'APK builder',
  '/history': 'Project history',
  '/settings': 'Settings',
};

export function Layout() {
  const { projects, selectedId, selectProject, meta, toasts, dismissToast } = useApp();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [newProjectOpen, setNewProjectOpen] = useState(false);
  const location = useLocation();
  const selected = projects.find((project) => project.id === selectedId);

  useEffect(() => {
    const handler = () => setNewProjectOpen(true);
    window.addEventListener('codedoctor:new-project', handler);
    return () => window.removeEventListener('codedoctor:new-project', handler);
  }, []);

  useEffect(() => { setSidebarOpen(false); }, [location.pathname]);

  return (
    <div className="min-h-screen bg-ink-950 text-slate-200">
      <div className="pointer-events-none fixed inset-0 bg-[radial-gradient(ellipse_at_top,rgba(20,201,173,0.08),transparent_55%)]" />
      {sidebarOpen && (
        <div className="fixed inset-0 z-30 bg-ink-950/70 backdrop-blur-sm lg:hidden" onClick={() => setSidebarOpen(false)} />
      )}
      <aside className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-white/5 bg-ink-900/95 backdrop-blur-xl transition-transform lg:translate-x-0 ${sidebarOpen ? 'translate-x-0' : '-translate-x-full'}`}>
        <div className="flex items-center gap-3 px-5 py-5">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-brand-400 to-accent shadow-glow">
            <Activity size={20} className="text-ink-950" strokeWidth={2.6} />
          </div>
          <div className="min-w-0">
            <div className="truncate text-[15px] font-bold tracking-tight text-white">CodeDoctor <span className="text-brand-400">AI</span></div>
            <div className="text-[10px] uppercase tracking-[0.22em] text-slate-500">Universal dev platform</div>
          </div>
          <button className="ml-auto icon-btn lg:hidden" onClick={() => setSidebarOpen(false)} aria-label="Close menu"><X size={16} /></button>
        </div>

        <div className="px-3">
          <label className="mb-1 block px-2 text-[10px] font-semibold uppercase tracking-[0.2em] text-slate-500">Active project</label>
          <div className="flex gap-2">
            <select
              className="input h-9 min-w-0 flex-1 px-2.5 text-xs"
              value={selectedId}
              onChange={(event) => selectProject(event.target.value)}
            >
              {projects.length === 0 && <option value="">No projects</option>}
              {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
            </select>
            <button className="icon-btn shrink-0" title="New project" onClick={() => setNewProjectOpen(true)}><Plus size={16} /></button>
          </div>
          {selected && (
            <div className="mt-2 flex items-center gap-2 px-1 text-[11px] text-slate-500">
              <span className="truncate">{kindLabel(selected.kind)}</span>
              <span className="h-1 w-1 rounded-full bg-slate-600" />
              <span className="truncate font-mono">{selected.primary_language}</span>
            </div>
          )}
        </div>

        <nav className="mt-5 flex-1 space-y-1 overflow-y-auto px-3 pb-4">
          {NAV.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              className={({ isActive }) => `nav-link ${isActive ? 'nav-link-active' : ''}`}
            >
              <Icon size={17} />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="space-y-2 border-t border-white/5 px-4 py-4 text-[11px]">
          <div className="flex items-center gap-2 text-slate-400">
            <span className={`h-1.5 w-1.5 rounded-full ${meta?.toolchain.android_ready ? 'bg-emerald-400' : 'bg-amber-400'}`} />
            Android toolchain {meta?.toolchain.android_ready ? 'ready' : 'unavailable'}
          </div>
          <div className="flex items-center gap-2 text-slate-400">
            <span className={`h-1.5 w-1.5 rounded-full ${meta?.ai_configured ? 'bg-emerald-400' : 'bg-slate-500'}`} />
            AI provider {meta?.ai_configured ? 'connected' : 'not configured'}
          </div>
          <a href="https://github.com/abidsheraniabro-design/codedoctor-ai" target="_blank" rel="noreferrer" className="flex items-center gap-2 pt-1 text-slate-500 hover:text-slate-300">
            <Github size={13} /> Open source · MIT
          </a>
        </div>
      </aside>

      <div className="lg:pl-64">
        <header className="sticky top-0 z-20 border-b border-white/5 bg-ink-950/80 backdrop-blur-xl">
          <div className="flex h-16 items-center gap-3 px-4 sm:px-6">
            <button className="icon-btn lg:hidden" onClick={() => setSidebarOpen(true)} aria-label="Open menu"><Menu size={18} /></button>
            <div className="min-w-0">
              <h1 className="truncate text-[15px] font-semibold text-white">{TITLES[location.pathname] || 'CodeDoctor AI'}</h1>
              <p className="hidden text-[11px] text-slate-500 sm:block">
                {selected ? `${selected.name} · ${selected.files?.length || selected.file_count || 0} files` : 'Create a project to begin'}
              </p>
            </div>
            <div className="ml-auto flex items-center gap-2">
              <div className={`hidden items-center gap-1.5 rounded-full border px-3 py-1 text-[11px] sm:flex ${
                meta?.ai_configured ? 'border-emerald-500/20 bg-emerald-500/10 text-emerald-300' : 'border-white/10 bg-white/5 text-slate-400'
              }`}>
                <Sparkles size={12} /> {meta?.ai_configured ? 'AI ready' : 'AI optional'}
              </div>
              <button className="btn-primary h-9 px-3 text-xs" onClick={() => setNewProjectOpen(true)}>
                <Plus size={15} /> <span className="hidden sm:inline">New project</span>
              </button>
            </div>
          </div>
        </header>
        <main className="relative mx-auto w-full max-w-[1600px] p-4 sm:p-6">
          <Outlet />
        </main>
      </div>

      {newProjectOpen && <NewProjectModal onClose={() => setNewProjectOpen(false)} />}

      <div className="fixed bottom-4 right-4 z-[60] flex w-[min(92vw,380px)] flex-col gap-2">
        {toasts.map((toast) => (
          <button
            key={toast.id}
            onClick={() => dismissToast(toast.id)}
            className={`toast ${toast.kind === 'error' ? 'toast-error' : toast.kind === 'success' ? 'toast-success' : ''}`}
          >
            {toast.kind === 'error' ? <AlertTriangle size={16} /> : toast.kind === 'success' ? <CheckCircle2 size={16} /> : <Sparkles size={16} />}
            <span className="text-left text-[13px]">{toast.message}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
