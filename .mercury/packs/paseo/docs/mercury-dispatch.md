# Dispatching agents in Paseo

Installed by Mercury (pack `paseo`) at `.mercury/packs/paseo/docs/mercury-dispatch.md`; do not edit the installed copy.
Mercury Issues #831 and #833.

Paseo is the orchestration layer: the main agent creates executor and reviewer agents in it and exchanges messages
with them. These rules say how the main agent does that so that the project's Git, review and cost rules still hold.
Each rule gives its reason. Scope, evidence and completion follow `mercury-task-contract.md`; this page adds only what
dispatching through Paseo needs. It depends on a controlled Git entry for the main agent's Git writes: the `git-safe`
pack, or an equivalent the project names.

**Before agents get Paseo's MCP tools.** The command rules of this pack check shell commands only and cannot stop
an MCP tool call. So the user's Paseo configuration (`paseoTools.disabledTools`) must leave out the tools that would
let an agent act on the control plane: the permission tools (such as `respond_to_permission`), mode changes,
schedules and heartbeats, the terminal tools (`create_terminal` with `send_terminal_keys` runs commands in a Paseo
terminal, outside the host's shell rules), `create_workspace`, `archive_workspace`, `kill_agent` and
`update_agent`. An agent session confirms that they are not offered before it relies on Paseo.
`list_pending_permissions` only reads; whether it stays offered is the user's decision. Neither the tool list nor
the command rules isolate the daemon: any agent with a shell on the same machine, with or without Paseo's MCP
tools, can still connect to it directly. These measures only close the tool-call and command paths. Isolating the
daemon is not delivered: it needs host-side measures outside this pack, verified in a real session. Nor is it
verified whether Paseo caps the permission mode of an agent created through its tools: leaving out mode changes
does not stop an agent that can create agents from starting one in a looser mode. Until the user has tested both,
enabling Paseo's MCP tools for agents is the user's decision, and only agents the user trusts not to connect to the
daemon or create looser agents run in Paseo.

## Rules

1. **Name the provider and the model when creating an agent.** Never rely on a provider's default model: the default
   may be an expensive one, and an unstated choice cannot be reviewed or repeated.
2. **Executors change only the working tree.** When a check needs staging or any other Git write, the executor stops and
   hands the check back with the reason. It never constructs a substitute index or repository (`GIT_INDEX_FILE`,
   `GIT_DIR`, `GIT_WORK_TREE`, `update-index`, `read-tree` and the like). The main agent stages the work during
   acceptance through the controlled Git entry and then runs every check on the real index. Reason: checks such as the
   installer's read the file list from the Git index, and a copied index hides what the real one holds.
3. **Before deleting or renaming a CI job, read every required check in force on the target branch.** Query them
   read-only: branch protection (`gh api repos/<owner>/<repo>/branches/<branch>/protection/required_status_checks`)
   and the rulesets that apply, repository and organization ones included
   (`gh api repos/<owner>/<repo>/rules/branches/<branch>`, its `required_status_checks` rules). If the job is on
   either list, or a list cannot be read in full, stop and report: only the user changes branch protection and
   rulesets, and a missing required check blocks every merge.
4. **Fingerprint the worktree around read-only reviews.** First stage the whole candidate, new files included, so that
   the staged diff carries all of it. Then, before and after a reviewer runs, record the branch, the full `HEAD`
   commit, hashes of the full staged diff, the full unstaged diff and the submodules' changes, the untracked paths, and
   compare the two records; any difference means something changed. Without `HEAD`, a branch that moved from one
   clean commit to another would look unchanged. Untracked files are then not part of the candidate; their path list
   only shows files that appeared or disappeared. Statistics and file counts are not enough: replacing one line keeps
   both. The reviewer's guards check commands, they do not isolate it. Run it from the task worktree's root both
   times (bash; a nonzero exit means the fingerprint is incomplete and must not be compared):

   ```bash
   ( set -o pipefail
     git branch --show-current &&
     git rev-parse HEAD &&
     u=$(git submodule foreach --quiet --recursive 'git ls-files --others --exclude-standard') &&
     test -z "$u" &&
     git diff --cached --binary --no-textconv --no-ext-diff --ignore-submodules=none | sha256sum &&
     git diff --binary --no-textconv --no-ext-diff --ignore-submodules=none | sha256sum &&
     git submodule foreach --quiet --recursive 'echo "$displaypath"; git rev-parse HEAD && echo staged &&
       git diff --cached --binary --no-textconv --no-ext-diff --ignore-submodules=none && echo unstaged &&
       git diff --binary --no-textconv --no-ext-diff --ignore-submodules=none' | sha256sum &&
     git ls-files --others --exclude-standard )
   ```

   The steps are chained with `&&` instead of relying on `set -e`, which a host can switch off: in Claude Code's Bash
   tool, `( set -e; false; echo reached )` printed `reached` and exited 0. The diffs hash raw content: without
   `--binary` a binary file shows only a fixed "Binary files differ" line, and by default a text conversion or an
   external diff driver configured for a file type can show nothing for a real change. `--ignore-submodules=none`
   overrides a submodule's `ignore` setting (for example `ignore = dirty`). The top-level diff shows a submodule only
   as its commit with a `-dirty` mark, so the `submodule foreach` line hashes each initialized submodule, at any depth,
   in its own directory with the same options: its `HEAD`, its staged diff and its unstaged diff. (Git's
   `--submodule=diff` is not enough: it runs the inner diff without these options, so a second change to a binary file
   in a submodule left the hash unchanged.) Untracked files inside a submodule appear in none of these, so the command
   stops with a nonzero exit when a submodule has untracked files: clean them, or stage what belongs to the
   candidate, and fingerprint again. Files marked `assume-unchanged` or `skip-worktree` in the index are not compared.
   The fingerprint covers the changes Git sees, not the bytes on disk: Git normalizes line endings by `.gitattributes`
   and `core.autocrlf`, so rewriting a `text eol=lf` script with CRLF endings can leave it unchanged. Where the exact
   bytes of a file matter, hash that file directly as well (`sha256sum <file>`).
5. **Create Codex reviewers on Windows in `auto-review` mode.** In the default mode even read-only `git` commands ask
   for approval, and an orchestrating agent cannot always approve them on the user's behalf, so the review stalls.
   Even so, a command that has to run outside the sandbox can still wait for the user's approval. When the
   reviewer's sandbox cannot run Git in the worktree (on Windows the worktree's owner can differ from the sandbox
   user), export the candidate diff with the fingerprint's options (`git diff --cached --binary --no-textconv
   --no-ext-diff --ignore-submodules=none <base>`) into an ignored file in the worktree (for example
   `.tmp/<task>/full.diff`) and give its path and fingerprint in the prompt, so that only the opening and closing
   fingerprint checks run outside the sandbox. Record the exported file's `sha256sum` at dispatch and compare it again
   after the reviewer's final report: the worktree fingerprint does not cover an ignored file, so a changed export
   would otherwise go unnoticed.
6. **The main agent may apply a reviewer's exact one-line documentation fix itself.** This holds when the reviewer
   gave the exact text and the main agent verified it; say so in the pull request.
7. **Keep writes and read-only checks in separate commands.** When a permission check refuses a combined command, it
   is not clear which step it refused.
8. **Message an agent you did not create before relying on its completion notice.** Paseo notifies the agent that
   created another one. When the main agent takes over an agent it did not create, it sends that agent one message
   first to register for the notice; otherwise it queries the agent's state itself, with a stated deadline.
9. **Bind every executor and reviewer to the task worktree.** Before creating the agent, list the workspaces and
   confirm that the chosen `workspaceId` points at the task's existing worktree (compare its absolute directory).
   Then create the agent with that `workspaceId` and check that the working directory reported on creation is that
   worktree. Reason: agent creation starts the first prompt at once, so a wrong workspace would already be running
   commands before a later check; and when `workspaceId` is left out, Paseo's agent creation inherits the caller's
   workspace, which for the main session is the main checkout. When no such workspace exists, ask the user to open the
   worktree in the Paseo app with "Existing worktree". Do not rely on `paseo run --cwd`: on its own it does not
   guarantee that the agent is bound to the intended workspace. Do not let Paseo create a worktree. Fall back only
   with the user's explicit consent, asked for beforehand and noted in the pull request: a main-checkout workspace,
   every shell command starting with `cd <worktree> && `, every file tool given absolute worktree paths (a `cd` does
   not move file edit tools), and a check after delivery that the main checkout is still clean.
10. **Test where nothing is changing, and only as much as is needed locally.** An executor runs only the test files
   directly related to its own change. The main agent runs the quick checks locally (the installer's `check`, the
   knowledge-base check, the tool-call lint, the test-coverage check) and the related test files; the full slow suites
   run in CI on Linux and Windows, and run locally only for what CI does not cover. Never run tests in a worktree
   while an agent is changing it: wait until the executor has delivered and is idle. Reason: a test run that reads
   half-edited files reports false failures. Guard code is proven in the real environment as well (for example a new
   Git entry option is used for the pull request's own commit).
11. **Keep role agents across tasks, within rule 9.** Executor and reviewer agents of a project are not archived when a
   task ends; their context about the project is worth keeping. Reuse one for a later task only after confirming that
   its `workspaceId` and working directory are that task's worktree: Paseo binds an agent to a workspace when it is
   created, and neither messaging nor updating an agent can move it, so a task in a new worktree gets a new agent in
   that worktree's workspace, given the context it needs. Also replace one when its context has grown too large, its
   cost per turn no longer pays, or the kind of work changes, and say why.

Prompts: the Windows `paseo.cmd` wrapper cuts a command-line prompt at the first line break and at double quotes. Send
multi-line prompts through Paseo's own tools or the app, or put the task in an ignored file inside the project (for
example `.tmp/<task>/task.md`) and send a one-line prompt that points to it.

## Executor template

```text
Reply in <language>. Explain for a reader outside the task: plain words, terms defined, every point backed by
evidence. Reason from the goal, the hard constraints and verified facts; mark unverified assumptions.

Goal: <what must be true when you are done; Issue #<n>>
Paseo workspace: <workspaceId of the task worktree>; working directory: <absolute path of the task worktree>.
Use absolute paths inside that worktree for every file read and edit.
You may write: <paths or globs>. Nothing else, and never the main checkout.

Hard constraints:
- No Git writes: no add, commit, push, stash, reset, checkout, branch switch, worktree creation or GitHub write.
- Never construct a substitute index or repository (GIT_INDEX_FILE, GIT_DIR, GIT_WORK_TREE, update-index,
  read-tree). If a check needs staging or any Git write, stop, name the check and the reason in the report, and
  hand it back.
- Do not read .env* or credential files; do not change user-level configuration.
- After editing pack sources, regenerate generated files with the project's installer; never edit them by hand.
- <task-specific limits>

Read first: <project instructions, governing KB documents, the files to change, the Issue>
Acceptance checks (run them and report the output): <commands; only the test files directly related to
your change, never the full slow suites>

Report: what changed, grouped by goal; how every reference to deleted or renamed content was handled; each check
with its command and key output; what you could not do and what needs the main agent's decision; `git status
--short` and `git diff --stat`.
```

## Read-only reviewer template

```text
Reply in <language>. Explain for a reader outside the task: plain words, terms defined, every point backed by
evidence. Reason from the goal, the hard constraints and verified facts; mark unverified assumptions.

You are a read-only reviewer: change no file, run no Git write, write nothing to GitHub.

Candidate:
- Paseo workspace: <workspaceId of the task worktree>; worktree: <absolute path>; branch: <branch>
- Base commit: <full sha>; candidate: <full HEAD sha> plus <the staged diff, or "nothing staged">
- Fingerprint at dispatch: HEAD <full sha>; staged diff sha256 <hash>; unstaged diff <hash or "empty">; submodules
  <hash>; untracked <paths, or "none">. Check it at the start and at the end and report any difference.
- Issue scope: #<n>: <goal and acceptance criteria>; out of scope: <...>

Review focus: <behaviour, security or permission changes, rule text, cross-references, tests>
Inspect the artifacts yourself: the candidate with
`git diff --cached --no-textconv --no-ext-diff --ignore-submodules=none <base>`, so that no submodule commit change
is hidden, listing each changed submodule commit; `git diff` to confirm nothing is left unstaged; the files; the
checks. Do not take the implementer's account as evidence.

Output, each finding with file and line and the evidence:
- Blocking: violated requirements and concrete reachable defects.
- Should fix: real problems that do not block.
- Optional: improvements.
End with the requirements you could not cover.
```

The reviewer prompt does not include the main agent's own conclusions, so the review stays independent.

A reviewer created in Paseo is a separate session, not the host's native subagent, and the host's read-only guard
does not bind it to the candidate. Its review counts for the git-safe pack's merge gate only when it was created
with this template and the rule 4 fingerprint, taken by the main agent right before dispatch and again after the
reviewer's final report, is the same both times (user decision of 2026-11-30, Mercury #831). Record it with
`reviewer=paseo-agent`, the Paseo agent's ID as `agent_id`, and the complete output of the two fingerprints as
`fingerprint_before` and `fingerprint_after` (the PR procedure lists the other fields); `pre-merge` refuses the
receipt when they differ, are cut short, do not name its head, or show staged or unstaged changes or untracked
files (for the merge gate the candidate is the committed head alone, in a worktree without untracked files), and
in a project that does not select this pack. Files Git ignores are outside the fingerprint: remove a local ignored
file that can change a check's result (for example a `conftest.py`) before the final review. A review created any
other way, or with differing fingerprints, needs a new review of the exact head before merging. Record each review
under what it was.
