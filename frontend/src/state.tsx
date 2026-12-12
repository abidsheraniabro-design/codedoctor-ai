import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';
import { api } from './api';
import type { Meta, Project, Stats } from './types';

type ToastKind = 'success' | 'error' | 'info';
interface Toast {
  id: number;
  kind: ToastKind;
  message: string;
}

interface AppContextValue {
  projects: Project[];
  meta: Meta | null;
  stats: Stats | null;
  selectedId: string;
  selectedProject: Project | null;
  loading: boolean;
  toasts: Toast[];
  selectProject: (id: string) => void;
  refreshProjects: () => Promise<void>;
  refreshStats: () => Promise<void>;
  refreshAll: () => Promise<void>;
  toast: (message: string, kind?: ToastKind) => void;
  dismissToast: (id: number) => void;
}

const AppContext = createContext<AppContextValue | null>(null);

export function AppProvider({ children }: { children: ReactNode }) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [stats, setStats] = useState<Stats | null>(null);
  const [selectedId, setSelectedId] = useState(() => localStorage.getItem('codedoctor_project') || '');
  const [loading, setLoading] = useState(true);
  const [toasts, setToasts] = useState<Toast[]>([]);

  const toast = useCallback((message: string, kind: ToastKind = 'info') => {
    const id = Date.now() + Math.random();
    setToasts((current) => [...current, { id, kind, message }]);
    window.setTimeout(() => setToasts((current) => current.filter((item) => item.id !== id)), 5500);
  }, []);

  const refreshProjects = useCallback(async () => {
    const result = await api.projects();
    setProjects(result.projects);
    setSelectedId((current) => {
      if (current && result.projects.some((project) => project.id === current)) return current;
      return result.projects[0]?.id || '';
    });
  }, []);

  const refreshStats = useCallback(async () => {
    setStats(await api.stats());
  }, []);

  const refreshAll = useCallback(async () => {
    try {
      const [projectResult, statsResult] = await Promise.all([api.projects(), api.stats()]);
      setProjects(projectResult.projects);
      setStats(statsResult);
      setSelectedId((current) => {
        if (current && projectResult.projects.some((project) => project.id === current)) return current;
        const fallback = projectResult.projects[0]?.id || '';
        if (fallback) localStorage.setItem('codedoctor_project', fallback);
        return fallback;
      });
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Could not load projects', 'error');
    }
  }, [toast]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [metaResult] = await Promise.all([api.meta(), refreshAll()]);
        if (!cancelled) setMeta(metaResult);
      } catch (error) {
        if (!cancelled) toast(error instanceof Error ? error.message : 'Backend is not reachable', 'error');
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, [refreshAll, toast]);

  const selectProject = useCallback((id: string) => {
    setSelectedId(id);
    if (id) localStorage.setItem('codedoctor_project', id);
    else localStorage.removeItem('codedoctor_project');
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    // Keep full project data (files/tree) available to pages after selection changes.
    api.project(selectedId).then((project) => {
      setProjects((current) => current.map((item) => (item.id === project.id ? { ...item, ...project } : item)));
    }).catch(() => undefined);
  }, [selectedId]);

  const selectedProject = useMemo(
    () => projects.find((project) => project.id === selectedId) || null,
    [projects, selectedId],
  );

  const value = useMemo(() => ({
    projects, meta, stats, selectedId, selectedProject, loading, toasts,
    selectProject, refreshProjects, refreshStats, refreshAll, toast,
    dismissToast: (id: number) => setToasts((current) => current.filter((item) => item.id !== id)),
  }), [projects, meta, stats, selectedId, selectedProject, loading, toasts, selectProject, refreshProjects, refreshStats, refreshAll, toast]);

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useApp(): AppContextValue {
  const context = useContext(AppContext);
  if (!context) throw new Error('useApp must be used inside AppProvider');
  return context;
}
