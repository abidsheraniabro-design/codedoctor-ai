export class ApiError extends Error {
  status: number;
  code: string;
  payload: unknown;
  constructor(message: string, status: number, code = 'request_failed', payload: unknown = null) {
    super(message);
    this.status = status;
    this.code = code;
    this.payload = payload;
  }
}

const API_BASE = (import.meta.env.VITE_API_URL as string | undefined) || '';

export function getToken(): string {
  return localStorage.getItem('codedoctor_api_token') || '';
}

export function setToken(token: string): void {
  if (token) localStorage.setItem('codedoctor_api_token', token);
  else localStorage.removeItem('codedoctor_api_token');
}

async function parseError(response: Response): Promise<ApiError> {
  let payload: unknown = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }
  const detail = (payload as { detail?: unknown } | null)?.detail;
  if (typeof detail === 'string') {
    return new ApiError(detail, response.status, 'http_error', payload);
  }
  if (detail && typeof detail === 'object') {
    const data = detail as { message?: string; code?: string };
    return new ApiError(data.message || `Request failed (${response.status})`, response.status, data.code || 'http_error', detail);
  }
  return new ApiError(`Request failed (${response.status})`, response.status, 'http_error', payload);
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers || {});
  const token = getToken();
  if (token) headers.set('Authorization', `Bearer ${token}`);
  if (init.body && !(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  const response = await fetch(API_BASE + path, { ...init, headers });
  if (!response.ok) throw await parseError(response);
  if (response.status === 204) return undefined as T;
  const contentType = response.headers.get('content-type') || '';
  if (contentType.includes('application/json')) return (await response.json()) as T;
  return (await response.text()) as unknown as T;
}

export const api = {
  meta: () => request<import('./types').Meta>('/api/meta'),
  stats: () => request<import('./types').Stats>('/api/stats'),
  projects: () => request<{ projects: import('./types').Project[] }>('/api/projects'),
  project: (id: string) => request<import('./types').Project>(`/api/projects/${id}`),
  createProject: (body: { name: string; description?: string; files?: Array<{ path: string; content: string }> }) =>
    request<import('./types').Project>('/api/projects', { method: 'POST', body: JSON.stringify(body) }),
  deleteProject: (id: string) => request(`/api/projects/${id}`, { method: 'DELETE' }),
  importProject: (name: string, file: File) => {
    const form = new FormData();
    form.append('name', name);
    form.append('file', file);
    return request<import('./types').Project>('/api/projects/import', { method: 'POST', body: form });
  },
  file: (id: string, path: string) =>
    request<{ path: string; content: string; language: string }>(`/api/projects/${id}/file/${encode(path)}`),
  saveFile: (id: string, path: string, content: string) =>
    request<{ path: string; language: string; size: number }>(`/api/projects/${id}/file/${encode(path)}`, {
      method: 'PUT',
      body: JSON.stringify({ content }),
    }),
  createFile: (id: string, path: string, content = '') =>
    request(`/api/projects/${id}/files`, { method: 'POST', body: JSON.stringify({ path, content }) }),
  deleteFile: (id: string, path: string) =>
    request(`/api/projects/${id}/file/${encode(path)}`, { method: 'DELETE' }),
  scan: (id: string) => request<import('./types').ScanResult>(`/api/projects/${id}/scan`, { method: 'POST' }),
  scanInline: (filename: string, content: string) =>
    request<import('./types').ScanResult>('/api/scan/inline', {
      method: 'POST',
      body: JSON.stringify({ filename, content }),
    }),
  issues: (id: string) => request<import('./types').ScanResult>(`/api/projects/${id}/issues`),
  fixIssue: (issueId: number, mode: 'deterministic' | 'ai', instruction = '') =>
    request<import('./types').FixResult>(`/api/issues/${issueId}/fix`, {
      method: 'POST',
      body: JSON.stringify({ mode, instruction }),
    }),
  acceptFix: (issueId: number, fixedCode?: string) =>
    request<{ applied: boolean; diff: string; verification: import('./types').Verification }>(`/api/issues/${issueId}/accept`, {
      method: 'POST',
      body: JSON.stringify({ fixed_code: fixedCode }),
    }),
  autofixPreview: (id: string) =>
    request<{ files: import('./types').DiffFile[]; file_count: number }>(`/api/projects/${id}/autofix/preview`, { method: 'POST' }),
  autofixApply: (id: string, files: import('./types').DiffFile[]) =>
    request<{ applied: Array<{ path: string; remaining_issues: number }>; count: number }>(
      `/api/projects/${id}/autofix/apply`,
      { method: 'POST', body: JSON.stringify({ files }) },
    ),
  matrix: () =>
    request<{ pairs: Array<{ source: string; target: string; mode: string; lossy: boolean }>; targets: string[] }>(
      '/api/conversions/matrix',
    ),
  convert: (body: { filename: string; code: string; target: string; project_id?: string }) =>
    request<import('./types').ConversionResult>('/api/convert', { method: 'POST', body: JSON.stringify(body) }),
  aiFix: (body: { filename: string; code: string; instruction?: string; issues?: unknown[] }) =>
    request<{ fixed_code: string; diff: string; summary: string; verification: import('./types').Verification; remaining_risks: string[] }>(
      '/api/ai/fix',
      { method: 'POST', body: JSON.stringify(body) },
    ),
  aiSettings: () => request<import('./types').AISettings>('/api/settings/ai'),
  saveAISettings: (body: { provider: string; base_url: string; model: string; api_key?: string | null }) =>
    request<import('./types').AISettings>('/api/settings/ai', { method: 'POST', body: JSON.stringify(body) }),
  deleteAISettings: () => request('/api/settings/ai', { method: 'DELETE' }),
  testAI: () => request<{ ok: boolean; latency_ms: number; models: string[] }>('/api/settings/ai/test', { method: 'POST' }),
  preview: (id: string, theme: string) =>
    request<import('./types').PreviewResult>(`/api/projects/${id}/preview?theme=${theme}`),
  toolchain: () => request<import('./types').Toolchain>('/api/builds/toolchain'),
  builds: (id: string) => request<{ builds: import('./types').Build[] }>(`/api/projects/${id}/builds`),
  startBuild: (id: string, buildType: string, release: boolean) =>
    request<import('./types').Build>(`/api/projects/${id}/builds`, {
      method: 'POST',
      body: JSON.stringify({ build_type: buildType, release }),
    }),
  build: (buildId: string) => request<import('./types').Build>(`/api/builds/${buildId}`),
  buildLogs: (buildId: string) => request<{ logs: string }>(`/api/builds/${buildId}/logs`),
  versions: (id: string) => request<{ versions: import('./types').Version[] }>(`/api/projects/${id}/versions`),
  restore: (id: string, versionId: number) =>
    request(`/api/projects/${id}/versions/${versionId}/restore`, { method: 'POST' }),
  history: (id?: string) =>
    request<import('./types').History>(`/api/history${id ? `?project_id=${id}` : ''}`),
  screenshots: (id: string) =>
    request<{ screenshots: Array<{ id: number; label: string; url: string; created_at: string }> }>(
      `/api/projects/${id}/screenshots`,
    ),
  uploadScreenshot: (id: string, blob: Blob, label: string) => {
    const form = new FormData();
    form.append('file', blob, 'screenshot.png');
    form.append('label', label);
    return request<{ id: number; url: string }>(`/api/projects/${id}/screenshots`, { method: 'POST', body: form });
  },
  downloadUrl: (path: string) => {
    const token = getToken();
    if (!token) return API_BASE + path;
    const separator = path.includes('?') ? '&' : '?';
    return `${API_BASE}${path}${separator}access_token=${encodeURIComponent(token)}`;
  },
};

function encode(path: string): string {
  return path.split('/').map(encodeURIComponent).join('/');
}
