export type Severity = 'critical' | 'high' | 'medium' | 'low';

export interface ProjectFile {
  path: string;
  language: string;
  size: number;
  updated_at?: string;
}

export interface TreeNode {
  name: string;
  path: string;
  type: 'file' | 'folder';
  size?: number;
  children?: TreeNode[];
}

export interface Project {
  id: string;
  name: string;
  description: string;
  kind: string;
  primary_language: string;
  created_at: string;
  updated_at: string;
  files: ProjectFile[];
  file_count?: number;
  open_issues?: number;
  tree?: TreeNode;
}

export interface Issue {
  id: number;
  project_id: string;
  scan_id: string;
  file_path: string;
  rule: string;
  title: string;
  severity: Severity;
  line: number;
  column: number;
  explanation: string;
  suggestion: string;
  fixed_code: string | null;
  autofixable: number;
  status: string;
  created_at: string;
}

export interface ScanResult {
  scan_id?: string;
  total: number;
  counts: Record<Severity, number>;
  issues: Issue[];
  scanned_files?: number;
  skipped_files?: number;
}

export interface Stats {
  projects: number;
  scans: number;
  bugs_detected: number;
  bugs_fixed: number;
  successful_builds: number;
  conversions: number;
  severity: Partial<Record<Severity, number>>;
  recent_projects: Array<Pick<Project, 'id' | 'name' | 'kind' | 'primary_language' | 'updated_at'>>;
}

export interface Verification {
  verified: boolean;
  rule_resolved?: boolean;
  remaining_issues: number;
  blocking_issues?: Issue[];
  critical_issues?: Issue[];
  errors?: string[];
  checked_by?: string;
}

export interface FixResult {
  issue: Issue;
  fixed_code: string;
  diff: string;
  verification: Verification;
  summary: string;
  remaining_risks: string[];
  changed: boolean;
}

export interface Build {
  id: string;
  project_id: string;
  build_type: string;
  status: 'queued' | 'running' | 'success' | 'failed';
  progress: number;
  logs?: string;
  artifact_path?: string;
  artifact_name?: string;
  apk_size?: number;
  error?: string;
  created_at: string;
  finished_at?: string;
  download_url?: string;
}

export interface Toolchain {
  java: string;
  java_version: string;
  gradle: string;
  flutter: string;
  node: string;
  android_home: string;
  platforms: string[];
  build_tools: string[];
  android_ready: boolean;
  web_ready: boolean;
  release_signing_configured: boolean;
  notes: string[];
  build_types?: Array<{ id: string; name: string; needs: string }>;
}

export interface Meta {
  name: string;
  version: string;
  languages: Array<{ id: string; name: string; mode: string }>;
  build_types: Array<{ id: string; name: string; needs: string }>;
  toolchain: Toolchain;
  ai_configured: boolean;
  limits: { upload_mb: number; project_mb: number; build_timeout: number };
}

export interface AISettings {
  provider: string;
  base_url: string;
  model: string;
  has_key: boolean;
  masked_key: string;
  configured: boolean;
  presets: Record<string, { label: string; base_url: string; model: string; requires_key: string }>;
}

export interface ConversionResult {
  id?: number;
  source_language: string;
  source_name: string;
  target_language: string;
  filename: string;
  code: string;
  notes: string;
  limitations: string[];
  unsupported?: string[];
  verified: boolean;
  verification?: Verification;
  mode: string;
}

export interface PreviewResult {
  html: string;
  entry: string;
  root: string;
  kind: string;
  warnings: string[];
  theme: string;
}

export interface Version {
  id: number;
  project_id: string;
  label: string;
  kind: string;
  created_at: string;
}

export interface History {
  versions: Version[];
  builds: Build[];
  conversions: Array<Record<string, unknown>>;
  screenshots: Array<{ id: number; label: string; created_at: string; url: string }>;
}

export interface DiffFile {
  path: string;
  original: string;
  proposed: string;
  diff: string;
  rules: string[];
  issue_ids: number[];
  skipped: Array<{ id: number; rule: string; reason: string }>;
}
