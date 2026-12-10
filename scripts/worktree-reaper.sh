#!/usr/bin/env sh
# Mercury's existing read-only entry. The installable audit lives in the git-safe pack.
set -eu

case "$#:$*" in
  '0:'|'1:--dry-run')
    ;;
  '1:--prune')
    printf '%s\n' 'Batch --prune was retired. Inspect with --dry-run, then use git-safe.ps1 retire-worktree for an exact released task.' >&2
    exit 2
    ;;
  *)
    printf 'Usage: %s [--dry-run]\n' "$0" >&2
    exit 2
    ;;
esac

# Probe each name: on Windows "python3" can be a Store placeholder that does not run Python.
python_cmd=
for candidate in python3 python; do
  if command -v "$candidate" >/dev/null 2>&1 &&
    "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 9))' >/dev/null 2>&1; then
    python_cmd=$candidate
    break
  fi
done
if [ -z "$python_cmd" ]; then
  printf '%s\n' 'worktree reaper: Python 3.9 or newer is required; neither python3 nor python was found.' >&2
  exit 2
fi

script_dir=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
exec "$python_cmd" -B "$script_dir/../packs/git-safe/scripts/worktree_audit.py" --with-prs
