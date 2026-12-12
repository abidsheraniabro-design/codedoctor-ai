# CodeDoctor AI

**A real code analyzer, AI fixer, universal converter, mobile previewer, and Android APK builder — in one dark developer workspace.**

CodeDoctor AI is an open-source, self-hosted platform. It is not a UI mockup: scans use real parsers and compiler diagnostics, fixes are re-analyzed before they are reported as verified, conversions are validated with target-format parsers, previews render your actual web build, and APK downloads only appear when Gradle produced a real file on disk.

Built and maintained by **Ghazi Zubair Khan Developers Team**.

---

## What it does

| Area | What is real |
| --- | --- |
| **Bug scanner** | Python AST rules, JavaScript/TypeScript syntax + pattern rules, C/C++ compiler diagnostics, HTML/CSS/SQL checks, JSON/YAML/TOML/XML/CSV/INI validation, Markdown checks, and secret scanning. |
| **Code editor** | Monaco editor with a project tree, per-file language detection, save (with automatic restore point), inline scan, and Ctrl/Cmd+S. |
| **AI correction** | Provider-agnostic layer (OpenAI, OpenRouter, Groq, Ollama, custom OpenAI-compatible). Encrypted API keys, retries, JSON validation, diff preview, accept/reject. |
| **Auto-correct all** | Applies every deterministic fixer whose result passes re-analysis. Anything that does not verify is skipped and reported, never silently applied. |
| **Universal converter** | Deterministic JSON ↔ YAML ↔ XML ↔ TOML, CSV → JSON/YAML/Markdown, INI → JSON, Markdown → HTML, HTML → React, CSS → SCSS. Code-to-code translation is delegated to the configured AI provider and labelled as such. |
| **Mobile preview** | Small / Standard / Large Android and iPhone frames, real status bar, light/dark app theme, sandboxed iframe rendering of your web build, PNG screenshot download saved to history. |
| **APK builder** | Real Gradle builds for Android Java/Kotlin and React Native projects, Flutter builds when the Flutter SDK is present, and a generated Android WebView wrapper for static web apps. Full streaming log, progress, failure hints, verified artifact. |
| **History** | Restore points, builds, conversions, and screenshots per project. |
| **Dashboard** | Severity breakdown, project activity, toolchain status, and AI readiness. |

### Supported languages and formats

Analyzed: C, C++, C#, Python, Java, JavaScript, TypeScript, PHP, Dart, Kotlin, Swift, Go, Rust, Ruby, SQL, HTML, CSS, SCSS, Vue, Svelte, React/JSX/TSX, JSON, XML, YAML, TOML, Markdown, CSV, INI.

Detected but not deeply analyzed: shell, Lua, R, Scala, Perl, Objective-C, Gradle, Dockerfile, environment files, and plain text (secret scanning still applies).

---

## Quick start

### Docker (recommended)

```bash
cp .env.example .env
# edit .env: set a long CODEDOCTOR_SECRET
docker compose up --build
```

Open <http://localhost:8000>. Data is stored in the `codedoctor-data` volume.

The default image does **not** include JDK/Android SDK/Gradle, so APK builds will fail with an explicit toolchain message. For real APK builds use the Android image:

```bash
docker compose -f docker-compose.yml -f docker-compose.android.yml up --build
```

### Android — run it inside Antigem (proot-distro)

CodeDoctor AI can run as a local server on the phone, with all data kept on-device:

```bash
# from Antigem's terminal, in the repo
bash scripts/antigem-setup.sh                 # app: analysis, AI, preview
bash scripts/antigem-setup.sh --with-android  # + JDK/Gradle/Android SDK for APKs
bash scripts/antigem-start.sh --bg
# open http://127.0.0.1:8000
bash scripts/antigem-stop.sh

# optional shortcut on PATH
bash scripts/install-antigem-command.sh
codedoctor status
```

`bash scripts/antigem-doctor.sh` reports the exact environment (Ubuntu, Python, Node, Java, Gradle, SDK, Flutter, port, disk). Full guide, requirements, storage estimates and troubleshooting: **[docs/ANTIGEM.md](docs/ANTIGEM.md)**.

### Local development

Requirements: Python 3.11+ (3.12 recommended), Node.js 20+.

```bash
# backend
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --reload --port 8000

# frontend (second terminal)
cd frontend
npm ci
npm run dev      # http://localhost:5173, proxies /api and /ws to :8000
```

For a single production server, build the frontend and let FastAPI serve `frontend/dist`:

```bash
cd frontend && npm run build
cd ../backend && .venv/bin/uvicorn app.main:app --port 8000
```

---

## Configuration

Copy `.env.example` to `.env`. The most important values:

| Variable | Purpose |
| --- | --- |
| `CODEDOCTOR_SECRET` | Key material used to encrypt AI API keys at rest (AES-GCM). Change it before production. |
| `CODEDOCTOR_DATA_DIR` | Root for projects, builds, artifacts, screenshots and the SQLite database. |
| `CODEDOCTOR_API_TOKEN` | Optional bearer token required by every `/api` route except `/api/health`. |
| `CODEDOCTOR_CORS_ORIGINS` | Comma-separated allowed origins. |
| `CODEDOCTOR_MAX_UPLOAD_MB` / `MAX_PROJECT_MB` | ZIP upload and extracted-project limits. |
| `CODEDOCTOR_BUILD_TIMEOUT` | Hard limit for one APK build, in seconds. |
| `CODEDOCTOR_MAX_BUILDS` | Concurrent Gradle builds. |
| `ANDROID_HOME`, `JAVA_HOME`, `CODEDOCTOR_GRADLE`, `CODEDOCTOR_FLUTTER` | Android toolchain discovery for real builds. |
| `CODEDOCTOR_KEYSTORE_PATH`, `..._PASSWORD`, `..._KEY_ALIAS`, `..._KEY_PASSWORD` | Release signing. Without them, release builds are refused. |

AI keys are added in **Settings** inside the app, or through `POST /api/settings/ai`. They are encrypted with the server secret and never returned to the browser.

### AI providers

Presets are provided for OpenAI, OpenRouter, Groq and Ollama. Any OpenAI-compatible `/chat/completions` endpoint works as a custom provider. Without a provider, every deterministic feature still works; AI-only actions return a clear `ai_not_configured` error.

---

## APK builds

Build types:

1. **Web → Android WebView** — requires a built `index.html` (for example Vite's `dist/`), generates a real Gradle project with `WebViewAssetLoader`, and compiles it.
2. **Android (Java/Kotlin)** — expects `android/app/build.gradle(.kts)` and a manifest.
3. **Flutter** — expects `pubspec.yaml` and `lib/main.dart`; needs the Flutter SDK on the server.
4. **React Native** — expects `android/app/build.gradle` and `package.json`.

Each build runs in a fresh copy of the project inside a resource-limited subprocess group. The log is streamed to the browser over WebSocket. Success is recorded only after an APK larger than 1 KB is found and copied to the artifact store.

See [docs/APK_BUILDING.md](docs/APK_BUILDING.md) for server setup, signing and common failure fixes.

---

## Testing

```bash
cd backend && pytest -q          # full backend test suite
cd frontend && npm run build     # TypeScript type-check + production build
```

A manual end-to-end check of the real Gradle pipeline:

```bash
cd backend && python scripts/smoke_apk.py
```

The GitHub Actions workflow [`.github/workflows/apk-e2e.yml`](.github/workflows/apk-e2e.yml) runs that script on a real Android toolchain and uploads the produced APK.

---

## Architecture

```
frontend/  React 18 + TypeScript + Vite + Tailwind + Monaco
backend/   FastAPI + SQLite + static analyzers + converters + AI layer + Gradle runner
```

- `backend/app/analyzers/engine.py` — language analyzers, secret rules, diffs, deterministic fixers, verification.
- `backend/app/converters.py` — deterministic conversion matrix, parsers, validation.
- `backend/app/ai_provider.py` — provider abstraction, encrypted keys, retries, structured fixes.
- `backend/app/storage.py` — safe project filesystem, ZIP import/export, snapshots and restore.
- `backend/app/apk_builder.py` — validation, toolchain detection, generated wrapper, Gradle process control, artifacts.
- `backend/app/routers/` — projects, analysis, conversion, AI, preview, builds, system endpoints.

More detail: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · API reference: [docs/API.md](docs/API.md) · Android/Antigem: [docs/ANTIGEM.md](docs/ANTIGEM.md).

---

## Honest limitations

- A clean scan means **no rule matched**, not that the code is proven correct. Semantic bugs need AI review.
- Deterministic conversion covers data/markup formats and a few UI transformations. Arbitrary language-to-language translation is not solved and is delegated to AI with explicit limitations.
- The mobile preview renders **web builds**. Flutter and native Android projects are not rendered as fake mockups.
- AI output depends on the configured model. Every AI fix is re-analyzed, but verification only proves the targeted rule is gone — it does not prove the whole file is correct.
- Preview executes project scripts in your browser inside an iframe. Only preview projects you trust; see [SECURITY.md](SECURITY.md).
- Analysis never executes user code; it invokes parse-only compilers and static rules. Build subprocesses are the only place a project is compiled, and they must run on a dedicated, isolated machine.

---

## Contributing

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request. The project rule is simple: **no fake features, no simulated results, no fabricated downloads**.

## Security

Please read [SECURITY.md](SECURITY.md) for the threat model and reporting instructions. Do not open a public issue for a vulnerability involving API keys, path traversal or build isolation.

## License

MIT — see [LICENSE](LICENSE).

---

Developed by **Ghazi Zubair Khan Developers Team**.
