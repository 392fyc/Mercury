"""git-safe.ps1 add: files only, plus registered submodule paths (#684). Runs the real script in a throwaway repository."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[3] / "packs" / "git-safe" / "scripts"
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts" / "ci"))
from unittest_shard import load_tests  # noqa: E402,F401  CI runs one part per job (#806)
FORWARDERS = Path(__file__).resolve().parents[3] / "scripts" / "codex"
PWSH = shutil.which("pwsh") or shutil.which("powershell")


def git(repo, *args):
    r = subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return r.stdout


def make_repo(path):
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-q")
    for key, value in (("core.autocrlf", "false"), ("user.name", "t"), ("user.email", "t@example.com")):
        git(path, "config", key, value)  # the scripts under test commit without the -c identity this helper adds
    (path / "seed.txt").write_text("seed\n")
    git(path, "add", "seed.txt")
    git(path, "commit", "-q", "-m", "seed")


@contextmanager
def ref_moved_before(step, repo, ref):
    """Put a git first on PATH that moves ref one commit on right before the command with `step` in it, as a fetch or a
    commit in another worktree could, and then runs the real git. Yields that later commit."""
    git(repo, "fetch", "-q", "origin")
    later = git(repo, "commit-tree", "-p", ref, "-m", "later", f"{ref}^{{tree}}").strip()
    real = shutil.which("git")
    move = f'"{real}" -C "{repo}" update-ref {ref} {later}'
    with tempfile.TemporaryDirectory() as folder:
        if os.name == "nt":
            (Path(folder) / "git.cmd").write_text(
                f'@echo off\necho %* | findstr /C:"{step}" >nul && {move}\n"{real}" %*\n')
        else:
            fake = Path(folder) / "git"
            fake.write_text(f'#!/bin/sh\ncase "$*" in *"{step}"*) {move} ;; esac\nexec "{real}" "$@"\n')
            fake.chmod(0o755)
        with patch.dict(os.environ, {"PATH": folder + os.pathsep + os.environ["PATH"]}):
            yield later


@unittest.skipUnless(PWSH, "PowerShell is not available")
class GitSafeAddTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name) / "repo"
        make_repo(self.repo)
        git(self.repo, "checkout", "-q", "-b", "feature/TASK-1-codex")
        (self.repo / "scripts/codex").mkdir(parents=True)
        for name in ("git-safe.ps1", "guard.ps1"):
            shutil.copyfile(SCRIPTS / name, self.repo / "scripts/codex" / name)
        # a clone that sits inside the repository, as `mercury.py source add` leaves it
        self.upstream = Path(tmp.name) / "upstream"
        make_repo(self.upstream)
        git(self.repo, "clone", "-q", self.upstream.as_posix(), "sources/sub")

    def add(self, *paths):
        r = subprocess.run([PWSH, "-NoLogo", "-NoProfile", "-NonInteractive", "-File", str(self.repo / "scripts/codex/git-safe.ps1"), "add", *paths],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=self.repo)
        return r.returncode, r.stdout + r.stderr

    def staged(self):
        return git(self.repo, "ls-files", "-s", "--", "sources", ".gitmodules", "plain", "other", ".dotdir", ".gitignore")

    def register(self, path="sources/sub"):
        (self.repo / ".gitmodules").write_text(f'[submodule "{path}"]\n\tpath = {path}\n\turl = https://github.com/o/r.git\n\tshallow = true\n')

    def test_a_registered_submodule_path_is_staged_as_a_gitlink(self):
        self.register()
        code, out = self.add(".gitmodules", "sources/sub")
        self.assertEqual(code, 0, out)
        head = git(self.upstream, "rev-parse", "HEAD").strip()
        self.assertIn(f"160000 {head} 0\tsources/sub", self.staged())
        self.assertIn(".gitmodules", self.staged())

    @unittest.skipUnless(sys.platform == "win32", "a backslash is a path separator only on Windows")
    def test_a_registered_path_written_with_a_backslash_is_accepted(self):
        self.register()
        code, out = self.add(".gitmodules", "sources" + chr(92) + "sub")
        self.assertEqual(code, 0, out)
        self.assertIn("160000", self.staged())

    def test_a_git_work_tree_that_is_not_registered_is_refused(self):
        code, out = self.add("sources/sub")
        self.assertNotEqual(code, 0)
        self.assertIn("Directories are not allowed", out)
        self.register("sources/elsewhere")
        self.assertNotEqual(self.add("sources/sub")[0], 0)
        self.assertEqual(self.staged(), "")

    def test_adding_a_child_cannot_remove_a_tracked_parent(self):
        folder = self.repo / "seed.txt"
        folder.rename(self.repo / "backup")
        folder.mkdir()
        (folder / "child").write_text("new")
        before = git(self.repo, "ls-files", "-s")
        self.assertNotEqual(self.add("seed.txt/child")[0], 0)
        self.assertEqual(git(self.repo, "ls-files", "-s"), before)

    def test_removed_directory_needs_individual_paths(self):
        folder = self.repo / "plain"
        folder.mkdir()
        for name in ("a", "b"):
            (folder / name).write_text("tracked")
        git(self.repo, "add", "plain")
        git(self.repo, "commit", "-qm", "two files")
        folder.rename(self.repo / "elsewhere")
        before = self.staged()
        self.assertNotEqual(self.add("plain")[0], 0)
        self.assertEqual(self.staged(), before)
        self.assertEqual(self.add("plain/a")[0], 0)
        self.assertIn("plain/b", self.staged())
        folder.write_text("a file in place of the directory")
        self.assertNotEqual(self.add("plain")[0], 0)
        self.assertIn("plain/b", self.staged())

    def test_a_registered_path_that_is_a_plain_directory_is_refused(self):
        (self.repo / "plain").mkdir()
        (self.repo / "plain/f.txt").write_text("x\n")
        self.register("plain")
        code, out = self.add("plain")
        self.assertNotEqual(code, 0)
        self.assertIn("Directories are not allowed", out)
        self.assertEqual(self.staged(), "")

    def test_other_directories_and_spellings_stay_refused(self):
        self.register()
        (self.repo / "other").mkdir()
        (self.repo / "other/f.txt").write_text("x\n")
        for path in ("other", str(self.repo / "other"), str(self.repo), "sources", "sources/sub/", "Sources/Sub", "sources/sub/.", ".", "sources/*", ":(top)sources/sub", "-A"):
            with self.subTest(path=path):
                self.assertNotEqual(self.add(path)[0], 0)
        self.assertEqual(self.staged(), "")

    def test_bracket_paths_are_literal(self):
        for name in ("[id]", "i", "{a}"):
            (self.repo / name).write_text("content")
        code, out = self.add("[id]", "{a}")
        self.assertEqual(code, 0, out)
        self.assertEqual(git(self.repo, "diff", "--cached", "--name-only").splitlines(), ["[id]", "{a}"])

    def test_plain_files_still_work(self):
        (self.repo / "other").mkdir()
        (self.repo / "other/f.txt").write_text("x\n")
        self.assertEqual(self.add("other/f.txt")[0], 0)
        self.assertIn("other/f.txt", self.staged())

    def test_an_unregistered_dot_directory_is_refused(self):
        """#685: a name starting with a dot is not exempt from the directory rule, whether it is a plain directory or a clone."""
        (self.repo / ".dotdir").mkdir()
        (self.repo / ".dotdir/f.txt").write_text("x\n")
        self.register()  # registers sources/sub only; .dotdir stays unregistered
        code, out = self.add(".dotdir")
        self.assertNotEqual(code, 0)
        self.assertIn("Directories are not allowed", out)
        shutil.rmtree(self.repo / ".dotdir")
        git(self.repo, "clone", "-q", self.upstream.as_posix(), ".dotdir")
        code, out = self.add(".dotdir")
        self.assertNotEqual(code, 0)
        self.assertIn("Directories are not allowed", out)
        self.assertEqual(self.staged(), "")

    def test_a_plain_dot_file_is_staged(self):
        """#685: `.gitignore` is a file, so it must stage even though its name starts with a dot."""
        (self.repo / ".gitignore").write_text("*.tmp\n")
        code, out = self.add(".gitignore")
        self.assertEqual(code, 0, out)
        self.assertIn(".gitignore", self.staged())

    def test_the_branch_check_still_applies(self):
        self.register()
        git(self.repo, "checkout", "-q", "-b", "scratch")
        code, out = self.add(".gitmodules", "sources/sub")
        self.assertNotEqual(code, 0)
        self.assertEqual(self.staged(), "")


@unittest.skipUnless(PWSH, "PowerShell is not available")
class BranchNamingTest(unittest.TestCase):
    """Branches are named for their purpose; lane and agent are optional suffixes, never prefixes (#703, #832)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name) / "repo"
        make_repo(self.repo)
        (self.repo / "scripts/codex").mkdir(parents=True)
        for name in ("git-safe.ps1", "guard.ps1"):
            shutil.copyfile(SCRIPTS / name, self.repo / "scripts/codex" / name)
        (self.repo / "plain").write_text("x\n")

    def add_on(self, branch):
        git(self.repo, "checkout", "-q", "-B", branch)
        r = subprocess.run([PWSH, "-NoLogo", "-NoProfile", "-NonInteractive", "-File", str(self.repo / "scripts/codex/git-safe.ps1"), "add", "plain"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=self.repo)
        return r.returncode, r.stdout + r.stderr

    def test_purpose_named_branches_are_accepted(self):
        for branch in ("feature/TASK-703-claude", "fix/guard-premerge-guard-codex", "docs/a-very-long-purpose-name-that-exceeds-forty-characters-codex",
                       "feature/new-work", "chore/paseo-trial-831"):
            code, out = self.add_on(branch)
            self.assertEqual(code, 0, f"{branch}: {out}")

    def test_branches_from_before_the_rule_can_still_be_committed_to(self):
        for branch in ("feature/TASK-657", "lane/guard/621-test"):
            code, out = self.add_on(branch)
            self.assertEqual(code, 0, f"{branch}: {out}")

    def test_agent_or_lane_prefixes_nested_paths_and_unknown_types_are_refused(self):
        for branch in ("codex/fix-guard", "claude/talent-design", "mercury/update-0123456789ab", "feature/nested/path-claude", "FEATURE/TASK-703-CLAUDE", "work/new-thing"):
            code, out = self.add_on(branch)
            self.assertNotEqual(code, 0, branch)
            self.assertIn("<type>/<purpose>", out, branch)


@unittest.skipUnless(PWSH, "PowerShell is not available")
class GitSafeSyncTest(unittest.TestCase):
    """git-safe sync merges origin/master into the current task branch and stops before committing (#716)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.origin = root / "origin.git"
        git(root, "init", "-q", "--bare", "-b", "master", self.origin.as_posix())
        self.trunk = root / "trunk"  # where "other PRs" land on master
        git(root, "clone", "-q", self.origin.as_posix(), "trunk")
        git(self.trunk, "config", "core.autocrlf", "false")
        git(self.trunk, "checkout", "-q", "-b", "master")
        (self.trunk / "shared.txt").write_text("line one\n")
        git(self.trunk, "add", "shared.txt")
        git(self.trunk, "commit", "-q", "-m", "seed")
        git(self.trunk, "push", "-q", "origin", "master")
        self.repo = root / "repo"
        git(root, "clone", "-q", self.origin.as_posix(), "repo")
        for key, value in (("core.autocrlf", "false"), ("user.name", "t"), ("user.email", "t@example.com")):
            git(self.repo, "config", key, value)
        git(self.repo, "checkout", "-q", "-b", "feature/TASK-1-codex")
        (self.repo / "scripts/codex").mkdir(parents=True)
        for name in ("git-safe.ps1", "guard.ps1"):
            shutil.copyfile(SCRIPTS / name, self.repo / "scripts/codex" / name)
        (self.repo / ".git/info/exclude").write_text("scripts/\n.mercury/\n")

    def run_ps(self, script, *args):
        r = subprocess.run([PWSH, "-NoLogo", "-NoProfile", "-NonInteractive", "-File", str(self.repo / "scripts/codex" / script), *args],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=self.repo, timeout=120)
        return r.returncode, r.stdout + r.stderr

    def sync(self, *args):
        return self.run_ps("git-safe.ps1", "sync", *args)

    def test_sync_leaves_submodule_remotes_alone(self):
        sub = self.repo.parent / "upstream"
        make_repo(sub)
        git(self.repo, "-c", "protocol.file.allow=always", "submodule", "add", "-q", sub.as_posix(), "lib")
        git(self.repo, "commit", "-qm", "add lib")
        git(self.repo, "config", "fetch.recurseSubmodules", "true")
        sub.rename(sub.with_name("offline"))
        self.land_on_master("more", "trunk")
        code, out = self.sync()
        self.assertEqual(code, 0, out)
        self.assertIn("sync=merged", out)

    def land_on_master(self, name, text):
        (self.trunk / name).write_text(text)
        git(self.trunk, "add", name)
        git(self.trunk, "commit", "-q", "-m", f"land {name}")
        git(self.trunk, "push", "-q", "origin", "master")

    def commit_on_branch(self, name, text):
        (self.repo / name).write_text(text)
        git(self.repo, "add", name)
        git(self.repo, "commit", "-q", "-m", f"branch {name}")

    def merging(self):
        return (self.repo / ".git/MERGE_HEAD").exists()

    def test_up_to_date_changes_nothing(self):
        head = git(self.repo, "rev-parse", "HEAD")
        code, out = self.sync()
        self.assertEqual(code, 0, out)
        self.assertIn("sync=up-to-date", out)
        self.assertFalse(self.merging())
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), head)

    def test_empty_params_object_uses_default_integration_branch_under_strict_mode(self):
        config = self.repo / ".mercury" / "config.json"
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text('{"params": {}}', encoding="utf-8")
        code, out = self.sync()
        self.assertEqual(code, 0, out)
        self.assertIn("sync=up-to-date", out)

    def test_config_whose_top_level_is_not_an_object_is_refused(self):
        # null or a list must not silently fall back to master (Argus on #840).
        config = self.repo / ".mercury" / "config.json"
        config.parent.mkdir(parents=True, exist_ok=True)
        for text in ("null", "[]", "[{}]"):
            with self.subTest(text=text):
                config.write_text(text, encoding="utf-8")
                code, out = self.sync()
                self.assertNotEqual(code, 0, out)
                self.assertIn("not a JSON object", out)

    def test_merges_the_fetched_commit_when_the_tracking_ref_moves(self):
        self.land_on_master("theirs.txt", "theirs\n")
        target = git(self.trunk, "rev-parse", "HEAD").strip()
        with ref_moved_before("merge --no-ff", self.repo, "refs/remotes/origin/master") as later:
            code, out = self.sync()
        self.assertEqual(git(self.repo, "rev-parse", "origin/master").strip(), later, out)  # it did move in between
        self.assertEqual((code, git(self.repo, "rev-parse", "MERGE_HEAD").strip()), (0, target), out)

    def test_a_clean_merge_is_staged_then_concluded_with_git_safe_commit(self):
        self.commit_on_branch("mine.txt", "mine\n")
        self.land_on_master("theirs.txt", "theirs\n")
        code, out = self.sync()
        self.assertEqual(code, 0, out)
        self.assertIn("sync=merged", out)
        self.assertTrue(self.merging())  # stopped before committing
        self.assertEqual(git(self.repo, "rev-list", "--count", "HEAD"), "2\n")
        self.assertEqual(self.run_ps("git-safe.ps1", "commit", "-Message", "chore(TASK-1): merge master")[0], 1)  # no review mark
        self.assertEqual(self.run_ps("guard.ps1", "mark-review")[0], 0)
        code, out = self.run_ps("git-safe.ps1", "commit", "-Message", "chore(TASK-1): merge master")
        self.assertEqual(code, 0, out)
        self.assertFalse(self.merging())
        parents = git(self.repo, "rev-list", "--parents", "-n", "1", "HEAD").split()
        self.assertEqual(parents[2], git(self.repo, "rev-parse", "origin/master").strip())
        self.assertTrue((self.repo / "theirs.txt").exists())
        self.assertEqual(git(self.repo, "rev-parse", "--abbrev-ref", "HEAD").strip(), "feature/TASK-1-codex")

    def test_a_fast_forward_still_stops_as_a_merge(self):
        self.land_on_master("theirs.txt", "theirs\n")
        code, out = self.sync()
        self.assertEqual(code, 0, out)
        self.assertTrue(self.merging())  # --no-ff: the branch history stays its own

    def test_conflicts_are_listed_and_left_for_the_agent(self):
        self.commit_on_branch("shared.txt", "branch edit\n")
        self.land_on_master("shared.txt", "master edit\n")
        code, out = self.sync()
        self.assertEqual(code, 1, out)
        self.assertIn("sync=conflicts", out)
        self.assertIn("conflict: shared.txt", out)
        self.assertTrue(self.merging())
        code, out = self.sync()  # a merge in progress is never stacked on
        self.assertNotEqual(code, 0)
        self.assertIn("Another Git operation is in progress (MERGE_HEAD)", out)
        (self.repo / "shared.txt").write_text("branch edit\nmaster edit\n")
        self.assertEqual(self.run_ps("git-safe.ps1", "add", "shared.txt")[0], 0)
        self.assertEqual(self.run_ps("guard.ps1", "mark-review")[0], 0)
        code, out = self.run_ps("git-safe.ps1", "commit", "-Message", "chore(TASK-1): merge master")
        self.assertEqual(code, 0, out)
        self.assertFalse(self.merging())

    def test_refuses_local_changes_protected_branches_and_arguments(self):
        self.land_on_master("theirs.txt", "theirs\n")
        (self.repo / "shared.txt").write_text("unstaged\n")
        code, out = self.sync()
        self.assertNotEqual(code, 0)
        self.assertIn("staged or unstaged changes", out)
        self.assertIn("[ M] shared.txt", out)  # changed in the work tree only
        git(self.repo, "add", "shared.txt")
        out = self.sync()[1]
        self.assertIn("staged or unstaged changes", out)
        self.assertIn("[M ] shared.txt", out)  # staged: the re-stage hint does not apply
        git(self.repo, "reset", "-q", "--hard")
        for args in (("origin", "develop"), ("-Message", "x")):
            with self.subTest(args=args):
                code, out = self.sync(*args)
                self.assertNotEqual(code, 0)
                self.assertIn("takes no arguments", out)
        for branch, reason in (("master", "Protected branch 'master'"), ("scratch", "Branch 'scratch' does not match")):
            with self.subTest(branch=branch):
                git(self.repo, "checkout", "-q", "-B", branch)
                code, out = self.sync()
                self.assertNotEqual(code, 0)
                self.assertIn(reason, out)
        git(self.repo, "checkout", "-q", "--detach")
        code, out = self.sync()
        self.assertNotEqual(code, 0)
        self.assertIn("Branch 'HEAD' does not match", out)
        self.assertFalse(self.merging())

    def test_refuses_other_operations_in_progress(self):
        self.land_on_master("theirs.txt", "theirs\n")
        marker = self.repo / ".git/CHERRY_PICK_HEAD"
        marker.write_text(git(self.repo, "rev-parse", "HEAD"))
        code, out = self.sync()
        self.assertNotEqual(code, 0)
        self.assertIn("(CHERRY_PICK_HEAD)", out)
        self.assertFalse(self.merging())

    def test_a_failed_merge_without_conflicts_leaves_nothing_behind(self):
        self.land_on_master("theirs.txt", "theirs\n")
        (self.repo / "theirs.txt").write_text("untracked, would be overwritten\n")
        head = git(self.repo, "rev-parse", "HEAD")
        code, out = self.sync()
        self.assertNotEqual(code, 0)
        self.assertIn("would overwrite local files", out)
        self.assertFalse(self.merging())
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), head)
        self.assertEqual((self.repo / "theirs.txt").read_text(), "untracked, would be overwritten\n")
        # An ignored file is in the way just the same; Git alone would replace it silently in a true merge.
        (self.repo / ".git/info/exclude").write_text("scripts/\n.mercury/\ntheirs.txt\n")
        code, out = self.sync()
        self.assertNotEqual(code, 0)
        self.assertEqual((self.repo / "theirs.txt").read_text(), "untracked, would be overwritten\n")
        self.assertFalse(self.merging())
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), head)

    def test_a_rename_that_only_changes_case_is_not_a_file_in_the_way(self):
        git(self.trunk, "mv", "shared.txt", "Shared.txt")  # on Windows and macOS the old name answers for the new one
        git(self.trunk, "commit", "-q", "-m", "rename")
        git(self.trunk, "push", "-q", "origin", "master")
        self.commit_on_branch("mine.txt", "mine\n")
        code, out = self.sync()
        self.assertEqual(code, 0, out)
        self.assertIn("sync=merged", out)

    def folders_that_differ_only_in_case(self, mine):
        # The other side adds files under `Build` and `build`; a local ignored file sits at one of the two paths.
        probe = self.repo / "CaseProbe"
        probe.write_text("x")
        same = (self.repo / "caseprobe").exists()
        probe.unlink()
        if same:
            self.skipTest("this file system does not tell Build from build")
        for name in ("Build/a.txt", "build/b.txt"):
            (self.trunk / name).parent.mkdir()
            (self.trunk / name).write_text("theirs\n")
            git(self.trunk, "add", name)
        git(self.trunk, "commit", "-q", "-m", "two folders")
        git(self.trunk, "push", "-q", "origin", "master")
        (self.repo / ".git/info/exclude").write_text("scripts/\n.mercury/\nBuild/\nbuild/\n")
        (self.repo / mine).parent.mkdir()
        (self.repo / mine).write_text("mine\n")
        self.commit_on_branch("mine.txt", "mine\n")
        head = git(self.repo, "rev-parse", "HEAD")
        code, out = self.sync()
        self.assertNotEqual(code, 0, out)
        self.assertIn("would overwrite local files", out)
        self.assertEqual((self.repo / mine).read_text(), "mine\n")
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), head)
        self.assertFalse(self.merging())

    def test_an_ignored_file_under_the_capitalized_folder_is_in_the_way(self):
        self.folders_that_differ_only_in_case("Build/a.txt")

    def test_an_ignored_file_under_the_lower_case_folder_is_in_the_way(self):
        self.folders_that_differ_only_in_case("build/b.txt")

    def test_an_ignored_file_where_a_folder_is_needed_is_in_the_way(self):
        (self.trunk / "build").mkdir()
        self.land_on_master("build/out.txt", "theirs\n")
        (self.repo / ".git/info/exclude").write_text("scripts/\n.mercury/\nbuild\n")
        (self.repo / "build").write_text("mine\n")
        self.commit_on_branch("mine.txt", "mine\n")
        head = git(self.repo, "rev-parse", "HEAD")
        code, out = self.sync()
        self.assertNotEqual(code, 0, out)
        self.assertIn("would overwrite local files", out)
        self.assertEqual((self.repo / "build").read_text(), "mine\n")
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), head)
        self.assertFalse(self.merging())

    def test_a_merge_that_changes_no_file_can_still_be_concluded(self):
        self.commit_on_branch("theirs.txt", "same\n")  # the branch already has what master brings
        self.land_on_master("theirs.txt", "same\n")
        code, out = self.sync()
        self.assertEqual(code, 0, out)
        self.assertEqual(git(self.repo, "diff", "--cached", "--name-only"), "")
        self.assertEqual(self.run_ps("guard.ps1", "mark-review")[0], 0)
        code, out = self.run_ps("git-safe.ps1", "commit", "-Message", "chore(TASK-1): merge master")
        self.assertEqual(code, 0, out)
        self.assertFalse(self.merging())

    def test_abort_sync_abandons_a_conflicted_sync_and_restores_the_branch(self):
        self.commit_on_branch("shared.txt", "branch edit\n")
        self.land_on_master("shared.txt", "master edit\n")
        head = git(self.repo, "rev-parse", "HEAD")
        code, out = self.sync()
        self.assertEqual(code, 1, out)
        self.assertIn("git-safe abort-sync", out)
        code, out = self.run_ps("git-safe.ps1", "abort-sync")
        self.assertEqual(code, 0, out)
        self.assertIn("sync=aborted", out)
        self.assertFalse(self.merging())
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), head)
        self.assertEqual((self.repo / "shared.txt").read_text(), "branch edit\n")
        self.assertEqual(git(self.repo, "status", "--porcelain", "--untracked-files=no"), "")

    def test_abort_sync_refuses_without_a_sync_merge(self):
        code, out = self.run_ps("git-safe.ps1", "abort-sync")
        self.assertNotEqual(code, 0)
        self.assertIn("No merge is in progress", out)
        for args in (("origin",), ("-Message", "x")):
            with self.subTest(args=args):
                code, out = self.run_ps("git-safe.ps1", "abort-sync", *args)
                self.assertNotEqual(code, 0)
                self.assertIn("takes no arguments", out)
        # A merge started by hand is left alone.
        git(self.repo, "checkout", "-q", "-b", "feature/side-codex")
        self.commit_on_branch("side.txt", "side\n")
        git(self.repo, "checkout", "-q", "feature/TASK-1-codex")
        self.commit_on_branch("mine.txt", "mine\n")
        git(self.repo, "merge", "-q", "--no-ff", "--no-commit", "feature/side-codex")
        code, out = self.run_ps("git-safe.ps1", "abort-sync")
        self.assertNotEqual(code, 0)
        self.assertIn("was not started by git-safe sync, pull or merge", out)
        self.assertTrue(self.merging())

    def test_abort_sync_refuses_a_merge_of_the_same_commit_redone_by_hand(self):
        self.commit_on_branch("mine.txt", "mine\n")
        self.land_on_master("theirs.txt", "theirs\n")
        self.assertEqual(self.sync()[0], 0)
        git(self.repo, "merge", "--abort")
        git(self.repo, "merge", "-q", "--no-ff", "--no-commit", "origin/master")
        code, out = self.run_ps("git-safe.ps1", "abort-sync")
        self.assertNotEqual(code, 0, out)
        self.assertIn("was not started by git-safe sync, pull or merge", out)
        self.assertTrue(self.merging())

    def test_abort_sync_accepts_a_record_of_the_commit_alone(self):
        """The release before #900 wrote it, and may have started the sync that brings the new script in."""
        self.land_on_master("theirs.txt", "theirs\n")
        self.assertEqual(self.sync()[0], 0)
        (self.repo / ".git/mercury-git-safe-merge").write_text(git(self.repo, "rev-parse", "MERGE_HEAD").strip())
        code, out = self.run_ps("git-safe.ps1", "abort-sync")
        self.assertEqual(code, 0, out)
        self.assertFalse(self.merging())

    def test_abort_sync_refuses_a_protected_branch(self):
        self.land_on_master("theirs.txt", "theirs\n")
        self.assertEqual(self.sync()[0], 0)
        git(self.repo, "branch", "-f", "master", "feature/TASK-1-codex")
        (self.repo / ".git/HEAD").write_text("ref: refs/heads/master\n")  # as if the merge had been started on master
        code, out = self.run_ps("git-safe.ps1", "abort-sync")
        self.assertNotEqual(code, 0)
        self.assertIn("Protected branch 'master'", out)
        self.assertTrue(self.merging())

    def test_an_ordinary_commit_with_nothing_staged_is_still_refused(self):
        self.assertEqual(self.run_ps("guard.ps1", "mark-review")[0], 0)
        code, out = self.run_ps("git-safe.ps1", "commit", "-Message", "chore(TASK-1): nothing")
        self.assertNotEqual(code, 0)
        self.assertIn("No staged changes found", out)


@unittest.skipUnless(PWSH, "PowerShell is not available")
class GitSafePullTest(unittest.TestCase):
    """git-safe pull brings the task branch up to origin/<the same branch> (#783)."""

    BRANCH = "feature/TASK-1-codex"
    setUp = GitSafeSyncTest.setUp
    run_ps = GitSafeSyncTest.run_ps
    commit_on_branch = GitSafeSyncTest.commit_on_branch
    merging = GitSafeSyncTest.merging

    def publish(self):
        git(self.repo, "push", "-q", "origin", self.BRANCH)

    def peer_pushes(self, name, text):
        """Another checkout adds a commit to the task branch on origin, as a merged helper pull request does."""
        git(self.trunk, "fetch", "-q", "origin")
        git(self.trunk, "checkout", "-q", "-B", self.BRANCH, f"origin/{self.BRANCH}")
        (self.trunk / name).write_text(text)
        git(self.trunk, "add", name)
        git(self.trunk, "commit", "-q", "-m", f"peer {name}")
        git(self.trunk, "push", "-q", "origin", self.BRANCH)
        return git(self.trunk, "rev-parse", "HEAD").strip()

    def pull(self, *args):
        return self.run_ps("git-safe.ps1", "pull", *args)

    def head(self):
        return git(self.repo, "rev-parse", "HEAD").strip()

    def test_fast_forwards_when_only_the_remote_moved(self):
        self.publish()
        (self.repo / "note.txt").write_text("untracked, untouched\n")
        peer = self.peer_pushes("theirs.txt", "theirs\n")
        code, out = self.pull()
        self.assertEqual(code, 0, out)
        self.assertIn("pull=fast-forwarded", out)
        self.assertEqual(self.head(), peer)
        self.assertFalse(self.merging())
        self.assertEqual((self.repo / "note.txt").read_text(), "untracked, untouched\n")
        code, out = self.pull()
        self.assertEqual(code, 0, out)
        self.assertIn("pull=up-to-date", out)

    def test_takes_the_fetched_commit_when_the_tracking_ref_moves(self):
        self.publish()
        ref = f"refs/remotes/origin/{self.BRANCH}"
        for step, taken in (("merge --ff-only", "HEAD"), ("merge --no-ff", "MERGE_HEAD")):
            with self.subTest(step):
                if taken == "MERGE_HEAD":  # commits on both sides
                    self.commit_on_branch("mine.txt", "mine\n")
                peer = self.peer_pushes(f"{taken}.txt", "theirs\n")
                with ref_moved_before(step, self.repo, ref) as later:
                    code, out = self.pull()
                self.assertEqual(git(self.repo, "rev-parse", ref).strip(), later, out)  # it did move in between
                self.assertEqual((code, git(self.repo, "rev-parse", taken).strip()), (0, peer), out)

    def test_local_commits_ahead_of_the_remote_are_up_to_date(self):
        self.publish()
        self.commit_on_branch("mine.txt", "mine\n")
        head = self.head()
        code, out = self.pull()
        self.assertEqual(code, 0, out)
        self.assertIn("pull=up-to-date", out)
        self.assertEqual(self.head(), head)

    def test_both_sides_moved_stops_as_a_merge_concluded_with_git_safe_commit(self):
        self.publish()
        peer = self.peer_pushes("theirs.txt", "theirs\n")
        self.commit_on_branch("mine.txt", "mine\n")
        code, out = self.pull()
        self.assertEqual(code, 0, out)
        self.assertIn("pull=merged", out)
        self.assertTrue(self.merging())
        self.assertEqual(self.run_ps("guard.ps1", "mark-review")[0], 0)
        code, out = self.run_ps("git-safe.ps1", "commit", "-Message", "chore(TASK-1): merge the remote branch")
        self.assertEqual(code, 0, out)
        self.assertEqual(git(self.repo, "rev-list", "--parents", "-n", "1", "HEAD").split()[2], peer)
        self.assertTrue((self.repo / "mine.txt").exists() and (self.repo / "theirs.txt").exists())

    def test_conflicts_are_listed_and_abort_sync_restores_the_branch(self):
        self.publish()
        self.peer_pushes("shared.txt", "peer edit\n")
        self.commit_on_branch("shared.txt", "branch edit\n")
        head = self.head()
        code, out = self.pull()
        self.assertEqual(code, 1, out)
        self.assertIn("pull=conflicts", out)
        self.assertIn("conflict: shared.txt", out)
        code, out = self.run_ps("git-safe.ps1", "abort-sync")
        self.assertEqual(code, 0, out)
        self.assertFalse(self.merging())
        self.assertEqual(self.head(), head)
        self.assertEqual((self.repo / "shared.txt").read_text(), "branch edit\n")

    def test_refusals_change_nothing(self):
        head = self.head()
        code, out = self.pull()  # never published
        self.assertNotEqual(code, 0)
        self.assertIn("origin has no branch", out)
        self.publish()
        self.peer_pushes("theirs.txt", "theirs\n")
        (self.repo / "shared.txt").write_text("unstaged\n")
        code, out = self.pull()
        self.assertNotEqual(code, 0)
        self.assertIn("before git-safe pull", out)
        git(self.repo, "checkout", "-q", "--", "shared.txt")
        (self.repo / "theirs.txt").write_text("untracked, would be overwritten\n")
        code, out = self.pull()
        self.assertNotEqual(code, 0)
        self.assertIn("fast-forward to origin/feature/TASK-1-codex was refused", out)
        self.assertEqual((self.repo / "theirs.txt").read_text(), "untracked, would be overwritten\n")
        (self.repo / "theirs.txt").unlink()
        for args in (("origin",), ("-Message", "x")):
            with self.subTest(args=args):
                code, out = self.pull(*args)
                self.assertNotEqual(code, 0)
                self.assertIn("takes no arguments", out)
        self.assertEqual(self.head(), head)
        git(self.repo, "checkout", "-q", "-B", "master")
        code, out = self.pull()
        self.assertNotEqual(code, 0)
        self.assertIn("Protected branch 'master'", out)

    def test_pull_never_writes_to_origin_and_reports_an_unreachable_origin(self):
        self.publish()
        peer = self.peer_pushes("theirs.txt", "theirs\n")
        self.commit_on_branch("mine.txt", "mine\n")
        self.assertEqual(self.pull()[0], 0)
        self.assertEqual(git(self.origin, "rev-parse", f"refs/heads/{self.BRANCH}").strip(), peer)
        self.assertEqual(self.run_ps("git-safe.ps1", "abort-sync")[0], 0)
        head = self.head()
        git(self.repo, "remote", "set-url", "origin", (self.repo.parent / "gone.git").as_posix())
        code, out = self.pull()
        self.assertNotEqual(code, 0)
        self.assertIn("Unable to read origin", out)  # also under Windows PowerShell 5.1, where stderr used to stop the script
        self.assertEqual(self.head(), head)

    def test_an_ignored_local_file_is_never_overwritten(self):
        """A file the worktree ignores (local settings, scratch output) that the remote now tracks: refused, kept."""
        self.publish()
        (self.repo / ".git/info/exclude").write_text("scripts/\n.mercury/\nlocal-settings.json\n")
        (self.repo / "local-settings.json").write_text("mine\n")
        self.peer_pushes("local-settings.json", "theirs\n")
        head = self.head()
        code, out = self.pull()  # only the remote moved: the fast-forward path
        self.assertNotEqual(code, 0, out)
        self.assertEqual((self.repo / "local-settings.json").read_text(), "mine\n")
        self.assertEqual(self.head(), head)
        self.commit_on_branch("mine.txt", "mine\n")
        head = self.head()
        code, out = self.pull()  # both sides moved: the merge path
        self.assertNotEqual(code, 0, out)
        self.assertEqual((self.repo / "local-settings.json").read_text(), "mine\n")
        self.assertEqual(self.head(), head)
        self.assertFalse(self.merging())

    def test_abort_sync_leaves_a_merge_this_script_did_not_start(self):
        self.publish()  # origin/<this branch> exists, as after any push
        git(self.repo, "checkout", "-q", "-b", "feature/side-codex")
        self.commit_on_branch("side.txt", "side\n")
        git(self.repo, "checkout", "-q", self.BRANCH)
        self.commit_on_branch("mine.txt", "mine\n")
        git(self.repo, "merge", "-q", "--no-ff", "--no-commit", "feature/side-codex")
        code, out = self.run_ps("git-safe.ps1", "abort-sync")
        self.assertNotEqual(code, 0)
        self.assertIn("was not started by git-safe", out)
        self.assertTrue(self.merging())


@unittest.skipUnless(PWSH, "PowerShell is not available")
class GitSafeMergeTest(unittest.TestCase):
    """git-safe merge takes another task branch into the current one and stops before committing (#783)."""

    BRANCH = "feature/TASK-1-codex"
    HELPER = "fix/TASK-1-helper-codex"
    setUp = GitSafeSyncTest.setUp
    run_ps = GitSafeSyncTest.run_ps
    commit_on_branch = GitSafeSyncTest.commit_on_branch
    merging = GitSafeSyncTest.merging

    def merge(self, *args):
        return self.run_ps("git-safe.ps1", "merge", *args)

    def head(self):
        return git(self.repo, "rev-parse", "HEAD").strip()

    def local_helper(self, name, text):
        git(self.repo, "checkout", "-q", "-b", self.HELPER)
        self.commit_on_branch(name, text)
        tip = self.head()
        git(self.repo, "checkout", "-q", self.BRANCH)
        return tip

    def test_a_local_branch_is_merged_and_concluded_with_git_safe_commit(self):
        tip = self.local_helper("helper.txt", "helper\n")
        self.commit_on_branch("mine.txt", "mine\n")
        code, out = self.merge(self.HELPER)
        self.assertEqual(code, 0, out)
        self.assertIn("merge=merged", out)
        self.assertTrue(self.merging())
        self.assertEqual((self.repo / ".git/mercury-git-safe-merge").read_text().split()[0], tip)  # recorded when started
        self.assertEqual(self.run_ps("git-safe.ps1", "commit", "-Message", "chore(TASK-1): merge the helper")[0], 1)  # no review mark
        self.assertEqual(self.run_ps("guard.ps1", "mark-review")[0], 0)
        code, out = self.run_ps("git-safe.ps1", "commit", "-Message", "chore(TASK-1): merge the helper")
        self.assertEqual(code, 0, out)
        self.assertEqual(git(self.repo, "rev-list", "--parents", "-n", "1", "HEAD").split()[2], tip)
        self.assertEqual(git(self.repo, "rev-parse", self.HELPER).strip(), tip)  # the source branch is not moved
        self.assertFalse((self.repo / ".git/mercury-git-safe-merge").exists())  # the record ends with the merge
        code, out = self.merge(self.HELPER)
        self.assertEqual(code, 0, out)
        self.assertIn("merge=up-to-date", out)

    def test_merges_the_resolved_commit_when_the_branch_moves(self):
        tip = self.local_helper("helper.txt", "helper\n")
        with ref_moved_before("merge --no-ff", self.repo, f"refs/heads/{self.HELPER}") as later:
            code, out = self.merge(self.HELPER)
        self.assertEqual(git(self.repo, "rev-parse", self.HELPER).strip(), later, out)  # it did move in between
        self.assertEqual((code, git(self.repo, "rev-parse", "MERGE_HEAD").strip()), (0, tip), out)

    def test_a_branch_on_origin_is_fetched_and_merged(self):
        git(self.trunk, "checkout", "-q", "-b", self.HELPER)
        (self.trunk / "helper.txt").write_text("helper\n")
        git(self.trunk, "add", "helper.txt")
        git(self.trunk, "commit", "-q", "-m", "helper")
        git(self.trunk, "push", "-q", "origin", self.HELPER)
        tip = git(self.trunk, "rev-parse", "HEAD").strip()
        code, out = self.merge(self.HELPER)  # not a local branch
        self.assertNotEqual(code, 0)
        # PowerShell wraps a long error at the terminal width, which differs between hosts: compare without the wrapping.
        flat = " ".join(re.sub(r"\x1b\[[0-9;]*m|[|]", " ", out).split())
        self.assertIn(f"For a branch on origin, name it origin/{self.HELPER}", flat)
        code, out = self.merge(f"origin/{self.HELPER}")
        self.assertEqual(code, 0, out)
        self.assertIn("merge=merged", out)
        self.assertEqual(git(self.repo, "rev-parse", "MERGE_HEAD").strip(), tip)

    def test_origins_default_branch_comes_in_when_the_project_integrates_elsewhere(self):
        """#793: a release of the integration branch (master here) into the default branch (main) takes main in."""
        for name in ("main", "develop"):
            git(self.trunk, "checkout", "-q", "-B", name, "master")
            (self.trunk / f"{name}.txt").write_text(f"{name}\n")
            git(self.trunk, "add", f"{name}.txt")
            git(self.trunk, "commit", "-q", "-m", name)
            git(self.trunk, "push", "-q", "origin", name)
        tip = git(self.trunk, "rev-parse", "main").strip()
        head = self.head()
        # origin's default branch is still master, the integration branch: main is only a protected name.
        code, out = self.merge("origin/main")
        self.assertNotEqual(code, 0)
        self.assertIn("does not take a protected branch", out)
        git(self.origin, "symbolic-ref", "HEAD", "refs/heads/main")
        git(self.repo, "branch", "-q", "main", "master")
        for source in ("main", "origin/develop", "origin/master", "origin/Main"):
            with self.subTest(source=source):  # a local copy, another protected branch, the trunk, another spelling
                code, out = self.merge(source)
                self.assertNotEqual(code, 0)
                self.assertIn("does not take a protected branch", out)
                self.assertFalse(self.merging())
        self.assertEqual(self.head(), head)
        code, out = self.merge("origin/main")
        self.assertEqual(code, 0, out)
        self.assertIn("merge=merged", out)
        self.assertEqual(git(self.repo, "rev-parse", "MERGE_HEAD").strip(), tip)
        code, out = self.run_ps("git-safe.ps1", "abort-sync")
        self.assertEqual(code, 0, out)
        self.assertFalse(self.merging())

    def test_conflicts_are_listed_and_abort_sync_restores_the_branch(self):
        self.local_helper("shared.txt", "helper edit\n")
        self.commit_on_branch("shared.txt", "branch edit\n")
        head = self.head()
        code, out = self.merge(self.HELPER)
        self.assertEqual(code, 1, out)
        self.assertIn("merge=conflicts", out)
        self.assertIn("conflict: shared.txt", out)
        code, out = self.run_ps("git-safe.ps1", "abort-sync")
        self.assertEqual(code, 0, out)
        self.assertFalse(self.merging())
        self.assertEqual(self.head(), head)
        self.assertEqual((self.repo / "shared.txt").read_text(), "branch edit\n")

    def test_refusals_change_nothing(self):
        self.local_helper("helper.txt", "helper\n")
        head = self.head()
        cases = (((), "exactly one argument"), ((self.HELPER, "extra"), "exactly one argument"),
                 ((self.HELPER, "-Message", "x"), "exactly one argument"),
                 (("master",), "does not take a protected branch"), (("origin/master",), "does not take a protected branch"),
                 ((self.BRANCH,), "Use git-safe pull"), (("origin/feature/none-codex",), "origin has no branch"),
                 (("feature/none-codex",), "There is no local branch"),
                 (("Master",), "does not take a protected branch"), (("origin/origin/x",), "origin has no branch"),
                 (("--abort",), "plain branch name"), (("a..b",), "plain branch name"), (("HEAD~1",), "plain branch name"),
                 (("refs/heads/x:y",), "plain branch name"))
        for args, reason in cases:
            with self.subTest(args=args):
                code, out = self.merge(*args)
                self.assertNotEqual(code, 0)
                self.assertIn(reason, out)
                self.assertFalse(self.merging())
        (self.repo / "shared.txt").write_text("unstaged\n")
        code, out = self.merge(self.HELPER)
        self.assertNotEqual(code, 0)
        self.assertIn("staged or unstaged changes", out)
        git(self.repo, "checkout", "-q", "--", "shared.txt")
        self.assertEqual(self.head(), head)
        git(self.repo, "checkout", "-q", "-B", "master")
        code, out = self.merge(self.HELPER)
        self.assertNotEqual(code, 0)
        self.assertIn("Protected branch 'master'", out)



@unittest.skipUnless(PWSH, "PowerShell is not available")
class GitSafeFastForwardTest(unittest.TestCase):
    """git-safe fast-forward brings the main checkout on the integration branch up to origin, and nothing else (#741)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        origin = root / "origin.git"
        git(root, "init", "-q", "--bare", "-b", "main", origin.as_posix())
        self.trunk = root / "trunk"  # where merged pull requests land
        git(root, "clone", "-q", origin.as_posix(), "trunk")
        git(self.trunk, "config", "core.autocrlf", "false")
        git(self.trunk, "checkout", "-q", "-b", "main")
        (self.trunk / "shared.txt").write_text("one\n")
        git(self.trunk, "add", "shared.txt")
        git(self.trunk, "commit", "-q", "-m", "seed")
        git(self.trunk, "push", "-q", "origin", "main")
        self.repo = root / "main-checkout"
        git(root, "clone", "-q", origin.as_posix(), "main-checkout")
        for key, value in (("core.autocrlf", "false"), ("user.name", "t"), ("user.email", "t@example.com")):
            git(self.repo, "config", key, value)
        self.scripts = self.repo / ".mercury/packs/git-safe/scripts"
        self.scripts.mkdir(parents=True)
        for name in ("git-safe.ps1", "guard.ps1"):
            shutil.copyfile(SCRIPTS / name, self.scripts / name)
        (self.repo / ".mercury/config.json").write_text('{"params": {"integration_branch": "main"}}')
        (self.repo / ".git/info/exclude").write_text(".mercury/\n")

    def ff(self, *args, cwd=None):
        return run_ps(self.scripts / "git-safe.ps1", "fast-forward", *args, cwd=cwd or self.repo)

    def land(self, name, text):
        (self.trunk / name).write_text(text)
        git(self.trunk, "add", name)
        git(self.trunk, "commit", "-q", "-m", f"land {name}")
        git(self.trunk, "push", "-q", "origin", "main")
        return git(self.trunk, "rev-parse", "HEAD").strip()

    def head(self):
        return git(self.repo, "rev-parse", "HEAD").strip()

    def test_up_to_date_changes_nothing(self):
        head = self.head()
        code, out = self.ff()
        self.assertEqual(code, 0, out)
        self.assertIn("fast-forward=up-to-date", out)
        self.assertEqual(self.head(), head)

    def test_an_ignored_local_file_is_never_overwritten(self):
        (self.repo / ".git/info/exclude").write_text(".mercury/\nlocal-settings.json\n")
        (self.repo / "local-settings.json").write_text("mine\n")
        self.land("local-settings.json", "theirs\n")
        head = self.head()
        code, out = self.ff()
        self.assertNotEqual(code, 0, out)
        self.assertEqual((self.repo / "local-settings.json").read_text(), "mine\n")
        self.assertEqual(self.head(), head)

    def test_fast_forwards_and_keeps_local_changes_it_does_not_touch(self):
        (self.repo / "shared.txt").write_text("human edit\n")
        (self.repo / "scratch.txt").write_text("untracked\n")
        target = self.land("theirs.txt", "theirs\n")
        code, out = self.ff(cwd=self.trunk)  # the target is the checkout holding the script, not the caller
        self.assertEqual(code, 0, out)
        self.assertIn("fast-forward=updated", out)
        self.assertIn(f"head={target}", out)
        self.assertEqual(self.head(), target)
        self.assertEqual(git(self.repo, "rev-list", "--count", "HEAD"), "2\n")  # no merge commit
        self.assertEqual((self.repo / "shared.txt").read_text(), "human edit\n")
        self.assertTrue((self.repo / "scratch.txt").exists())

    def test_takes_the_fetched_commit_when_the_tracking_ref_moves(self):
        target = self.land("theirs.txt", "theirs\n")
        with ref_moved_before("merge --ff-only", self.repo, "refs/remotes/origin/main") as later:
            code, out = self.ff()
        self.assertEqual(git(self.repo, "rev-parse", "refs/remotes/origin/main").strip(), later, out)  # it did move
        self.assertEqual((code, self.head()), (0, target), out)

    def test_refuses_to_overwrite_a_local_change_even_with_autostash(self):
        """Review of #741: merge.autoStash would stash the edit, move HEAD and could leave the edit stashed."""
        (self.repo / "shared.txt").write_text("human edit\n")
        self.land("shared.txt", "two\n")
        head = self.head()
        for autostash in ("false", "true"):
            with self.subTest(autostash=autostash):
                git(self.repo, "config", "merge.autoStash", autostash)
                code, out = self.ff()
                self.assertNotEqual(code, 0, out)
                self.assertIn("HEAD was not moved", out)
                self.assertEqual(self.head(), head)
                self.assertEqual((self.repo / "shared.txt").read_text(), "human edit\n")
                self.assertEqual(git(self.repo, "stash", "list").strip(), "")

    def test_refuses_to_overwrite_an_untracked_file(self):
        (self.repo / "theirs.txt").write_text("mine, untracked\n")
        self.land("theirs.txt", "theirs\n")
        head = self.head()
        code, out = self.ff()
        self.assertNotEqual(code, 0, out)
        self.assertEqual(self.head(), head)
        self.assertEqual((self.repo / "theirs.txt").read_text(), "mine, untracked\n")

    def test_refuses_a_linked_worktree_on_the_trunk(self):
        self.land("theirs.txt", "theirs\n")
        git(self.repo, "checkout", "-q", "--detach")
        linked = self.repo.parent / "linked"
        git(self.repo, "worktree", "add", "-q", linked.as_posix(), "main")
        code, out = run_ps(self.scripts / "git-safe.ps1", "fast-forward", cwd=linked)
        self.assertNotEqual(code, 0, out)  # the script copy in the main checkout acts on the main checkout: detached
        scripts = linked / ".mercury/packs/git-safe/scripts"
        scripts.mkdir(parents=True)
        for name in ("git-safe.ps1", "guard.ps1"):
            shutil.copyfile(SCRIPTS / name, scripts / name)
        (linked / ".mercury/config.json").write_text('{"params": {"integration_branch": "main"}}')
        head = git(linked, "rev-parse", "HEAD").strip()
        code, out = run_ps(scripts / "git-safe.ps1", "fast-forward", cwd=linked)
        self.assertNotEqual(code, 0, out)
        self.assertIn("only on the main checkout", out)
        self.assertEqual(git(linked, "rev-parse", "HEAD").strip(), head)

    def test_without_a_config_the_trunk_is_master(self):
        (self.repo / ".mercury/config.json").unlink()
        code, out = self.ff()
        self.assertNotEqual(code, 0, out)
        self.assertIn("acts only on the integration branch 'master'", out)

    def test_refuses_local_commits(self):
        (self.repo / "local.txt").write_text("local\n")
        git(self.repo, "add", "local.txt")
        git(self.repo, "commit", "-q", "-m", "local")
        self.land("theirs.txt", "theirs\n")
        head = self.head()
        code, out = self.ff()
        self.assertNotEqual(code, 0, out)
        self.assertIn("a fast-forward is impossible", out)
        self.assertEqual(self.head(), head)

    def test_refuses_other_branches_arguments_and_operations_in_progress(self):
        self.land("theirs.txt", "theirs\n")
        head = self.head()
        for args in (("origin", "main"), ("-Message", "x")):
            with self.subTest(args=args):
                code, out = self.ff(*args)
                self.assertNotEqual(code, 0)
                self.assertIn("takes no arguments", out)
        (self.repo / ".git/MERGE_HEAD").write_text(head + "\n")
        code, out = self.ff()
        self.assertNotEqual(code, 0)
        self.assertIn("(MERGE_HEAD)", out)
        (self.repo / ".git/MERGE_HEAD").unlink()
        git(self.repo, "checkout", "-q", "-b", "feature/TASK-4-claude")
        code, out = self.ff()
        self.assertNotEqual(code, 0)
        self.assertIn("acts only on the integration branch 'main'", out)
        git(self.repo, "checkout", "-q", "--detach")
        code, out = self.ff()
        self.assertNotEqual(code, 0)
        self.assertIn("acts only on the integration branch", out)
        self.assertEqual(self.head(), head)


def run_ps(script, *args, cwd):
    r = subprocess.run([PWSH, "-NoLogo", "-NoProfile", "-NonInteractive", "-File", str(script), *args],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd, timeout=120)
    return r.returncode, r.stdout + r.stderr


@unittest.skipUnless(PWSH, "PowerShell is not available")
class GitSafePackTest(unittest.TestCase):
    """The pack copy acts on the work tree that holds it and keeps its review mark in the Git directory (#723)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.caller = root / "caller"  # the checkout the agent happens to run in
        make_repo(self.caller)
        git(self.caller, "checkout", "-q", "-b", "feature/TASK-2-claude")
        self.project = root / "project"  # the downstream project with the pack installed
        make_repo(self.project)
        git(self.project, "checkout", "-q", "-b", "docs/kb-links-claude")
        self.scripts = self.project / ".mercury/packs/git-safe/scripts"
        self.scripts.mkdir(parents=True)
        for name in ("git-safe.ps1", "guard.ps1"):
            shutil.copyfile(SCRIPTS / name, self.scripts / name)
        (self.project / ".git/info/exclude").write_text(".mercury/\n")

    def test_the_target_is_the_work_tree_holding_the_script_not_the_caller(self):
        (self.project / "note.md").write_text("note\n")
        (self.caller / "note.md").write_text("caller\n")
        code, out = run_ps(self.scripts / "git-safe.ps1", "add", "note.md", cwd=self.caller)
        self.assertEqual(code, 0, out)
        self.assertIn("note.md", git(self.project, "diff", "--cached", "--name-only"))
        self.assertEqual(git(self.caller, "diff", "--cached", "--name-only").strip(), "")
        code, out = run_ps(self.scripts / "guard.ps1", "status", cwd=self.caller)
        self.assertEqual(code, 0, out)
        self.assertIn("branch=docs/kb-links-claude", out)

    def test_the_review_mark_lives_in_the_git_directory(self):
        (self.project / "note.md").write_text("note\n")
        git(self.project, "add", "note.md")
        code, out = run_ps(self.scripts / "guard.ps1", "mark-review", cwd=self.project)
        self.assertEqual(code, 0, out)
        self.assertTrue((self.project / ".git/mercury-review-passed").is_file())
        self.assertFalse((self.project / ".mercury/state").exists())
        code, out = run_ps(self.scripts / "git-safe.ps1", "commit", "-Message", "docs(TASK-2): note", cwd=self.caller)
        self.assertEqual(code, 0, out)
        self.assertIn("docs(TASK-2): note", git(self.project, "log", "-1", "--format=%s"))
        self.assertEqual(git(self.caller, "log", "--format=%s").strip(), "seed")

    def test_an_unusable_integration_branch_is_refused(self):
        (self.project / ".mercury/config.json").write_text('{"params": {"integration_branch": "main; rm -rf"}}')
        code, out = run_ps(self.scripts / "git-safe.ps1", "sync", cwd=self.project)
        self.assertNotEqual(code, 0, out)
        # PowerShell colours and wraps the error to the console width (with a "| " gutter on Linux); compare the bare words.
        bare = re.sub(r"\x1b\[[0-9;]*m|[\s|]", "", out)
        self.assertIn("notaplainbranchname", bare)


@unittest.skipUnless(PWSH, "PowerShell is not available")
class GitSafeSyncIntegrationBranchTest(unittest.TestCase):
    """sync merges origin/<params.integration_branch>, here main, not master (#723)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        origin = root / "origin.git"
        git(root, "init", "-q", "--bare", "-b", "main", origin.as_posix())
        self.trunk = root / "trunk"
        git(root, "clone", "-q", origin.as_posix(), "trunk")
        git(self.trunk, "config", "core.autocrlf", "false")
        git(self.trunk, "checkout", "-q", "-b", "main")
        (self.trunk / "shared.txt").write_text("one\n")
        git(self.trunk, "add", "shared.txt")
        git(self.trunk, "commit", "-q", "-m", "seed")
        git(self.trunk, "push", "-q", "origin", "main")
        self.repo = root / "repo"
        git(root, "clone", "-q", origin.as_posix(), "repo")
        for key, value in (("core.autocrlf", "false"), ("user.name", "t"), ("user.email", "t@example.com")):
            git(self.repo, "config", key, value)
        git(self.repo, "checkout", "-q", "-b", "feature/TASK-3-codex")
        self.scripts = self.repo / ".mercury/packs/git-safe/scripts"
        self.scripts.mkdir(parents=True)
        for name in ("git-safe.ps1", "guard.ps1"):
            shutil.copyfile(SCRIPTS / name, self.scripts / name)
        (self.repo / ".mercury/config.json").write_text('{"params": {"integration_branch": "main"}}')
        (self.repo / ".git/info/exclude").write_text(".mercury/\n")

    def test_sync_merges_the_integration_branch(self):
        (self.trunk / "theirs.txt").write_text("theirs\n")
        git(self.trunk, "add", "theirs.txt")
        git(self.trunk, "commit", "-q", "-m", "land theirs")
        git(self.trunk, "push", "-q", "origin", "main")
        code, out = run_ps(self.scripts / "git-safe.ps1", "sync", cwd=self.repo)
        self.assertEqual(code, 0, out)
        self.assertIn("sync=merged", out)
        self.assertTrue((self.repo / "theirs.txt").is_file())
        self.assertTrue((self.repo / ".git/MERGE_HEAD").exists())


@unittest.skipUnless(PWSH, "PowerShell is not available")
class ForwarderTest(unittest.TestCase):
    """Mercury's scripts/codex entries forward to the pack with their parameters intact (#723).

    Runs in a throw-away repository laid out like Mercury and on a task branch, so the result never depends on what the
    Mercury checkout running the tests has checked out (CI checks out a detached merge commit)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name) / "mercury"
        make_repo(self.repo)
        git(self.repo, "checkout", "-q", "-b", "feature/TASK-5-claude")
        for rel, source in (("scripts/codex", FORWARDERS), ("packs/git-safe/scripts", SCRIPTS)):
            (self.repo / rel).mkdir(parents=True)
            for name in ("git-safe.ps1", "guard.ps1"):
                shutil.copyfile(source / name, self.repo / rel / name)
        (self.repo / ".git/info/exclude").write_text("scripts/" + chr(10) + "packs/" + chr(10))
        self.forwarders = self.repo / "scripts/codex"

    def test_remaining_arguments_reach_the_pack_script_and_its_exit_code_comes_back(self):
        # Only the pack script knows that master is protected, so this message proves the arguments arrived.
        code, out = run_ps(self.forwarders / "git-safe.ps1", "push", "origin", "HEAD:master", cwd=self.repo)
        self.assertEqual(code, 1, out)
        self.assertIn("targets a protected branch", out)

    def test_named_parameters_reach_the_guard(self):
        # The receipt check runs inside the pack guard before anything else, so it fires only if -NativeReviewReceipt arrived.
        code, out = run_ps(self.forwarders / "guard.ps1", "status", "-NativeReviewReceipt", "x.json", cwd=self.repo)
        self.assertEqual(code, 1, out)
        self.assertIn("valid only with the pre-merge action", out)
        code, out = run_ps(self.forwarders / "guard.ps1", "status", cwd=self.repo)
        self.assertEqual(code, 0, out)
        self.assertIn("branch=feature/TASK-5-claude", out)

    def test_message_file_reaches_the_pack_script(self):
        # Only the pack script reads the file, so this message proves -MessageFile arrived as a named parameter.
        code, out = run_ps(self.forwarders / "git-safe.ps1", "commit", "-MessageFile", "missing-message.txt", cwd=self.repo)
        self.assertEqual(code, 1, out)
        self.assertIn("Commitmessagefilenotfound", bare(out))


def bare(out):
    """PowerShell colours and wraps an error to the console width (with a "| " gutter on Linux); keep the bare words."""
    return re.sub(r"\x1b\[[0-9;]*m|[\s|]", "", out)


@unittest.skipUnless(PWSH, "PowerShell is not available")
class GitSafeMessageFileTest(unittest.TestCase):
    """git-safe commit -MessageFile takes a multi-line message from a UTF-8 file, with the checks of -Message (#833)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.repo = self.root / "repo"
        make_repo(self.repo)
        git(self.repo, "checkout", "-q", "-b", "feature/TASK-6-codex")
        self.scripts = self.repo / "scripts/codex"
        self.scripts.mkdir(parents=True)
        for name in ("git-safe.ps1", "guard.ps1"):
            shutil.copyfile(SCRIPTS / name, self.scripts / name)
        (self.repo / ".git/info/exclude").write_text("scripts/\n")
        (self.repo / "plain.txt").write_text("x\n")
        git(self.repo, "add", "plain.txt")

    def run_ps(self, script, *args):
        return run_ps(self.scripts / script, *args, cwd=self.repo)

    def message_file(self, text, name="message.txt", bom=False):
        path = self.root / name
        path.write_bytes((b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8"))
        return str(path)

    def commits(self):
        return git(self.repo, "rev-list", "--count", "HEAD").strip()

    def test_a_multi_line_message_from_a_file_is_committed_word_for_word(self):
        text = "chore(TASK-6): 多行提交说明\n\nThe body says why.\n- a list line\n\nRefs #833\n"
        self.assertEqual(self.run_ps("guard.ps1", "mark-review")[0], 0)
        # Written with a UTF-8 BOM, as Windows editors often do: the BOM must not reach the commit message.
        code, out = self.run_ps("git-safe.ps1", "commit", "-MessageFile", self.message_file(text, bom=True))
        self.assertEqual(code, 0, out)
        self.assertEqual(git(self.repo, "cat-file", "commit", "HEAD").split("\n\n", 1)[1], text)
        self.assertIn("plain.txt", git(self.repo, "show", "--name-only", "--format=", "HEAD"))
        self.assertEqual(list((self.repo / ".git").glob("mercury-commit-message*")), [])  # the UTF-8 copy is removed

    def test_a_relative_path_is_read_from_the_guarded_work_tree_not_the_callers_directory(self):
        # A long-lived session calls the task worktree's script from the main checkout: a relative path must name the
        # file in the guarded work tree, never a same-named file in the caller's directory.
        (self.repo / ".git/info/exclude").write_text("scripts/\n.tmp/\n")
        (self.repo / ".tmp").mkdir()
        (self.repo / ".tmp/msg.txt").write_text("chore(TASK-6): from the work tree\n", encoding="utf-8")
        caller = self.root / "caller"
        (caller / ".tmp").mkdir(parents=True)
        (caller / ".tmp/msg.txt").write_text("chore(TASK-6): from the caller\n", encoding="utf-8")
        self.assertEqual(self.run_ps("guard.ps1", "mark-review")[0], 0)
        code, out = run_ps(self.scripts / "git-safe.ps1", "commit", "-MessageFile", ".tmp/msg.txt", cwd=caller)
        self.assertEqual(code, 0, out)
        self.assertEqual(git(self.repo, "log", "-1", "--format=%s").strip(), "chore(TASK-6): from the work tree")

    @unittest.skipUnless(sys.platform == "win32", "drive-relative paths exist only on Windows")
    def test_a_drive_relative_path_is_refused(self):
        self.assertEqual(self.run_ps("guard.ps1", "mark-review")[0], 0)
        for path in ("C:msg.txt", "\\msg.txt"):
            with self.subTest(path=path):
                code, out = self.run_ps("git-safe.ps1", "commit", "-MessageFile", path)
                self.assertNotEqual(code, 0)
                self.assertIn("depends on the current drive", out)
        self.assertEqual(self.commits(), "1")

    def test_the_remotes_default_branch_is_protected_even_when_it_looks_like_a_task_branch(self):
        # A downstream whose default branch is build/release and whose integration branch is another one (#832).
        git(self.repo, "update-ref", "refs/remotes/origin/build/release", "HEAD")
        git(self.repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/build/release")
        git(self.repo, "checkout", "-q", "-b", "build/release")
        self.run_ps("guard.ps1", "mark-review")
        code, out = self.run_ps("git-safe.ps1", "commit", "-Message", "build(TASK-6): direct write")
        self.assertNotEqual(code, 0)
        self.assertIn("Protected branch 'build/release'", out)
        self.assertEqual(self.commits(), "1")

    def test_an_input_file_in_the_git_directory_is_never_removed(self):
        # The old fixed name of the copy: the input must survive, and the copy must not overwrite it.
        text = "chore(TASK-6): message kept in the Git directory\n"
        source = self.repo / ".git/mercury-commit-message"
        source.write_bytes(text.encode("utf-8"))
        self.assertEqual(self.run_ps("guard.ps1", "mark-review")[0], 0)
        code, out = self.run_ps("git-safe.ps1", "commit", "-MessageFile", str(source))
        self.assertEqual(code, 0, out)
        self.assertEqual(source.read_bytes(), text.encode("utf-8"))
        self.assertEqual(git(self.repo, "cat-file", "commit", "HEAD").split("\n\n", 1)[1], text)
        self.assertEqual(list((self.repo / ".git").glob("mercury-commit-message-*")), [])

    def test_message_and_message_file_together_or_neither_are_refused(self):
        self.assertEqual(self.run_ps("guard.ps1", "mark-review")[0], 0)
        for args in (("-Message", "chore(TASK-6): one", "-MessageFile", self.message_file("chore(TASK-6): two\n")), ()):
            with self.subTest(args=args):
                code, out = self.run_ps("git-safe.ps1", "commit", *args)
                self.assertNotEqual(code, 0, out)
                self.assertIn("exactlyoneof-Messageand-MessageFile", bare(out))
        self.assertEqual(self.commits(), "1")

    def test_a_missing_or_empty_file_is_refused(self):
        self.assertEqual(self.run_ps("guard.ps1", "mark-review")[0], 0)
        cases = ((str(self.root / "missing.txt"), "Commitmessagefilenotfound"),
                 (self.message_file("", "empty.txt"), "Commitmessagefileisempty"),
                 (self.message_file(" \n\t\n", "blank.txt"), "Commitmessagefileisempty"))
        for path, expected in cases:
            with self.subTest(path=path):
                code, out = self.run_ps("git-safe.ps1", "commit", "-MessageFile", path)
                self.assertNotEqual(code, 0, out)
                self.assertIn(expected, bare(out))
        self.assertEqual(self.commits(), "1")

    def test_commit_rejects_a_trailing_path(self):
        self.assertEqual(self.run_ps("guard.ps1", "mark-review")[0], 0)
        self.assertNotEqual(self.run_ps("git-safe.ps1", "commit", "-m", "fix: typo", "plain.txt")[0], 0)
        self.assertEqual(self.commits(), "1")

    def test_quoted_message_never_expands_the_reviewed_commit(self):
        self.assertEqual(self.run_ps("guard.ps1", "mark-review")[0], 0)
        (self.repo / "seed.txt").write_text("unstaged")
        message = 'docs: describe "sync --all"'
        shell = shutil.which("powershell.exe") or PWSH
        subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command",
                        "& ./scripts/codex/git-safe.ps1 commit -Message $env:TEST_MESSAGE"],
                       env=dict(os.environ, TEST_MESSAGE=message), cwd=self.repo, check=True, timeout=60)
        self.assertEqual(git(self.repo, "show", "--format=%s", "--name-only", "HEAD").splitlines(),
                         [message, "", "plain.txt"])

    def test_the_short_form_m_still_means_message(self):
        # -MessageFile also starts with -m; the alias keeps "-m" bound to -Message instead of an ambiguity error.
        self.assertEqual(self.run_ps("guard.ps1", "mark-review")[0], 0)
        code, out = self.run_ps("git-safe.ps1", "commit", "-m", "chore(TASK-6): short form")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.commits(), "2")

    def test_the_commit_is_recorded_as_utf8_whatever_the_repository_encoding(self):
        # A repository set to another commit encoding must not get UTF-8 bytes labelled as that encoding.
        git(self.repo, "config", "i18n.commitEncoding", "GBK")
        text = "chore(TASK-6): 中文说明\n"
        self.assertEqual(self.run_ps("guard.ps1", "mark-review")[0], 0)
        code, out = self.run_ps("git-safe.ps1", "commit", "-MessageFile", self.message_file(text))
        self.assertEqual(code, 0, out)
        header, body = git(self.repo, "cat-file", "commit", "HEAD").split("\n\n", 1)
        self.assertNotIn("\nencoding ", "\n" + header)
        self.assertEqual(body, text)

    def test_a_file_that_is_not_utf8_is_refused(self):
        # Not valid UTF-8, so none of these may be committed with U+FFFD: a GBK file, the same bytes after a UTF-8
        # byte order mark (a reader that honours the mark must not fall back to lenient decoding), and UTF-16.
        text = "chore(TASK-6): 中文说明\n"
        cases = (("gbk.txt", text.encode("gbk")),
                 ("bom-gbk.txt", b"\xef\xbb\xbf" + text.encode("gbk")),
                 ("utf16.txt", text.encode("utf-16")),
                 ("utf16le-ascii.txt", "chore(TASK-6): ascii only\n".encode("utf-16-le")))
        self.assertEqual(self.run_ps("guard.ps1", "mark-review")[0], 0)
        for name, data in cases:
            with self.subTest(name=name):
                path = self.root / name
                path.write_bytes(data)
                code, out = self.run_ps("git-safe.ps1", "commit", "-MessageFile", str(path))
                self.assertNotEqual(code, 0, out)
                self.assertIn("CommitmessagefileisnotvalidUTF-8", bare(out))
        self.assertEqual(self.commits(), "1")

    def test_other_actions_refuse_a_message_file(self):
        (self.repo / "other.txt").write_text("y\n")
        path = self.message_file("chore(TASK-6): x\n")
        for args in (("add", "other.txt"), ("push", "origin", "feature/TASK-6-codex"), ("sync",), ("abort-sync",)):
            with self.subTest(args=args):
                code, out = self.run_ps("git-safe.ps1", *args, "-MessageFile", path)
                self.assertNotEqual(code, 0, out)
                self.assertIn("-MessageFileisvalidonlywiththecommitaction", bare(out))
        self.assertNotIn("other.txt", git(self.repo, "diff", "--cached", "--name-only"))
        self.assertEqual(self.commits(), "1")

@unittest.skipUnless(PWSH, "PowerShell is not available")
class ProtectionTest(unittest.TestCase):
    """A custom integration branch is protected, and inherited Git variables are refused (#723)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name) / "project"
        make_repo(self.repo)
        git(self.repo, "checkout", "-q", "-b", "feature/TASK-4-codex")
        self.scripts = self.repo / ".mercury/packs/git-safe/scripts"
        self.scripts.mkdir(parents=True)
        for name in ("git-safe.ps1", "guard.ps1"):
            shutil.copyfile(SCRIPTS / name, self.scripts / name)
        (self.repo / ".mercury/config.json").write_text('{"params": {"integration_branch": "trunk"}}')
        (self.repo / ".git/info/exclude").write_text(".mercury/\n")

    def test_pushing_to_the_integration_branch_is_refused(self):
        for target in ("HEAD:trunk", "HEAD:refs/heads/trunk", "HEAD:master"):
            with self.subTest(target=target):
                code, out = run_ps(self.scripts / "git-safe.ps1", "push", "origin", target, cwd=self.repo)
                self.assertEqual(code, 1, out)
                self.assertIn("protected branch", out)

    def test_inherited_git_variables_are_refused(self):
        env = dict(os.environ, GIT_DIR=str(self.repo / ".git"))
        r = subprocess.run([PWSH, "-NoLogo", "-NoProfile", "-NonInteractive", "-File", str(self.scripts / "guard.ps1"), "status"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=self.repo, env=env, timeout=60)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("GIT_DIR", r.stdout + r.stderr)

GBK_WRAPPER = """param([string]$Script, [Parameter(ValueFromRemainingArguments = $true)][string[]]$Rest)
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::GetEncoding(936)
if ([Console]::OutputEncoding.CodePage -ne 936) { exit 99 }
$ErrorActionPreference = "Continue"
$at = [array]::IndexOf($Rest, "-Message")
if ($at -ge 0) { & $Script $Rest[0] -Message $Rest[$at + 1] } else { & $Script @Rest }
exit $LASTEXITCODE
"""


@unittest.skipUnless(PWSH and os.name == "nt", "the console code page is a Windows concern")
class NonAsciiRepositoryPathTest(unittest.TestCase):
    """Real git under a GBK console: 5 Chinese characters are 15 UTF-8 bytes, which GBK cannot read back (#766)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name) / "张三的项目" / "repo"
        make_repo(self.repo)
        git(self.repo, "checkout", "-q", "-b", "feature/TASK-1-codex")
        (self.repo / "scripts/codex").mkdir(parents=True)
        for name in ("git-safe.ps1", "guard.ps1"):
            shutil.copyfile(SCRIPTS / name, self.repo / "scripts/codex" / name)
        self.wrapper = Path(tmp.name) / "gbk.ps1"
        self.wrapper.write_text(GBK_WRAPPER, encoding="ascii")
        self.upstream = Path(tmp.name) / "upstream"
        make_repo(self.upstream)
        git(self.repo, "clone", "-q", self.upstream.as_posix(), "sources/子模块")

    def linked_worktree(self, branch):
        tree = self.repo.parent / "linked"
        git(self.repo, "worktree", "add", "-q", "-b", branch, str(tree))
        (tree / "scripts/codex").mkdir(parents=True)
        for name in ("git-safe.ps1", "guard.ps1"):
            shutil.copyfile(SCRIPTS / name, tree / "scripts/codex" / name)
        return tree

    def run_script(self, name, *args, repo=None):
        r = subprocess.run([PWSH, "-NoLogo", "-NoProfile", "-NonInteractive", "-File", str(self.wrapper),
                            str((repo or self.repo) / "scripts/codex" / name), *args],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=self.repo)
        return r.returncode, r.stdout + r.stderr

    def test_a_linked_worktree_marks_review_and_commits(self):
        # A linked worktree's git paths are absolute, so they carry the Chinese part of the path.
        tree = self.linked_worktree("feature/TASK-2-codex")
        (tree / "plain.txt").write_text("x\n")
        self.assertEqual(self.run_script("git-safe.ps1", "add", "plain.txt", repo=tree)[0], 0)
        code, out = self.run_script("guard.ps1", "mark-review", repo=tree)
        self.assertEqual(code, 0, out)
        code, out = self.run_script("git-safe.ps1", "commit", "-Message", "chore(TASK-2): add", repo=tree)
        self.assertEqual(code, 0, out)
        self.assertIn("plain.txt", git(tree, "show", "--name-only", "--format=", "HEAD"))

    def test_a_linked_worktree_sees_a_merge_in_progress(self):
        tree = self.linked_worktree("feature/TASK-2-codex")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "other")
        git(tree, "merge", "-q", "--no-ff", "--no-commit", "feature/TASK-1-codex")
        code, out = self.run_script("git-safe.ps1", "sync", repo=tree)
        self.assertNotEqual(code, 0, out)
        self.assertIn("MERGE_HEAD", out)

    def test_guard_status_runs(self):
        code, out = self.run_script("guard.ps1", "status")
        self.assertEqual(code, 0, out)

    def test_git_safe_adds_a_plain_file(self):
        (self.repo / "plain.txt").write_text("x\n")
        code, out = self.run_script("git-safe.ps1", "add", "plain.txt")
        self.assertEqual(code, 0, out)
        self.assertIn("plain.txt", git(self.repo, "diff", "--cached", "--name-only"))

    def test_git_safe_stages_a_registered_non_ascii_submodule(self):
        (self.repo / ".gitmodules").write_text(
            '[submodule "sources/子模块"]\n\tpath = sources/子模块\n\turl = https://github.com/o/r.git\n', encoding="utf-8")
        code, out = self.run_script("git-safe.ps1", "add", "sources/子模块")
        self.assertEqual(code, 0, out)
        self.assertIn("160000", git(self.repo, "ls-files", "-s", "--", "sources"))



@unittest.skipUnless(PWSH, "PowerShell is not available")
class PushTargetTest(unittest.TestCase):
    """A push is checked by what Git would really update, not only by its words (#772)."""

    BRANCH = "feature/TASK-9-claude"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.origin = Path(tmp.name) / "origin.git"
        subprocess.run(["git", "init", "-q", "--bare", str(self.origin)], check=True)
        self.repo = Path(tmp.name) / "project"
        make_repo(self.repo)
        git(self.repo, "branch", "-M", "master")
        git(self.repo, "remote", "add", "origin", self.origin.as_posix())
        git(self.repo, "push", "-q", "origin", "master")
        git(self.repo, "checkout", "-q", "-b", self.BRANCH)
        (self.repo / "work.txt").write_text("work\n")
        git(self.repo, "add", "work.txt")
        git(self.repo, "commit", "-q", "-m", "work")
        self.scripts = self.repo / ".mercury/packs/git-safe/scripts"
        self.scripts.mkdir(parents=True)
        for name in ("git-safe.ps1", "guard.ps1"):
            shutil.copyfile(SCRIPTS / name, self.scripts / name)
        (self.repo / ".git/info/exclude").write_text(".mercury/\n")
        self.master = self.remote_ref("master")

    def remote_ref(self, branch):
        r = subprocess.run(["git", "-C", str(self.origin), "rev-parse", "--verify", "-q", f"refs/heads/{branch}"],
                           capture_output=True, text=True)
        return r.stdout.strip() or None

    def push(self, *args):
        return run_ps(self.scripts / "git-safe.ps1", "push", *args, cwd=self.repo)

    def test_an_explicit_task_branch_push_still_works_and_sets_the_upstream(self):
        code, out = self.push("-u", "origin", self.BRANCH)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.remote_ref(self.BRANCH), git(self.repo, "rev-parse", "HEAD").strip())
        self.assertEqual(git(self.repo, "config", f"branch.{self.BRANCH}.remote").strip(), "origin")

    def test_a_gemini_task_branch_can_stage_commit_and_push(self):
        branch = "docs/design-note-gemini"
        git(self.repo, "checkout", "-q", "-b", branch)
        (self.repo / "note.md").write_text("design note\n")
        code, out = run_ps(self.scripts / "git-safe.ps1", "add", "note.md", cwd=self.repo)
        self.assertEqual(code, 0, out)
        code, out = run_ps(self.scripts / "guard.ps1", "mark-review", cwd=self.repo)
        self.assertEqual(code, 0, out)
        code, out = run_ps(self.scripts / "git-safe.ps1", "commit", "-Message", "docs: design note", cwd=self.repo)
        self.assertEqual(code, 0, out)

        code, out = self.push("-u", "origin", branch)
        self.assertEqual(code, 0, out)
        self.assertEqual(git(self.origin, "show", f"{branch}:note.md"), "design note\n")

    def test_a_push_without_a_refspec_is_refused(self):
        code, out = self.push("origin")
        self.assertEqual(code, 1, out)
        self.assertIn("Name what to push", out)

    def test_a_push_without_arguments_uses_an_upstream_of_the_same_name_only(self):
        code, out = self.push()
        self.assertEqual(code, 1, out)
        self.assertIn("Provide explicit push arguments", out)  # PowerShell may wrap the rest of the message
        code, out = self.push("-u", "origin", self.BRANCH)
        self.assertEqual(code, 0, out)
        (self.repo / "more.txt").write_text("more\n")
        git(self.repo, "add", "more.txt")
        git(self.repo, "commit", "-q", "-m", "more")
        code, out = self.push()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.remote_ref(self.BRANCH), git(self.repo, "rev-parse", "HEAD").strip())
        # An upstream of another name (here the protected master) is not taken as the push target.
        git(self.repo, "config", f"branch.{self.BRANCH}.merge", "refs/heads/master")
        code, out = self.push()
        self.assertEqual(code, 1, out)
        self.assertIn("Provide explicit push arguments", out)  # PowerShell may wrap the rest of the message
        self.assertEqual(self.remote_ref("master"), self.master)
        # The rewritten push is still checked by the dry run: a push mapping to master is refused.
        git(self.repo, "config", f"branch.{self.BRANCH}.merge", f"refs/heads/{self.BRANCH}")
        git(self.repo, "config", "remote.origin.push", f"refs/heads/{self.BRANCH}:refs/heads/master")
        code, out = self.push()
        self.assertEqual(code, 1, out)
        self.assertIn("protected branch", out)
        self.assertEqual(self.remote_ref("master"), self.master)

    def test_force_update_and_pattern_refspecs_are_refused(self):
        for spec, message in ((f"+HEAD:refs/heads/{self.BRANCH}", "Force-update"),
                              ("refs/heads/*:refs/heads/*", "Pattern")):
            with self.subTest(spec=spec):
                code, out = self.push("origin", spec)
                self.assertEqual(code, 1, out)
                self.assertIn(message, out)
        self.assertIsNone(self.remote_ref(self.BRANCH))

    def test_a_configured_push_mapping_cannot_reach_a_protected_branch(self):
        git(self.repo, "config", "remote.origin.push", f"refs/heads/{self.BRANCH}:refs/heads/master")
        # A branch name is mapped through remote.origin.push, so the words name the task branch while Git would
        # update master: only the dry run sees that.
        code, out = self.push("origin", self.BRANCH)
        self.assertEqual(code, 1, out)
        self.assertIn("protected branch", out)
        self.assertEqual(self.remote_ref("master"), self.master)
        # HEAD is not mapped (Git 2.43, measured here): it updates the branch of the same name.
        code, out = self.push("origin", "HEAD")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.remote_ref("master"), self.master)
        self.assertEqual(self.remote_ref(self.BRANCH), git(self.repo, "rev-parse", "HEAD").strip())

    def test_a_configured_push_mapping_cannot_reach_the_remotes_default_branch(self):
        # The default branch looks like a task branch (build/release), so only the protected list stops it (#832).
        git(self.repo, "config", "remote.origin.push", f"refs/heads/{self.BRANCH}:refs/heads/build/release")
        git(self.repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/build/release")
        code, out = self.push("origin", self.BRANCH)
        self.assertEqual(code, 1, out)
        self.assertIn("protected branch", out)
        self.assertIsNone(self.remote_ref("build/release"))

    def test_arguments_that_could_turn_the_dry_run_into_a_real_push_are_refused(self):
        git(self.repo, "config", "remote.origin.push", f"refs/heads/{self.BRANCH}:refs/heads/master")
        for args in (("--no-dry-run", "origin", self.BRANCH), ("--no-dry", "origin", self.BRANCH),
                     ("origin", "--", self.BRANCH)):
            with self.subTest(args=args):
                code, out = self.push(*args)
                self.assertEqual(code, 1, out)
                self.assertEqual(self.remote_ref("master"), self.master)
                self.assertIsNone(self.remote_ref(self.BRANCH))

    def test_an_option_value_that_looks_like_a_flag_is_kept(self):
        # "-q" here is the value of --push-option, not the quiet flag; dropping it would make the branch name the
        # repository. (The short -o cannot reach the script: PowerShell reads it as -OutVariable/-OutBuffer.)
        git(self.origin, "config", "receive.advertisePushOptions", "true")
        code, out = self.push("--push-option", "-q", "origin", self.BRANCH)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.remote_ref(self.BRANCH), git(self.repo, "rev-parse", "HEAD").strip())

    def test_the_pre_push_hook_runs_once_even_with_verify(self):
        hooks = self.repo / ".git" / "hooks"
        hooks.mkdir(parents=True, exist_ok=True)
        log = self.repo.parent / "hook-runs.txt"
        hook = hooks / "pre-push"
        hook.write_text(f'#!/bin/sh\necho run >> "{log.as_posix()}"\n', newline="\n")
        hook.chmod(0o755)
        code, out = self.push("--verify", "origin", self.BRANCH)
        self.assertEqual(code, 0, out)
        self.assertEqual(log.read_text().splitlines(), ["run"])

    def test_an_option_without_its_value_is_refused_before_any_push(self):
        log = self.repo.parent / "hook-runs.txt"
        hook = self.repo / ".git" / "hooks" / "pre-push"
        hook.parent.mkdir(parents=True, exist_ok=True)
        hook.write_text('#!/bin/sh\necho run >> "' + log.as_posix() + '"\n', newline="\n")
        hook.chmod(0o755)
        for option in ("--push-option", "--repo", "--receive-pack", "--exec"):
            with self.subTest(option=option):
                code, out = self.push("origin", self.BRANCH, option)
                self.assertEqual(code, 1, out)
                self.assertIn("needs a value", out)
        self.assertFalse(log.exists())                      # the dry run never ran the hook
        self.assertIsNone(self.remote_ref(self.BRANCH))

    def test_combined_short_options_still_push(self):
        code, out = self.push("-qu", "origin", self.BRANCH)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.remote_ref(self.BRANCH), git(self.repo, "rev-parse", "HEAD").strip())
        self.assertEqual(git(self.repo, "config", f"branch.{self.BRANCH}.remote").strip(), "origin")

    def test_a_quiet_push_and_an_up_to_date_push_both_succeed(self):
        code, out = self.push("-q", "origin", self.BRANCH)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.remote_ref(self.BRANCH), git(self.repo, "rev-parse", "HEAD").strip())
        code, out = self.push("origin", self.BRANCH)       # nothing new: porcelain reports "="
        self.assertEqual(code, 0, out)

    def test_a_push_git_would_reject_is_not_attempted(self):
        # The remote task branch moved on; a plain push would be a non-fast-forward.
        other = Path(self.repo.parent) / "other"
        git(self.repo.parent, "clone", "-q", self.origin.as_posix(), "other")
        git(other, "checkout", "-q", "-b", self.BRANCH)
        (other / "theirs.txt").write_text("theirs\n")
        git(other, "add", "theirs.txt")
        git(other, "commit", "-q", "-m", "theirs")
        git(other, "push", "-q", "origin", self.BRANCH)
        theirs = self.remote_ref(self.BRANCH)
        code, out = self.push("origin", self.BRANCH)
        self.assertEqual(code, 1, out)
        self.assertIn("Git said:", out)
        self.assertEqual(self.remote_ref(self.BRANCH), theirs)



if __name__ == "__main__":
    unittest.main()

