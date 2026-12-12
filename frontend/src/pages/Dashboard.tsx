import { useNavigate } from 'react-router-dom';
import {
  ArrowRight, Bug, CheckCircle2, Code2, FolderPlus, Package, Plus, Repeat2,
  ShieldCheck, Smartphone, Sparkles, Wand2,
} from 'lucide-react';
import { useApp } from '../state';
import { kindLabel, severityOrder, severityStyle, timeAgo } from '../lib/format';

function Stat({ label, value, icon: Icon, accent }: { label: string; value: number | string; icon: typeof Bug; accent: string }) {
  return (
    <div className="stat-card">
      <div className="flex items-start justify-between">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-500">{label}</div>
          <div className="mt-2 text-3xl font-bold tracking-tight text-white">{value}</div>
        </div>
        <div className={`flex h-9 w-9 items-center justify-center rounded-xl ${accent}`}><Icon size={17} /></div>
      </div>
    </div>
  );
}

export function Dashboard() {
  const { stats, meta, projects, selectProject, loading } = useApp();
  const navigate = useNavigate();

  const openProject = (id: string, path: string) => {
    selectProject(id);
    navigate(path);
  };
  const newProject = () => window.dispatchEvent(new Event('codedoctor:new-project'));

  return (
    <div className="space-y-6">
      <section className="panel relative overflow-hidden p-6 sm:p-8">
        <div className="absolute right-0 top-0 h-64 w-64 rounded-full bg-brand-500/10 blur-3xl" />
        <div className="relative flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between">
          <div className="max-w-2xl">
            <div className="mb-3 inline-flex items-center gap-2 rounded-full border border-brand-500/20 bg-brand-500/10 px-3 py-1 text-[11px] font-medium text-brand-300">
              <Sparkles size={12} /> AI-assisted engineering workspace
            </div>
            <h2 className="text-balance text-2xl font-bold tracking-tight text-white sm:text-3xl">
              Find bugs, fix them, convert code, preview it on mobile, and build a real APK.
            </h2>
            <p className="mt-3 max-w-xl text-sm leading-6 text-slate-400">
              Every scan runs real parsers and compiler diagnostics. Every fix is re-analyzed before it is reported as verified.
              APK builds run a real Gradle toolchain — no placeholder downloads.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button className="btn-primary" onClick={newProject}><Plus size={16} /> New project</button>
            <button className="btn-ghost" onClick={() => navigate('/converter')}><Repeat2 size={16} /> Convert code</button>
          </div>
        </div>
      </section>

      <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <Stat label="Projects" value={loading ? '—' : stats?.projects ?? 0} icon={Code2} accent="bg-sky-500/10 text-sky-300" />
        <Stat label="Bugs detected" value={loading ? '—' : stats?.bugs_detected ?? 0} icon={Bug} accent="bg-rose-500/10 text-rose-300" />
        <Stat label="Bugs fixed" value={loading ? '—' : stats?.bugs_fixed ?? 0} icon={CheckCircle2} accent="bg-emerald-500/10 text-emerald-300" />
        <Stat label="Successful builds" value={loading ? '—' : stats?.successful_builds ?? 0} icon={Package} accent="bg-amber-500/10 text-amber-300" />
        <Stat label="Conversions" value={loading ? '—' : stats?.conversions ?? 0} icon={Repeat2} accent="bg-violet-500/10 text-violet-300" />
      </section>

      <div className="grid gap-5 xl:grid-cols-[1.5fr_1fr]">
        <section className="panel overflow-hidden">
          <div className="flex items-center justify-between border-b border-white/5 px-5 py-4">
            <h3 className="card-title">Recent projects</h3>
            <button className="text-xs text-brand-300 hover:text-brand-200" onClick={() => navigate('/editor')}>Open editor <ArrowRight size={13} className="inline" /></button>
          </div>
          {projects.length === 0 ? (
            <div className="flex flex-col items-center justify-center gap-3 px-6 py-14 text-center">
              <FolderPlus size={30} className="text-slate-600" />
              <div className="text-sm text-slate-300">No projects yet</div>
              <p className="max-w-sm text-xs text-slate-500">Paste a file, upload a ZIP archive, or start from a blank project.</p>
              <button className="btn-primary mt-2 text-xs" onClick={newProject}><Plus size={14} /> Create your first project</button>
            </div>
          ) : (
            <div className="divide-y divide-white/5">
              {projects.slice(0, 7).map((project) => (
                <button key={project.id} onClick={() => openProject(project.id, '/editor')} className="flex w-full items-center gap-4 px-5 py-3.5 text-left transition hover:bg-white/[0.03]">
                  <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-white/5 bg-ink-950 text-brand-300">
                    <Code2 size={16} />
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-sm font-medium text-slate-200">{project.name}</div>
                    <div className="mt-0.5 text-[11px] text-slate-500">
                      {kindLabel(project.kind)} · {project.file_count ?? project.files?.length ?? 0} files · {timeAgo(project.updated_at)}
                    </div>
                  </div>
                  {(project.open_issues ?? 0) > 0 && (
                    <span className="badge border-rose-500/20 bg-rose-500/10 text-rose-300">{project.open_issues} issues</span>
                  )}
                  <ArrowRight size={15} className="text-slate-600" />
                </button>
              ))}
            </div>
          )}
        </section>

        <div className="space-y-5">
          <section className="panel p-5">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="card-title">Severity breakdown</h3>
              <ShieldCheck size={16} className="text-slate-500" />
            </div>
            <div className="space-y-3">
              {severityOrder.map((severity) => {
                const value = stats?.severity?.[severity] ?? 0;
                const total = severityOrder.reduce((sum, key) => sum + (stats?.severity?.[key] ?? 0), 0) || 1;
                return (
                  <div key={severity}>
                    <div className="mb-1 flex items-center justify-between text-[11px]">
                      <span className={severityStyle[severity].text}>{severityStyle[severity].label}</span>
                      <span className="font-mono text-slate-500">{value}</span>
                    </div>
                    <div className="h-1.5 overflow-hidden rounded-full bg-white/5">
                      <div className={`h-full rounded-full ${severityStyle[severity].dot}`} style={{ width: `${Math.max(2, (value / total) * 100)}%` }} />
                    </div>
                  </div>
                );
              })}
            </div>
          </section>

          <section className="panel p-5">
            <h3 className="card-title mb-3">Environment</h3>
            <div className="space-y-2 text-xs text-slate-400">
              <div className="flex items-center justify-between">
                <span>Android toolchain</span>
                <span className={meta?.toolchain.android_ready ? 'text-emerald-300' : 'text-amber-300'}>
                  {meta?.toolchain.android_ready ? 'Ready' : 'Not installed'}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span>AI provider</span>
                <span className={meta?.ai_configured ? 'text-emerald-300' : 'text-slate-500'}>
                  {meta?.ai_configured ? 'Configured' : 'Optional'}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span>Languages detected</span>
                <span className="font-mono text-slate-300">{meta?.languages.length ?? '—'}</span>
              </div>
              <div className="flex items-center justify-between">
                <span>Build timeout</span>
                <span className="font-mono text-slate-300">{meta ? `${Math.round(meta.limits.build_timeout / 60)} min` : '—'}</span>
              </div>
            </div>
          </section>
        </div>
      </div>

      <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {[
          { icon: Code2, title: 'Code editor', text: 'Monaco editor with project tree, save and restore points.', action: () => navigate('/editor') },
          { icon: Wand2, title: 'AI fixer', text: 'Request a targeted correction and review the diff.', action: () => navigate('/fixer') },
          { icon: Smartphone, title: 'Mobile preview', text: 'Render the real web build in Android and iPhone frames.', action: () => navigate('/preview') },
          { icon: Package, title: 'Build APK', text: 'Validate the project and run a real Gradle build.', action: () => navigate('/builder') },
        ].map(({ icon: Icon, title, text, action }) => (
          <button key={title} onClick={action} className="panel group p-5 text-left transition hover:border-brand-500/25 hover:bg-ink-800/80">
            <Icon size={18} className="mb-3 text-brand-400" />
            <div className="text-sm font-semibold text-slate-200">{title}</div>
            <p className="mt-1 text-xs leading-5 text-slate-500">{text}</p>
          </button>
        ))}
      </section>
    </div>
  );
}
