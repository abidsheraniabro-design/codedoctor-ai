#!/usr/bin/env bash
# Stop a background CodeDoctor AI server started with antigem-start.sh --bg.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/antigem-common.sh
. "$SCRIPT_DIR/antigem-common.sh"

PIDFILE="$ANTIGEM_STATE_DIR/server.pid"
[ -f "$PIDFILE" ] || antigem_die "no background server is tracked. If it runs in the foreground, press Ctrl+C there."

PID="$(cat "$PIDFILE" 2>/dev/null || true)"
if [ -z "$PID" ] || ! kill -0 "$PID" 2>/dev/null; then
  rm -f "$PIDFILE"
  echo "No running background server found (removed stale PID file)."
  exit 0
fi

# setsid made the launcher a process-group leader, so signal the whole group.
kill -TERM -- "-$PID" 2>/dev/null || kill -TERM "$PID" 2>/dev/null || true
for ((i = 0; i < 20; i++)); do
  if ! kill -0 "$PID" 2>/dev/null; then
    break
  fi
  sleep 0.5
done
if kill -0 "$PID" 2>/dev/null; then
  kill -KILL -- "-$PID" 2>/dev/null || kill -KILL "$PID" 2>/dev/null || true
  sleep 1
fi

rm -f "$PIDFILE"
echo "CodeDoctor AI stopped."
