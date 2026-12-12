#!/usr/bin/env bash
# Reports the environment CodeDoctor AI will use inside Ubuntu (proot-distro).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

for file in "$ROOT/.env" "$ROOT/backend/.env"; do
  if [ -f "$file" ]; then
    set -a
    # shellcheck disable=SC1090
    . "$file"
    set +a
  fi
done

VENV="${CD_VENV:-/root/cdvenv}"
DATA_DIR="${CODEDOCTOR_DATA_DIR:-$ROOT/backend/data}"
case "$DATA_DIR" in ./*) DATA_DIR="$ROOT/backend/${DATA_DIR#./}" ;; esac
HOST="${CODEDOCTOR_HOST:-127.0.0.1}"
PORT="${CODEDOCTOR_PORT:-8000}"

row() { printf '  %-18s %s\n' "$1" "$2"; }
have() { command -v "$1" >/dev/null 2>&1; }

echo "CodeDoctor AI - Antigem environment"
echo
row "project" "$ROOT"
row "commit" "$(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo 'not a git checkout')"
row "system" "$(grep -E '^PRETTY_NAME=' /etc/os-release | cut -d= -f2- | tr -d '"')"
row "python" "$(python3 --version 2>/dev/null || echo missing)"
row "venv" "$([ -x "$VENV/bin/python" ] && "$VENV/bin/python" --version 2>/dev/null || echo "missing ($VENV)")"
if [ -x "$VENV/bin/python" ]; then
  row "fastapi" "$("$VENV/bin/python" -c 'import fastapi; print(fastapi.__version__)' 2>/dev/null || echo missing)"
  row "uvicorn" "$("$VENV/bin/python" -c 'import uvicorn; print(uvicorn.__version__)' 2>/dev/null || echo missing)"
fi
row "node" "$(node --version 2>/dev/null || echo missing)"
row "npm" "$(npm --version 2>/dev/null || echo missing)"
row "frontend" "$([ -f frontend/dist/index.html ] && echo "built ($(du -sh frontend/dist | cut -f1))" || echo 'not built')"
row "java" "$(java -version 2>&1 | awk -F'"' '/version/{print $2; exit}' || echo missing)"
row "gradle" "$(gradle --version 2>/dev/null | awk '/^Gradle /{print $2; exit}' || echo missing)"
row "flutter" "$(flutter --version 2>/dev/null | head -1 || echo missing)"

SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-}}"
if [ -z "$SDK" ]; then
  for candidate in /root/android-sdk "$HOME/android-sdk"; do
    [ -d "$candidate/platforms" ] && SDK="$candidate" && break
  done
fi
row "android sdk" "${SDK:-missing}"
if [ -n "${SDK:-}" ]; then
  row "platforms" "$(ls "$SDK/platforms" 2>/dev/null | tr '\n' ' ' | sed 's/ $//')"
  row "build-tools" "$(ls "$SDK/build-tools" 2>/dev/null | tr '\n' ' ' | sed 's/ $//')"
fi

row "data" "$DATA_DIR$([ -d "$DATA_DIR" ] && echo " ($(du -sh "$DATA_DIR" 2>/dev/null | cut -f1))" || echo ' (not created yet)')"
row "database" "$([ -f "${CODEDOCTOR_DB:-$DATA_DIR/codedoctor.db}" ] && echo present || echo 'created on first start')"
row "bind" "$HOST:$PORT"
if python3 - "$HOST" "$PORT" <<'PY' >/dev/null 2>&1
import socket, sys
s = socket.socket()
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
try:
    s.bind((sys.argv[1], int(sys.argv[2])))
except OSError:
    sys.exit(1)
finally:
    s.close()
PY
then
  row "port" "free"
else
  row "port" "in use (server may already be running)"
fi
row "api token" "$([ -n "${CODEDOCTOR_API_TOKEN:-}" ] && echo required || echo 'not required')"
row "ai secret" "$([ "${CODEDOCTOR_SECRET:-dev-only-change-me}" = "dev-only-change-me" ] && echo 'development default' || echo configured)"
row "disk free" "$(df -h /root | awk 'NR==2{print $4}')"
echo
echo "Run 'bash scripts/antigem-setup.sh --with-android' to install anything marked missing."
echo "Run 'bash scripts/antigem-start.sh --bg' and open http://$HOST:$PORT"
