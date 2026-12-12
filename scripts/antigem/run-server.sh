#!/usr/bin/env bash
# Starts CodeDoctor AI inside the Ubuntu container. Invoked by antigem-start.sh.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

# Load configuration written by the user (never required to start).
for file in "$ROOT/.env" "$ROOT/backend/.env"; do
  if [ -f "$file" ]; then
    set -a
    # shellcheck disable=SC1090
    . "$file"
    set +a
  fi
done

HOST="${ANTIGEM_CLI_HOST:-${CODEDOCTOR_HOST:-127.0.0.1}}"
PORT="${ANTIGEM_CLI_PORT:-${CODEDOCTOR_PORT:-8000}}"
VENV="${CD_VENV:-/root/cdvenv}"

# Relative data paths are interpreted from backend/ because that is uvicorn's
# working directory. This keeps ./data in .env working the same as Docker/docs.
DATA_DIR="${CODEDOCTOR_DATA_DIR:-$ROOT/backend/data}"
case "$DATA_DIR" in
  ./*) DATA_DIR="$ROOT/backend/${DATA_DIR#./}" ;;
esac
DB_PATH="${CODEDOCTOR_DB:-$DATA_DIR/codedoctor.db}"
case "$DB_PATH" in
  ./*) DB_PATH="$ROOT/backend/${DB_PATH#./}" ;;
esac
export CODEDOCTOR_DATA_DIR="$DATA_DIR" CODEDOCTOR_DB="$DB_PATH"

# Android toolchain autodetection for real APK builds.
if [ -z "${JAVA_HOME:-}" ] && command -v java >/dev/null 2>&1; then
  JAVA_HOME="$(dirname "$(dirname "$(readlink -f "$(command -v java)")")")"
fi
if [ -z "${ANDROID_HOME:-}" ]; then
  for candidate in /root/android-sdk "$HOME/android-sdk"; do
    if [ -d "$candidate/platforms" ]; then
      ANDROID_HOME="$candidate"
      break
    fi
  done
fi
if [ -n "${ANDROID_HOME:-}" ] && [ -d "$ANDROID_HOME" ]; then
  export ANDROID_HOME ANDROID_SDK_ROOT="$ANDROID_HOME"
  export PATH="$ANDROID_HOME/cmdline-tools/latest/bin:$ANDROID_HOME/platform-tools:$PATH"
fi
[ -d /root/tools/node/bin ] && export PATH="/root/tools/node/bin:$PATH"
export PATH="/usr/local/bin:$PATH"

if [ ! -x "$VENV/bin/uvicorn" ]; then
  echo "error: Python environment missing at $VENV" >&2
  echo "Run: bash scripts/antigem-setup.sh" >&2
  exit 1
fi
if [ ! -f "$ROOT/frontend/dist/index.html" ]; then
  echo "error: frontend build missing (frontend/dist/index.html)" >&2
  echo "Run: bash scripts/antigem-setup.sh   (or --rebuild after an update)" >&2
  exit 1
fi

if [ "${CODEDOCTOR_SECRET:-dev-only-change-me}" = "dev-only-change-me" ]; then
  printf 'warning: CODEDOCTOR_SECRET is not set; using the development key.\n'
  printf '         AI API keys stored now are not protected by a custom secret.\n\n'
fi

# Fail with a clear message instead of a raw uvicorn traceback.
if ! "$VENV/bin/python" - "$HOST" "$PORT" <<'PY'
import socket
import sys

host, port = sys.argv[1], int(sys.argv[2])
probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
try:
    probe.bind((host, port))
except OSError:
    sys.exit(1)
finally:
    probe.close()
PY
then
  echo "error: $HOST:$PORT is already in use." >&2
  echo "Stop the running instance with: bash scripts/antigem-stop.sh" >&2
  exit 1
fi

printf 'CodeDoctor AI starting\n'
printf '  URL       http://%s:%s\n' "$HOST" "$PORT"
printf '  data      %s\n' "$DATA_DIR"
if [ -n "${CODEDOCTOR_API_TOKEN:-}" ]; then
  printf '  security  API token required - enter it on the Settings page\n'
fi
if [ -n "${ANDROID_HOME:-}" ]; then
  printf '  android   %s\n' "$ANDROID_HOME"
else
  printf '  android   toolchain not found (APK builds will report the missing pieces)\n'
fi
if [ "$HOST" = "0.0.0.0" ]; then
  printf '  warning   listening on all interfaces; use an API token on shared networks\n'
fi
printf '\n'

cd "$ROOT/backend"
UVICORN_ARGS=(app.main:app --host "$HOST" --port "$PORT" --proxy-headers)
if [ "${CODEDOCTOR_RELOAD:-0}" = "1" ]; then
  UVICORN_ARGS+=(--reload)
fi
exec "$VENV/bin/uvicorn" "${UVICORN_ARGS[@]}"
