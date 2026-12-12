#!/usr/bin/env bash
# One-time environment setup for CodeDoctor AI inside Ubuntu (proot-distro).
# Run through ../antigem-setup.sh, or directly inside the container:
#   bash scripts/antigem/inner-setup.sh [--with-android] [--rebuild] [--skip-frontend]
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

WITH_ANDROID=0
REBUILD=0
SKIP_FRONTEND=0
for arg in "$@"; do
  case "$arg" in
    --with-android) WITH_ANDROID=1 ;;
    --rebuild) REBUILD=1 ;;
    --skip-frontend) SKIP_FRONTEND=1 ;;
    -h|--help)
      sed -n '2,4p' "$0"
      exit 0
      ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

say() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
ok() { printf '    \033[1;32mok\033[0m %s\n' "$*"; }

[ "$(id -u)" -eq 0 ] || { echo "Run this inside the proot Ubuntu container as root." >&2; exit 1; }

say "Installing base packages"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends \
  python3 python3-venv python3-pip build-essential \
  curl ca-certificates unzip zip git >/dev/null
ok "python $(python3 -c 'import sys; print(".".join(map(str, sys.version_info[:2])))')"

say "Preparing Python virtual environment"
VENV="${CD_VENV:-/root/cdvenv}"
if [ ! -x "$VENV/bin/python" ]; then
  python3 -m venv "$VENV"
  ok "created $VENV"
else
  ok "reusing $VENV"
fi
"$VENV/bin/pip" install -q --disable-pip-version-check -r backend/requirements.txt
ok "backend dependencies installed"

say "Checking Node.js"
NODE_MAJOR=0
if command -v node >/dev/null 2>&1; then
  NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]' 2>/dev/null || echo 0)"
fi
if [ "$NODE_MAJOR" -lt 20 ]; then
  curl -fsSL https://deb.nodesource.com/setup_20.x | bash - >/dev/null
  apt-get install -y -qq --no-install-recommends nodejs >/dev/null
  NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]')"
fi
ok "node $(node --version), npm $(npm --version)"

if [ "$SKIP_FRONTEND" -eq 0 ]; then
  say "Installing frontend dependencies"
  if [ ! -d frontend/node_modules ] || [ "$REBUILD" -eq 1 ]; then
    (cd frontend && npm ci --no-audit --no-fund)
  fi
  ok "npm packages ready"

  if [ ! -f frontend/dist/index.html ] || [ "$REBUILD" -eq 1 ]; then
    say "Building the production frontend (2-4 minutes on a phone)"
    (cd frontend && npm run build)
  fi
  [ -f frontend/dist/index.html ] || { echo "frontend build missing" >&2; exit 1; }
  ok "frontend/dist ready"
else
  say "Skipping frontend (--skip-frontend)"
fi

if [ "$WITH_ANDROID" -eq 1 ]; then
  say "Installing the Android toolchain (JDK, Gradle, SDK)"
  JAVA_MAJOR=0
  if command -v java >/dev/null 2>&1; then
    JAVA_MAJOR="$(java -version 2>&1 | awk -F'"' '/version/{split($2, v, "."); print v[1]; exit}')"
    [ "$JAVA_MAJOR" = "1" ] && JAVA_MAJOR=8
  fi
  if [ "${JAVA_MAJOR:-0}" -lt 17 ]; then
    apt-get install -y -qq --no-install-recommends openjdk-21-jdk-headless >/dev/null
  fi
  ok "java $(java -version 2>&1 | head -1)"

  if ! command -v gradle >/dev/null 2>&1; then
    curl -fsSLo /tmp/gradle-8.9-bin.zip https://services.gradle.org/distributions/gradle-8.9-bin.zip
    unzip -q /tmp/gradle-8.9-bin.zip -d /opt
    ln -sf /opt/gradle-8.9/bin/gradle /usr/local/bin/gradle
    rm -f /tmp/gradle-8.9-bin.zip
  fi
  ok "gradle $(gradle --version 2>/dev/null | awk '/^Gradle /{print $2; exit}')"

  SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-/root/android-sdk}}"
  mkdir -p "$SDK"
  platforms=("$SDK"/platforms/android-*)
  build_tools=("$SDK"/build-tools/*)
  if [ ! -e "${platforms[0]}" ] || [ ! -e "${build_tools[0]}" ]; then
    curl -fsSLo /tmp/cmdline-tools.zip https://dl.google.com/android/repository/commandlinetools-linux-11076708_latest.zip
    rm -rf /tmp/cmdline-tools
    unzip -q /tmp/cmdline-tools.zip -d /tmp
    mkdir -p "$SDK/cmdline-tools"
    rm -rf "$SDK/cmdline-tools/latest"
    mv /tmp/cmdline-tools "$SDK/cmdline-tools/latest"
    rm -f /tmp/cmdline-tools.zip
    yes | "$SDK/cmdline-tools/latest/bin/sdkmanager" --licenses >/dev/null || true
    "$SDK/cmdline-tools/latest/bin/sdkmanager" \
      "platform-tools" "platforms;android-35" "build-tools;35.0.0" >/dev/null
  fi
  ok "Android SDK at $SDK (platforms: $(ls "$SDK/platforms" 2>/dev/null | tr '\n' ' '))"
  echo "    export ANDROID_HOME=$SDK ANDROID_SDK_ROOT=$SDK  # used automatically by scripts/antigem/run-server.sh"
fi

say "Setup complete"
echo "Start the server from Antigem with:  bash scripts/antigem-start.sh"
echo "Then open:                           http://127.0.0.1:8000"
if [ "$WITH_ANDROID" -eq 0 ]; then
  echo "APK builds need the Android toolchain. Re-run with --with-android when required."
fi
