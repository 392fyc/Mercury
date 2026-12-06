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

script_dir=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
exec python -B "$script_dir/../packs/git-safe/scripts/worktree_audit.py" --with-prs
