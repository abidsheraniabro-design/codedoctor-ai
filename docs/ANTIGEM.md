# Running CodeDoctor AI inside Antigem (Android)

This guide turns CodeDoctor AI into a **local developer server on your phone**. The web UI runs in your browser, the backend runs inside an Ubuntu container managed by `proot-distro`, and every project, screenshot and APK stays in Antigem's private storage.

No cloud account, no remote backend, no fake "download" links.

---

## 1. What you need

| Component | Minimum | Recommended | Verified here |
| --- | --- | --- | --- |
| Antigem app | A working package shell | Latest | — |
| Android | 8.0 (API 26) | 10+ | — |
| Free storage | ~1 GB (analysis + preview) | ~4 GB (with real APK builds) | 24 GB free |
| RAM | 3 GB | 6 GB+ | — |
| `proot-distro` | required | latest | installed |
| Ubuntu rootfs | 22.04 | 24.04 | 24.04.5 LTS |
| Python | 3.11 | 3.12 | 3.12.3 |
| Node.js | 20 | 20–24 | 24.24.0 |
| JDK (APK only) | 17 | 21 | 21.0.13 |
| Gradle (APK only) | 8.7 | 8.9 | 8.9 |
| Android SDK (APK only) | platform 34 + build-tools | 35/36 | platform 36, build-tools 36.0.0 |
| Flutter (optional) | stable | stable | 3.50.2 |

Approximate disk usage after setup on this device:

| Item | Size |
| --- | --- |
| Python virtualenv (`/root/cdvenv`) | 102 MB |
| Frontend dependencies (`node_modules`) | 259 MB |
| Built frontend (`frontend/dist`) | 13 MB |
| Android SDK (`/root/android-sdk`) | 1.5 GB |
| Gradle 8.9 | 145 MB |
| Gradle caches (`~/.gradle`) | 389 MB |

The default setup (analysis, conversion, AI, preview) needs roughly **1 GB**. Real APK builds add about **2.5 GB**.

---

## 2. One-time setup

Open Antigem's terminal (outside the Ubuntu container) and run:

```bash
cd /data/user/0/ai.antigem/files/home/projects/codedoctor-ai

# First time only: make sure the container exists.
pkg install proot-distro        # skip if already installed
proot-distro install ubuntu     # skip if "ubuntu" already exists

# Install Python, Node, backend deps and build the UI.
bash scripts/antigem-setup.sh
```

For real APK builds, add the Android toolchain (large download, ~2 GB):

```bash
bash scripts/antigem-setup.sh --with-android
```

After a `git pull` that changes frontend code:

```bash
bash scripts/antigem-setup.sh --rebuild
```

### What the setup script does

1. Installs `python3`, `python3-venv`, `pip`, compiler tools, `curl`, `git`, `unzip`, `zip` inside Ubuntu.
2. Creates or reuses a virtualenv (default `/root/cdvenv`) and installs `backend/requirements.txt`.
3. Installs Node.js 20 via NodeSource **only if** Node is missing or older than 20.
4. Runs `npm ci` when `node_modules` is missing and builds `frontend/dist` when it is missing or `--rebuild` is passed.
5. With `--with-android`: installs JDK 21 if needed, Gradle 8.9, Android command-line tools, platform-tools, platform 35 and build-tools 35 (skips anything already present).

Everything is idempotent; re-running is safe.

> If your repo lives somewhere other than the default Antigem projects folder, set `CODEDOCTOR_PROOT_PATH` to the container-visible path of the repo. The scripts automatically map `/data/user/0/...` to `/data/data/...`.

### Check the environment

```bash
bash scripts/antigem-doctor.sh
```

Example output from this device:

```
CodeDoctor AI - Antigem environment

  project            /data/data/ai.antigem/files/home/projects/codedoctor-ai
  system             Ubuntu 24.04.5 LTS
  python             Python 3.12.3
  venv               Python 3.12.3
  fastapi            0.115.6
  uvicorn            0.34.0
  node               v24.24.0
  npm                11.21.3
  frontend           built (13M)
  java               21.0.13.1
  gradle             8.9
  flutter            Flutter 3.50.2 • channel stable
  android sdk        /root/android-sdk
  platforms          android-36 android-37.0
  build-tools        34.0.0 36.0.0
  data               .../backend/data (created on first start)
  bind               127.0.0.1:8000
  port               free
  api token          not required
  ai secret          development default
  disk free          24G
```

Anything marked **missing** tells you exactly which setup mode to run.

---

## 3. Start and use the app

### Foreground (simplest)

```bash
bash scripts/antigem-start.sh
```

Keep that terminal open, then open this URL in your Android browser:

**http://127.0.0.1:8000**

Press `Ctrl+C` to stop.

### Background

```bash
bash scripts/antigem-start.sh --bg
# Ready: http://127.0.0.1:8000
# Logs:  .antigem/server.log
# Stop:  bash scripts/antigem-stop.sh
```

The script waits for `/api/health` before reporting success, so "Ready" means the backend is really responding. Logs are written to `.antigem/server.log`.

### Shortcut command (optional)

Install a `codedoctor` command on Antigem's `PATH`:

```bash
bash scripts/install-antigem-command.sh

codedoctor            # start if needed, then open the browser
codedoctor status
codedoctor logs
codedoctor doctor
codedoctor restart
codedoctor stop
codedoctor update
```

### Custom address

```bash
bash scripts/antigem-start.sh --port 8080
bash scripts/antigem-start.sh --host 0.0.0.0   # reachable from other devices
```

Only use `0.0.0.0` on a trusted network and set `CODEDOCTOR_API_TOKEN` first (see section 5).

### First project

1. **Dashboard → New project**.
2. Paste code, create files manually, or upload a ZIP (for example a Vite `dist/` build).
3. **Scanner → Scan project** to store issues.
4. **Fixer** to review a diff, or **Auto-correct all** for verified deterministic fixes.
5. **Preview** to render the web build in an Android/iPhone frame and download a PNG.
6. **Builder** to produce a real APK (toolchain required).
7. **History** to restore a snapshot, rebuild, or download a previous screenshot/APK.

You can add the page to your home screen from the browser menu; it behaves like a standalone app.

---

## 4. Configuration

Create `.env` in the repo root (copy `.env.example`):

```bash
cp .env.example .env
```

The Antigem scripts read it inside the container. Important values:

| Variable | Default | Meaning |
| --- | --- | --- |
| `CODEDOCTOR_SECRET` | development key | Encrypts AI API keys at rest. **Set a long random value before adding AI keys.** |
| `CODEDOCTOR_DATA_DIR` | `backend/data` | Projects, builds, artifacts, screenshots, database. Relative paths are resolved from `backend/`. |
| `CODEDOCTOR_DB` | `<data>/codedoctor.db` | SQLite database. |
| `CODEDOCTOR_HOST` / `CODEDOCTOR_PORT` | `127.0.0.1` / `8000` | Bind address. CLI flags win. |
| `CODEDOCTOR_API_TOKEN` | empty | Requires a bearer token on every `/api` route except `/api/health`. |
| `CODEDOCTOR_BUILD_TIMEOUT` | `1200` | Hard limit per APK build, in seconds. |
| `CODEDOCTOR_MAX_BUILDS` | `2` | Concurrent Gradle builds. Keep at 1 on phones. |
| `ANDROID_HOME`, `JAVA_HOME` | auto-detected | Android toolchain for APK builds. |
| `CODEDOCTOR_GRADLE`, `CODEDOCTOR_FLUTTER`, `CODEDOCTOR_NODE` | `gradle`, `flutter`, `node` | Executable overrides. |

Generate a secret:

```bash
proot-distro login ubuntu -- bash -lc "openssl rand -hex 32"
```

Restart the server after changing `.env`.

### AI provider

1. Open **Settings**.
2. Choose OpenAI, OpenRouter, Groq, Ollama, or a custom OpenAI-compatible endpoint.
3. Enter the base URL, model and API key.
4. Press **Test connection**. The key is encrypted with `CODEDOCTOR_SECRET`; the browser only receives a masked value.
5. Every deterministic feature still works without a provider.

On a phone, a small local model through Ollama is usually too heavy; use a hosted provider or point to an Ollama server on your LAN.

### API token

If you set `CODEDOCTOR_API_TOKEN`:

1. Restart the server.
2. Open **Settings → Server API token** and paste the same token.
3. The token is stored only in that browser's `localStorage`; every API, WebSocket and download URL uses it.
4. `/api/health` remains public so the start script and uptime checks work.

---

## 5. Real APK builds on Android

Install the toolchain once:

```bash
bash scripts/antigem-setup.sh --with-android
```

Then open **Builder → Toolchain**. It must show Java, Gradle, an Android platform, build-tools and release-signing status. Server-side check:

```bash
curl -s http://127.0.0.1:8000/api/builds/toolchain
```

Supported build types:

1. **Web → WebView wrapper** — needs `index.html`, `dist/index.html`, `build/index.html`, `www/index.html` or `public/index.html`. For React/Vite projects, upload the result of `npm run build`, not the source tree.
2. **Android Java/Kotlin** — needs `android/app/build.gradle(.kts)` and a manifest.
3. **React Native** — needs `android/app/build.gradle` and `package.json`.
4. **Flutter** — needs `pubspec.yaml`, `lib/main.dart` and a Flutter SDK on `PATH`.

Practical phone advice:

- Build **debug** first. Release builds are refused unless signing variables are set.
- Keep Antigem in the foreground while Gradle runs; Android may freeze background apps.
- Use one build at a time (`CODEDOCTOR_MAX_BUILDS=1`).
- The first Gradle run downloads dependencies and is the slowest; later builds reuse `~/.gradle`.
- A build is marked successful only after a real `.apk` exists in the artifact store. Download it from **Builder** or **History**.

Signing (optional, release only):

```bash
export CODEDOCTOR_KEYSTORE_PATH=/root/keys/release.jks
export CODEDOCTOR_KEYSTORE_PASSWORD=...
export CODEDOCTOR_KEY_ALIAS=...
export CODEDOCTOR_KEY_PASSWORD=...
```

More detail: [APK_BUILDING.md](APK_BUILDING.md).

---

## 6. Data, backup and updates

Everything lives in `backend/data` by default:

```
backend/data/
├── codedoctor.db        SQLite metadata
├── projects/            project files
├── versions/            restore points
├── builds/              per-build copies and logs
├── artifacts/           real APKs
├── screenshots/         PNG captures
└── tmp/
```

Back up while the server is stopped:

```bash
bash scripts/antigem-stop.sh
tar -czf codedoctor-backup-$(date +%F).tar.gz -C backend data
```

Update:

```bash
git pull
bash scripts/antigem-setup.sh --rebuild
bash scripts/antigem-start.sh --bg
```

Your data is not touched by updates.

---

## 7. Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| `proot-distro: not found` | Run `pkg install proot-distro` in Antigem's package shell. |
| `The 'ubuntu' proot distribution is missing` | Run `proot-distro install ubuntu`. |
| `frontend/dist is missing` | Run `bash scripts/antigem-setup.sh` (or `--rebuild`). |
| `Python environment missing` | Run setup again; never point `CD_VENV` at the host Python 3.14 (pydantic v2 will not install). |
| `127.0.0.1:8000 is already in use` | Use `bash scripts/antigem-stop.sh`, or start with `--port 8080`. |
| Server starts then dies | Read `.antigem/server.log`; Android may have frozen Antigem. Disable battery optimisation for Antigem and keep it open. |
| Browser shows `Unauthorized` | Set the same token in **Settings → Server API token**, then reload. |
| Preview is blank | Only web projects render. Build the frontend first (`npm run build`), then upload the output. |
| Screenshot fails | The iframe must stay same-origin. Do not open the API through a different host; use the URL the server printed. |
| `SDK location not found` | Run setup with `--with-android`, then restart the server. |
| `licenses not accepted` | Run `proot-distro login ubuntu -- bash -lc "/root/android-sdk/cmdline-tools/latest/bin/sdkmanager --licenses"` and accept each prompt. |
| `Unsupported class file major version` | Wrong JDK. Use JDK 17 or 21 (setup installs 21). |
| `Could not resolve all dependencies` | Gradle needs network access to Maven; check the connection and retry. |
| Gradle runs out of memory | Lower concurrency (`CODEDOCTOR_MAX_BUILDS=1`) and close other apps; generated wrappers use modest heap settings. |
| `No space left on device` | Free storage or remove old `backend/data/builds`; APK builds need several GB. |
| AI says `ai_not_configured` | Add a provider in Settings. Deterministic scanning/fixing still works. |
| AI says keys are unreadable | `CODEDOCTOR_SECRET` changed. Re-enter the API key or restore the old secret. |

Need a precise picture? Run:

```bash
bash scripts/antigem-doctor.sh
```

---

## 8. Security on a phone

- The server binds to `127.0.0.1` by default, so only apps on the phone can reach it.
- Set `CODEDOCTOR_SECRET` before storing AI keys.
- If you bind to `0.0.0.0`, set `CODEDOCTOR_API_TOKEN` and use a trusted network.
- Preview executes uploaded project JavaScript in your browser inside an iframe. Do not preview untrusted projects on a shared device profile.
- APK builds compile code on the device. Only build projects you trust; builds are process-limited and time-limited, but they are still local compilation.
- Back up `backend/data`; deleting the app or clearing its data removes projects, screenshots and APKs.

---

## 9. Quick reference

```bash
# one-time
bash scripts/antigem-setup.sh
bash scripts/antigem-setup.sh --with-android

# daily
bash scripts/antigem-start.sh --bg
# open http://127.0.0.1:8000
bash scripts/antigem-stop.sh

# optional shortcut
bash scripts/install-antigem-command.sh
codedoctor status
codedoctor open

# diagnostics
bash scripts/antigem-doctor.sh
tail -f .antigem/server.log

# update
git pull && bash scripts/antigem-setup.sh --rebuild && bash scripts/antigem-start.sh --bg
```

Developed by **Ghazi Zubair Khan Developers Team**.
