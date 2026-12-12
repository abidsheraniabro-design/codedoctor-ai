"""Real Android build pipeline.

The builder never fabricates an APK. It validates the project, checks the
toolchain, generates a WebView wrapper when needed, runs Gradle/Flutter in a
resource-limited subprocess, captures the full log, and only reports success
when an actual APK file exists on disk.
"""
from __future__ import annotations

import glob
import os
import re
import resource
import shutil
import signal
import subprocess
import threading
import time
import uuid
from pathlib import Path

from . import config, db, storage

BUILD_TYPES = [
    {"id": "web", "name": "Web app → Android WebView", "needs": "index.html"},
    {"id": "android-java", "name": "Android Native (Java)", "needs": "android/app/build.gradle"},
    {"id": "android-kotlin", "name": "Android Native (Kotlin)", "needs": "android/app/build.gradle.kts"},
    {"id": "flutter", "name": "Flutter", "needs": "pubspec.yaml + lib/main.dart"},
    {"id": "react-native", "name": "React Native", "needs": "android/app/build.gradle"},
]

BUILD_SEMAPHORE = threading.BoundedSemaphore(max(1, config.MAX_CONCURRENT_BUILDS))
KNOWN_TOOLCHAIN_ERRORS = [
    (r"SDK location not found|ANDROID_HOME|sdk\.dir", "Android SDK not found. Set ANDROID_HOME and accept the SDK licenses."),
    (r"licen[cs]e.*not accepted|accept.*licen[cs]e", "Android SDK licenses are not accepted. Run `sdkmanager --licenses`."),
    (r"Unsupported class file major version|invalid source release|Android Gradle plugin requires Java", "Unsupported JDK. Use JDK 17 or 21 for AGP 8.x."),
    (r"Could not find or load main class org\.gradle\.wrapper", "Gradle wrapper is missing. Install Gradle 8.x or add a valid gradle/wrapper."),
    (r"Could not resolve all (files|dependencies|artifacts)|Could not GET|Network is unreachable", "Gradle could not resolve dependencies. Check network access to Maven repositories."),
    (r"No such file or directory.*flutter", "Flutter SDK not found. Install Flutter and add it to PATH."),
]


def _find_android_home() -> str:
    candidates = [
        config.ANDROID_HOME,
        os.getenv("ANDROID_HOME", ""),
        os.getenv("ANDROID_SDK_ROOT", ""),
        str(Path.home() / "android-sdk"),
        "/opt/android-sdk",
        "/usr/lib/android-sdk",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_dir():
            return candidate
    return ""


def _versions(directory: Path) -> list[str]:
    if not directory.is_dir():
        return []
    return sorted(
        [item.name for item in directory.iterdir() if item.is_dir()],
        key=lambda name: [int(part) if part.isdigit() else 0 for part in re.split(r"[._-]", name)],
    )


def toolchain_status() -> dict:
    android_home = _find_android_home()
    java = shutil.which("java") or (
        str(Path(config.JAVA_HOME) / "bin" / "java") if config.JAVA_HOME else ""
    )
    gradle = shutil.which(config.GRADLE_BIN) or ""
    flutter = shutil.which(config.FLUTTER_BIN) or ""
    platforms = _versions(Path(android_home) / "platforms") if android_home else []
    build_tools = _versions(Path(android_home) / "build-tools") if android_home else []
    node = shutil.which(config.NODE_BIN) or ""
    ready = bool(java and gradle and android_home and platforms and build_tools)
    return {
        "java": java,
        "java_version": _java_version(java),
        "gradle": gradle,
        "flutter": flutter,
        "node": node,
        "android_home": android_home,
        "platforms": platforms,
        "build_tools": build_tools,
        "android_ready": ready,
        "web_ready": bool(java and gradle and android_home and platforms),
        "release_signing_configured": bool(os.getenv("CODEDOCTOR_KEYSTORE_PATH")),
        "notes": [] if ready else [
            "Install JDK 17/21, Android SDK platform + build-tools, and Gradle 8.x.",
            "Set ANDROID_HOME. For release builds provide CODEDOCTOR_KEYSTORE_PATH, "
            "CODEDOCTOR_KEYSTORE_PASSWORD, CODEDOCTOR_KEY_ALIAS, CODEDOCTOR_KEY_PASSWORD.",
        ],
    }


def _java_version(java: str) -> str:
    if not java:
        return ""
    try:
        result = subprocess.run([java, "-version"], capture_output=True, text=True, timeout=10)
        return (result.stderr or result.stdout).splitlines()[0] if (result.stderr or result.stdout) else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def _limit_build_resources() -> None:  # pragma: no cover - OS level
    try:
        resource.setrlimit(resource.RLIMIT_CPU, (config.BUILD_TIMEOUT + 60, config.BUILD_TIMEOUT + 120))
        resource.setrlimit(resource.RLIMIT_FSIZE, (2 * 1024 * 1024 * 1024, 2 * 1024 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_NOFILE, (4096, 4096))
    except (ValueError, OSError):
        pass


def create_build(project_id: str, build_type: str, release: bool = False) -> dict:
    if build_type not in {item["id"] for item in BUILD_TYPES}:
        raise ValueError(f"Unsupported build type: {build_type}")
    if storage.get_project(project_id) is None:
        raise FileNotFoundError("Project not found")
    build_id = "bld_" + uuid.uuid4().hex[:14]
    with db.db() as conn:
        conn.execute(
            "INSERT INTO builds(id, project_id, build_type, status, progress, logs) VALUES(?,?,?,?,?,?)",
            (build_id, project_id, build_type + ("-release" if release else "-debug"), "queued", 0, ""),
        )
    thread = threading.Thread(target=_run_build, args=(build_id, project_id, build_type, release), daemon=True)
    thread.start()
    return get_build(build_id)  # type: ignore[return-value]


def get_build(build_id: str) -> dict | None:
    with db.db() as conn:
        row = conn.execute("SELECT * FROM builds WHERE id = ?", (build_id,)).fetchone()
        if row is None:
            return None
        build = dict(row)
        if build.get("artifact_path"):
            build["download_url"] = f"/api/builds/{build_id}/apk"
        return build


def list_builds(project_id: str | None = None, limit: int = 50) -> list[dict]:
    with db.db() as conn:
        if project_id:
            rows = conn.execute(
                "SELECT * FROM builds WHERE project_id = ? ORDER BY created_at DESC LIMIT ?",
                (project_id, limit),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM builds ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item.pop("logs", None)
        if item.get("artifact_path"):
            item["download_url"] = f"/api/builds/{item['id']}/apk"
        result.append(item)
    return result


def build_logs(build_id: str) -> str:
    with db.db() as conn:
        row = conn.execute("SELECT log_path, logs FROM builds WHERE id = ?", (build_id,)).fetchone()
    if row is None:
        raise FileNotFoundError("Build not found")
    if row["log_path"]:
        path = config.DATA_DIR / row["log_path"]
        if path.is_file():
            return path.read_text(errors="replace")
    return row["logs"] or ""


class _BuildLogger:
    def __init__(self, build_id: str):
        self.build_id = build_id
        self.path = config.BUILDS_DIR / build_id / "build.log"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("")
        with db.db() as conn:
            conn.execute(
                "UPDATE builds SET log_path = ?, status = 'running', progress = 5 WHERE id = ?",
                (str(self.path.relative_to(config.DATA_DIR)), build_id),
            )

    def write(self, text: str) -> None:
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(text)
            if not text.endswith("\n"):
                handle.write("\n")

    def stage(self, message: str, progress: int) -> None:
        self.write(f"\n==> {message}")
        with db.db() as conn:
            conn.execute("UPDATE builds SET progress = ? WHERE id = ?", (progress, self.build_id))


def _run_build(build_id: str, project_id: str, build_type: str, release: bool) -> None:
    logger = _BuildLogger(build_id)
    workdir = config.BUILDS_DIR / build_id
    started = time.time()
    try:
        with BUILD_SEMAPHORE:
            logger.stage("Validating project structure", 10)
            project = storage.get_project(project_id)
            if project is None:
                raise RuntimeError("Project was deleted before the build started")
            source = workdir / "source"
            if source.exists():
                shutil.rmtree(source)
            shutil.copytree(storage.files_root(project_id), source, dirs_exist_ok=True)

            validation_errors = validate_project(source, build_type)
            if validation_errors:
                raise RuntimeError("Project validation failed: " + "; ".join(validation_errors))

            status = toolchain_status()
            logger.write(
                "Toolchain: " + ", ".join(
                    f"{key}={value}" for key, value in {
                        "java": status["java"], "gradle": status["gradle"],
                        "android_home": status["android_home"],
                        "platforms": status["platforms"], "build_tools": status["build_tools"],
                        "flutter": status["flutter"],
                    }.items()
                )
            )
            if build_type == "flutter":
                if not status["flutter"]:
                    raise RuntimeError("Flutter SDK not found. Install Flutter or use the builder Docker image.")
            elif not status["android_ready"]:
                raise RuntimeError(
                    "Android build toolchain is not available on this server. "
                    + " ".join(status["notes"])
                )

            logger.stage("Preparing build", 25)
            if build_type == "web":
                build_dir = prepare_web_wrapper(source, workdir, build_id, logger)
            else:
                build_dir = source

            logger.stage("Building APK (this can take several minutes)", 40)
            if build_type == "flutter":
                command = [status["flutter"], "build", "apk", "--debug"]
                cwd = build_dir
            else:
                gradle = resolve_gradle(build_dir)
                if not gradle:
                    raise RuntimeError(
                        "No Gradle executable found. Install Gradle 8.x on the server or include a valid gradlew wrapper in the project."
                    )
                command = gradle + ["assembleRelease" if release else "assembleDebug", "--no-daemon", "--stacktrace", "--console=plain"]
                if release:
                    if not os.getenv("CODEDOCTOR_KEYSTORE_PATH"):
                        raise RuntimeError(
                            "Release builds require signing. Set CODEDOCTOR_KEYSTORE_PATH, CODEDOCTOR_KEYSTORE_PASSWORD, "
                            "CODEDOCTOR_KEY_ALIAS and CODEDOCTOR_KEY_PASSWORD."
                        )
                    command += [
                        "-Pandroid.injected.signing.store.file=" + os.environ["CODEDOCTOR_KEYSTORE_PATH"],
                        "-Pandroid.injected.signing.store.password=" + os.getenv("CODEDOCTOR_KEYSTORE_PASSWORD", ""),
                        "-Pandroid.injected.signing.key.alias=" + os.getenv("CODEDOCTOR_KEY_ALIAS", ""),
                        "-Pandroid.injected.signing.key.password=" + os.getenv("CODEDOCTOR_KEY_PASSWORD", ""),
                    ]
                cwd = build_dir / "android" if (build_dir / "android" / "settings.gradle").is_file() else build_dir
                logger.write("Working directory: " + str(cwd))

            env = os.environ.copy()
            env.update({
                "ANDROID_HOME": status["android_home"] or env.get("ANDROID_HOME", ""),
                "ANDROID_SDK_ROOT": status["android_home"] or env.get("ANDROID_SDK_ROOT", ""),
                "GRADLE_OPTS": env.get("GRADLE_OPTS", "-Dorg.gradle.jvmargs=-Xmx2g -Dorg.gradle.daemon=false"),
                "CI": "true",
            })
            returncode = _stream_process(command, cwd, logger, env)
            if returncode != 0:
                raise RuntimeError(f"Build command exited with code {returncode}")

            logger.stage("Locating APK artifact", 90)
            apk = find_apk(build_dir)
            if apk is None:
                raise RuntimeError("Build finished but no APK was produced. Check the log for skipped tasks.")
            config.ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
            safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "-", project["name"]).strip("-") or "app"
            artifact = config.ARTIFACTS_DIR / f"{safe_name}-{build_id}.apk"
            shutil.copy2(apk, artifact)
            size = artifact.stat().st_size
            logger.stage(f"APK ready: {artifact.name} ({size / 1_048_576:.1f} MB)", 100)
            with db.db() as conn:
                conn.execute(
                    "UPDATE builds SET status = 'success', progress = 100, artifact_path = ?, artifact_name = ?, "
                    "apk_size = ?, finished_at = datetime('now') WHERE id = ?",
                    (str(artifact.relative_to(config.DATA_DIR)), artifact.name, size, build_id),
                )
            logger.write(f"Duration: {time.time() - started:.1f}s")
    except Exception as exc:  # noqa: BLE001 - reported to the user
        message = str(exc)
        for pattern, hint in KNOWN_TOOLCHAIN_ERRORS:
            if re.search(pattern, message, re.I):
                message = f"{message}\nHint: {hint}"
                break
        logger.write("\nBUILD FAILED: " + message)
        with db.db() as conn:
            conn.execute(
                "UPDATE builds SET status = 'failed', error = ?, finished_at = datetime('now'), progress = 100 WHERE id = ?",
                (message[:4000], build_id),
            )


def _stream_process(command: list[str], cwd: Path, logger: _BuildLogger, env: dict) -> int:
    logger.write("$ " + " ".join(command))
    process = subprocess.Popen(
        command,
        cwd=str(cwd),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        env=env,
        start_new_session=True,
        preexec_fn=_limit_build_resources if os.name == "posix" else None,
    )
    deadline = time.time() + config.BUILD_TIMEOUT
    assert process.stdout is not None
    try:
        for line in process.stdout:
            logger.write(line.rstrip("\n"))
            if time.time() > deadline:
                raise TimeoutError(f"Build exceeded the {config.BUILD_TIMEOUT}s timeout")
        process.wait(timeout=max(10, deadline - time.time()))
    except BaseException:
        try:
            os.killpg(os.getpgid(process.pid), signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            process.kill()
        raise
    return process.returncode


def validate_project(source: Path, build_type: str) -> list[str]:
    errors: list[str] = []
    if build_type == "web":
        if not find_web_entry(source):
            errors.append("No static index.html found (upload a built web app, not only React source)")
    elif build_type in ("android-java", "android-kotlin"):
        gradle_file = source / "android" / "app" / "build.gradle"
        gradle_kts = source / "android" / "app" / "build.gradle.kts"
        if not gradle_file.is_file() and not gradle_kts.is_file():
            errors.append("Missing android/app/build.gradle(.kts)")
        if not (source / "android" / "AndroidManifest.xml").is_file() and not (source / "android" / "app" / "src" / "main" / "AndroidManifest.xml").is_file():
            errors.append("Missing AndroidManifest.xml")
    elif build_type == "flutter":
        if not (source / "pubspec.yaml").is_file():
            errors.append("Missing pubspec.yaml")
        if not (source / "lib" / "main.dart").is_file():
            errors.append("Missing lib/main.dart")
    elif build_type == "react-native":
        if not (source / "android" / "app" / "build.gradle").is_file():
            errors.append("Missing android/app/build.gradle")
        if not (source / "package.json").is_file():
            errors.append("Missing package.json")
    return errors


def find_web_entry(source: Path) -> Path | None:
    for candidate in (
        source / "index.html",
        source / "dist" / "index.html",
        source / "build" / "index.html",
        source / "www" / "index.html",
        source / "public" / "index.html",
    ):
        if candidate.is_file():
            return candidate
    matches = list(source.glob("**/index.html"))
    return matches[0] if matches else None


def resolve_gradle(build_dir: Path) -> list[str] | None:
    for candidate in (build_dir / "gradlew", build_dir / "android" / "gradlew"):
        if candidate.is_file():
            candidate.chmod(candidate.stat().st_mode | 0o111)
            return [str(candidate)]
    gradle = shutil.which(config.GRADLE_BIN)
    return [gradle] if gradle else None


def prepare_web_wrapper(source: Path, workdir: Path, build_id: str, logger: _BuildLogger) -> Path:
    entry = find_web_entry(source)
    if entry is None:
        raise RuntimeError("No index.html found for the WebView wrapper")
    web_root = entry.parent
    project = workdir / "project"
    if project.exists():
        shutil.rmtree(project)
    (project / "app" / "src" / "main" / "java" / "com" / "codedoctor" / "generated").mkdir(parents=True, exist_ok=True)
    (project / "app" / "src" / "main" / "assets").mkdir(parents=True, exist_ok=True)
    (project / "app" / "src" / "main" / "res" / "values").mkdir(parents=True, exist_ok=True)

    for index, item in enumerate(sorted(web_root.iterdir())):
        if item.is_file():
            shutil.copy2(item, project / "app" / "src" / "main" / "assets" / item.name)
        elif item.is_dir() and index < 50:
            shutil.copytree(item, project / "app" / "src" / "main" / "assets" / item.name, dirs_exist_ok=True)

    compile_sdk = _compile_sdk()
    app_id = "com.codedoctor.generated.app" + re.sub(r"[^a-z0-9]", "", build_id.lower())[-10:]
    (project / "settings.gradle").write_text(
        "pluginManagement { repositories { google(); mavenCentral(); gradlePluginPortal() } }\n"
        "dependencyResolutionManagement {\n"
        "  repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)\n"
        "  repositories { google(); mavenCentral() }\n"
        "}\n"
        "rootProject.name = 'CodeDoctorGeneratedApp'\n"
        "include(':app')\n"
    )
    (project / "build.gradle").write_text(
        "plugins { id 'com.android.application' version '8.7.3' apply false }\n"
    )
    (project / "gradle.properties").write_text(
        "android.useAndroidX=true\nandroid.nonTransitiveRClass=true\n"
        "org.gradle.jvmargs=-Xmx2g -Dfile.encoding=UTF-8\n"
    )
    (project / "app" / "build.gradle").write_text(
        "plugins { id 'com.android.application' }\n"
        "android {\n"
        f"  namespace '{app_id}'\n"
        f"  compileSdk {compile_sdk}\n"
        "  defaultConfig {\n"
        f"    applicationId '{app_id}'\n"
        "    minSdk 24\n"
        f"    targetSdk {compile_sdk}\n"
        "    versionCode 1\n"
        "    versionName '1.0'\n"
        "  }\n"
        "  buildTypes {\n"
        "    release { minifyEnabled false }\n"
        "  }\n"
        "  configurations.configureEach {\n"
        "    exclude group: 'org.jetbrains.kotlin', module: 'kotlin-stdlib-jdk7'\n"
        "    exclude group: 'org.jetbrains.kotlin', module: 'kotlin-stdlib-jdk8'\n"
        "  }\n"
        "  compileOptions {\n"
        "    sourceCompatibility JavaVersion.VERSION_17\n"
        "    targetCompatibility JavaVersion.VERSION_17\n"
        "  }\n"
        "}\n"
        "dependencies {\n"
        "  implementation 'androidx.appcompat:appcompat:1.7.0'\n"
        "  implementation 'androidx.webkit:webkit:1.12.1'\n"
        "}\n"
    )
    (project / "app" / "src" / "main" / "AndroidManifest.xml").write_text(
        "<?xml version=\"1.0\" encoding=\"utf-8\"?>\n"
        "<manifest xmlns:android=\"http://schemas.android.com/apk/res/android\">\n"
        "  <uses-permission android:name=\"android.permission.INTERNET\" />\n"
        f"  <application android:label=\"CodeDoctor App\" android:usesCleartextTraffic=\"true\" android:allowBackup=\"true\">\n"
        "    <activity android:name=\".MainActivity\" android:exported=\"true\"\n"
        "      android:configChanges=\"orientation|screenSize|keyboardHidden\">\n"
        "      <intent-filter>\n"
        "        <action android:name=\"android.intent.action.MAIN\" />\n"
        "        <category android:name=\"android.intent.category.LAUNCHER\" />\n"
        "      </intent-filter>\n"
        "    </activity>\n"
        "  </application>\n"
        "</manifest>\n"
    )
    (project / "app" / "src" / "main" / "java" / "com" / "codedoctor" / "generated" / "MainActivity.java").write_text(
        f"package {app_id};\n\n"
        "import android.annotation.SuppressLint;\n"
        "import android.os.Bundle;\n"
        "import android.webkit.WebSettings;\n"
        "import android.webkit.WebView;\n"
        "import androidx.appcompat.app.AppCompatActivity;\n"
        "import androidx.webkit.WebViewAssetLoader;\n\n"
        "public class MainActivity extends AppCompatActivity {\n"
        "  private WebView webView;\n\n"
        "  @SuppressLint(\"SetJavaScriptEnabled\")\n"
        "  @Override protected void onCreate(Bundle savedInstanceState) {\n"
        "    super.onCreate(savedInstanceState);\n"
        "    WebViewAssetLoader loader = new WebViewAssetLoader.Builder()\n"
        "      .addPathHandler(\"/assets/\", new WebViewAssetLoader.AssetsPathHandler(this))\n"
        "      .build();\n"
        "    webView = new WebView(this);\n"
        "    WebSettings settings = webView.getSettings();\n"
        "    settings.setJavaScriptEnabled(true);\n"
        "    settings.setDomStorageEnabled(true);\n"
        "    webView.setWebViewClient(new androidx.webkit.WebViewClientCompat() {\n"
        "      @Override public android.webkit.WebResourceResponse shouldInterceptRequest(\n"
        "          WebView view, android.webkit.WebResourceRequest request) {\n"
        "        return loader.shouldInterceptRequest(request.getUrl());\n"
        "      }\n"
        "    });\n"
        "    webView.loadUrl(\"https://appassets.androidplatform.net/assets/index.html\");\n"
        "    setContentView(webView);\n"
        "  }\n"
        "}\n"
    )
    logger.write(f"Generated WebView wrapper with compileSdk {compile_sdk} and applicationId {app_id}")
    return project


def _compile_sdk() -> int:
    android_home = _find_android_home()
    if android_home:
        platforms = _versions(Path(android_home) / "platforms")
        numbers = []
        for name in platforms:
            match = re.match(r"android-(\d+)", name)
            if match:
                numbers.append(int(match.group(1)))
        stable = [number for number in numbers if number <= 36]
        if stable:
            return max(stable)
        if numbers:
            return min(numbers)
    return 34


def find_apk(build_dir: Path) -> Path | None:
    candidates: list[Path] = []
    for pattern in (
        "app/build/outputs/apk/**/*.apk",
        "android/app/build/outputs/apk/**/*.apk",
        "build/app/outputs/flutter-apk/*.apk",
        "build/app/outputs/apk/**/*.apk",
        "**/build/outputs/apk/**/*.apk",
    ):
        candidates.extend(Path(path) for path in glob.glob(str(build_dir / pattern), recursive=True))
    candidates = [path for path in candidates if path.is_file() and path.stat().st_size > 1024]
    if not candidates:
        return None
    return max(candidates, key=lambda path: path.stat().st_mtime)


def artifact_path(build_id: str) -> Path:
    with db.db() as conn:
        row = conn.execute("SELECT artifact_path FROM builds WHERE id = ?", (build_id,)).fetchone()
    if row is None or not row["artifact_path"]:
        raise FileNotFoundError("No APK artifact for this build")
    path = config.DATA_DIR / row["artifact_path"]
    if not path.is_file():
        raise FileNotFoundError("APK artifact is missing on disk")
    return path
