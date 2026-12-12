#!/usr/bin/env bash
# Show the exact environment CodeDoctor AI uses inside the Ubuntu container.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/antigem-common.sh
. "$SCRIPT_DIR/antigem-common.sh"

antigem_check_proot
antigem_run "bash scripts/antigem/inner-doctor.sh"

PIDFILE="$ANTIGEM_STATE_DIR/server.pid"
echo
if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE" 2>/dev/null)" 2>/dev/null; then
  echo "background server: running (PID $(cat "$PIDFILE"))"
  echo "log: $ANTIGEM_STATE_DIR/server.log"
else
  echo "background server: not running"
fi
