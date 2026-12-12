# Building real APKs

CodeDoctor AI does not fabricate APKs. A build succeeds only when the toolchain produced an `.apk` file that is copied into the artifact store and downloadable through `/api/builds/{id}/apk`.

> Running on a phone? See [ANTIGEM.md](ANTIGEM.md) for the on-device Ubuntu toolchain setup and launcher scripts.

## 1. Server toolchain

Minimum for web wrappers, Android Java/Kotlin and React Native:

| Component | Version |
| --- | --- |
| JDK | 17 or 21 |
| Gradle | 8.7 – 8.9 (AGP 8.7.x) |
| Android SDK platform | 34–36 |
| Android build-tools | matching platform |
| Node.js | only needed by React Native projects at build time |

Flutter builds additionally need the Flutter SDK on `PATH` (or `CODEDOCTOR_FLUTTER`).

Environment:

```bash
export ANDROID_HOME="$HOME/android-sdk"
export ANDROID_SDK_ROOT="$ANDROID_HOME"
export JAVA_HOME="/usr/lib/jvm/java-21-openjdk-amd64"
export PATH="$ANDROID_HOME/cmdline-tools/latest/bin:$ANDROID_HOME/platform-tools:$PATH"
```

Install the SDK pieces and accept licenses:

```bash
sdkmanager --licenses
sdkmanager "platform-tools" "platforms;android-35" "build-tools;35.0.0"
```

Install Gradle 8.9 (example):

```bash
curl -sSLo /tmp/gradle.zip https://services.gradle.org/distributions/gradle-8.9-bin.zip
sudo unzip -q /tmp/gradle.zip -d /opt
sudo ln -sf /opt/gradle-8.9/bin/gradle /usr/local/bin/gradle
```

Check the result in the app: **APK Builder → Toolchain** shows Java, Gradle, SDK, platforms, build-tools, Flutter and release-signing readiness. Or call:

```bash
curl -s localhost:8000/api/builds/toolchain | jq
```

The Docker image `docker/android.Dockerfile` provisions JDK 21, Gradle 8.9, Android platform 35 and build-tools 35 automatically.

## 2. Build types

### Web → Android WebView

Requirements: a built static entry, one of `index.html`, `dist/index.html`, `build/index.html`, `www/index.html`, or `public/index.html`. React/Vite **source** is not a web build; run `npm run build` first, then upload the build output.

The builder generates:

- `settings.gradle`, root `build.gradle`, `gradle.properties`
- `app/build.gradle` with namespace, compileSdk (highest installed ≤ 36), minSdk 24
- `AndroidManifest.xml` with the launcher activity and INTERNET permission
- `MainActivity.java` using `WebViewAssetLoader` to serve `appassets.androidplatform.net/assets/...`

### Android Java / Kotlin

Requirements:

- `android/app/build.gradle` or `android/app/build.gradle.kts`
- `android/app/src/main/AndroidManifest.xml` (or `android/AndroidManifest.xml`)

If the project has a Gradle wrapper (`gradlew`), it is used; otherwise the server `gradle` binary is used.

### Flutter

Requirements: `pubspec.yaml` and `lib/main.dart`, plus Flutter SDK. The builder runs `flutter build apk --debug`.

### React Native

Requirements: `android/app/build.gradle` and `package.json`. Gradle runs in the `android/` directory.

## 3. Debug vs release

- **Debug** builds use the standard debug keystore; no configuration needed.
- **Release** builds are refused unless signing is configured:

```bash
export CODEDOCTOR_KEYSTORE_PATH=/secure/release.jks
export CODEDOCTOR_KEYSTORE_PASSWORD=...
export CODEDOCTOR_KEY_ALIAS=...
export CODEDOCTOR_KEY_PASSWORD=...
```

These are passed to Gradle as `-Pandroid.injected.signing.*` properties. Never commit a keystore.

## 4. How failures are reported

Builds run with:

- a fresh copy of the project per build,
- `RLIMIT_CPU`, `RLIMIT_FSIZE`, `RLIMIT_NOFILE`,
- `CODEDOCTOR_BUILD_TIMEOUT` (default 20 minutes),
- process-group kill on timeout or shutdown.

Logs are streamed over `/api/ws/builds/{id}` and kept on disk. The UI shows the raw Gradle error plus a hint for common causes:

| Message contains | Meaning |
| --- | --- |
| `SDK location not found` | `ANDROID_HOME` is missing or wrong. |
| `licenses not accepted` | Run `sdkmanager --licenses`. |
| `Unsupported class file major version` | Wrong JDK for the Android Gradle plugin. |
| `Could not find or load main class org.gradle.wrapper` | Missing Gradle/wrapper; install Gradle 8.x. |
| `Could not resolve all dependencies` | No network access to Maven repositories. |
| `No such file or directory ... flutter` | Flutter SDK missing. |

## 5. End-to-end verification

```bash
cd backend
export ANDROID_HOME=... JAVA_HOME=...
python scripts/smoke_apk.py
```

The script creates a project with a minimal `index.html`, starts a web build, polls the database, and exits non-zero unless a real APK was produced. CI runs it in `.github/workflows/apk-e2e.yml` and uploads the artifact.

## 6. Hardening

- Run builds on a dedicated host or container with no access to unrelated secrets.
- Keep `CODEDOCTOR_MAX_BUILDS` low on shared machines.
- Do not mount a Docker socket into the app container.
- Back up `CODEDOCTOR_DATA_DIR`; artifacts and logs live there.
- Reap old build directories if disk usage matters; they are not deleted automatically.
