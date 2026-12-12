#!/usr/bin/env bash
# Start CodeDoctor AI from Antigem.
#
# Usage:
#   bash scripts/antigem-start.sh              # foreground, Ctrl+C to stop
#   bash scripts/antigem-start.sh --bg         # background + log file
#   bash scripts/antigem-start.sh --port 8080  # custom port
#   bash scripts/antigem-start.sh --host 0.0.0.0  # reachable from other devices
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/antigem-common.sh
. "$SCRIPT_DIR/antigem-common.sh"

BACKGROUND=0
CLI_PORT=""
CLI_HOST=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    --bg|--background) BACKGROUND=1 ;;
    --port) [ "$#" -ge 2 ] || antigem_die "--port needs a value"; CLI_PORT="$2"; shift ;;
    --host) [ "$#" -ge 2 ] || antigem_die "--host needs a value"; CLI_HOST="$2"; shift ;;
    -h|--help) sed -n '2,8p' "$0"; exit 0 ;;
    *) antigem_die "unknown option: $1" ;;
  esac
  shift
done

antigem_load_env
PORT="${CLI_PORT:-$(antigem_port)}"
HOST="${CLI_HOST:-${CODEDOCTOR_HOST:-127.0.0.1}}"
HEALTH_HOST="$HOST"
[ "$HEALTH_HOST" = "0.0.0.0" ] && HEALTH_HOST="127.0.0.1"
HEALTH_URL="http://$HEALTH_HOST:$PORT/api/health"

antigem_check_proot

if curl -fsS --max-time 2 "$HEALTH_URL" >/dev/null 2>&1; then
  echo "CodeDoctor AI is already running: http://$HEALTH_HOST:$PORT"
  exit 0
fi

[ -f "$ANTIGEM_ROOT/frontend/dist/index.html" ] || antigem_die \
  "frontend/dist is missing. Run: bash scripts/antigem-setup.sh"

mkdir -p "$ANTIGEM_STATE_DIR"
PIDFILE="$ANTIGEM_STATE_DIR/server.pid"
LOGFILE="$ANTIGEM_STATE_DIR/server.log"

# Refuse to silently replace a tracked instance that is still alive.
if [ -f "$PIDFILE" ]; then
  OLD_PID="$(cat "$PIDFILE" 2>/dev/null || true)"
  if [ -n "$OLD_PID" ] && kill -0 "$OLD_PID" 2>/dev/null; then
    antigem_die "a server process is already tracked (PID $OLD_PID). Run: bash scripts/antigem-stop.sh"
  fi
  rm -f "$PIDFILE"
fi

INNER="ANTIGEM_CLI_PORT=$(printf '%q' "$PORT") ANTIGEM_CLI_HOST=$(printf '%q' "$HOST") exec bash scripts/antigem/run-server.sh"

if [ "$BACKGROUND" -eq 1 ]; then
  : > "$LOGFILE"
  setsid nohup proot-distro login "$ANTIGEM_DISTRO" -- bash -lc \
    "cd $(printf '%q' "$ANTIGEM_PROOT_ROOT") && $INNER" \
    >>"$LOGFILE" 2>&1 </dev/null &
  SERVER_PID=$!
  echo "$SERVER_PID" > "$PIDFILE"
  echo "Starting CodeDoctor AI in the background (PID $SERVER_PID)..."
  for ((i = 0; i < 45; i++)); do
    if curl -fsS --max-time 2 "$HEALTH_URL" >/dev/null 2>&1; then
      echo "Ready: http://$HEALTH_HOST:$PORT"
      echo "Logs:  $LOGFILE"
      echo "Stop:  bash scripts/antigem-stop.sh"
      exit 0
    fi
    if ! kill -0 "$SERVER_PID" 2>/dev/null; then
      break
    fi
    sleep 1
  done
  echo "error: the server did not become healthy. Last log lines:" >&2
  tail -n 30 "$LOGFILE" >&2 || true
  rm -f "$PIDFILE"
  exit 1
fi

echo "Starting CodeDoctor AI in the foreground. Press Ctrl+C to stop."
echo "Open: http://$HEALTH_HOST:$PORT"
exec proot-distro login "$ANTIGEM_DISTRO" -- bash -lc \
  "cd $(printf '%q' "$ANTIGEM_PROOT_ROOT") && $INNER"
