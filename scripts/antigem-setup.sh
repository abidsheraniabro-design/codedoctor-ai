#!/usr/bin/env bash
# One-time setup of CodeDoctor AI inside the Ubuntu proot container.
#
# Usage (from Antigem):
#   bash scripts/antigem-setup.sh                 # app only (analysis, AI, preview)
#   bash scripts/antigem-setup.sh --with-android  # + JDK, Gradle, Android SDK for APKs
#   bash scripts/antigem-setup.sh --rebuild       # rebuild the frontend after an update
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/antigem-common.sh
. "$SCRIPT_DIR/antigem-common.sh"

for arg in "$@"; do
  case "$arg" in
    --with-android|--rebuild|--skip-frontend|-h|--help) ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

antigem_check_proot

echo "Setting up CodeDoctor AI in the '$ANTIGEM_DISTRO' container..."
echo "Project: $ANTIGEM_PROOT_ROOT"
echo

INNER_ARGS=""
for arg in "$@"; do
  INNER_ARGS+=" $(printf '%q' "$arg")"
done
antigem_run "bash scripts/antigem/inner-setup.sh$INNER_ARGS"
