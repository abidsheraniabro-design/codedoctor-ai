#!/usr/bin/env bash
# Install the `codedoctor` command into Antigem's $PREFIX/bin so it is on PATH.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BIN_DIR="${CODEDOCTOR_BIN_DIR:-${PREFIX:-/data/user/0/ai.antigem/files/usr}/bin}"

[ -d "$BIN_DIR" ] || { echo "error: $BIN_DIR does not exist" >&2; exit 1; }
chmod +x "$ROOT/scripts/codedoctor" "$ROOT/scripts/antigem-"[a-z]*.sh "$ROOT/scripts/antigem/"*.sh

# Android has no /usr/bin/env, so build a tiny launcher with the real bash path.
BASH_BIN="$(command -v bash)"
rm -f "$BIN_DIR/codedoctor"
cat > "$BIN_DIR/codedoctor" <<EOF
#!$BASH_BIN
exec "$BASH_BIN" "$ROOT/scripts/codedoctor" "\$@"
EOF
chmod 0755 "$BIN_DIR/codedoctor"

echo "Installed: $BIN_DIR/codedoctor -> $ROOT/scripts/codedoctor"
echo
echo "Try:"
echo "  codedoctor            # start if needed, then open the browser"
echo "  codedoctor status"
echo "  codedoctor doctor"
echo "  codedoctor stop"
