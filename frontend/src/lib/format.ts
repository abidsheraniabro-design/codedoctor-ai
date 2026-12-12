import type { Severity } from '../types';

export const severityOrder: Severity[] = ['critical', 'high', 'medium', 'low'];

export const severityStyle: Record<Severity, { badge: string; dot: string; text: string; label: string }> = {
  critical: { badge: 'bg-rose-500/15 text-rose-300 border-rose-500/30', dot: 'bg-rose-400', text: 'text-rose-300', label: 'Critical' },
  high: { badge: 'bg-orange-500/15 text-orange-300 border-orange-500/30', dot: 'bg-orange-400', text: 'text-orange-300', label: 'High' },
  medium: { badge: 'bg-amber-500/15 text-amber-200 border-amber-500/30', dot: 'bg-amber-300', text: 'text-amber-200', label: 'Medium' },
  low: { badge: 'bg-sky-500/15 text-sky-300 border-sky-500/30', dot: 'bg-sky-400', text: 'text-sky-300', label: 'Low' },
};

export function formatBytes(bytes?: number | null): string {
  if (!bytes || bytes < 0) return '—';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function timeAgo(value?: string | null): string {
  if (!value) return '—';
  const date = new Date(value.includes('T') ? value : value.replace(' ', 'T') + 'Z');
  if (Number.isNaN(date.getTime())) return value;
  const seconds = Math.max(0, Math.floor((Date.now() - date.getTime()) / 1000));
  if (seconds < 60) return `${seconds}s ago`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ago`;
  return `${Math.floor(seconds / 86400)}d ago`;
}

export function languageToMonaco(language: string): string {
  const map: Record<string, string> = {
    c: 'c', cpp: 'cpp', csharp: 'csharp', python: 'python', java: 'java',
    javascript: 'javascript', typescript: 'typescript', php: 'php', dart: 'dart',
    kotlin: 'kotlin', swift: 'swift', go: 'go', rust: 'rust', ruby: 'ruby',
    sql: 'sql', shell: 'shell', lua: 'lua', r: 'r', scala: 'scala', perl: 'perl',
    html: 'html', vue: 'html', svelte: 'html', xml: 'xml', css: 'css', scss: 'scss',
    less: 'less', json: 'json', yaml: 'yaml', toml: 'ini', markdown: 'markdown',
    csv: 'plaintext', ini: 'ini', text: 'plaintext', gradle: 'groovy',
    objectivec: 'objective-c', dockerfile: 'dockerfile', envexample: 'ini',
    gitignore: 'plaintext', makefile: 'plaintext', react: 'javascript', flutter: 'dart',
  };
  return map[language] || 'plaintext';
}

export function fileName(path: string): string {
  return path.split('/').pop() || path;
}

export function kindLabel(kind: string): string {
  const map: Record<string, string> = {
    web: 'Web app', flutter: 'Flutter', 'react-native': 'React Native',
    'android-java': 'Android · Java', 'android-kotlin': 'Android · Kotlin',
    generic: 'Generic',
  };
  return map[kind] || kind;
}
