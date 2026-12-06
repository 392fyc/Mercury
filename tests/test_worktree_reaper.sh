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
