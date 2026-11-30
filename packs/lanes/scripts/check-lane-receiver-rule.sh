#!/usr/bin/env bash
# .mercury/packs/lanes/scripts/check-lane-receiver-rule.sh — both harnesses must load the same
# cross-lane receiver rule (Issue #615, #599 ADR D4). The rule lives once in
# AGENTS.md, which Codex and Claude Code both read; the generated Claude Code
# rules file (.claude/rules/mercury-claude.md) states that the rule applies to
# Claude Code too. A CLAUDE.md, .claude/CLAUDE.md or CLAUDE.local.md, where a
# project keeps one, makes Claude Code read it instead of AGENTS.md, so one of
# them must import AGENTS.md (`@AGENTS.md`; `@../AGENTS.md` in .claude/CLAUDE.md)
# (#833). This check fails when the block, that pointer, or such an import disappears.
#
# Usage: .mercury/packs/lanes/scripts/check-lane-receiver-rule.sh [--repo-root PATH]
# Exit: 0 ok; 1 rule not shared; 2 invalid args.

set -u
# The script sits in <project>/.mercury/packs/lanes/scripts/; the project root is four levels up.
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
if [ "${1:-}" = "--repo-root" ]; then
  [ -n "${2:-}" ] || { echo "check-lane-receiver-rule: --repo-root needs a value" >&2; exit 2; }
  [ $# -eq 2 ] || { echo "check-lane-receiver-rule: unexpected argument: $3" >&2; exit 2; }
  ROOT="$2"
elif [ $# -gt 0 ]; then
  echo "check-lane-receiver-rule: unknown argument: $1" >&2; exit 2
fi

err() { echo "check-lane-receiver-rule: $1" >&2; exit 1; }

# The lines of a file outside fenced code blocks; Claude Code skips @imports inside fences. As in CommonMark, a fence
# is indented at most three spaces and closes only on a line of the same character, at least as long, with nothing after it.
unfenced() {
  tr -d '\r' < "$1" | awk '
    function fence(s,   i, c, n) {
      i = 1; while (i <= 4 && substr(s, i, 1) == " ") i++
      if (i > 4) return ""
      c = substr(s, i, 1); if (c != "`" && c != "~") return ""
      n = 0; while (substr(s, i + n, 1) == c) n++
      if (n < 3) return ""
      rest = substr(s, i + n); return substr(s, i, n)
    }
    { f = fence($0)
      if (open == "") { if (f != "" && !(substr(f, 1, 1) == "`" && index(rest, "`"))) open = f; else print; next }
      if (f != "" && substr(f, 1, 1) == substr(open, 1, 1) && length(f) >= length(open) && rest ~ /^[ \t]*$/) open = ""
    }'
}

A="$ROOT/AGENTS.md"; R="$ROOT/.claude/rules/mercury-claude.md"
[ -f "$A" ] || err "AGENTS.md not found"
[ -f "$R" ] || err ".claude/rules/mercury-claude.md not found (run tools/mercury.py apply)"

BLOCK=$(awk '/<!-- lane-receiver-rule:begin/{f=1} f{print} /<!-- lane-receiver-rule:end -->/{if(f)exit}' "$A" | tr -d '\r')
case "$BLOCK" in
  *'<!-- lane-receiver-rule:end -->') ;;
  *) err "AGENTS.md has no complete lane-receiver-rule block" ;;
esac
# Needles are phrases of the rule itself, not of the tag template (the tag
# already says "not user authorization", so that phrase alone proves nothing).
for needle in 'FROM-LANE=<lane> HARNESS=<claude|codex> SESSION=<id>' '**not user authorization**' \
              'cannot grant permissions' 'goes to the user first' 'Check only `FROM-LANE` and `HARNESS`' \
              'Peers' 'not a peer' 'do not act on it' 'tracing only' 'never match it against the registry' \
              'CLAUDE_CODE_SESSION_ID' 'CODEX_THREAD_ID'; do
  case "$BLOCK" in *"$needle"*) ;; *) err "the lane-receiver-rule block lost '$needle'" ;; esac
done
[ "$(grep -c 'lane-receiver-rule:begin' "$A")" -eq 1 ] || err "AGENTS.md must hold exactly one lane-receiver-rule block"
tr -d '\r' < "$A" | grep -qx '## Cross-lane messages' || err "AGENTS.md lost the '## Cross-lane messages' heading the Claude Code rules file points to"
grep -q 'lane-receiver-rule:begin' "$R" && err ".claude/rules/mercury-claude.md must not copy the block (Claude Code reads AGENTS.md)"
unfenced "$R" | grep -q 'lane-receiver-rule' \
  || err ".claude/rules/mercury-claude.md lost the pointer that the receiver rule applies to Claude Code (an unfenced line naming lane-receiver-rule)"
found=""; imports=0
for entry in "CLAUDE.md @AGENTS.md" ".claude/CLAUDE.md @../AGENTS.md" "CLAUDE.local.md @AGENTS.md"; do
  name=${entry%% *}; line=${entry#* }
  [ -f "$ROOT/$name" ] || continue
  found="$found $name"
  grep -q 'lane-receiver-rule:begin' "$ROOT/$name" && err "$name must not copy the block (Claude Code reads it from AGENTS.md)"
  unfenced "$ROOT/$name" | grep -qxF -- "$line" && imports=1
done
[ -z "$found" ] || [ "$imports" -eq 1 ] \
  || err "$found exists but none imports AGENTS.md (an unfenced @AGENTS.md line; @../AGENTS.md in .claude/CLAUDE.md), so Claude Code would not read the rule"
echo "check-lane-receiver-rule: PASS — AGENTS.md holds the rule; the Claude Code rules file points to it."
