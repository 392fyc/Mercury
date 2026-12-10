#!/usr/bin/env bash
# Regression for the existing entry point after moving inventory to the git-safe pack.
set -eu

repo=$(cd "$(dirname "$0")/.." && pwd)
before=$(git -C "$repo" worktree list --porcelain)
set +e
out=$(bash "$repo/scripts/worktree-reaper.sh" --prune 2>&1)
result=$?
set -e
test "$result" -eq 2
case "$out" in *retire-worktree*) ;; *) exit 1 ;; esac
test "$(git -C "$repo" worktree list --porcelain)" = "$before"
printf '%s\n' 'ok - the legacy batch route preserves worktree registrations'

# An isolated repository with no origin keeps the real audit off the network.
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
fixture="$scratch/repo"
bin="$scratch/bin"
mkdir -p "$bin"
git init --quiet "$fixture"

# Give the reaper a controlled PATH. Restore the real PATH for Python's Git subprocesses.
export REAPER_PYTHON REAPER_PATH="$PATH" REAPER_DIRNAME
REAPER_PYTHON=
for candidate in python3 python; do
  if command -v "$candidate" >/dev/null 2>&1 &&
    "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 9))' >/dev/null 2>&1; then
    REAPER_PYTHON=$(command -v "$candidate")
    break
  fi
done
test -n "$REAPER_PYTHON"
REAPER_DIRNAME=$(command -v dirname)
shell=$(command -v bash)
cat > "$bin/python3" <<'SH'
#!/bin/sh
PATH="$REAPER_PATH" exec "$REAPER_PYTHON" "$@"
SH
cat > "$bin/dirname" <<'SH'
#!/bin/sh
exec "$REAPER_DIRNAME" "$@"
SH
chmod +x "$bin/python3" "$bin/dirname"

run_dry() {
  (cd "$fixture" && PATH="$bin" "$shell" "$repo/scripts/worktree-reaper.sh" --dry-run)
}

fixture_before=$(git -C "$fixture" worktree list --porcelain)
for interpreter in python3 python; do
  out=$(run_dry)
  case "$out" in 'EXCLUDE '*' - main checkout'*) ;; *) printf '%s\n' "$out" >&2; exit 1 ;; esac
  test "$(git -C "$fixture" worktree list --porcelain)" = "$fixture_before"
  printf 'ok - --dry-run inventories the main checkout with only %s on PATH\n' "$interpreter"
  if [ "$interpreter" = python3 ]; then mv "$bin/python3" "$bin/python"; fi
done
rm -- "$bin/python"
result=0
out=$(run_dry 2>&1) || result=$?
test "$result" -eq 2
case "$out" in *'neither python3 nor python was found'*) ;; *) printf '%s\n' "$out" >&2; exit 1 ;; esac
printf '%s\n' 'ok - --dry-run reports a missing interpreter'
