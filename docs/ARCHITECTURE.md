# Architecture

CodeDoctor AI is a two-tier application: a React single-page frontend and a FastAPI backend that owns projects, analysis, conversion, AI access, preview serving and APK builds.

```
┌──────────────────────────── Browser ────────────────────────────┐
│ React + Vite + Tailwind + Monaco                                │
│  Dashboard · Editor · Scanner · Fixer · Converter · Preview      │
│  Builder · History · Settings                                    │
│                                                                  │
│  iframe (same-origin) ── renders /api/projects/{id}/preview/html │
│  html2canvas ── captures the iframe document as PNG              │
└───────────────┬──────────────────────────────────────────────────┘
                │ JSON / multipart / WebSocket
┌───────────────▼──────────────────────────────────────────────────┐
│ FastAPI                                                          │
│  routers: system · projects · analysis · conversion · ai ·       │
│           preview · builds                                       │
│                                                                  │
│  analyzers/engine  ─ AST + compilers + patterns + secrets         │
│  converters        ─ deterministic parsers + validators          │
│  ai_provider       ─ OpenAI-compatible client + encryption       │
│  storage           ─ safe files, ZIP, snapshots                  │
│  apk_builder       ─ validation, wrapper generation, Gradle      │
│  db                ─ SQLite + SQL migrations                     │
└───────────────┬──────────────────────────────────────────────────┘
                │
        ┌───────▼────────┐        ┌──────────────────────────┐
        │ SQLite + files │        │ Gradle / Flutter / SDK   │
        │ CODEDOCTOR_DATA│        │ subprocess, limited      │
        └────────────────┘        └──────────────────────────┘
```

## Backend modules

### `app/main.py`
Creates the FastAPI app, runs migrations on startup, adds security headers, optional bearer-token auth, exception shaping, and serves `frontend/dist` with SPA fallback when present.

### `app/db.py` and `migrations/001_init.sql`
Short-lived SQLite connections (WAL, foreign keys, busy timeout) so threaded FastAPI handlers and background build threads can share one database safely. Tables: `projects`, `files` metadata is derived from disk; `scans`, `issues`, `versions`, `builds`, `conversions`, `screenshots`, `settings`.

### `app/storage.py`
All project content lives on disk under `DATA_DIR/projects/<project_id>`. `safe_relative` rejects NUL bytes, absolute escapes and `..`. `resolve_path` verifies the resolved target stays inside the project root. Snapshots copy the project tree into `DATA_DIR/versions/<project_id>/<snapshot>/` and restore is itself snapshotted first, so restore is reversible.

### `app/language.py`
Extension mapping plus content sniffing (shebangs, JSON/XML/YAML/TOML structure, HTML doctype, SQL keywords). Unknown binary content is classified as binary so it is never scanned as text.

### `app/analyzers/engine.py`
One file per language strategy:

- Python: `ast.parse` (never `exec`), undefined-name heuristic, mutable defaults, broad excepts, `== None`, debug prints, unused imports, plus AST call inspection for `pickle`, `eval`, `exec`, `os.system`, `subprocess(..., shell=True)`.
- JavaScript/TypeScript: Node syntax check when available, `var`, `debugger`, empty catch, loose equality, interval leaks, `innerHTML`, `document.write`, `eval`.
- C/C++: compiler `-fsyntax-only` when available, unsafe string functions, unchecked allocation, memory-leak heuristics.
- HTML/CSS/SQL: tag balance, dangling close tags, missing `lang`/viewport, `img` alt, inline handlers, deprecated tags; `!important`, CSS `expression`; `SELECT *`, `DELETE/UPDATE` without `WHERE`, string-concatenated queries.
- Data formats: real parsers (`json`, `yaml`, `tomllib`, ElementTree, `csv`, `configparser`) with line/column diagnostics.
- Cross-cutting: secret patterns (AWS, GitHub, OpenAI-style, Slack, private keys, JWTs) and generic hardcoded-credential assignment heuristics.

Every issue carries `rule`, `severity`, `line`, `column`, `explanation`, `suggestion`, `fixed_code` and `autofixable`. `apply_deterministic_fix` implements the small set of provably safe transformations. `verify_fix` re-runs the analyzer and only returns `verified: true` when the targeted rule disappeared **and** no syntax/critical blocker remains.

### `app/converters.py`
A pair matrix separates deterministic conversions from AI-recommended ones. Deterministic conversions parse the source into an object, serialize to the target, then validate the output with the target parser. HTML → React emits a component with `className`, JSX-safe attributes and self-closing void elements, and reports unsupported constructs instead of inventing behavior.

### `app/ai_provider.py`
`AIConfig` reads the stored provider, base URL, model and decrypted key. Requests go through `httpx` with a timeout, retry/backoff on transient failures, and strict JSON extraction/validation. Fixes include the issue list and an instruction; the result is re-analyzed before being returned. Conversion requires the model to return parseable code; invalid output is rejected.

### `app/preview.py` and the preview router
Locates a static entry (`index.html`, `dist/index.html`, …), injects a `<base>` pointing at the raw asset route, injects a viewport meta tag when missing, and optionally adds a theme attribute. The HTML is served same-origin for the iframe so screenshots can be captured client-side. Non-web projects get a precise `preview_unsupported` error.

### `app/apk_builder.py`
1. Validate project structure for the requested build type.
2. Verify the toolchain (Java, Gradle, Android SDK platforms/build-tools, Flutter when needed). Fail with actionable hints when missing.
3. For web projects, generate a complete Gradle project (`settings.gradle`, `build.gradle`, manifest, `MainActivity` using `WebViewAssetLoader`) and copy static assets.
4. Run Gradle/Flutter with `preexec_fn` resource limits, a timeout, streamed output, and process-group cleanup.
5. Search for an `.apk`, copy it into the artifact store, and only then mark the build successful.

## Frontend modules

- `src/api.ts` — typed API client, bearer token from localStorage, structured error parsing.
- `src/state.tsx` — app context: projects, meta, stats, selection, toasts, refresh helpers.
- `src/lib/monaco.ts` — locally bundled Monaco workers (no CDN), custom dark theme.
- `src/pages/*` — one page per nav item; all actions call the real API and surface failures.
- `src/components/*` — layout/sidebar, modals, file tree, diff viewer, terminal, fix dialog.

## Data flow: fixing an issue

1. Scanner calls `POST /projects/{id}/scan`; issues are stored in SQLite.
2. The fix dialog calls `POST /issues/{id}/fix` with `deterministic` or `ai`.
3. The backend produces `fixed_code`, a unified diff, a summary and a verification report.
4. The user reviews the diff and calls `POST /issues/{id}/accept`.
5. The backend re-verifies, snapshots the project, writes the file, re-analyzes it and updates issue status.

## Data flow: building an APK

1. Builder posts `{ build_type, release }`; the API returns `202` with a build id.
2. A background thread copies the project, validates it, prepares a toolchain and starts Gradle.
3. The UI opens `/api/ws/builds/{id}` and appends log chunks while drawing progress.
4. On success the build row gets `artifact_path`, `artifact_name`, `apk_size`; the download route serves that file.
5. On failure the row stores the error plus a known-cause hint, and the log remains available.

## Design decisions

- **SQLite, not Postgres.** Single-node self-hosting is the target; fewer moving parts, simple backups.
- **No code execution for analysis.** Static analysis is deterministic and safe; AI is optional and explicit.
- **Deterministic first.** Safe transformations are implemented without a model, so the app remains useful offline.
- **Honest outputs.** Unsupported preview, missing toolchains, unverified fixes and invalid conversions produce errors, not placeholders.
