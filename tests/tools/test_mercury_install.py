"""Installer for external projects and the `source` commands (#684): commit pinning, ignore rules, v1 adoption, dry run.

No test touches the network: `source add/update` run against a fake `Ext` that answers `gh api` from a table and redirects
`git fetch origin` to a local repository."""
import base64
import contextlib
import hashlib
import importlib.util
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "ci"))
from unittest_shard import load_tests  # noqa: E402,F401  CI runs one part per job (#806)
TOOL = ROOT / "tools" / "mercury.py"
LOCK, CONFIG = ".mercury/lock.json", ".mercury/config.json"
V1_LOCK = ".codex/mercury-template.lock"
ORIGIN = "https://github.com/test/mercury.git"
DEV_ROLE = '---\ndescription: "Builds things."\nclaude:\n  model: sonnet\ncodex:\n  sandbox_mode: workspace-write\n---\n\n# Role: builder\n'


def load_tool():
    spec = importlib.util.spec_from_file_location("mercury_tool_install", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))


def is_case_insensitive(directory):
    """Create CaseProbe.tmp and ask for caseprobe.tmp: does this file system fold case?"""
    probe = directory / "CaseProbe.tmp"
    probe.write_bytes(b"")
    try:
        return (directory / "caseprobe.tmp").exists()
    finally:
        probe.unlink()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git(repo, *args, check=True):
    r = subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                       capture_output=True, text=True, encoding="utf-8")
    if check:
        assert r.returncode == 0, r.stderr
    return r.stdout


def init_repo(path):
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-q")
    git(path, "config", "core.autocrlf", "false")
    git(path, "config", "core.fileMode", "false")


class ExternalTarget(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src, self.dst = Path(tmp.name) / "src", Path(tmp.name) / "dst"
        init_repo(self.src)
        git(self.src, "remote", "add", "origin", ORIGIN)
        p = self.src / "packs"
        write(self.src / "mercury.json", json.dumps({"schema_version": 1, "packs": {
            "core": {"enabled": True, "required": True}, "extra": {"enabled": True}, "off": {"enabled": False}}}))
        write(p / "core/pack.json", json.dumps({"schema_version": 1, "name": "core", "skills": {"alpha": {"hosts": ["claude"]}}}))
        write(p / "core/skills/alpha/SKILL.md", "---\nname: alpha\ndescription: Alpha.\n---\n\nalpha body\n")
        write(p / "core/agents.md", "## Core\n\nCore text.\n")
        write(p / "core/claude.md", "@AGENTS.md\n\nClaude text.\n")
        write(p / "core/roles/dev.md", DEV_ROLE)
        write(p / "core/rules/mercury-git-safety.rules", "# rules\n")
        write(p / "extra/pack.json", json.dumps({"schema_version": 1, "name": "extra", "skills": {}}))
        write(p / "extra/note.txt", "note\n")
        write(p / "extra/run.sh", "#!/bin/sh\n")
        self.commit_all("one", exec_paths=["packs/extra/run.sh"])
        init_repo(self.dst)

    def commit_all(self, msg, exec_paths=()):
        git(self.src, "add", "-A")
        for rel in exec_paths:
            git(self.src, "update-index", "--chmod=+x", rel)
        git(self.src, "commit", "-q", "-m", msg)
        head = git(self.src, "rev-parse", "HEAD").strip()
        git(self.src, "update-ref", "refs/remotes/origin/master", head)  # as if pushed and fetched
        return head

    def head(self):
        return git(self.src, "rev-parse", "HEAD").strip()

    def tool(self, *args):
        r = subprocess.run([sys.executable, "-B", str(TOOL), *args], capture_output=True, text=True, encoding="utf-8")
        return r.returncode, r.stdout + r.stderr

    def install(self, *extra, mode="install"):
        return self.tool(mode, "--source", str(self.src), "--target", str(self.dst), *extra)

    def snapshot(self):
        return {p.relative_to(self.dst).as_posix(): p.read_bytes() for p in sorted(self.dst.rglob("*"))
                if p.is_file() and ".git" not in p.relative_to(self.dst).parts}

    # --- first installation, pinning, lock ---

    def test_installer_disables_fsmonitor_only_for_its_git_commands(self):
        from unittest.mock import patch

        self.settings_release()
        git(self.dst, "config", "core.fsmonitor", "true")
        tool = load_tool()
        with patch.object(tool.subprocess, "run", wraps=subprocess.run) as run:
            code = tool.main(["install", "--source", str(self.src), "--target", str(self.dst), "--packs", "core,extra"])
        self.assertEqual(code, 0)
        commands = [call.args[0] for call in run.call_args_list if call.args[0][0] == "git"]
        self.assertTrue(any("check-ignore" in cmd for cmd in commands))
        for cmd in commands:
            self.assertIn(("-c", "core.fsmonitor=false"), list(zip(cmd, cmd[1:])), cmd)
        self.assertEqual(git(self.dst, "config", "--get", "core.fsmonitor").strip(), "true")

    def test_first_install_creates_config_and_records_the_source(self):
        code, out = self.install()
        self.assertEqual(code, 0, out)
        s = self.snapshot()
        self.assertEqual(json.loads(s[CONFIG]), {"schema_version": 1, "packs": ["core"]})
        lock = json.loads(s[LOCK])
        self.assertEqual((lock["source_repo"], lock["source_commit"]), ("test/mercury", self.head()))
        self.assertIn(".codex/agents/mercury-dev.toml", s)
        self.assertIn(".codex/rules/mercury-git-safety.rules", s)
        self.assertNotIn(".mercury/packs/extra/note.txt", s)  # core only by default
        self.assertTrue(s["AGENTS.md"].startswith(b"<!-- MERCURY:BEGIN"))
        before = self.snapshot()
        code, out = self.install()
        self.assertEqual((code, self.snapshot()), (0, before))
        self.assertIn("wrote 0, deleted 0", out)
        self.assertEqual(self.install(mode="check")[0], 0)

    def test_packs_option_creates_the_config_and_a_mismatch_with_an_existing_one_is_an_error(self):
        self.assertEqual(self.install("--packs", "core,extra")[0], 0)
        s = self.snapshot()
        self.assertEqual(json.loads(s[CONFIG])["packs"], ["core", "extra"])
        self.assertEqual(s[".mercury/packs/extra/note.txt"], b"note\n")
        self.assertEqual(json.loads(s[LOCK])["executable"], [".mercury/packs/extra/run.sh"])  # mode comes from the tree
        code, out = self.install("--packs", "core")
        self.assertEqual(code, 2, out)
        self.assertIn("does not match", out)
        self.assertEqual(self.snapshot(), s)
        self.assertEqual(self.install("--packs", "extra,core")[0], 0)  # same set, any order
        self.assertEqual(self.snapshot()[CONFIG], s[CONFIG])  # the project's config is never rewritten
        self.assertEqual(self.install("--packs", "off")[0], 2)

    # --- project-owned files with managed settings ---

    def settings_release(self):
        path = self.src / "packs/extra/pack.json"
        spec = json.loads(path.read_bytes())
        spec["settings"] = json.loads((ROOT / "packs/superpowers/pack.json").read_bytes())["settings"]
        write(path, json.dumps(spec))
        return self.commit_all("manage host settings")

    def test_settings_install_check_and_second_run(self):
        self.settings_release()
        self.assertEqual(self.install("--packs", "core,extra")[0], 0)
        before = self.snapshot()
        self.assertIn(b"superpowers-dev", before[".claude/settings.json"])
        self.assertIn(b"[marketplaces.superpowers-dev]", before[".codex/config.toml"])
        self.assertIn(b"obra/superpowers@", before[".pi/settings.json"])
        self.assertIn(b"!/.claude/settings.json", before[".gitignore"])
        self.assertEqual(self.install(mode="check")[0], 0)
        code, result = self.install(mode="apply")
        self.assertEqual(code, 0, result)
        self.assertIn("wrote 0, deleted 0", result)
        self.assertEqual(before, self.snapshot())

    def test_a_lock_without_settings_adopts_hand_made_values(self):
        self.assertEqual(self.install("--packs", "core,extra")[0], 0)
        self.assertNotIn("settings", json.loads((self.dst / LOCK).read_bytes()))
        release = self.settings_release()
        write(self.dst / ".claude/settings.json", '{"env":{"SUPERPOWERS_DISABLE_TELEMETRY":"1"},"permissions":{"deny":[]}}')
        write(self.dst / ".codex/config.toml", (ROOT / ".codex/config.toml").read_bytes())
        write(self.dst / ".pi/settings.json", '{"packages":["npm:keep"]}')
        write(self.dst / ".gitignore", "/.pi/git/\n")
        before = self.snapshot()
        code, out = self.install("--source-commit", release, mode="apply")
        self.assertEqual(code, 0, out)
        after = self.snapshot()
        self.assertEqual(json.loads(after[LOCK])["settings"]["created"], [])
        self.assertEqual(after[".codex/config.toml"], before[".codex/config.toml"])
        expected = json.loads(before[".claude/settings.json"])
        declared = json.loads((ROOT / "packs/superpowers/pack.json").read_bytes())["settings"]["files"]
        for entry in declared[".claude/settings.json"]:
            group, name = entry["path"]
            expected.setdefault(group, {})[name] = entry["value"]
        self.assertEqual(json.loads(after[".claude/settings.json"]), expected)
        self.assertEqual(json.loads(after[".pi/settings.json"]),
                         {"packages": ["npm:keep", declared[".pi/settings.json"][0]["value"]]})
        self.assertEqual(self.install(mode="check")[0], 0)

    def test_dry_run_reports_the_same_settings_result(self):
        self.settings_release()
        code, out = self.install("--packs", "core,extra", "--dry-run")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.snapshot(), {})
        names = (".claude/settings.json", ".codex/config.toml", ".pi/settings.json", ".gitignore")
        created = out.split("create (", 1)[1].split("update (", 1)[0]
        self.assertEqual({line.strip().split(" ")[0] for line in created.splitlines() if "(managed settings)" in line},
                         set(names))
        self.assertEqual(self.install("--packs", "core,extra")[0], 0)
        self.assertEqual(set(names) & self.snapshot().keys(), set(names))
        write(self.dst / ".claude/settings.json", '{"env":{"SUPERPOWERS_DISABLE_TELEMETRY":"secret-x"}}')
        before = self.snapshot()
        failures = []
        for args in [("--dry-run",), ()]:
            code, out = self.install(*args)
            self.assertEqual(code, 1, out)
            self.assertNotIn("secret-x", out)
            self.assertIn('expected "1"', out)
            failures.append([s for s in out.splitlines() if s.startswith("conflict:")])
            self.assertEqual(self.snapshot(), before)
        self.assertTrue(failures[0])
        self.assertEqual(*failures)

    def test_a_settings_conflict_writes_nothing(self):
        self.settings_release()
        write(self.dst / ".claude/settings.json", '{"env":{"SUPERPOWERS_DISABLE_TELEMETRY":"secret-x"}}')
        before = self.snapshot()
        for args in [("--dry-run",), ()]:
            code, out = self.install("--packs", "core,extra", *args)
            self.assertEqual(code, 1, out)
            self.assertIn("env.SUPERPOWERS_DISABLE_TELEMETRY", out)
            self.assertNotIn("secret-x", out)
            self.assertEqual(self.snapshot(), before)

    def test_removing_the_pack_removes_only_its_settings(self):
        self.settings_release()
        write(self.dst / ".pi/settings.json", '{"packages":["npm:keep"]}')
        self.assertEqual(self.install("--packs", "core,extra")[0], 0)
        write(self.dst / CONFIG, json.dumps({"schema_version": 1, "packs": ["core"]}))
        code, out = self.install(mode="apply")
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads((self.dst / ".pi/settings.json").read_bytes()), {"packages": ["npm:keep"]})
        self.assertFalse((self.dst / ".codex/config.toml").exists())
        self.assertFalse((self.dst / ".gitignore").exists())
        self.assertNotIn("settings", json.loads((self.dst / LOCK).read_bytes()))

    def private_copy(self, other=False):
        self.settings_release()
        write(self.dst / ".gitignore", "/.claude/settings.json\n/.codex/config.toml\n")
        main = self.dst
        if other:
            git(main, "add", ".gitignore")
            git(main, "commit", "-qm", "ignore local switches")
            self.dst = main.parent / "task tree"
            git(main, "worktree", "add", "--detach", str(self.dst))
        write(main / ".claude/settings.json", '{"env":{"TOKEN":"secret-x"}}')
        write(main / ".codex/config.toml", 'private_key = "private-value"\n[marketplaces.local]\n[plugins.local]\n')
        return main

    def test_an_ignored_private_copy_stops_the_install(self):
        self.private_copy()
        normal = self.dst
        separate = normal.parent / "separate"
        git(normal.parent, "init", "-q", "--separate-git-dir", str(normal.parent / "metadata"), str(separate))
        for rel in (".gitignore", ".claude/settings.json", ".codex/config.toml"):
            write(separate / rel, (normal / rel).read_bytes())
        for self.dst in (normal, separate):
            before = self.snapshot()
            for args in [("--dry-run",), ()]:
                with self.subTest(target=self.dst.name, args=args):
                    code, out = self.install("--packs", "core,extra", *args)
                    self.assertEqual(code, 1, out)
                    self.assertIn(".claude/settings.json", out)
                    self.assertIn("env", out)
                    self.assertIn(".codex/config.toml", out)
                    self.assertIn("keys: marketplaces, plugins", out)
                    self.assertNotIn("private_key", out)
                    self.assertNotIn("private-value", out)
                    self.assertNotIn("secret-x", out)
                    self.assertEqual(self.snapshot(), before)

    def test_self_apply_also_checks_private_copies(self):
        self.settings_release()
        self.dst = self.src
        write(self.dst / CONFIG, '{"schema_version":1,"packs":["core","extra"]}')
        write(self.dst / ".gitignore", "/.claude/settings.json\n")
        write(self.dst / ".claude/settings.json", '{"env":{"LOCAL":"private-value"}}')
        before = self.snapshot()
        for mode, args in [("install", ["--dry-run"]), ("apply", [])]:
            with self.subTest(mode=mode):
                code, out = self.install(*args, mode=mode)
                self.assertEqual(code, 1, out)
                self.assertIn(".claude/settings.json: private ignored copy", out)
                self.assertNotIn("private-value", out)
                self.assertEqual(self.snapshot(), before)

    def test_private_copy_in_a_separate_gitdir_main_checkout(self):
        main = self.dst.parent / "main"
        git(self.dst.parent, "init", "-q", "--separate-git-dir", str(main.parent / "metadata"), str(main))
        self.dst = main
        self.private_copy(other=True)
        before = self.snapshot()
        for args in [("--dry-run",), ()]:
            code, out = self.install("--packs", "core,extra", *args)
            self.assertNotEqual(code, 0, out)
            self.assertRegex(out, "main worktree|private ignored copy")
            self.assertNotIn("private-value", out)
            self.assertEqual(self.snapshot(), before)

    def test_sparse_settings_are_not_recreated(self):
        self.settings_release()
        write(self.dst / ".claude/settings.json", '{"permissions":{"deny":["WebFetch"]}}')
        git(self.dst, "add", ".claude/settings.json")
        git(self.dst, "commit", "-qm", "shared permissions")
        git(self.dst, "sparse-checkout", "set", "--no-cone", "/other/")
        before = self.snapshot()
        self.assertNotIn(".claude/settings.json", before)
        for args in [("--dry-run",), ()]:
            code, out = self.install("--packs", "core,extra", *args)
            self.assertNotEqual(code, 0, out)
            self.assertIn(".claude/settings.json", out)
            self.assertIn("sparse", out)
            self.assertEqual(self.snapshot(), before)

    def test_only_prunable_missing_worktrees_are_skipped(self):
        self.settings_release()
        git(self.dst, "commit", "--allow-empty", "-qm", "initial")
        other = self.dst.parent / "offline"
        git(self.dst, "worktree", "add", "--detach", "--lock", str(other))
        other.rename(other.with_name("unmounted"))
        before = self.snapshot()
        code, out = self.install("--packs", "core,extra")
        self.assertEqual(code, 2, out)
        self.assertIn("offline", out)
        self.assertEqual(self.snapshot(), before)
        git(self.dst, "worktree", "unlock", str(other))
        self.assertIn("prunable", git(self.dst, "worktree", "list", "--porcelain"))
        self.assertEqual(self.install("--packs", "core,extra", "--dry-run")[0], 0)
        other.mkdir()  # The old worktree folder remains, but its .git file is gone.
        self.assertIn("prunable", git(self.dst, "worktree", "list", "--porcelain"))
        code, out = self.install("--packs", "core,extra")
        self.assertEqual(code, 0, out)

    def test_installed_settings_check_when_temporary_storage_is_unavailable(self):
        from unittest.mock import patch
        self.settings_release()
        self.assertEqual(self.install("--packs", "core,extra")[0], 0)
        tool = load_tool()
        with patch.object(tool.tempfile, "TemporaryDirectory", side_effect=OSError("no temporary folder")):
            self.assertEqual(tool.main(["check", "--source", str(self.src), "--target", str(self.dst)]), 0)

    def test_a_private_copy_in_another_worktree_stops_the_install(self):
        self.private_copy(other=True)
        before = self.snapshot()
        code, out = self.install("--packs", "core,extra")
        self.assertEqual(code, 1, out)
        self.assertIn(".claude/settings.json", out)
        self.assertIn(".codex/config.toml", out)
        self.assertNotIn("keys:", out)
        self.assertNotIn("private-value", out)
        self.assertNotIn("secret-x", out)
        self.assertEqual(self.snapshot(), before)

    def test_a_private_copy_elsewhere_does_not_block_check_or_later_updates(self):
        self.private_copy(other=True)
        write(self.dst / ".gitignore", "# no exclusion\n")
        write(self.dst / ".claude/settings.json", "{}")
        write(self.dst / ".codex/config.toml", "# shared\n")
        git(self.dst, "add", ".claude/settings.json", ".codex/config.toml")
        for mode in ["install", "check", "apply"]:
            code, out = self.install("--packs", "core,extra") if mode == "install" else self.install(mode=mode)
            self.assertEqual(code, 0, out)

    def test_a_lock_cannot_reach_other_settings(self):
        self.settings_release()
        self.assertEqual(self.install("--packs", "core,extra")[0], 0)
        lock = json.loads((self.dst / LOCK).read_bytes())
        for key in [["permissions", "deny"], ["env", "OTHER"]]:
            lock["settings"]["files"][".claude/settings.json"][0]["path"] = key
            write(self.dst / LOCK, json.dumps(lock))
            before = self.snapshot()
            self.assertEqual(self.install(mode="apply")[0], 2)
            self.assertEqual(self.snapshot(), before)

    def test_settings_preflight_respects_relative_excludes(self):
        self.settings_release()
        git(self.dst, "config", "core.excludesFile", ".local/git-excludes")
        write(self.dst / ".local/git-excludes", ".pi/\n")
        before = self.snapshot()
        for args in [("--dry-run",), ()]:
            code, out = self.install("--packs", "core,extra", *args)
            self.assertEqual(code, 1, out)
            self.assertIn(".pi/settings.json: ignored by", out)
            self.assertIn("git-excludes:1", out)
            self.assertEqual(self.snapshot(), before)

    def test_settings_preflight_allows_retry_after_interruption(self):
        from unittest.mock import patch

        self.settings_release()
        write(self.dst / ".gitignore", "/.codex/config.toml\n")
        tool = load_tool()
        original = tool.atomic_write

        def interrupt(target, name, data):
            original(target, name, data)
            if name == ".codex/config.toml":
                raise OSError("interrupted after writing Codex settings")

        with patch.object(tool, "atomic_write", interrupt), contextlib.redirect_stderr(io.StringIO()) as err:
            code = tool.main(["install", "--source", str(self.src), "--target", str(self.dst), "--packs", "core,extra"])
        self.assertEqual(code, 2)
        self.assertIn("interrupted after writing", err.getvalue())
        self.assertFalse((self.dst / LOCK).exists())
        code, out = self.install("--packs", "core,extra")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.install(mode="check")[0], 0)

    def test_a_shared_file_saved_during_the_run_is_kept(self):
        from unittest.mock import patch

        self.settings_release()
        tool, claude = load_tool(), ".claude/settings.json"
        old = {"AGENTS.md": b"# Old\n", claude: b'{"permissions":{"deny":["Old"]}}'}
        new = {rel: data.replace(b"Old", b"New") for rel, data in old.items()}
        # Another program saves the file just before and just after one step of the run.
        for n, (step, rel, first, last) in enumerate([
                ("plan", claude, old, new),  # saved after planning
                ("plan", claude, new, old),  # planning read a change that was then undone
                ("plan", "AGENTS.md", new, old),
                ("set_exe", claude, old, new),  # saved while the pack files are written
                ("set_exe", "AGENTS.md", old, new)]):
            with self.subTest(step=step, rel=rel, last=last[rel]):
                self.dst = self.dst.with_name(f"project-{n}")
                init_repo(self.dst)
                for name, data in old.items():
                    write(self.dst / name, data)
                before, original = self.snapshot(), getattr(tool, step)

                def save(*args, **kwargs):
                    write(self.dst / rel, first[rel])
                    result = original(*args, **kwargs)
                    write(self.dst / rel, last[rel])
                    return result

                with patch.object(tool, step, save), contextlib.redirect_stderr(io.StringIO()) as err:
                    code = tool.main(["install", "--source", str(self.src), "--target", str(self.dst), "--packs", "core,extra"])
                self.assertEqual(code, 2)
                self.assertIn(f"{rel} changed", err.getvalue())
                self.assertEqual((self.dst / rel).read_bytes(), last[rel])
                if step == "plan":
                    self.assertEqual(self.snapshot(), {**before, rel: last[rel]})
                code, out = self.install("--packs", "core,extra")
                self.assertEqual(code, 0, out)
                self.assertIn(b"New" if last is new else b"Old", (self.dst / rel).read_bytes())

    def test_a_folder_replaced_by_a_link_during_the_run_is_refused(self):
        from unittest.mock import patch

        self.settings_release()
        tool, folder, outside = load_tool(), self.dst / ".claude", self.dst.parent / "outside"
        write(folder / "settings.json", "{}")
        original = tool.report_lines  # the last step before the writes, after Git has read the paths

        def swap(*args, **kwargs):
            result = original(*args, **kwargs)
            folder.rename(outside)  # the link leads to the same bytes
            if sys.platform == "win32":
                import _winapi
                _winapi.CreateJunction(str(outside), str(folder))
            else:
                folder.symlink_to(outside, target_is_directory=True)
            return result

        with patch.object(tool, "report_lines", swap), contextlib.redirect_stderr(io.StringIO()) as err:
            code = tool.main(["install", "--source", str(self.src), "--target", str(self.dst), "--packs", "core,extra"])
        self.assertEqual(code, 2)
        self.assertRegex(err.getvalue(), r"target: .*\.claude")  # the wording depends on the Python version
        self.assertEqual([path.name for path in outside.iterdir()], ["settings.json"])
        self.assertEqual((outside / "settings.json").read_bytes(), b"{}")

    def test_ignore_rules_are_judged_as_written(self):
        self.settings_release()
        # Leave the settings untracked, but seed the other pack outputs so Git cannot ignore them.
        self.assertEqual(self.install()[0], 0)
        git(self.dst, "add", ".")
        write(self.dst / CONFIG, '{"schema_version":1,"packs":["core","extra"]}')
        write(self.dst / ".gitignore", ".claude/*\n*.json\n!/.mercury/packs/extra/pack.json\n")
        write(self.dst / ".git/info/exclude", "/.codex/config.toml\n")
        global_ignore = self.dst.parent / "excludes"
        write(global_ignore, "/.pi/settings.json\n")
        git(self.dst, "config", "core.excludesFile", str(global_ignore))
        before = self.snapshot()
        for file, rule in [(".claude/.gitignore", "settings.json"), (".gitignore", ".claude/"),
                           (".gitignore", "**/.pi")]:
            write(self.dst / file, "# project\n" + rule + "\n")
            snapshot = self.snapshot()
            for mode, args in [("install", ["--dry-run"]), ("apply", [])]:
                with self.subTest(rule=rule, mode=mode):
                    code, out = self.install(*args, mode=mode)
                    self.assertEqual(code, 1, out)
                    self.assertIn(file + ":2", out)
                    self.assertEqual(self.snapshot(), snapshot)
            if file != ".gitignore":
                (self.dst / file).unlink()
            write(self.dst / ".gitignore", before[".gitignore"])
        code, out = self.install(mode="apply")
        self.assertEqual(code, 0, out)
        self.assertEqual(git(self.dst, "check-ignore", ".claude/settings.json", ".claude/settings.local.json"),
                         ".claude/settings.local.json\n")
        installed = (self.dst / ".gitignore").read_bytes()
        git(self.dst, "add", ".mercury/packs/extra/pack.json")
        for suffix in [b"*.json\n", b"!/.superpowers/\n"]:
            write(self.dst / ".gitignore", installed + suffix)
            code, out = self.install(mode="check")
            self.assertEqual(code, 1, out)

    def test_ignore_all_with_open_parents_and_tracked_global_exclusion(self):
        self.settings_release()
        self.assertEqual(self.install("--packs", "core,extra")[0], 0)
        # All unrelated managed paths are already in the index. Replay the first adoption.
        for rel in (".claude/settings.json", ".codex/config.toml", ".pi/settings.json"):
            (self.dst / rel).unlink()
        lock = json.loads((self.dst / LOCK).read_bytes())
        del lock["settings"]
        write(self.dst / LOCK, json.dumps(lock))
        (self.dst / ".gitignore").unlink()
        git(self.dst, "add", ".")
        write(self.dst / ".gitignore", "*\n!.claude/\n!.codex/\n!.pi/\n!.gitignore\n")
        code, out = self.install(mode="apply")
        self.assertEqual(code, 0, out)
        git(self.dst, "add", ".")
        write(self.dst / ".gitignore", b"# MERCURY:BEGIN" + (self.dst / ".gitignore").read_bytes().split(b"# MERCURY:BEGIN", 1)[1])
        global_ignore = self.dst.parent / "excludes"
        write(global_ignore, ".claude/\n")
        git(self.dst, "config", "core.excludesFile", str(global_ignore))
        code, out = self.install(mode="check")
        self.assertEqual(code, 0, out)

    def test_crlf_blank_lines_are_not_excluded_parents(self):
        self.settings_release()
        write(self.dst / ".gitignore", b"# project\r\n\r\nsomewhere/\r\n\r\n")
        code, out = self.install("--packs", "core,extra")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.install(mode="check")[0], 0)

    def test_a_linked_settings_file_is_refused(self):
        self.settings_release()
        target = self.dst.parent / "original"
        write(target, "{}")
        path = self.dst / ".claude/settings.json"
        path.parent.mkdir()
        try:
            path.symlink_to(target)
        except OSError:
            self.skipTest("cannot create symlink")
        self.assertNotEqual(self.install("--packs", "core,extra")[0], 0)
        self.assertEqual(target.read_bytes(), b"{}")
        self.assertFalse((self.dst / LOCK).exists())

    def test_apply_adds_superpowers_to_an_existing_core_only_project(self):
        write(self.dst / ".claude/settings.json", '{"env":{"KEEP":"me"}}')
        write(self.dst / ".pi/settings.json", '{"packages":["npm:keep"]}')
        write(self.dst / ".codex/config.toml", '# project\n[agents]\nn=2\n')
        for path in (".codex/rules/local.rules", ".gitignore", "docs/README.md"):
            write(self.dst / path, "project owned\n")
        code, out = self.install()
        self.assertEqual(code, 0, out)
        before = self.snapshot()
        master = json.loads((self.src / "mercury.json").read_text(encoding="utf-8"))
        catalog = json.loads((ROOT / "mercury.json").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(before[CONFIG])["packs"], ["core"])
        master["packs"]["superpowers"] = catalog["packs"]["superpowers"]
        write(self.src / "mercury.json", json.dumps(master))
        shutil.copytree(ROOT / "packs/superpowers", self.src / "packs/superpowers")
        old = self.src / "packs/superpowers/examples/obsolete.example"
        write(old, "retired example\n")
        previous = self.commit_all("include Superpowers rules")
        code, out = self.install("--source-commit", previous, mode="apply")
        self.assertEqual(code, 0, out)
        self.assertIn(".mercury/packs/superpowers/examples/obsolete.example", self.snapshot())
        old.unlink()
        release = self.commit_all("retire examples")
        code, out = self.install("--source-commit", release, mode="apply")
        self.assertEqual(code, 0, out)
        installed = self.snapshot()
        prefix = ".mercury/packs/superpowers/"
        self.assertIn((prefix + "docs/workflow.md").encode(), installed["AGENTS.md"])
        self.assertIn(prefix + "docs/workflow.md", installed)
        self.assertFalse(any(p.startswith(prefix + "examples/") for p in installed))
        self.assertLessEqual(len(installed["AGENTS.md"]), 24000)
        self.assertEqual(self.install(mode="check")[0], 0)
        for path in set(before) | set(installed):
            if path in (".codex/config.toml", ".gitignore"):
                self.assertTrue(installed[path].startswith(before[path]))
                self.assertIn(b"superpowers", installed[path])
            elif path == ".pi/settings.json":
                self.assertEqual(json.loads(installed[path])["packages"][0], "npm:keep")
                self.assertIn(b"obra/superpowers", installed[path])
            elif path == ".claude/settings.json":
                env = json.loads(installed[path])["env"]
                self.assertEqual((env["KEEP"], env["CLAUDE_CODE_SYNC_PLUGIN_INSTALL"]), ("me", "1"))
            elif path not in (LOCK, "AGENTS.md") and not path.startswith(prefix):
                self.assertEqual(installed[path], before[path], path)

    def test_graphify_is_optional_and_removes_only_its_managed_files(self):
        old_commit = self.head()
        master = json.loads((self.src / "mercury.json").read_text(encoding="utf-8"))
        master["packs"]["graphify"] = {"enabled": True}
        write(self.src / "mercury.json", json.dumps(master))
        shutil.copytree(ROOT / "packs" / "graphify", self.src / "packs" / "graphify")
        release = self.commit_all("offer the Graphify pack")

        code, out = self.install("--source-commit", old_commit)
        self.assertEqual(code, 0, out)
        before = self.snapshot()
        self.assertEqual(json.loads(before[LOCK])["source_commit"], old_commit)
        code, out = self.install("--source-commit", release, "--dry-run")
        self.assertEqual(code, 0, out)
        planned_lines = out.splitlines()
        self.assertIn("packs: core", planned_lines)
        self.assertNotIn("  .mercury/packs/graphify/pack.json", planned_lines)
        skill_paths = (
            ".agents/skills/mercury-graphify/SKILL.md",
            ".claude/skills/mercury-graphify/SKILL.md",
        )
        for rel in skill_paths:
            self.assertNotIn(rel, before)
            self.assertNotIn(f"  {rel}", planned_lines)
        self.assertNotIn(b"mercury-graphify", before["AGENTS.md"])

        write(self.dst / ".graphifyignore", "/vendor/\n")
        write(self.dst / ".gitignore", "/graphify-out/\n")
        write(self.dst / "graphify-out/graph.json", "{}\n")
        project_files = (".graphifyignore", ".gitignore", "graphify-out/graph.json")
        project_bytes = {rel: (self.dst / rel).read_bytes() for rel in project_files}
        config = json.loads(before[CONFIG])
        config["packs"].append("graphify")
        write(self.dst / CONFIG, json.dumps(config))
        unupgraded = self.snapshot()
        code, out = self.install(mode="apply")
        self.assertEqual(code, 2, out)
        self.assertIn("unknown pack(s): graphify", out)
        self.assertEqual(self.snapshot(), unupgraded)
        code, out = self.install("--source-commit", release, mode="apply")
        self.assertEqual(code, 0, out)
        enabled = self.snapshot()
        self.assertEqual(json.loads(enabled[LOCK])["source_commit"], release)
        for rel in skill_paths:
            self.assertIn(b".mercury/packs/graphify/skills/graphify", enabled[rel])
        self.assertIn(".mercury/packs/graphify/UPSTREAM.md", enabled)
        self.assertIn(b"mercury-graphify", enabled["AGENTS.md"])
        self.assertEqual(self.install(mode="check")[0], 0)

        write(self.dst / CONFIG, before[CONFIG].decode())
        code, out = self.install(mode="apply")
        self.assertEqual(code, 0, out)
        removed = self.snapshot()
        self.assertEqual(json.loads(removed.pop(LOCK))["source_commit"], release)
        before.pop(LOCK)
        self.assertEqual(removed, {**before, **project_bytes})

    def test_content_comes_from_the_commit_not_the_working_tree(self):
        self.assertEqual(self.install("--packs", "core,extra")[0], 0)
        first = self.head()
        write(self.src / "packs/extra/note.txt", "edited in the working tree only\n")
        write(self.src / "packs/extra/untracked.txt", "x\n")
        write(self.src / "mercury.json", json.dumps({"schema_version": 1, "packs": {"core": {"enabled": True, "required": True}, "extra": {"enabled": False}}}))
        self.assertEqual(self.install(mode="check")[0], 0)  # still in sync with the recorded commit
        code, out = self.install(mode="apply")
        self.assertEqual(code, 0, out)
        s = self.snapshot()
        self.assertEqual(s[".mercury/packs/extra/note.txt"], b"note\n")
        self.assertNotIn(".mercury/packs/extra/untracked.txt", s)
        # a new commit is picked up by `install` (default HEAD) and by --source-commit, never by check/apply alone
        git(self.src, "checkout", "-q", "--", "packs", "mercury.json")
        write(self.src / "packs/extra/note.txt", "second\n")
        second = self.commit_all("two")
        self.assertEqual(self.install(mode="check")[0], 0)
        self.assertEqual(json.loads(self.snapshot()[LOCK])["source_commit"], first)
        code, out = self.install("--source-commit", second, mode="check")
        self.assertEqual(code, 1, out)
        self.assertIn("update: .mercury/packs/extra/note.txt", out)
        self.assertEqual(self.install()[0], 0)
        self.assertEqual(self.snapshot()[".mercury/packs/extra/note.txt"], b"second\n")
        self.assertEqual(json.loads(self.snapshot()[LOCK])["source_commit"], second)
        self.assertEqual(self.install("--source-commit", first, mode="apply")[0], 0)  # and back
        self.assertEqual(self.snapshot()[".mercury/packs/extra/note.txt"], b"note\n")

    def test_the_master_switch_is_read_from_the_commit(self):
        write(self.src / "mercury.json", json.dumps({"schema_version": 1, "packs": {"core": {"enabled": True, "required": True}, "extra": {"enabled": False}}}))
        self.commit_all("disable extra")
        code, out = self.install("--packs", "extra")
        self.assertEqual(code, 2, out)
        self.assertIn("disabled", out)
        git(self.src, "checkout", "-q", "HEAD~1", "--", "mercury.json")  # working tree says enabled; the commit still says disabled
        self.assertEqual(self.install("--packs", "extra")[0], 2)

    def test_links_and_odd_tree_entries_are_refused(self):
        r = subprocess.run(["git", "-C", str(self.src), "hash-object", "-w", "--stdin"], input="note.txt", capture_output=True, text=True)
        git(self.src, "update-index", "--add", "--cacheinfo", f"120000,{r.stdout.strip()},packs/core/link.txt")
        git(self.src, "commit", "-q", "-m", "link")
        git(self.src, "update-ref", "refs/remotes/origin/master", "HEAD")
        code, out = self.install()
        self.assertEqual(code, 2, out)
        self.assertIn("only regular files", out)
        self.assertEqual(self.snapshot(), {})

    def test_the_source_commit_must_exist_and_needs_an_origin(self):
        self.assertEqual(self.install("--source-commit", "0" * 40)[0], 2)
        self.assertEqual(self.install("--source-commit", "--help")[0], 2)
        git(self.src, "remote", "remove", "origin")
        code, out = self.install()
        self.assertEqual(code, 2, out)
        self.assertIn("origin", out)
        self.assertEqual(self.snapshot(), {})

    def test_target_must_be_a_git_work_tree_root(self):
        plain = self.dst.parent / "plain"
        plain.mkdir()
        code, out = self.tool("install", "--source", str(self.src), "--target", str(plain))
        self.assertEqual(code, 2, out)
        self.assertEqual(list(plain.iterdir()), [])
        sub = self.dst / "inner"
        sub.mkdir()
        self.assertEqual(self.tool("install", "--source", str(self.src), "--target", str(sub))[0], 2)

    # --- the source commit must be on origin; the commit in use is printed (A-F2) ---

    def test_a_commit_that_exists_only_locally_cannot_be_installed_but_can_be_previewed(self):
        write(self.src / "packs/extra/note.txt", "local only\n")
        git(self.src, "add", "-A")
        git(self.src, "commit", "-q", "-m", "unpushed")
        local = self.head()
        code, out = self.install()
        self.assertEqual(code, 2, out)
        self.assertIn("not reachable from origin/master", out)
        self.assertEqual(self.snapshot(), {})
        for mode in ("apply",):
            self.assertEqual(self.install(mode=mode)[0], 2)
        code, out = self.install("--dry-run")
        self.assertEqual(code, 0, out)
        self.assertIn(f"source commit {local} (NOT on origin/master", out)
        self.assertEqual(self.snapshot(), {})
        git(self.src, "update-ref", "refs/remotes/origin/master", local)  # pushed and fetched
        code, out = self.install()
        self.assertEqual(code, 0, out)
        self.assertIn(f"mercury: source commit {local}\n", out)
        self.assertEqual(json.loads(self.snapshot()[LOCK])["source_commit"], local)

    def test_a_commit_only_on_another_branch_of_origin_is_not_released(self):
        # The release gate is origin/master (#688): origin/develop or a feature branch is not enough.
        git(self.src, "update-ref", "-d", "refs/remotes/origin/master")
        git(self.src, "update-ref", "refs/remotes/origin/feature/x", "HEAD")
        git(self.src, "update-ref", "refs/remotes/origin/develop", "HEAD")
        for mode in ("install", "apply"):
            code, out = self.install(mode=mode)
            self.assertEqual(code, 2, out)
            self.assertIn("not reachable from origin/master", out)
        self.assertEqual(self.snapshot(), {})
        code, out = self.install("--dry-run")  # a preview still works and says so
        self.assertEqual(code, 0, out)
        self.assertIn("(NOT on origin/master", out)
        git(self.src, "update-ref", "refs/remotes/origin/master", "HEAD")
        self.assertEqual(self.install()[0], 0)

    def test_an_older_commit_below_origin_master_counts_and_check_only_annotates(self):
        first = self.head()
        write(self.src / "packs/extra/note.txt", "newer\n")
        git(self.src, "add", "-A")
        git(self.src, "commit", "-q", "-m", "two")
        git(self.src, "update-ref", "refs/remotes/origin/master", "HEAD")  # master moved past `first`
        code, out = self.install("--source-commit", first)
        self.assertEqual(code, 0, out)
        write(self.src / "packs/extra/note.txt", "unreleased\n")
        git(self.src, "add", "-A")
        git(self.src, "commit", "-q", "-m", "three, not released")
        local = self.head()
        code, out = self.install("--source-commit", local, mode="check")
        self.assertIn(f"source commit {local} (NOT on origin/master", out)  # check annotates instead of refusing
        self.assertNotEqual(code, 2, out)

    def test_check_and_install_print_the_commit_in_use(self):
        self.assertEqual(self.install()[0], 0)
        code, out = self.install(mode="check")
        self.assertEqual(code, 0, out)
        self.assertIn(f"mercury: source commit {self.head()}", out)

    # --- check renders with the tool of the recorded commit (#708) ---

    STUB_TOOL = "import sys\nprint('recorded tool', sys.argv[1:])\nsys.exit(7)\n"

    def test_check_runs_the_tool_of_the_recorded_commit(self):
        write(self.src / "tools/mercury.py", self.STUB_TOOL)
        recorded = self.commit_all("with an older tool")
        self.assertEqual(self.install()[0], 0)
        write(self.src / "packs/extra/note.txt", "later\n")
        self.commit_all("a later release")  # check still compares with the recorded commit, not with HEAD
        code, out = self.install(mode="check")
        self.assertEqual(code, 7, out)
        self.assertIn(f"checking with the tool of {recorded[:12]}", out)
        self.assertIn("recorded tool", out)
        self.assertIn(recorded, out)  # --source-commit is passed on

    def test_check_runs_here_when_the_recorded_tool_is_this_one(self):
        write(self.src / "tools/mercury.py", TOOL.read_text(encoding="utf-8"))
        self.commit_all("with this tool")
        self.assertEqual(self.install()[0], 0)
        code, out = self.install(mode="check")
        self.assertEqual(code, 0, out)
        self.assertNotIn("checking with the tool of", out)

    def test_check_refuses_a_recorded_tool_outside_the_source_history(self):
        write(self.src / "tools/mercury.py", self.STUB_TOOL)
        self.commit_all("with an older tool")
        self.assertEqual(self.install()[0], 0)
        git(self.src, "checkout", "-q", "--orphan", "elsewhere")
        git(self.src, "commit", "-q", "-m", "unrelated history")
        code, out = self.install(mode="check")
        self.assertEqual(code, 2, out)
        self.assertIn("not in the history of --source HEAD", out)
        self.assertNotIn("recorded tool", out)

    # --- the origin url is never echoed (A-F3) ---

    def test_an_unreadable_origin_url_is_not_echoed(self):
        git(self.src, "remote", "set-url", "origin", "https://user:s3cret-token@example.com/onlyone")
        code, out = self.install()
        self.assertEqual(code, 2, out)
        self.assertNotIn("s3cret-token", out)
        self.assertNotIn("example.com", out)
        self.assertEqual(self.snapshot(), {})

    def test_credentials_in_a_readable_origin_url_do_not_reach_the_lock(self):
        git(self.src, "remote", "set-url", "origin", "https://user:s3cret-token@github.com/test/mercury.git")
        code, out = self.install()
        self.assertEqual(code, 0, out)
        lock = self.snapshot()[LOCK].decode()
        self.assertNotIn("s3cret-token", lock + out)
        self.assertEqual(json.loads(lock)["source_repo"], "test/mercury")

    # --- ignore rules ---

    def test_ignored_managed_paths_stop_the_run_before_any_write(self):
        for rule in (".mercury/", ".codex/rules/", ".claude/rules/", "AGENTS.md", ".mercury/lock.json", ".mercury/config.json"):
            with self.subTest(rule=rule):
                write(self.dst / ".gitignore", rule + "\n")
                code, out = self.install()
                self.assertEqual(code, 2, out)
                self.assertIn("ignore rules", out)
                self.assertEqual({k for k in self.snapshot() if k != ".gitignore"}, set())
        write(self.dst / ".gitignore", "scratch/\n")
        self.assertEqual(self.install()[0], 0)

    def test_an_ignored_claude_md_is_left_alone(self):
        # Mercury writes no CLAUDE.md (#833): a private, ignored one that no lock records does not stop the run
        # anchored to the root: unanchored, a case-insensitive match would also hide the installed claude.md fragments
        write(self.dst / ".gitignore", "/CLAUDE.md\n")
        write(self.dst / "CLAUDE.md", "@AGENTS.md\n# private notes\n")
        code, out = self.install()
        self.assertEqual(code, 0, out)
        self.assertEqual((self.dst / "CLAUDE.md").read_bytes(), b"@AGENTS.md\n# private notes\n")

    # --- dry run ---

    def test_dry_run_writes_nothing_and_says_what_it_would_do(self):
        write(self.dst / "AGENTS.md", "# Mine\n\nline\n")
        write(self.dst / "docs/a.md", "see .codex/project/mercury-lane-contract.md for details\n")
        write(self.dst / ".github/workflows/sync.yml", "name: s\nrun: python scripts/codex/sync-project-template.py check\n")
        write(self.dst / ".github/workflows/ci.yml", "name: ci\n")
        git(self.dst, "add", "docs/a.md")
        contract = b"v1 contract\n"
        write(self.dst / ".codex/project/mercury-lane-contract.md", contract)
        write(self.dst / V1_LOCK, json.dumps({"schema_version": 1, "source_repo": "x/y", "source_commit": "a" * 40, "manifest_sha256": "b" * 64,
                                              "files": {"project/mercury-lane-contract.md": sha(contract)}}))
        before = self.snapshot()
        code, out = self.install("--dry-run")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.dst / ".mercury").exists())
        for expect in (f"@ {self.head()}", f"{CONFIG} (packs: core)", "create (", "delete (", ".codex/project/mercury-lane-contract.md (v1 file, no longer shipped)",
                       f"{V1_LOCK} (the v1 lock)", "AGENTS.md: insert: managed section goes to the top (line 1), above the existing 3 line(s)",
                       ".claude/rules/mercury-claude.md", "docs/a.md:1: .codex/project/mercury-lane-contract.md", ".github/workflows/sync.yml:2:"):
            self.assertIn(expect, out)
        self.assertNotIn("ci.yml", out)

    def test_dry_run_reports_conflicts_with_exit_1(self):
        write(self.dst / "AGENTS.md", "# Mine\n")
        self.assertEqual(self.install()[0], 0)
        agents = (self.dst / "AGENTS.md").read_bytes()
        (self.dst / "AGENTS.md").write_bytes(agents.replace(b"Core text.", b"hand edit"))
        code, out = self.install("--dry-run")
        self.assertEqual(code, 1, out)
        self.assertIn("conflict:", out)

    # --- v1 adoption ---

    def v1_files(self, project=b"v1 contract\n", dev=b"old v1 dev\n", rules=b"# rules\n"):
        write(self.dst / ".codex/agents/mercury-dev.toml", dev)
        write(self.dst / ".codex/rules/mercury-git-safety.rules", rules)
        write(self.dst / ".codex/project/mercury-lane-contract.md", project)
        files = {"agents/mercury-dev.toml": b"old v1 dev\n", "rules/mercury-git-safety.rules": b"# rules\n",
                 "project/mercury-lane-contract.md": b"v1 contract\n"}
        write(self.dst / V1_LOCK, json.dumps({"schema_version": 1, "source_repo": "392fyc/Mercury", "source_commit": "a" * 40,
                                              "manifest_sha256": "b" * 64, "files": {k: sha(v) for k, v in files.items()}}))

    def test_v1_files_with_the_recorded_hash_are_adopted(self):
        self.v1_files()
        code, out = self.install("--dry-run")
        self.assertEqual(code, 0, out)
        self.assertIn(".codex/agents/mercury-dev.toml (replaces the v1 file)", out)
        self.assertIn(".codex/rules/mercury-git-safety.rules (v1 file, content already identical", out)
        code, out = self.install()
        self.assertEqual(code, 0, out)
        s = self.snapshot()
        self.assertNotIn(V1_LOCK, s)
        self.assertNotIn(".codex/project/mercury-lane-contract.md", s)
        self.assertFalse((self.dst / ".codex/project").exists())  # emptied directory goes with its last file
        self.assertTrue((self.dst / ".codex/agents").is_dir())
        self.assertIn(b"# Role: builder", s[".codex/agents/mercury-dev.toml"])
        lock = json.loads(s[LOCK])
        self.assertIn(".codex/agents/mercury-dev.toml", lock["files"])
        self.assertIn(".codex/rules/mercury-git-safety.rules", lock["files"])
        before = self.snapshot()
        code, out = self.install()
        self.assertEqual((code, self.snapshot()), (0, before))
        self.assertIn("wrote 0, deleted 0", out)

    def test_a_hand_edited_v1_file_stops_with_zero_writes(self):
        self.v1_files()
        write(self.dst / ".codex/project/mercury-lane-contract.md", b"edited by the project\n")
        write(self.dst / CONFIG, json.dumps({"schema_version": 1, "packs": ["core"]}))
        before = self.snapshot()
        for mode, extra in (("install", ()), ("install", ("--dry-run",)), ("apply", ()), ("check", ())):
            with self.subTest(mode=mode, extra=extra):
                code, out = self.install(*extra, mode=mode)
                self.assertEqual(code, 1, out)
                self.assertIn(".codex/project/mercury-lane-contract.md: modified since the v1 installation", out)
                self.assertEqual(self.snapshot(), before)
        write(self.dst / ".codex/project/mercury-lane-contract.md", b"v1 contract\n")
        write(self.dst / ".codex/agents/mercury-dev.toml", b"edited dev\n")
        code, out = self.install()
        self.assertEqual(code, 1, out)
        self.assertIn("mercury-dev.toml: modified since the v1 installation", out)
        self.assertFalse((self.dst / LOCK).exists())

    def test_a_crlf_only_difference_from_a_windows_checkout_does_not_block_adoption(self):
        self.v1_files()  # the lock hashes the LF bytes; a core.autocrlf checkout has CRLF in the work tree
        write(self.dst / ".codex/project/mercury-lane-contract.md", bytes([118]) + b"1 contract" + bytes([13, 10]))
        write(self.dst / ".codex/agents/mercury-dev.toml", b"old v1 dev" + bytes([13, 10]))
        code, out = self.install()
        self.assertEqual(code, 0, out)
        self.assertFalse((self.dst / ".codex/project").exists())
        self.assertIn(b"# Role: builder", (self.dst / ".codex/agents/mercury-dev.toml").read_bytes())

    def test_any_other_change_to_a_v1_file_is_a_modification(self):
        self.v1_files()
        write(self.dst / ".codex/project/mercury-lane-contract.md", b"v1 contract and more" + bytes([13, 10]))
        code, out = self.install()
        self.assertEqual(code, 1, out)
        self.assertIn("modified since the v1 installation", out)

    def test_v1_lock_entries_outside_the_template_namespace_are_refused(self):
        write(self.dst / "keep.txt", b"keep\n")
        for rel in ("../keep.txt", "keep.txt", "agents/other.toml", "agents/sub/mercury-x.toml", "project/mercury-x.toml"):
            with self.subTest(rel=rel):
                write(self.dst / V1_LOCK, json.dumps({"schema_version": 1, "files": {rel: sha(b"keep\n")}}))
                code, out = self.install()
                self.assertEqual(code, 2, out)
                self.assertEqual((self.dst / "keep.txt").read_bytes(), b"keep\n")
                self.assertFalse((self.dst / ".mercury").exists())

    def test_a_v1_spelling_that_differs_only_in_case_from_a_wanted_path_is_never_deleted(self):
        scratch = self.dst.parent / "scratch"
        init_repo(scratch)
        self.assertEqual(self.tool("install", "--source", str(self.src), "--target", str(scratch))[0], 0)
        new = (scratch / ".codex/agents/mercury-dev.toml").read_bytes()  # content equal to the new installation
        write(self.dst / ".codex/agents/mercury-Dev.toml", new)
        write(self.dst / V1_LOCK, json.dumps({"schema_version": 1, "files": {"agents/mercury-Dev.toml": sha(new)}}))
        write(self.dst / CONFIG, json.dumps({"schema_version": 1, "packs": ["core"]}))
        before = self.snapshot()
        for extra, mode in (((), "install"), (("--dry-run",), "install"), ((), "apply"), ((), "check")):
            with self.subTest(mode=mode, extra=extra):
                code, out = self.install(*extra, mode=mode)
                self.assertEqual(code, 1, out)
                self.assertIn("spells this path differently", out)
                self.assertEqual(self.snapshot(), before)  # zero writes; the file is still there under its spelling
        self.assertTrue((self.dst / ".codex/agents/mercury-Dev.toml").exists())
        # platform independent: the plan itself, not the file system, decides
        tool = load_tool()
        src = tool.CommitSource(self.src, self.head())
        master, src.master_hash = tool.load_master(src)
        selected, chash, extras, _ = tool.prepare_config(src, self.dst, master, [], True)
        P = tool.plan(src, self.dst, selected, chash, extras, True, False)
        self.assertEqual(P.v1_deletes, [])
        self.assertEqual(len([c for c in P.conflicts if "mercury-Dev.toml" in c]), 1)
        self.assertNotIn(".codex/agents/mercury-Dev.toml", [r for r, _ in P.writes])

    def test_the_plan_alone_refuses_a_v1_spelling_that_differs_only_in_case(self):
        """#686: assert plan() directly. The install-level test above leans on the file system; this one does not.

        The v1 lock spells the file `mercury-Dev.toml`, the new installation wants `mercury-dev.toml`. On a
        case-insensitive file system (Windows) those are one file: the plan finds the wanted path already in place
        and plans no write for it. On a case-sensitive one (Linux) they are two files: the wanted path does not
        exist yet, so the plan lists it as a "create". Both are right for their file system, so the plan's write
        list is NOT the invariant (CI showed this on Linux). What holds everywhere: the plan keeps the old
        spelling (no v1 delete, no write or delete of it), reports exactly one conflict, and because there is a
        conflict a real run stops and changes nothing.
        """
        scratch = self.dst.parent / "scratch"
        init_repo(scratch)
        self.assertEqual(self.tool("install", "--source", str(self.src), "--target", str(scratch))[0], 0)
        new = (scratch / ".codex/agents/mercury-dev.toml").read_bytes()
        write(self.dst / ".codex/agents/mercury-Dev.toml", new)
        write(self.dst / V1_LOCK, json.dumps({"schema_version": 1, "files": {"agents/mercury-Dev.toml": sha(new)}}))
        write(self.dst / CONFIG, json.dumps({"schema_version": 1, "packs": ["core"]}))
        tool = load_tool()
        src = tool.CommitSource(self.src, self.head())
        master, src.master_hash = tool.load_master(src)
        selected, chash, extras, _ = tool.prepare_config(src, self.dst, master, [], True)
        P = tool.plan(src, self.dst, selected, chash, extras, True, False)
        self.assertEqual(P.v1_deletes, [])
        conflicts = [c for c in P.conflicts if "mercury-Dev.toml" in c]
        self.assertEqual(len(conflicts), 1, P.conflicts)
        self.assertIn("spells this path differently", conflicts[0])
        written = [r for r, _ in P.writes]
        self.assertNotIn(".codex/agents/mercury-Dev.toml", written)
        self.assertNotIn(".codex/agents/mercury-Dev.toml", P.deletes)
        wanted = [kind for r, kind in P.writes if r == ".codex/agents/mercury-dev.toml"]
        self.assertEqual(wanted, [] if is_case_insensitive(self.dst) else ["create"], P.writes)
        # the invariant: with a conflict nothing is applied, on either kind of file system
        before = self.snapshot()
        for extra, mode in (((), "install"), (("--dry-run",), "install"), ((), "apply"), ((), "check")):
            with self.subTest(mode=mode, extra=extra):
                code, out = self.install(*extra, mode=mode)
                self.assertEqual(code, 1, out)
                self.assertIn("spells this path differently", out)
                self.assertEqual(self.snapshot(), before)

    def test_a_v1_lock_alone_is_just_removed(self):
        write(self.dst / V1_LOCK, json.dumps({"schema_version": 1, "files": {"agents/mercury-gone.toml": "0" * 64}}))
        self.assertEqual(self.install()[0], 0)
        self.assertFalse((self.dst / V1_LOCK).exists())


class FakeExt:
    """Answers `gh api` from a table, sends `git fetch ... origin` to a local repository, runs every other command for real."""

    def __init__(self, tool, upstream, api, fail_fetch=False):
        self.real, self.upstream, self.api, self.calls, self.fail_fetch = tool.Ext(), upstream, api, [], fail_fetch

    def run(self, argv, cwd=None):
        self.calls.append(list(argv))
        if argv[0] == "gh":
            path = argv[2]
            if path not in self.api:
                return 1, b"", f"no fake answer for {path}".encode()
            return 0, json.dumps(self.api[path]).encode(), b""
        if argv[0] == "git" and "fetch" in argv:
            if self.fail_fetch:
                return 1, b"", b"fatal: simulated network failure"
            argv = [self.upstream.as_uri() if a == "origin" else a for a in argv]
        return self.real.run(argv, cwd)

    gh_api = lambda self, path: type(self.real).gh_api(self, path)  # noqa: E731  (uses this fake's run)
    git = lambda self, cwd, *args: type(self.real).git(self, cwd, *args)  # noqa: E731


class SourceCommands(unittest.TestCase):
    def setUp(self):
        self.tool = load_tool()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.up = base / "upstream"
        init_repo(self.up)
        write(self.up / "LICENSE", "MIT\n")
        write(self.up / "f.txt", "one\n")
        git(self.up, "add", "-A")
        git(self.up, "commit", "-q", "-m", "first")
        self.sha1 = git(self.up, "rev-parse", "HEAD").strip()
        write(self.up / "f.txt", "two\n")
        git(self.up, "commit", "-qam", "second: change f")
        self.sha2 = git(self.up, "rev-parse", "HEAD").strip()
        self.root = base / "mercury"
        init_repo(self.root)
        write(self.root / "mercury.json", json.dumps({"schema_version": 1, "packs": {"core": {"enabled": True, "required": True}}}, indent=2) + "\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "base")
        self.api = {}

    def set_api(self, spdx="MIT", sha=None, ref="HEAD"):
        sha = sha or self.sha1
        self.api[f"repos/o/r/commits/{ref}"] = {"sha": sha}
        self.api[f"repos/o/r/license?ref={sha}"] = {"license": {"spdx_id": spdx}}

    def run_main(self, ext, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = self.tool.main(["source", *args, "--root", str(self.root)], ext=ext)
        return code, out.getvalue() + err.getvalue()

    def add(self, ext=None, name="up", url="https://github.com/o/r", extra=()):
        ext = ext or FakeExt(self.tool, self.up, self.api)
        return self.run_main(ext, "add", name, url, "--rationale", "Needed for tests.", *extra), ext

    def staged(self):
        return git(self.root, "diff", "--cached", "--name-only").strip()

    def test_add_checks_out_the_commit_records_it_and_never_touches_the_index(self):
        self.set_api()
        (code, out), ext = self.add()
        self.assertEqual(code, 0, out)
        self.assertEqual(git(self.root / "sources/up", "rev-parse", "HEAD").strip(), self.sha1)
        self.assertEqual((self.root / "sources/up/f.txt").read_text().strip(), "one")
        gm = (self.root / ".gitmodules").read_text()
        self.assertIn('[submodule "sources/up"]', gm)
        self.assertIn("url = https://github.com/o/r.git", gm)
        self.assertIn("shallow = true", gm)
        rec = json.loads((self.root / "mercury.json").read_text())["sources"]
        self.assertEqual(len(rec), 1)
        self.assertEqual({k: rec[0][k] for k in ("name", "url", "commit", "license", "rationale")},
                         {"name": "up", "url": "https://github.com/o/r.git", "commit": self.sha1, "license": "MIT", "rationale": "Needed for tests."})
        self.assertRegex(rec[0]["added"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertIn("git-safe.ps1 add .gitmodules mercury.json sources/up", out)
        self.assertEqual(self.staged(), "")  # the tool never writes the index
        self.assertEqual(git(self.root, "config", "--get", "submodule.sources/up.url").strip(), "https://github.com/o/r.git")
        # once staged it is a gitlink with a .gitmodules entry, and the work tree keeps its Git directory under modules/
        git(self.root, "add", ".gitmodules", "mercury.json", "sources/up")
        self.assertIn(f"160000 {self.sha1}", git(self.root, "ls-files", "-s", "sources/up"))
        self.assertRegex((self.root / "sources/up/.git").read_text(), r"^gitdir: .*modules[/\\]sources[/\\]up")
        self.assertEqual(self.tool.load_master(self.root)[0]["sources"][0]["name"], "up")

    def test_the_layout_is_the_one_git_submodule_add_makes(self):
        self.set_api()
        self.assertEqual(self.add()[0][0], 0)
        dest = self.root / "sources/up"
        text = (dest / ".git").read_text()
        self.assertTrue(text.startswith("gitdir: "), text)
        link = text[len("gitdir: "):].strip()
        self.assertFalse(Path(link).is_absolute(), link)
        self.assertTrue(link.startswith(".."), link)
        gitdir = (dest / link).resolve()
        self.assertTrue((gitdir / "HEAD").is_file())
        # git submodule add keeps the Git directory at <repo>/.git/modules/<submodule name>; the name of this one is its path
        self.assertEqual(gitdir, (self.root / ".git" / "modules" / "sources" / "up").resolve())
        worktree = git(dest, "config", "--file", str(gitdir / "config"), "--get", "core.worktree").strip()
        self.assertFalse(Path(worktree).is_absolute(), worktree)
        self.assertEqual((gitdir / worktree).resolve(), dest.resolve())
        self.assertEqual(Path(git(dest, "rev-parse", "--show-toplevel").strip()).resolve(), dest.resolve())

    @unittest.skipUnless(shutil.which("pwsh") or shutil.which("powershell"), "PowerShell is not available")
    def test_the_result_of_add_is_accepted_by_git_safe_and_staged_as_a_gitlink(self):
        # Everything happens in the scratch repository self.root, never in the Mercury index.
        self.set_api()
        self.assertEqual(self.add()[0][0], 0)
        scripts = ROOT / "packs/git-safe/scripts"  # the source; scripts/codex only forwards to it (#723)
        (self.root / "scripts/codex").mkdir(parents=True)
        for name in ("git-safe.ps1", "guard.ps1"):
            shutil.copyfile(scripts / name, self.root / "scripts/codex" / name)
        git(self.root, "checkout", "-q", "-b", "feature/TASK-1")
        pwsh = shutil.which("pwsh") or shutil.which("powershell")
        r = subprocess.run([pwsh, "-NoLogo", "-NoProfile", "-NonInteractive", "-File", str(self.root / "scripts/codex/git-safe.ps1"),
                            "add", ".gitmodules", "mercury.json", "sources/up"], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", cwd=self.root)
        self.assertEqual(r.returncode, 0, (r.stdout or "") + (r.stderr or ""))
        self.assertEqual(git(self.root, "ls-files", "-s", "sources/up").split()[:3], ["160000", self.sha1, "0"])
        self.assertEqual(sorted(git(self.root, "diff", "--cached", "--name-only").split()), [".gitmodules", "mercury.json", "sources/up"])
        self.assertEqual(git(self.root, "submodule", "status").split()[0], self.sha1)  # an initialised, active submodule

    def test_add_refuses_a_license_that_is_not_permissive(self):
        for spdx in ("GPL-3.0", "NOASSERTION", None):
            with self.subTest(spdx=spdx):
                self.set_api(spdx=spdx)
                (code, out), _ = self.add()
                self.assertEqual(code, 2, out)
                self.assertIn("permissive", out)
                self.assertFalse((self.root / "sources").exists())
                self.assertFalse((self.root / ".gitmodules").exists())

    def test_every_permissive_license_is_accepted(self):
        for i, spdx in enumerate(("MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "0BSD", "Unlicense")):
            with self.subTest(spdx=spdx):
                self.set_api(spdx=spdx)
                (code, out), _ = self.add(name=f"s{i}")
                self.assertEqual(code, 0, out)

    def test_add_verifies_the_commit_id_and_the_source(self):
        self.api["repos/o/r/commits/HEAD"] = {"sha": "not-a-sha"}
        self.assertEqual(self.add()[0][0], 2)
        self.set_api(sha=self.sha2, ref=self.sha1)  # asked for sha1, GitHub answers sha2
        self.assertEqual(self.add(extra=("--ref", self.sha1))[0][0], 2)
        self.assertEqual(self.add(url="https://gitlab.com/o/r")[0][0], 2)
        self.assertEqual(self.add(url="git@github.com:o/r.git")[0][0], 2)
        self.assertEqual(self.add(extra=("--ref=--evil",))[0][0], 2)
        self.assertEqual(self.add(name="../x")[0][0], 2)
        self.assertFalse((self.root / "sources").exists())
        self.assertEqual(git(self.root, "status", "--porcelain").strip(), "")

    def test_a_failed_add_names_both_leftovers(self):
        self.set_api()
        ext = FakeExt(self.tool, self.up, self.api, fail_fetch=True)
        (code, out), _ = self.add(ext)
        self.assertEqual(code, 2, out)
        self.assertIn("simulated network failure", out)
        self.assertIn("sources", out)
        # The tool prints the resolved (long, canonical) path; a temp dir can be given in its 8.3 short form
        # (C:\\Users\\RUNNER~1) on Windows, so compare against the resolved root (#686, seen on CI).
        self.assertIn(str(self.root.resolve() / "sources" / "up"), out)
        self.assertIn("modules", out)
        self.assertIn("submodule.sources/up.url", out)
        self.assertFalse((self.root / ".gitmodules").exists())  # recorded nothing

    def test_github_urls_and_names_are_parsed_strictly(self):
        for ok in ("https://github.com/o/r", "https://github.com/o/r.git", "https://github.com/o/r/", "https://github.com/o/.github"):
            with self.subTest(ok=ok):
                self.assertIsNotNone(self.tool.parse_github(ok))
        for bad in ("https://github.com/o/.", "https://github.com/o/..", "https://github.com/o/.git", "https://github.com/o/x.git.git",
                    "https://github.com/o/r" + chr(10), "https://github.com/o/r" + chr(10) + "x", "http://github.com/o/r", "https://github.com/o"):
            with self.subTest(bad=bad):
                self.assertIsNone(self.tool.parse_github(bad))
                self.assertEqual(self.add(url=bad)[0][0], 2)
        self.assertIsNone(self.tool.NAME_RE.match("up" + chr(10)))
        self.assertEqual(self.add(name="up" + chr(10))[0][0], 2)
        self.assertEqual(self.add(name=".")[0][0], 2)
        self.assertFalse((self.root / "sources").exists())

    def test_add_refuses_an_existing_name_or_directory(self):
        self.set_api()
        self.assertEqual(self.add()[0][0], 0)
        self.assertEqual(self.add()[0][0], 2)  # recorded
        write(self.root / "sources/other/x", "x")
        self.assertEqual(self.add(name="other")[0][0], 2)  # directory exists

    def record(self, name="up", commit=None):
        self.set_api()
        (code, out), _ = self.add(name=name)
        self.assertEqual(code, 0, out)

    def test_update_summarises_moves_the_checkout_and_updates_the_record(self):
        self.record()
        self.set_api(sha=self.sha2, ref="HEAD")
        self.api[f"repos/o/r/compare/{self.sha1}...{self.sha2}"] = {
            "status": "ahead", "ahead_by": 1, "files": [{"status": "modified", "filename": "f.txt", "additions": 1, "deletions": 1}],
            "commits": [{"sha": self.sha2, "commit": {"message": "second: change f\n\nbody"}}]}
        ext = FakeExt(self.tool, self.up, self.api)
        code, out = self.run_main(ext, "update", "up")
        self.assertEqual(code, 0, out)
        self.assertIn(f"upstream changes {self.sha1[:7]}..{self.sha2[:7]}: ahead, 1 commit(s) ahead, 1 file(s) changed", out)
        self.assertIn("second: change f", out)
        self.assertIn("modified: f.txt (+1 -1)", out)
        self.assertEqual(git(self.root / "sources/up", "rev-parse", "HEAD").strip(), self.sha2)
        self.assertEqual(json.loads((self.root / "mercury.json").read_text())["sources"][0]["commit"], self.sha2)
        self.assertEqual(self.staged(), "")

    def test_update_refuses_local_modifications_in_the_checkout(self):
        self.record()
        self.set_api(sha=self.sha2, ref="HEAD")
        ext = FakeExt(self.tool, self.up, self.api)
        for change in ("tracked", "untracked"):
            with self.subTest(change=change):
                path = self.root / ("sources/up/f.txt" if change == "tracked" else "sources/up/new.txt")
                write(path, "local change\n")
                code, out = self.run_main(ext, "update", "up")
                self.assertEqual(code, 2, out)
                self.assertIn("local modifications", out)
                self.assertEqual(git(self.root / "sources/up", "rev-parse", "HEAD").strip(), self.sha1)
                self.assertEqual(path.read_text(), "local change\n")
                self.assertEqual(json.loads((self.root / "mercury.json").read_text())["sources"][0]["commit"], self.sha1)
                if change == "tracked":
                    git(self.root / "sources/up", "checkout", "-q", "--", "f.txt")
                else:
                    path.unlink()

    def test_update_to_the_same_commit_is_a_no_op(self):
        self.record()
        before = (self.root / "mercury.json").read_bytes()
        code, out = self.run_main(FakeExt(self.tool, self.up, self.api), "update", "up", "--to", self.sha1)
        self.assertEqual(code, 2, out)  # no fake answer for that ref yet
        self.api[f"repos/o/r/commits/{self.sha1}"] = {"sha": self.sha1}
        code, out = self.run_main(FakeExt(self.tool, self.up, self.api), "update", "up", "--to", self.sha1)
        self.assertEqual(code, 0, out)
        self.assertIn("nothing to move", out)
        self.assertEqual((self.root / "mercury.json").read_bytes(), before)

    def test_update_refuses_a_rewind_an_unknown_source_and_a_checkout_off_the_record(self):
        self.record()
        self.set_api(sha=self.sha2, ref="HEAD")
        self.api[f"repos/o/r/compare/{self.sha1}...{self.sha2}"] = {"status": "diverged", "commits": [], "files": []}
        ext = FakeExt(self.tool, self.up, self.api)
        self.assertEqual(self.run_main(ext, "update", "up")[0], 2)
        self.assertEqual(git(self.root / "sources/up", "rev-parse", "HEAD").strip(), self.sha1)
        self.assertEqual(self.run_main(ext, "update", "nope")[0], 2)
        git(self.root / "sources/up", "-c", "protocol.file.allow=always", "fetch", "-q", self.up.as_uri(), self.sha2)
        git(self.root / "sources/up", "checkout", "-q", "--detach", self.sha2)
        self.assertEqual(self.run_main(ext, "update", "up")[0], 2)

    def test_update_runs_the_generator_check_of_packs_that_use_the_source(self):
        self.record()
        gen = self.root / "packs/demo/build/generate.py"
        write(gen, "import pathlib, sys\nsys.exit(int(pathlib.Path(__file__).with_name('rc').read_text()))\n# uses sources/up\n")
        write(self.root / "packs/demo/build/rc", "1")
        write(self.root / "packs/other/build/generate.py", "import sys\nsys.exit(1)\n# no mention of the source\n")
        self.set_api(sha=self.sha2, ref="HEAD")
        self.api[f"repos/o/r/compare/{self.sha1}...{self.sha2}"] = {"status": "ahead", "ahead_by": 1, "commits": [], "files": []}
        ext = FakeExt(self.tool, self.up, self.api)
        code, out = self.run_main(ext, "update", "up")
        self.assertEqual(code, 1, out)
        self.assertIn("demo generator --check: FAILS", out)
        self.assertNotIn("other", out)
        self.assertEqual(json.loads((self.root / "mercury.json").read_text())["sources"][0]["commit"], self.sha2)  # moved and recorded
        self.assertEqual([c for c in ext.calls if c[0] == sys.executable and "--check" in c][0][-2].replace("\\", "/")[-28:], "packs/demo/build/generate.py")
        self.assertEqual(len([c for c in ext.calls if c[0] == sys.executable]), 1)
        write(self.root / "packs/demo/build/rc", "0")
        self.api[f"repos/o/r/commits/{self.sha2}"] = {"sha": self.sha2}
        code, out = self.run_main(ext, "update", "up", "--to", self.sha2)
        self.assertEqual(code, 0, out)
        self.assertIn("demo generator --check: passes", out)

    def test_the_sources_record_is_validated(self):
        tool = self.tool
        good = {"name": "a", "url": "https://github.com/o/r.git", "commit": "a" * 40, "license": "MIT", "added": "2026-01-01", "rationale": "x"}
        self.assertEqual(tool.load_sources([good]), [good])
        for bad in ({**good, "license": "GPL-3.0"}, {**good, "url": "https://gitlab.com/o/r.git"}, {**good, "commit": "abc"},
                    {**good, "added": "yesterday"}, {**good, "rationale": "two\nlines"}, {**good, "extra": 1}, {"name": "a"}):
            with self.subTest(bad=bad), self.assertRaises(tool.BuildError):
                tool.load_sources([bad])
        with self.assertRaises(tool.BuildError):
            tool.load_sources([good, {**good, "name": "A"}])


class LicenseClassification(unittest.TestCase):
    def test_only_an_identical_verified_file_can_supply_a_missing_classification(self):
        tool = load_tool()
        commit = "a" * 40

        def record(contents, license_id):
            blob = b"blob %d\0" % len(contents) + contents
            return {"type": "file", "encoding": "base64", "path": "LICENSE", "size": len(contents),
                    "sha": hashlib.sha1(blob).hexdigest(), "content": base64.b64encode(contents).decode(),
                    "license": {"spdx_id": license_id}}

        pinned = record(b"original\n", "NOASSERTION")
        classified = record(b"original\n", "Apache-2.0")
        responses = {f"repos/o/r/commits/{commit}": {"sha": commit}, f"repos/o/r/license?ref={commit}": pinned,
                     "repos/o/r/license": classified}
        ext = SimpleNamespace(gh_api=responses.__getitem__)
        self.assertEqual(tool.verified_commit(ext, "o", "r", commit), (commit, "Apache-2.0"))
        for change in ({"path": "COPYING"}, {"type": "symlink"}, {"content": "%%%"},
                       {"size": 0}, {"sha": "b" * 40}, record(b"different\n", "MIT"),
                       {"license": {"spdx_id": "GPL-3.0"}}):
            with self.subTest(change=change), self.assertRaises(tool.BuildError):
                responses["repos/o/r/license"] = {**classified, **change}
                tool.verified_commit(ext, "o", "r", commit)
        # Explicitly classified or malformed pinned responses cannot use the fallback.
        del responses["repos/o/r/license"]
        for change in ({"license": {"spdx_id": "GPL-3.0"}}, {"content": ""}, {"license": None}):
            with self.subTest(change=change), self.assertRaises(tool.BuildError):
                responses[f"repos/o/r/license?ref={commit}"] = {**pinned, **change}
                tool.verified_commit(ext, "o", "r", commit)


class RepositorySources(unittest.TestCase):
    def test_the_repository_records_its_pinned_submodules(self):
        master, _ = load_tool().load_master(ROOT)
        got = {e["name"]: e["commit"] for e in master["sources"]}
        self.assertEqual(got, {
            "claude-plugins-community": "88003be1129c09381d27100b37a8fdc21b3214bf",
            "deer-flow": "95bc9a402fbfef0218ce6f47cfc612864c31f8ea",
            "graphify": "9d5aaf128f36a4b58fdff617434b3fb114dbbd19",
        })


if __name__ == "__main__":
    unittest.main()
