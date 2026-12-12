#!/usr/bin/env bash
# Shared helpers for the Antigem (Android + proot-distro) launchers.
# Sourced by the scripts in this directory; not executed directly.

ANTIGEM_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ANTIGEM_DISTRO="${CODEDOCTOR_DISTRO:-ubuntu}"
ANTIGEM_STATE_DIR="$ANTIGEM_ROOT/.antigem"

antigem_die() {
  printf 'error: %s\n' "$*" >&2
  exit 1
}

# Antigem's host paths appear as /data/user/0/... while proot-distro exposes
# the same files under /data/data/.... Allow an explicit override for unusual
# installs.
antigem_host_to_proot() {
  case "$1" in
    /data/user/0/*) printf '/data/data/%s' "${1#/data/user/0/}" ;;
    /data/data/*) printf '%s' "$1" ;;
    *) printf '%s' "$1" ;;
  esac
}

ANTIGEM_PROOT_ROOT="${CODEDOCTOR_PROOT_PATH:-$(antigem_host_to_proot "$ANTIGEM_ROOT")}"

antigem_check_proot() {
  command -v proot-distro >/dev/null 2>&1 || antigem_die \
    "proot-distro is not installed. In Antigem's package shell run: pkg install proot-distro && proot-distro install ubuntu"
  proot-distro list 2>/dev/null | grep -Eq "^(Installed: )?$ANTIGEM_DISTRO\$|^$ANTIGEM_DISTRO " \
    || proot-distro login "$ANTIGEM_DISTRO" -- true >/dev/null 2>&1 \
    || antigem_die "The '$ANTIGEM_DISTRO' proot distribution is missing. Run: proot-distro install $ANTIGEM_DISTRO"
}

antigem_run() {
  local command="$1"
  proot-distro login "$ANTIGEM_DISTRO" -- bash -lc "cd $(printf '%q' "$ANTIGEM_PROOT_ROOT") && $command"
}

# Loads .env files so the host knows the configured port for health checks.
# The server itself reloads them inside the container.
antigem_load_env() {
  local file
  for file in "$ANTIGEM_ROOT/.env" "$ANTIGEM_ROOT/backend/.env"; do
    [ -f "$file" ] || continue
    set -a
    # shellcheck disable=SC1090
    . "$file"
    set +a
  done
}

antigem_port() {
  printf '%s' "${CODEDOCTOR_PORT:-8000}"
}
