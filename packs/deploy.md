# Deploy pack

`deploy` is optional. It brings every released Mercury commit into a project through a pull request and merges that pull
request without a person when, and only when, [all conditions](#when-the-update-is-merged) hold. It installs two workflows in
`.github/workflows/`:

- `mercury-update.yml` opens or renews the update pull request and merges it.
- `mercury-verify.yml` runs the check `Mercury verify` on every pull request to the integration branch, with a read-only token.
  The installed files must match the recorded Mercury commit, and an update pull request must keep to its limits.

To set it up, choose the parameters, create the GitHub App, and prepare each machine before it checks out the first update.

## Parameters

Set them under `params` in `.mercury/config.json`. The installer refuses a malformed value and says why.

```json
{"integration_branch": "main", "required_checks": ["Unit tests", "Repository contract"],
 "update_schedule": "17 3,10 * * *", "verify_runs_on": ["self-hosted", "Linux", "X64"]}
```

- **`integration_branch`** (required): the branch that update pull requests target.
- **`required_checks`** (required, may be `[]`): the names of the project's own checks that must be green before a merge. The
  installer does not detect a letter that only looks like another one, such as a Cyrillic capital I. A commit status can
  claim a name too. Review every change to this list like code.
- **`update_schedule`** (default `17 3,10 * * *`, that is 03:17 and 10:17 UTC): five cron fields. A new schedule takes effect
  once the rendered workflow reaches the default branch. GitHub can delay or drop scheduled runs. Avoiding the start of the
  hour, as the default does, makes a delay less likely.
- **`verify_runs_on`** (default `ubuntu-latest`): the runner of the `Mercury verify` job only, as one name or a list of labels.

An update pull request may not change `.mercury/config.json`. Change a parameter in an
[ordinary pull request](README.md#updating-a-project).

**A self-hosted runner** executes a workflow that a pull request controls, because its author can change the workflow itself.
Select one only for trusted pull request authors, and only an isolated runner without production credentials, host mounts or
host admin access. A read-only token does not isolate the runner host. Keep workflows of untrusted forks disabled or enforce
an equivalent trust boundary. See
[GitHub's guidance](https://docs.github.com/en/actions/reference/security/secure-use#hardening-for-self-hosted-runners).

## The GitHub App

The project owner sets this up once. A pull request opened with the workflow's own `GITHUB_TOKEN` would not start its checks
by itself.

1. Create the App on the owner account, with the webhook off and installable on that account only. Repository permissions:
   Contents, Pull requests and Workflows read and write; Checks and Commit statuses read-only. GitHub adds Metadata read-only.
2. Install it on the downstream repositories only (choose "Only select repositories").
3. In each downstream repository, set the variable `MERCURY_APP_CLIENT_ID` to the App's Client ID, not the App ID, and the
   secret `MERCURY_APP_PRIVATE_KEY` to the whole `.pem` file. Never commit the key or send it anywhere else.

The workflow narrows its token to the current repository and these five permissions, even if the App holds more.

**Who can use the token.** Anyone with write access to the repository can start the update workflow on any branch, from the
Actions tab or with `gh workflow run --ref <branch>`. It then runs with the App token and with the workflow file of that
branch. The design already trusts write access. Do not assume that only the integration branch can reach the token.

## Before a machine checks out an update

An update can add `.claude/settings.json`, `.codex/config.toml` or `.pi/settings.json` to the repository. CI cannot see private
copies that local or global ignore rules hide. Before the first checkout of the update on each machine, check all worktrees
and move private settings aside. Use git-safe where it is installed. Its fast-forward refuses to overwrite ignored files,
while a default Git checkout can silently replace them.

## When updates run

- **On the schedule.** GitHub runs schedules only from the default branch. If that is not the integration branch, the run
  there only starts the workflow on the integration branch, with that branch's own copy of the file.
- **By hand.** For an update that cannot wait, or to recover a missed run, the downstream integrator may run
  `gh workflow run mercury-update.yml --ref <integration-branch>` if the project authorizes it.
- **After a check.** When a pull request workflow succeeds on the update branch, the run tries to merge that exact commit. It
  uses no artifact, cache or code of the workflow that triggered it. GitHub reads this trigger from the default branch too, so
  it works once the updated workflow has reached that branch through the project's normal release flow.

Runs never work side by side. Each one reads the current state when it starts, so a later one recovers a missed event.

## If an expected update is missing

1. Check that `mercury-update.yml` is active, and read its cron line on the default branch.
2. List the scheduled runs. Replace `OWNER/REPO` and `DEFAULT_BRANCH`, and set `START` and `END` to UTC timestamps from the
   expected trigger to now, so that runs created late are included:

   ```bash
   gh api --method GET --paginate 'repos/OWNER/REPO/actions/workflows/mercury-update.yml/runs' \
     -f event=schedule -f 'branch=DEFAULT_BRANCH' -f 'created=START..END' -F per_page=100 \
     --jq '.workflow_runs[] | {created_at, status, conclusion, html_url}'
   ```

3. If the result reaches GitHub's limit of 1,000, split the interval and query each part.
4. Look at the jobs of each relevant run. If the default and integration branches differ, also follow the
   `workflow_dispatch` run that it started on the integration branch.

An empty result means that no scheduled run is recorded for that interval yet. A delayed run may still appear.

## What happens to an open update pull request

There is one update pull request at a time, on a branch `mercury/update-<12 hex>`.

- If it is ready to merge, it is merged before a newer release is published. A failed optional check does not prevent this.
  A workflow from an older release that does not pass on the list of required checks skips this step.
- If it is a draft, blocked or still being checked, a newer release can be added on top with a regular push, which never
  discards anyone's commits.
- It is retired when it no longer merges cleanly with the base (for example after an `apply` by hand), when
  `.mercury/config.json` on the base changed since the merge base, or when the base already matches the release. The tool
  comments on it, deletes its branch if nobody moved it since the check, closes it, and opens a fresh one if needed. If it
  cannot delete the branch, the pull request stays open. Other new commits on the base change nothing.
- Only a publish run does this. A run that a finished check started (`workflow_run`) only tries the merge.

The tool changes or deletes only a branch in the same repository with that name pattern, whose commits beyond the base all
carry the tool's committer identity. It leaves any other branch alone and reports it. That identity can be forged, so it is
not a security boundary. The merge checks the content of the head whoever wrote it.

## When the update is merged

The update is squash-merged at exactly the checked head, and only when all six conditions hold:

1. It is the only open pull request from a `mercury/update-*` branch, and the branch is in the same repository.
2. It contains only the [changes an update may contain](#changes-an-update-may-contain).
3. The new lock's `source_commit` is on Mercury's `origin/master`, descends from the commit in the old lock and has the same
   `source_repo`. On a first installation there is no old lock.
4. `tools/mercury.py check` passes on a read-only checkout of the head. A pull request that edits `mercury-verify.yml` to
   always pass therefore cannot vouch for itself.
5. Every name in `required_checks` and `Mercury verify` has a completed, successful result on exactly this head. Missing,
   pending, failed, skipped or cancelled means stop, and so does an incomplete list of results.
   - `Mercury verify` counts only as a check run created by GitHub Actions, because anyone with write access can post a
     commit status or another app's check run with that name.
   - The project's own names may come from a check run of any app or from a commit status. The project must make sure that no
     untrusted writer can claim them. If several sources report a name, all of them must be green.
6. At the time of the check, `.mercury/config.json` on the base has not changed since the merge base. The pull request is open, not
   a draft, and GitHub reports it mergeable. After a configuration change or on a conflict, the next publish run replaces the pull
   request. If GitHub has not computed the answer yet, a later run looks again.

If a condition fails, the run prints the reason and does not merge. Credentials never appear in its output.

GitHub merges only if the head is still the checked commit (`--match-head-commit`), but the base can move between the check and the
merge. To rule that out, require
[up-to-date branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches)
in the target repository.

### Changes an update may contain

| Path | Allowed change |
|---|---|
| Listed in the new lock, and `.mercury/lock.json` itself | Create or modify. Condition 4 checks the content |
| Listed only in the old lock or in the v1 lock, and the v1 lock itself | Delete only, because nothing checks its content again |
| `AGENTS.md` | Only between the markers, and the section must match the new lock |
| `CLAUDE.md` | Only the removal of the section that an earlier release wrote |
| `.claude/settings.json`, `.codex/config.toml`, `.pi/settings.json`, `.gitignore` | Exactly what the release's settings produce on the merge base, with the same file mode, and the settings recorded in the lock must match them too. A new file must not be executable. Except for `.gitignore`, it must not be ignored there either |
| The project area: `.mercury/local.json`, `.mercury/local/`, and every path in the `local` section of either lock | None, except outputs that the release renders differently from unchanged sources. They may only be modified |
| `.mercury/config.json` and any other path | None |

`AGENTS.md` and `CLAUDE.md` must not be deleted. Every other changed path must be a regular file, not a symbolic link or a
submodule. Any further change in the project area needs the project's own `apply` in an ordinary pull request.

## Changing the deploy pack

- **Templates.** `packs/deploy/templates/*.yml` hold `@@NAME@@` placeholders, and the `rendered` object in `pack.json` maps each
  destination to its template. Values are written as JSON literals that are valid YAML, so no parameter can end its value or
  add a line. Without `verify_runs_on`, keep the bare word `ubuntu-latest`, so that existing installations do not change.
- **Command line of `tools/mercury_update.py`.** It must stay compatible, because the workflow copy on a default branch can be
  older than the tool, which always comes from Mercury's `master`. Only add flags, and only optional ones. Never remove or
  rename a flag, make it required, or change the meaning of an exit code. `tests/tools/test_mercury_update.py` pins the
  argument lists of the released workflows.
- **Permissions.** Keep `contents: read` at the top level. Only the job `dispatch` may also have `actions: write`, and it uses
  no App token, variable or secret. The job `update` creates the App token right before the first step that needs it.
  `Mercury verify` does not use `pull_request_target`, and no text from a pull request is written into a command line.
- `publish` needs Git 2.38 or later. The [maintainer notes](maintainer-notes.md#github) have the sources for GitHub's behavior.
