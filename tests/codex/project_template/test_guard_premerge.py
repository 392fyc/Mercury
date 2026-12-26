from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


GUARD = Path(__file__).resolve().parents[3] / "packs/git-safe/scripts/guard.ps1"
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts" / "ci"))
from unittest_shard import load_tests  # noqa: E402,F401  CI runs one part per job (#806)


# PowerShell writes its own error frame (the "At line" / "Line |" block) in the
# console's code page, and on a Chinese Windows that is GBK, not UTF-8. The
# wrapper switches the console to UTF-8 first so the bytes the test decodes
# really are UTF-8 on every locale (#686).
GH_FUNCTION = r'''
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
# A function hands PowerShell strings, so it cannot show how a real gh is decoded.
# With GUARD_NATIVE_PYTHON set, the JSON comes out of an external process as UTF-8 bytes.
function global:Write-Fixture([string]$Json) {
  if (-not $env:GUARD_NATIVE_PYTHON) { Write-Output $Json; return }
  [IO.File]::WriteAllText("$env:GUARD_FIXTURE.out", $Json, [System.Text.UTF8Encoding]::new($false))
  & $env:GUARD_NATIVE_PYTHON -c "import os,sys; sys.stdout.buffer.write(open(os.environ['GUARD_FIXTURE']+'.out','rb').read())"
}
function global:gh {
  param([Parameter(ValueFromRemainingArguments = $true)][string[]]$GhArgs)
  $global:LASTEXITCODE = 0
  $fixture = Get-Content -LiteralPath $env:GUARD_FIXTURE -Raw | ConvertFrom-Json
  if ($GhArgs.Count -ge 2 -and $GhArgs[0] -eq "auth" -and $GhArgs[1] -eq "status") {
    if ($GhArgs -contains "offline.example") {
      & $env:GUARD_NATIVE_PYTHON -c "import sys; sys.stderr.write('offline'); sys.exit(1)"
    }
    return
  }
  if ($GhArgs.Count -ge 2 -and $GhArgs[0] -eq "repo" -and $GhArgs[1] -eq "view") {
    if ($GhArgs -contains "defaultBranchRef") {
      Add-Content -LiteralPath $env:GUARD_CALL_LOG -Value "default-branch:" -Encoding utf8
      if ($fixture.PSObject.Properties["default_branch_exit"]) { $global:LASTEXITCODE = [int]$fixture.default_branch_exit }
      Write-Output ($fixture.default_branch | ConvertTo-Json -Depth 5 -Compress)
      return
    }
    if (-not (Test-Path -LiteralPath ./fixture.json -PathType Leaf)) { throw "repo lookup outside the guarded checkout" }
    Write-Output '{"owner":{"login":"392fyc"},"name":"Mercury"}'
    return
  }
  if ($GhArgs.Count -ge 2 -and $GhArgs[0] -eq "pr" -and $GhArgs[1] -eq "view") {
    Write-Fixture ($fixture.pr | ConvertTo-Json -Depth 30 -Compress)
    return
  }
  if ($GhArgs.Count -ge 2 -and $GhArgs[0] -eq "api" -and $GhArgs[1] -eq "graphql") {
    $queryArg = @($GhArgs | Where-Object { $_ -like "query=*" })[0]
    if (-not $queryArg) { throw "missing GraphQL query" }
    $query = $queryArg.Substring(6)
    $after = ""
    foreach ($argument in $GhArgs) {
      if ($argument -like "after=*") { $after = $argument.Substring(6) }
    }
    $kind = if ($query -match "statusCheckRollup") { "checks" }
      elseif ($query -match "reviews\(first") { "reviews" }
      elseif ($query -match "reviewThreads") { "threads" }
      else { throw "unknown GraphQL fixture query" }
    $pages = @($fixture.pages.$kind)
    $pageIndex = 0
    if (-not [string]::IsNullOrEmpty($after)) {
      $found = $false
      for ($i = 0; $i -lt $pages.Count - 1; $i++) {
        $previousCursor = if ($kind -eq "checks") {
          $pages[$i].data.repository.object.statusCheckRollup.contexts.pageInfo.endCursor
        } elseif ($kind -eq "reviews") {
          $pages[$i].data.repository.pullRequest.reviews.pageInfo.endCursor
        } else {
          $pages[$i].data.repository.pullRequest.reviewThreads.pageInfo.endCursor
        }
        if ($previousCursor -eq $after) {
          $pageIndex = $i + 1
          $found = $true
          break
        }
      }
      if (-not $found) { throw "unexpected pagination cursor" }
    }
    if ($pageIndex -ge $pages.Count) { throw "fixture page is missing" }
    Add-Content -LiteralPath $env:GUARD_CALL_LOG -Value ("{0}:{1}" -f $kind, $after) -Encoding utf8
    $page = $pages[$pageIndex]
    Write-Fixture ($page | ConvertTo-Json -Depth 30 -Compress)
    return
  }
  throw "unexpected gh command"
}

try {
  $receiptArgs = @{}
  if (-not [string]::IsNullOrEmpty($env:GUARD_RECEIPT_ARGS)) {
    $receiptParts = @($env:GUARD_RECEIPT_ARGS -split "\|")
    $receiptArgs[$receiptParts[0].TrimStart("-")] = $receiptParts[1]
  }
  if ($env:GUARD_CONSOLE_CP) { [Console]::OutputEncoding = [System.Text.Encoding]::GetEncoding([int]$env:GUARD_CONSOLE_CP) }
  & $env:GUARD_SCRIPT pre-merge -PullRequestNumber 123 @receiptArgs
  if ($env:GUARD_CONSOLE_CP) { [IO.File]::WriteAllText("$env:GUARD_FIXTURE.cp", [string][Console]::OutputEncoding.CodePage) }
  exit 0
} catch {
  [Console]::Error.WriteLine((($_ | Out-String) + $_.ScriptStackTrace))
  exit 1
}
'''


def connection(nodes=None, *, has_next=False, cursor=None, page_info=True):
    value = {"nodes": [] if nodes is None else nodes}
    if page_info:
        value["pageInfo"] = {"hasNextPage": has_next, "endCursor": cursor}
    return value


def check_page(nodes=None, *, has_next=False, cursor=None, rollup=True, page_info=True):
    result = {"data": {"repository": {"object": {}}}}
    if rollup:
        result["data"]["repository"]["object"]["statusCheckRollup"] = {
            "contexts": connection(nodes, has_next=has_next, cursor=cursor, page_info=page_info)
        }
    else:
        result["data"]["repository"]["object"]["statusCheckRollup"] = None
    return result


def review_page(nodes=None, *, has_next=False, cursor=None, page_info=True):
    return {"data": {"repository": {"pullRequest": {
        "reviews": connection(nodes, has_next=has_next, cursor=cursor, page_info=page_info)
    }}}}


def thread_page(nodes=None, *, has_next=False, cursor=None, page_info=True):
    return {"data": {"repository": {"pullRequest": {
        "reviewThreads": connection(nodes, has_next=has_next, cursor=cursor, page_info=page_info)
    }}}}


def success_check():
    return {"__typename": "CheckRun", "name": "test", "status": "COMPLETED", "conclusion": "SUCCESS"}


def review(state, reviewer="reviewer", submitted_at="2026-10-03T00:00:00Z"):
    return {"state": state, "submittedAt": submitted_at, "author": {"login": reviewer}}


class GuardPreMergeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="mercury-guard-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "repo"
        self.root.mkdir()
        self._git("init", "--initial-branch=fix/621-test-guard-codex", str(self.root))
        self._git("config", "user.name", "Guard Test")
        self._git("config", "user.email", "guard@example.invalid")
        (self.root / "tracked.txt").write_text("fixture\n", encoding="utf-8")
        self._git("add", "tracked.txt")
        self._git("commit", "-m", "fixture")
        self.head = self._git("rev-parse", "HEAD").strip()
        script_dir = self.root / "scripts" / "codex"
        script_dir.mkdir(parents=True)
        shutil.copy2(GUARD, script_dir / "guard.ps1")
        self.wrapper = self.root / "run-guard.ps1"
        self.wrapper.write_text(GH_FUNCTION, encoding="utf-8")
        self.fixture_path = self.root / "fixture.json"
        self.call_log = self.root / "calls.log"
        self.receipt_path = self.root / "native-review.json"
        self.env = os.environ.copy()
        self.env.update({
            "GUARD_SCRIPT": str(script_dir / "guard.ps1"),
            "GUARD_FIXTURE": str(self.fixture_path),
            "GUARD_CALL_LOG": str(self.call_log),
            "GUARD_RECEIPT_ARGS": "",
        })
        self.pwsh = shutil.which("pwsh") or shutil.which("powershell")
        if not self.pwsh:
            self.skipTest("PowerShell is required for guard integration fixtures")
        self.setUpFixture()

    def _git(self, *args):
        result = subprocess.run(["git", "-C", str(self.root), *args], check=True,
                                capture_output=True, text=True, encoding="utf-8")
        return result.stdout

    def setUpFixture(self):
        self.fixture = {
            "pr": {
                "number": 123,
                "state": "OPEN",
                "isDraft": False,
                "mergeable": "MERGEABLE",
                "reviewDecision": "REVIEW_REQUIRED",
                "statusCheckRollup": [success_check()],
                "headRefName": "fix/621-test-guard-codex",
                "headRefOid": self.head,
                "baseRefName": "master",
                "body": "Refs #123\nOpen: none",
            },
            "default_branch": {"defaultBranchRef": {"name": "master"}},
            "pages": {
                "checks": [check_page([success_check()])],
                "reviews": [review_page([])],
                "threads": [thread_page([])],
            },
        }
        self.write_fixture()
        self.write_receipt()

    def write_fixture(self):
        self.fixture_path.write_text(json.dumps(self.fixture), encoding="utf-8")

    def write_receipt(self, **changes):
        receipt = {
            "repository": "392fyc/Mercury",
            "pull_request": 123,
            "head": self.head,
            "verdict": "pass",
            "reviewer": "native-subagent",
            "agent_id": "agent-621",
            "reviewed_at": "2026-10-03T00:00:00Z",
            "findings": [],
        }
        receipt.update(changes)
        self.receipt_path.write_text(json.dumps(receipt, ensure_ascii=False), encoding="utf-8")

    def run_guard(self, *, receipt=True, cwd=None):
        self.env["GUARD_RECEIPT_ARGS"] = f"-NativeReviewReceipt|{self.receipt_path}" if receipt else ""
        if self.call_log.exists():
            self.call_log.unlink()
        command = [self.pwsh, "-NoLogo", "-NoProfile", "-NonInteractive",
                   "-ExecutionPolicy", "Bypass", "-File", str(self.wrapper)]
        return subprocess.run(command, cwd=cwd or self.root, env=self.env, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=30)

    def assert_rejected(self, *, receipt=True):
        result = self.run_guard(receipt=receipt)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    @unittest.skipUnless(os.name == "nt", "the console code page is a Windows concern")
    def test_non_ascii_check_names_survive_a_gbk_console(self):
        # 11 Chinese characters are 33 UTF-8 bytes: read as GBK, the odd last byte
        # swallows the closing quote and the JSON stops parsing (#764).
        check = dict(success_check(), name="仓库契约与采集配置测试")
        self.fixture["pr"]["statusCheckRollup"] = [check]
        self.fixture["pages"]["checks"] = [check_page([check])]
        self.write_fixture()
        self.env["GUARD_NATIVE_PYTHON"] = sys.executable
        self.env["GUARD_CONSOLE_CP"] = "936"
        result = self.run_guard()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(Path(f"{self.fixture_path}.cp").read_text(), "936")

    def test_default_mode_still_requires_github_approval(self):
        self.assert_rejected(receipt=False)
        self.fixture["pr"]["reviewDecision"] = "APPROVED"
        self.write_fixture()
        self.assertEqual(self.run_guard(receipt=False).returncode, 0)

    def test_valid_receipt_allows_missing_approval_with_green_complete_ci(self):
        result = self.run_guard()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("native_review_receipt=validated", result.stdout)
        self.assertNotIn("APPROVED", result.stdout)

    @unittest.skipUnless(shutil.which("powershell.exe"), "Windows PowerShell")
    def test_windows_powershell_reads_utf8_without_a_bom(self):
        self.pwsh = shutil.which("powershell.exe")
        self._git("remote", "add", "upstream", "https://offline.example/test/repo.git")
        self._git("remote", "add", "origin", "https://github.com/test/repo.git")
        self.env["GUARD_NATIVE_PYTHON"] = sys.executable
        cfg = self.root / ".mercury/config.json"
        cfg.parent.mkdir(exist_ok=True)
        cfg.write_text('{"note":"仓库契约与采集配置测试"}', encoding="utf-8")
        self.write_receipt(note="仓库契约与采集配置测试")
        result = self.run_guard()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_relative_receipt_from_outside_the_guarded_checkout(self):
        self.receipt_path = Path("repo") / self.receipt_path.name
        self.env["GUARD_FIXTURE"] = str(self.root / ".." / "repo" / self.fixture_path.name)
        result = self.run_guard(cwd=self.root.parent)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_receipt_identity_and_findings_are_exact(self):
        for changes in [
            {"head": "0" * 40},
            {"repository": "other/Mercury"},
            {"pull_request": 124},
            {"verdict": "fail"},
            {"findings": [{"issue": "finding"}]},
            {"findings": None},
        ]:
            with self.subTest(changes=changes):
                self.write_receipt(**changes)
                self.assert_rejected()
        self.write_receipt()
        self.fixture["pr"]["headRefOid"] = "0" * 40
        self.write_fixture()
        self.assert_rejected()

    def test_a_paseo_reviewer_receipt_is_checked_like_a_native_one(self):
        self.write_receipt(reviewer="paseo-agent", agent_id="paseo-agent-1")
        result = self.run_guard()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("native_review_receipt=validated", result.stdout)
        for changes in [
            {"reviewer": "other-agent"},
            {"reviewer": "paseo-agent", "head": "0" * 40},
            {"reviewer": "paseo-agent", "findings": [{"issue": "finding"}]},
        ]:
            with self.subTest(changes=changes):
                self.write_receipt(**changes)
                self.assert_rejected()

    # params.review_exempt_paths (#833): a receipt for an earlier head covers later commits that change only files
    # under the exempt directory prefixes.
    def set_exempt(self, paths):
        """Commit a configuration and make that commit the reviewed head: the guard reads the list from it."""
        self.__dict__.setdefault("base_head", self.head)
        config = self.root / ".mercury" / "config.json"
        config.parent.mkdir(parents=True, exist_ok=True)
        doc = {"schema_version": 1, "packs": ["core"]}
        if paths is not None:
            doc["params"] = {"review_exempt_paths": paths}
        config.write_text(json.dumps(doc), encoding="utf-8")
        self._git("add", "--", ".mercury/config.json")
        self._git("commit", "-q", "-m", "configuration")
        self.head = self._git("rev-parse", "HEAD").strip()
        self.fixture["pr"]["headRefOid"] = self.head
        self.write_fixture()
        self.write_receipt()

    def restart(self):
        """Back to the fixture's first commit, with a receipt for it."""
        self.head = self.__dict__.setdefault("base_head", self.head)
        self._git("reset", "-q", "--hard", self.head)
        self.write_receipt()

    def commit_after_review(self, *files):
        """Commit the files on top of the reviewed head; the PR head follows, the receipt still names self.head."""
        for rel in files:
            path = self.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("changed after the review\n", encoding="utf-8")
            self._git("add", "--", rel)
        self._git("commit", "-q", "-m", "after the review")
        new_head = self._git("rev-parse", "HEAD").strip()
        self.fixture["pr"]["headRefOid"] = new_head
        self.write_fixture()
        return new_head

    def test_a_receipt_for_the_current_head_passes_with_exempt_paths_set(self):
        self.set_exempt(["tests/"])
        result = self.run_guard()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("review_exempt_paths", result.stdout)

    def test_later_commits_only_under_exempt_paths_pass_and_are_listed(self):
        self.set_exempt(["tests/", "docs/analysis/"])
        self.commit_after_review("tests/test_x.py", "docs/analysis/README.md")
        self.commit_after_review("tests/deeper/case.py")
        result = self.run_guard()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("native_review_receipt=accepted_by_review_exempt_paths", result.stdout)
        for rel in ("tests/test_x.py", "docs/analysis/README.md", "tests/deeper/case.py"):
            self.assertIn(f"review_exempt_file={rel}", result.stdout)
        self.assertIn("native_review_receipt=validated", result.stdout)

    def test_a_later_change_outside_exempt_paths_is_rejected(self):
        self.set_exempt(["tests/"])
        for rel in ("tracked.txt", "tests_extra.py", "docs/analysis/README.md"):
            with self.subTest(changed=rel):
                self._git("reset", "-q", "--hard", self.head)  # the reviewed head, with the configuration
                self.commit_after_review("tests/fine.py", rel)
                result = self.assert_rejected()
                self.assertIn("outside params.review_exempt_paths", result.stderr)
                self.assertIn(rel, result.stderr)

    def test_a_later_change_outside_exempt_paths_is_rejected_even_when_undone(self):
        self.set_exempt(["tests/"])
        self.commit_after_review("tracked.txt")
        self._git("revert", "--no-edit", "HEAD")
        self.fixture["pr"]["headRefOid"] = self._git("rev-parse", "HEAD").strip()
        self.write_fixture()
        self.assertEqual(self._git("diff", "--name-only", self.head, "HEAD"), "")  # the two ends are the same
        result = self.assert_rejected()
        self.assertIn("outside params.review_exempt_paths", result.stderr)
        self.assertIn("tracked.txt", result.stderr)

    def test_policy_instruction_names_and_dot_directories_under_an_exempt_path_are_not_exempt(self):
        # This verifies the guard's conservative policy, not whether a host loads files from these paths.
        self.set_exempt(["tests/"])
        for rel in ("tests/AGENTS.md", "tests/sub/AGENTS.md", "tests/sub/agents.md", "tests/CLAUDE.md", "tests/CLAUDE.local.md",
                    "tests/AGENTS.override.md", "tests/.claude/rules/x.md", "tests/.codex/config.toml",
                    "tests/.gitattributes"):
            with self.subTest(changed=rel):
                self._git("reset", "-q", "--hard", self.head)
                self.commit_after_review("tests/fine.py", rel)
                result = self.assert_rejected()
                self.assertIn(rel, result.stderr)
        self._git("reset", "-q", "--hard", self.head)
        self.commit_after_review("tests/agents_notes.md", "tests/sub/README.md")  # other names stay exempt
        result = self.run_guard()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_a_deletion_or_rename_out_of_an_exempt_path_is_rejected(self):
        self.set_exempt(["tests/"])
        (self.root / "tests").mkdir()
        self._git("mv", "tracked.txt", "tests/tracked.txt")  # the old path leaves a non-exempt place
        self._git("commit", "-q", "-m", "move")
        self.fixture["pr"]["headRefOid"] = self._git("rev-parse", "HEAD").strip()
        self.write_fixture()
        result = self.assert_rejected()
        self.assertIn("tracked.txt", result.stderr)

    def test_a_receipt_head_that_is_not_an_ancestor_is_rejected(self):
        self.set_exempt(["tests/"])
        self._git("checkout", "-q", "-b", "side")
        side = self.commit_after_review("tests/side.py")
        self._git("checkout", "-q", "fix/621-test-guard-codex")
        self.commit_after_review("tests/main.py")
        for head in (side, "f" * 40, "not-a-sha"):
            with self.subTest(receipt_head=head):
                self.write_receipt(head=head)
                result = self.assert_rejected()
                self.assertIn("does not match the current HEAD", result.stderr)

    def test_without_exempt_paths_an_earlier_receipt_is_rejected_as_before(self):
        for paths in (None, []):
            with self.subTest(paths=paths):
                self.restart()
                self.set_exempt(paths)
                self.commit_after_review("tests/x.py")
                result = self.assert_rejected()
                self.assertIn("Native review receipt head does not match the current HEAD.", result.stderr)
                self.assertNotIn("review_exempt_paths", result.stderr)
        self.restart()  # no configuration at all
        self.commit_after_review("tests/x.py")
        result = self.assert_rejected()
        self.assertIn("Native review receipt head does not match the current HEAD.", result.stderr)

    def test_a_sync_after_the_review_is_rejected_even_when_only_exempt_files_differ(self):
        # The trunk fixes tracked.txt after the review; the sync keeps the reviewed version (as a conflict resolved
        # "ours" would), so the two commits differ only under tests/, yet merging would drop the trunk's fix.
        self.set_exempt(["tests/"])
        self._git("checkout", "-q", "-b", "trunk")
        (self.root / "tracked.txt").write_text("fixed on the trunk\n", encoding="utf-8")
        self._git("add", "tracked.txt")
        self._git("commit", "-q", "-m", "trunk fix")
        self._git("checkout", "-q", "fix/621-test-guard-codex")
        self._git("merge", "-q", "-s", "ours", "--no-edit", "trunk")
        self.commit_after_review("tests/x.py")
        self.assertEqual(self._git("diff", "--name-only", self.head, "HEAD").split(), ["tests/x.py"])
        result = self.assert_rejected()
        self.assertIn("merge commit came in since the reviewed head", result.stderr)

    def test_an_uncommitted_configuration_does_not_widen_the_list(self):
        self.set_exempt(["tests/"])
        config = self.root / ".mercury" / "config.json"
        config.write_text(json.dumps({"params": {"review_exempt_paths": ["tests/", "src/"]}}), encoding="utf-8")
        self.commit_after_review("src/code.py")  # commits only the named file; the widened list stays uncommitted
        result = self.assert_rejected()
        self.assertIn("src/code.py", result.stderr)

    def test_a_submodule_pointer_that_gitmodules_ignores_is_still_listed(self):
        # With `ignore = all`, a plain `git diff --name-only` leaves a submodule pointer change out (Argus on #839).
        (self.root / ".gitmodules").write_text(
            '[submodule "x"]\n\tpath = sources/x\n\turl = ./x\n\tignore = all\n', encoding="utf-8")
        self._git("add", ".gitmodules")
        self._git("update-index", "--add", "--cacheinfo", f"160000,{self.head},sources/x")
        self._git("commit", "-q", "-m", "submodule")
        self.set_exempt(["tests/"])
        self._git("update-index", "--cacheinfo", "160000," + "1" * 40 + ",sources/x")
        self.commit_after_review("tests/x.py")
        result = self.assert_rejected()
        self.assertIn("sources/x", result.stderr)

    @unittest.skipIf(os.name == "nt", "Windows cannot create a file whose name ends in a space")
    def test_a_file_name_of_spaces_is_not_dropped(self):
        self.set_exempt(["tests/"])
        self.commit_after_review("tests/x.py", "  ")
        self.assert_rejected()

    def test_without_exempt_paths_a_stale_head_is_still_the_first_complaint(self):
        # As before the change: the head is checked right after the pull request number, before verdict and findings.
        self.commit_after_review("tests/x.py")
        self.write_receipt(verdict="fail", findings=[{"issue": "finding"}])
        result = self.assert_rejected()
        self.assertIn("Native review receipt head does not match the current HEAD.", result.stderr)
        self.assertNotIn("verdict", result.stderr)

    def test_a_malformed_exempt_list_stops_the_check(self):
        for paths in ("tests/", ["tests"], ["../tests/"], [".github/"], ["/tests/"], [1], ["tests/\n"],
                      ["tests/", "tests/"]):
            with self.subTest(paths=paths):
                self.restart()
                self.set_exempt(paths)
                self.commit_after_review("tests/x.py")
                result = self.assert_rejected()
                self.assertIn("review_exempt_paths", result.stderr)

    def test_an_invalid_receipt_is_rejected_before_the_exemption_is_considered(self):
        self.set_exempt(["tests/"])
        self.commit_after_review("tests/x.py")
        self.write_receipt(findings=[{"issue": "finding"}])
        result = self.assert_rejected()
        self.assertIn("findings must be empty", result.stderr)
        self.assertNotIn("accepted_by_review_exempt_paths", result.stdout)

    def select_kb(self):
        (self.root / ".mercury").mkdir(exist_ok=True)
        (self.root / ".mercury" / "config.json").write_text(
            json.dumps({"schema_version": 1, "packs": ["core", "kb"]}), encoding="utf-8")

    def test_open_line_is_required_without_the_kb_pack(self):
        self.fixture["pr"]["body"] = "Refs #123"
        self.write_fixture()
        result = self.assert_rejected()
        self.assertIn("no 'Open:' line", result.stderr)
        self.fixture["pr"]["body"] = "Open: none"
        self.write_fixture()
        self.assertEqual(self.run_guard().returncode, 0)
        (self.root / ".mercury").mkdir(exist_ok=True)
        for config in ['{"packs": null}', '{"packs": {"kb": true}}']:
            with self.subTest(config=config):
                (self.root / ".mercury" / "config.json").write_text(config, encoding="utf-8")
                result = self.run_guard()
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_open_none_and_issue_linked_out_of_scope_items_pass(self):
        for body in [
            "Open: none",
            "Open:\n- #12 — out of scope because this is an independent project.",
            "Open:\n- owner/repo#12 — out of scope because this is handled by that project.\n"
            "- https://github.com/owner/repo/issues/34 — out of scope because it has a different owner.",
        ]:
            with self.subTest(body=body):
                self.fixture["pr"]["body"] = body
                self.write_fixture()
                result = self.run_guard()
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_open_requires_issue_link_and_out_of_scope_reason_for_each_item(self):
        for body, message in [
            ("", "no 'Open:' line"),
            ("<!-- Open: none -->", "no 'Open:' line"),
            ("Open:", "empty 'Open:' list"),
            ("Open:\n- independent project — out of scope because owned elsewhere.", "without an Issue reference"),
            ("Open:\n- #12 — out of scope because this is independent.\n\n- another independent item — out of scope because owned elsewhere.", "without an Issue reference"),
            ("Open:\n- #12 — another team handles it.", "without a reason it is out of scope"),
        ]:
            with self.subTest(body=body):
                self.fixture["pr"]["body"] = body
                self.write_fixture()
                result = self.assert_rejected()
                self.assertIn(message, result.stderr)

    def test_the_kb_pack_requires_an_issue_reference_and_a_kb_line(self):
        """#736: with the kb pack selected, pre-merge refuses a description without both."""
        self.select_kb()
        for body, fragment in [
            ("Open: none", "does not reference its Issue"),
            ("KB: no impact, tests only\nOpen: none", "does not reference its Issue"),
            ("Refs #736\nOpen: none\n\nNo knowledge base note.", "no 'KB:' line"),
            ("Refs #736\nOpen: none\n<!-- KB: fill in -->", "no 'KB:' line"),
            ("Refs #736\nOpen: none\nKB:", "no 'KB:' line"),
            ("<!-- Closes #1 -->\nOpen: none\nKB: docs/README.md", "does not reference its Issue"),
            ("Refs #736\nOpen: none\n<!--\nKB: an example\n-->", "no 'KB:' line"),
            ("Refs #736\nOpen: none\nKB:<!-- fill in -->", "no 'KB:' line"),
        ]:
            with self.subTest(body=body):
                self.fixture["pr"]["body"] = body
                self.write_fixture()
                result = self.assert_rejected()
                self.assertIn(fragment, result.stderr)
        for body in [
            "Refs #736\nOpen: none\n\n## KB\nKB: updated docs/01-rules/principles.md",
            "Closes 392fyc/Mercury#736\n  KB: no impact (CI only)\nOpen: none",
            "fixes #12\r\nKB: docs/README.md\r\nOpen: none",
        ]:
            with self.subTest(body=body):
                self.fixture["pr"]["body"] = body
                self.write_fixture()
                result = self.run_guard()
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_native_receipt_does_not_override_pr_review_state(self):
        for changes in [
            {"state": "CLOSED"},
            {"isDraft": True},
            {"mergeable": "CONFLICTING"},
        ]:
            with self.subTest(changes=changes):
                self.fixture["pr"].update(changes)
                self.write_fixture()
                self.assert_rejected()
                self.fixture["pr"].update({"state": "OPEN", "isDraft": False, "mergeable": "MERGEABLE"})
        self.fixture["pr"]["reviewDecision"] = "CHANGES_REQUESTED"
        self.write_fixture()
        self.assert_rejected()

    def test_wrong_base_branch_is_rejected(self):
        self.fixture["pr"]["baseRefName"] = "main"
        self.write_fixture()
        result = self.assert_rejected()
        self.assertIn("or the repository's default branch 'master'", " ".join(result.stderr.replace("|", " ").split()))

    def test_the_default_branch_is_accepted_as_a_base_when_the_project_integrates_elsewhere(self):
        """#793: the project integrates on develop, its default branch is main; a pull request into main is checked."""
        config = self.root / ".mercury" / "config.json"
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text(json.dumps({"params": {"integration_branch": "develop"}}), encoding="utf-8")
        self.fixture["pr"]["baseRefName"] = "main"
        self.fixture["default_branch"] = {"defaultBranchRef": {"name": "main"}}
        self.write_fixture()
        result = self.run_guard()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("default-branch:", self.call_log.read_text(encoding="utf-8-sig"))
        # Every other gate still applies to such a pull request.
        self.fixture["pages"]["threads"] = [thread_page([{"isResolved": False}])]
        self.write_fixture()
        self.assertIn("unresolved review thread", self.assert_rejected().stderr)
        self.fixture["pages"]["threads"] = [thread_page([])]
        # The default branch is asked only when the base is not the integration branch.
        self.fixture["pr"]["baseRefName"] = "develop"
        self.write_fixture()
        self.assertEqual(self.run_guard().returncode, 0)
        self.assertNotIn("default-branch:", self.call_log.read_text(encoding="utf-8-sig"))

    def test_an_unreadable_default_branch_fails_closed(self):
        self.fixture["pr"]["baseRefName"] = "main"
        for changes in [
            {"default_branch": {"defaultBranchRef": {"name": "Main"}}},
            {"default_branch": {"defaultBranchRef": {"name": ""}}},
            {"default_branch": {"defaultBranchRef": None}},
            {"default_branch": {}},
            {"default_branch": {"defaultBranchRef": {"name": "main"}}, "default_branch_exit": 1},
        ]:
            with self.subTest(changes=changes):
                self.fixture.pop("default_branch_exit", None)
                self.fixture.update(changes)
                self.write_fixture()
                self.assert_rejected()

    def test_empty_params_object_uses_master_without_strict_mode_error(self):
        config = self.root / ".mercury" / "config.json"
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text('{"params": {}}', encoding="utf-8")
        self.write_fixture()
        result = self.run_guard()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_config_whose_top_level_is_not_an_object_is_refused(self):
        # A config file written as null or a list must not silently fall back to master (Argus on #840).
        config = self.root / ".mercury" / "config.json"
        config.parent.mkdir(parents=True, exist_ok=True)
        self.write_fixture()
        for text in ("null", "[]", "[{}]"):
            with self.subTest(text=text):
                config.write_text(text, encoding="utf-8")
                self.assert_rejected()

    def test_base_branch_follows_the_project_integration_branch(self):
        # A downstream project integrates elsewhere (#723): params.integration_branch replaces master.
        config = self.root / ".mercury" / "config.json"
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text(json.dumps({"params": {"integration_branch": "develop"}}), encoding="utf-8")
        self.fixture["default_branch"] = {"defaultBranchRef": {"name": "develop"}}
        self.write_fixture()
        self.assert_rejected()  # the fixture PR still targets master
        self.fixture["pr"]["baseRefName"] = "develop"
        self.write_fixture()
        result = self.run_guard()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_native_receipt_never_overrides_active_reviewer_rejection(self):
        self.fixture["pages"]["reviews"] = [review_page([review("CHANGES_REQUESTED"), review("COMMENT")])]
        self.write_fixture()
        self.assert_rejected()

    def test_native_review_history_is_paginated_before_bypass(self):
        self.fixture["pages"]["reviews"] = [
            review_page([review("COMMENT")], has_next=True, cursor="review-page-2"),
            review_page([review("CHANGES_REQUESTED", reviewer="second-reviewer")]),
        ]
        self.write_fixture()
        self.assert_rejected()
        self.assertIn("reviews:review-page-2", self.call_log.read_text(encoding="utf-8"))

    def test_same_timestamp_rejection_wins_over_approval(self):
        timestamp = "2026-10-03T00:00:00Z"
        self.fixture["pages"]["reviews"] = [review_page([
            review("APPROVED", submitted_at=timestamp),
            review("CHANGES_REQUESTED", submitted_at=timestamp),
        ])]
        self.write_fixture()
        self.assert_rejected()

    def test_later_substantive_dismissal_clears_rejection(self):
        self.fixture["pages"]["reviews"] = [review_page([
            review("CHANGES_REQUESTED", submitted_at="2026-10-02T00:00:00Z"),
            review("COMMENT", submitted_at="2026-10-03T00:00:00Z"),
            review("DISMISSED", submitted_at="2026-10-04T00:00:00Z"),
        ])]
        self.write_fixture()
        result = self.run_guard()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_native_receipt_allows_resolved_threads_but_rejects_unresolved_ones(self):
        self.fixture["pages"]["threads"] = [thread_page([{"isResolved": True}, {"isResolved": True}])]
        self.write_fixture()
        result = self.run_guard()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.fixture["pages"]["threads"] = [thread_page([{"isResolved": True}, {"isResolved": False}])]
        self.write_fixture()
        self.assert_rejected()

    def test_default_allows_resolved_thread_but_rejects_unresolved_thread(self):
        self.fixture["pr"]["reviewDecision"] = "APPROVED"
        self.fixture["pages"]["threads"] = [thread_page([{"isResolved": True}])]
        self.write_fixture()
        self.assertEqual(self.run_guard(receipt=False).returncode, 0)
        self.fixture["pages"]["threads"] = [thread_page([{"isResolved": False}])]
        self.write_fixture()
        self.assert_rejected(receipt=False)

    def test_review_thread_pagination_finds_an_unresolved_thread_on_a_later_page(self):
        self.fixture["pages"]["threads"] = [
            thread_page([{"isResolved": True}], has_next=True, cursor="thread-page-2"),
            thread_page([{"isResolved": False}]),
        ]
        self.write_fixture()
        result = self.assert_rejected()
        calls = self.call_log.read_text(encoding="utf-8")
        self.assertIn("threads:thread-page-2", calls, result.stderr + calls)

    def test_missing_or_incomplete_thread_connection_fails_closed(self):
        self.fixture["pages"]["threads"] = [thread_page([], page_info=False)]
        self.write_fixture()
        self.assert_rejected()
        self.fixture["pages"]["threads"] = [thread_page([])]
        del self.fixture["pages"]["threads"][0]["data"]["repository"]["pullRequest"]["reviewThreads"]["nodes"]
        self.write_fixture()
        self.assert_rejected()

    def test_native_ci_requires_actual_successes_and_full_pagination(self):
        bad_pages = [
            [check_page([], rollup=False)],
            [check_page([])],
            [check_page([dict(success_check(), conclusion="SKIPPED")])],
            [check_page([dict(success_check(), conclusion="NEUTRAL")])],
            [check_page([{"__typename": "FutureCheck", "name": "unknown"}])],
            [check_page([success_check()], page_info=False)],
            [check_page([success_check()], has_next=True, cursor=None)],
            [check_page([success_check()], has_next=True, cursor="check-page-2"),
             check_page([dict(success_check(), conclusion="FAILURE")])],
        ]
        for pages in bad_pages:
            with self.subTest(pages=pages):
                self.fixture["pages"]["checks"] = pages
                self.write_fixture()
                self.assert_rejected()
        self.fixture["pages"]["checks"] = [check_page([success_check()])]
        self.write_fixture()
        self.assertEqual(self.run_guard().returncode, 0)
        self.fixture["pages"]["checks"] = [
            check_page([success_check()], has_next=True, cursor="check-page-2"),
            check_page([success_check()]),
        ]
        self.write_fixture()
        result = self.run_guard()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("checks:check-page-2", self.call_log.read_text(encoding="utf-8"))

    def test_default_mode_keeps_existing_skipped_and_neutral_check_behavior(self):
        self.fixture["pr"]["reviewDecision"] = "APPROVED"
        self.fixture["pr"]["statusCheckRollup"] = [
            dict(success_check(), conclusion="SKIPPED"),
            dict(success_check(), conclusion="NEUTRAL"),
        ]
        self.write_fixture()
        self.assertEqual(self.run_guard(receipt=False).returncode, 0)

    def test_graphql_errors_and_incomplete_review_pagination_fail_closed(self):
        page = check_page([success_check()])
        page["errors"] = [{"message": "fixture failure"}]
        self.fixture["pages"]["checks"] = [page]
        self.write_fixture()
        self.assertIn("GitHub reported an error", self.run_guard().stderr)
        self.fixture["pages"]["checks"] = [check_page([success_check()])]
        self.fixture["pages"]["reviews"] = [review_page([], page_info=False)]
        self.write_fixture()
        self.assert_rejected()


class ScriptEncodingTest(unittest.TestCase):
    def test_bomless_pack_scripts_are_ascii(self):
        # Windows PowerShell 5.1 reads a BOM-less script in the ANSI code page; a UTF-8 em dash there ends in byte
        # 0x94, which Windows-1252 maps to a closing double quote and cuts a double-quoted string (Argus on #840).
        for script in sorted(GUARD.parent.glob("*.ps1")):
            data = script.read_bytes()
            if data.startswith(b"\xef\xbb\xbf"):
                continue
            with self.subTest(script=script.name):
                self.assertTrue(data.isascii(), f"{script.name} has non-ASCII bytes and no BOM")


if __name__ == "__main__":
    unittest.main()
