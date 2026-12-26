"""Tests for the leftover inventory and its guarded retirement action."""
from datetime import datetime, timezone
import importlib.util
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "ci"))
from unittest_shard import load_tests  # noqa: E402,F401

SCRIPT = ROOT / "packs/git-safe/scripts/worktree_audit.py"
spec = importlib.util.spec_from_file_location("worktree_audit", SCRIPT)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)

ISSUE = "test/project#13"
TIP = "a" * 40
NEW = "b" * 40
NOW = datetime(2026, 12, 7, tzinfo=timezone.utc)


def pr_node(branch, state="MERGED"):
    repo = {"nameWithOwner": "test/project"}
    return {"number": 7, "state": state, "headRefName": branch, "headRefOid": TIP,
            "baseRefName": "main", "headRepository": repo, "baseRepository": repo,
            "updatedAt": "2026-12-06T00:00:00Z"}


def pr_page(*nodes):
    return {"totalCount": len(nodes), "pageInfo": {"hasNextPage": False}, "nodes": list(nodes)}


class AuditRules(unittest.TestCase):
    def test_guard_success_is_specific_to_the_requested_operation(self):
        target = ROOT / ".worktrees" / "topic"
        argv = ["audit", "--json", "--released", "feature/topic", TIP, "7"]
        worktree = {"class": "retire", "kind": "worktree", "path": str(target)}
        branch = {"class": "retire", "kind": "branch"}
        with patch.object(audit, "inventory") as inventory, patch("sys.stdout"), patch("sys.stderr"), \
                patch("builtins.print") as output, patch.object(audit, "COMMAND_DEADLINE"):
            def run(row, *extra):
                inventory.return_value = {"entries": [row]}
                output.reset_mock()
                with patch.object(sys, "argv", argv + list(extra)):
                    return audit.main()

            path = ("--released-path", str(target))
            self.assertEqual(run(worktree, *path), 0)
            self.assertEqual(json.loads(output.call_args.args[0]), {"entries": [worktree]})
            self.assertEqual(run(worktree, "--guard", *path), 0)
            output.assert_called_once_with('{"retire":"worktree"}')
            self.assertEqual(run(branch, "--guard"), 0)
            output.assert_called_once_with('{"retire":"branch"}')
            for row, args in ((worktree, ()), (branch, path), (dict(worktree, path=str(ROOT)), path)):
                self.assertEqual(run(row, "--guard", *args), 2)
                output.assert_called_once_with('{"error":"mismatch"}')
            with self.assertRaises(SystemExit) as refused:
                run(branch, "--guard", "--private-sentinel")
            self.assertEqual(refused.exception.code, 2)
            output.assert_called_once_with('{"error":"arguments"}')
            for error in (OSError("private-sentinel"), audit.Unavailable("private-sentinel")):
                inventory.side_effect = error
                self.assertEqual(run(branch, "--guard"), 2)
                output.assert_called_once_with('{"error":"unavailable"}')

            for reason, code in (
                ("local branch changed during the PR lookup", "branch-changed"),
                ("worktree registration or tip changed during the PR lookup", "registration-changed"),
                (".tmp not inspectable: private-sentinel", "ownership"),
                (".worktrees not inspectable: private-sentinel", "worktree-root"),
                ("git exited private-sentinel", "git"),
                ("local branch changed during the PR lookup: private-sentinel", "unavailable"),
            ):
                inventory.side_effect = audit.Unavailable(reason)
                self.assertEqual(run(branch, "--guard"), 2)
                output.assert_called_once_with(json.dumps({"error": code}, separators=(",", ":")))

    def test_caller_alias_still_identifies_a_subdirectory_of_the_target_worktree(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            tree = root / "checkout"
            (tree / "child").mkdir(parents=True)
            sibling = root / "checkout-sibling"
            sibling.mkdir()
            if os.name == "nt":
                caller = Path((tree / "child").as_posix().upper())
            else:
                alias = root / "alias"
                alias.symlink_to(tree, target_is_directory=True)
                caller = alias / "child"
            self.assertTrue(audit.caller_inside_worktree(caller, tree))
            self.assertFalse(audit.caller_inside_worktree(sibling, tree))
            with self.assertRaises(audit.Unavailable):
                audit.caller_inside_worktree(root / "missing", tree)

    def test_merge_evidence_is_independent_of_ahead_and_requires_exact_current_release(self):
        entry = {"branch": "feature/topic", "head": TIP, "ahead": 3, "activity": {}}
        pr = {"number": 7, "state": "merged", "same_repo": True, "base": "main", "head": TIP}

        def result(*, row=entry, pulls=(pr,), release=(7, TIP), default="main"):
            return audit.classify(ROOT, row, pulls, release, default, "main", None, NOW)[0]

        self.assertEqual(result(), "retire")
        self.assertEqual(result(release=None), "retire-candidate")
        self.assertEqual(result(row={**entry, "branch": "master"}), "exclude")
        for variant in (
                {"pulls": None}, {"pulls": ()}, {"release": (8, TIP)},
                {"pulls": ({**pr, "base": "other"},)}, {"pulls": ({**pr, "same_repo": False},)},
                {"pulls": (pr, {**pr, "number": 8, "state": "open"})},
                {"row": {**entry, "head": NEW}},
                {"row": {**entry, "blocked": "worktree still in use"}},
        ):
            with self.subTest(variant=variant):
                self.assertEqual(result(**variant), "keep")
        with patch.object(audit, "is_ancestor", return_value=False):
            self.assertEqual(result(row={**entry, "head": NEW}, release=(7, NEW)), "keep")

    def test_merge_accepts_only_integration_and_known_default_as_bases(self):
        entry = {"branch": "feature/release", "head": TIP, "activity": {}}
        pr = {"number": 7, "state": "merged", "same_repo": True, "head": TIP}

        def result(base, default, branch=entry["branch"], release=(7, TIP)):
            return audit.classify(ROOT, {**entry, "branch": branch}, [{**pr, "base": base}], release,
                                  default, "integration", None, NOW)[0]

        self.assertEqual(result("stable", "stable"), "retire")
        self.assertEqual(result("stable", "stable", release=None), "retire-candidate")
        self.assertEqual(result("integration", "stable"), "retire")
        self.assertEqual(result("integration", None), "keep")
        self.assertEqual(result("integration", None, release=None), "retire-candidate")
        self.assertEqual(result("stable", None), "keep")
        self.assertEqual(result("unrelated", "stable"), "keep")
        for protected in ("stable", "integration"):
            with self.subTest(protected=protected):
                self.assertEqual(result("stable", "stable", branch=protected), "exclude")

    def test_local_origin_head_is_excluded_even_when_github_reports_a_different_default(self):
        pr = {"number": 7, "state": "merged", "base": "main", "head": TIP, "same_repo": True, "updated": None}

        def git_fixture(root, *args):
            outputs = {"remote": "https://github.com/test/project.git", "symbolic-ref": "origin/trunk",
                       "for-each-ref": f"refs/heads/trunk\0{TIP}\n", "rev-parse": TIP}
            if args[0] not in outputs:
                raise audit.Unavailable("not available")
            return outputs[args[0]]

        with (tempfile.TemporaryDirectory() as temp, patch.object(audit, "git", git_fixture),
              patch.object(audit.PullRequests, "api", return_value={
                  "full_name": "test/project", "default_branch": "main"}),
              patch.object(audit.PullRequests, "branch", return_value=[pr])):
            root = Path(temp).resolve()
            trees = [{"worktree": str(root), "HEAD": TIP, "branch": "refs/heads/main"}]
            with patch.object(audit, "worktrees", return_value=trees):
                for released in (None, ("trunk", TIP, 7)):
                    with self.subTest(released=released):
                        row = audit.inventory(root, True, released)["entries"][-1]
                        self.assertEqual(row["branch"], "trunk")
                        self.assertEqual((row["class"], row["reason"]), ("exclude", "protected branch"))

    def test_ssh_over_443_origin_uses_the_verified_github_repository(self):
        trees = [{"worktree": str(ROOT), "HEAD": TIP, "branch": "refs/heads/main"}]
        urls = (
            ("ssh://git@ssh.github.com:443/test/project.git", "test/project"),
            ("ssh://git@ssh.github.com:443/test/project", "test/project"),
            ("ssh://git@ssh.github.com:22/test/project.git", None),
            ("ssh://git@ssh.github.com.example:443/test/project.git", None),
        )
        for url, repo in urls:
            def git_fixture(path, *args, raw=False):
                if args == ("remote", "get-url", "origin"):
                    return url + "\n"
                if args[0] == "for-each-ref":
                    return ""
                raise audit.Unavailable("not available")

            with (self.subTest(url=url), patch.object(audit, "worktrees", return_value=trees),
                  patch.object(audit, "git", git_fixture), patch.object(audit.PullRequests, "api", return_value={
                      "full_name": "test/project", "default_branch": "main"}) as api):
                self.assertEqual(audit.inventory(ROOT, True)["repo"], repo)
                if repo:
                    api.assert_called_once_with("repos/test/project")
                else:
                    api.assert_not_called()

    def test_no_pr_without_own_commits_is_never_retired(self):
        entry = {"branch": "feature/topic", "head": TIP,
                 "activity": {"branch_reflog": "2026-11-01T00:00:00+00:00"}}
        self.assertEqual(audit.classify(ROOT, entry, [], None, "trunk", "trunk", TIP, NOW)[0], "confirm")
        self.assertEqual(audit.classify(ROOT, entry, [], None, "trunk", "trunk", None, NOW)[0], "keep")
        entry["ahead"] = 1
        self.assertEqual(audit.classify(ROOT, entry, [], None, "trunk", "trunk", None, NOW)[0], "confirm")
        entry["activity"]["branch_reflog"] = "2026-12-06T00:00:00+00:00"
        self.assertEqual(audit.classify(ROOT, entry, [], None, "trunk", "trunk", TIP, NOW)[0], "keep")

    def test_old_no_pr_branch_in_integration_is_listed_for_targeted_cleanup_only(self):
        entry = {"branch": "feature/topic", "head": TIP, "ahead": 0,
                 "activity": {"branch_reflog": "2026-11-01T00:00:00+00:00"}}

        def result(row=entry, pulls=(), release=None, creation=NEW):
            return audit.classify(ROOT, row, pulls, release, "main", "trunk", creation, NOW)

        category, reason = result()
        self.assertEqual(category, "confirm")
        self.assertIn("tip is contained in origin/trunk", reason)
        self.assertIn("targeted cleanup procedure", reason)
        self.assertEqual(result(creation=TIP),
                         ("confirm", "unmerged or never committed; obtain user confirmation before retiring"))
        for variant in (
                {"creation": None}, {"release": (7, TIP)}, {"pulls": None},
                {"row": {**entry, "ahead": None}}, {"row": {**entry, "activity": {}}},
                {"row": {**entry, "activity": {"branch_reflog": "2026-12-06T00:00:00Z"}}},
                {"row": {**entry, "blocked": "worktree contains changes or ignored content"}},
                {"row": {**entry, "blocked": "Git worktree is locked or prunable"}},
        ):
            with self.subTest(variant=variant):
                self.assertEqual(result(**variant)[0], "keep")

    def test_audit_keeps_dirty_detached_and_unverified_named_checkouts(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            a, b = root / ".worktrees/draft-a", root / ".worktrees/draft-b"
            for path in (a, b):
                path.mkdir(parents=True)
            marker = root / ".tmp/topic/owner.json"
            marker.parent.mkdir(parents=True)
            marker.write_text(json.dumps({"schema_version": 1, "issue": ISSUE, "worktrees": [a.name, b.name]}))
            trees = [
                {"worktree": str(root), "HEAD": TIP, "branch": "refs/heads/main"},
                {"worktree": str(a), "HEAD": TIP, "detached": ""},
                {"worktree": str(b), "HEAD": TIP, "branch": "refs/heads/feature/topic"},
            ]

            def git_fixture(path, *args, raw=False):
                if args[0] == "remote":
                    return "https://github.com/test/project.git"
                if args[0] == "for-each-ref":
                    return "refs/heads/main\0" + TIP + "\nrefs/heads/feature/topic\0" + TIP + "\n"
                if args[0] == "ls-files":
                    return b""
                if args[0] == "status":
                    return " M notes.md\0" if path == a else ""
                raise audit.Unavailable("not available")

            with patch.object(audit, "worktrees", return_value=trees), patch.object(audit, "git", git_fixture):
                items = audit.inventory(root, False)["entries"]
                with patch.object(audit, "dirty_status", return_value="clean"):
                    clean_detached = audit.inventory(root, False)["entries"][1]
            self.assertEqual(clean_detached["class"], "keep")
            self.assertIn("detached HEAD", clean_detached["reason"])
            excluded, detached, named = items[:3]
            self.assertEqual(excluded["class"], "exclude")
            self.assertEqual(excluded["path"], str(root))
            self.assertEqual(detached["class"], "keep")
            self.assertIn("detached with uncommitted changes", detached["flags"])
            for entry in (detached, named):
                self.assertEqual(entry["class"], "keep")
                self.assertEqual(entry["owner"], ISSUE)
                self.assertIn("multiple worktrees for the same Issue", entry["flags"])

    def test_parallel_deliveries_can_each_retire_only_on_their_own_release(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            deliveries = [("feature/a", TIP, 7, root / ".worktrees/a"),
                          ("feature/b", NEW, 8, root / ".worktrees/b")]
            for _, _, _, path in deliveries:
                path.mkdir(parents=True)
            marker = root / ".tmp/topic/owner.json"
            marker.parent.mkdir(parents=True)
            marker.write_text(json.dumps({"schema_version": 1, "issue": ISSUE,
                                          "worktrees": [d[3].name for d in deliveries]}))
            trees = [{"worktree": str(root), "HEAD": TIP, "branch": "refs/heads/main"}]
            trees += [{"worktree": str(path), "HEAD": tip, "branch": f"refs/heads/{branch}"}
                      for branch, tip, _, path in deliveries]
            heads = {branch: tip for branch, tip, _, _ in deliveries}
            pulls = {branch: [{"number": number, "state": "merged", "base": "main", "head": tip,
                               "same_repo": True, "updated": None}] for branch, tip, number, _ in deliveries}

            def git_fixture(path, *args, raw=False):
                if args[0] == "remote":
                    return "https://github.com/test/project.git"
                if args[0] == "symbolic-ref":
                    return "origin/main"
                if args[0] == "for-each-ref":
                    return "".join(f"refs/heads/{name}\0{tip}\n" for name, tip in heads.items())
                if args[0] == "rev-parse":
                    return heads[args[-1].removeprefix("refs/heads/")]
                if args[0] in {"status", "check-ignore"}:
                    return ""
                if args[0] == "ls-files":
                    return b""
                raise audit.Unavailable("not available")

            def released(branch, tip, number, path):
                [entry] = audit.inventory(root, True, (branch, tip, number), path)["entries"]
                return entry

            with (patch.object(audit, "worktrees", return_value=trees),
                  patch.object(audit, "git", git_fixture),
                  patch.object(audit.PullRequests, "api", return_value={
                      "full_name": "test/project", "default_branch": "main"}),
                  patch.object(audit.PullRequests, "branch", side_effect=pulls.__getitem__),
                  patch.object(audit, "eligible_tree") as verify_tree):
                for branch, tip, number, path in deliveries:
                    with self.subTest(branch=branch):
                        row = released(branch, tip, number, path)
                        self.assertEqual(row["class"], "retire")
                        self.assertIn("multiple worktrees for the same Issue", row["flags"])
                        verify_tree.assert_called_with(root, path, branch, tip)
                branch, tip, number, path = deliveries[0]
                _, other_tip, other_pr, other_path = deliveries[1]
                with self.assertRaisesRegex(audit.Unavailable, "local branch changed"):
                    released(branch, other_tip, number, path)
                self.assertEqual(released(branch, tip, other_pr, path)["class"], "keep")
                self.assertEqual(released(branch, tip, number, other_path)["class"], "keep")
                # Simulate a case-folded Path match that names a distinct on-disk directory.
                with patch.object(os.path, "samestat", return_value=False):
                    mismatched = released(branch, tip, number, path)
                    self.assertEqual((mismatched["class"], mismatched["reason"]),
                                     ("keep", "worktree path differs from the recorded release"))
                other = root / ".tmp/other/owner.json"
                other.parent.mkdir()
                other.write_text(json.dumps({"schema_version": 1, "issue": "test/project#14",
                                             "worktrees": [path.name]}))
                conflict = released(branch, tip, number, path)
                self.assertEqual((conflict["class"], conflict["reason"]), ("keep", "conflicting owner markers"))

    def test_index_flags_block_worktrees_even_when_status_would_be_clean(self):
        for tag, reason in (("h", "assume-unchanged"), ("S", "skip-worktree"),
                            ("s", "assume-unchanged and skip-worktree")):
            with self.subTest(tag=tag), patch.object(audit, "git", side_effect=[f"H ordinary\0{tag} file\0".encode(), ""]) as git:
                with self.assertRaisesRegex(audit.Unavailable, f"index has {reason} entries"):
                    audit.dirty_status(ROOT)
                git.assert_called_once_with(ROOT, "ls-files", "-v", "--stage", "-z", raw=True)
        with patch.object(audit, "git", side_effect=[b"H ordinary\0", ""]):
            self.assertEqual(audit.dirty_status(ROOT), "clean")

    def test_indexed_symlink_targets_are_read_in_one_batch(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            subprocess.run(["git", "init", "-q", str(repo)], check=True, timeout=15)

            def store(data):
                return subprocess.run(["git", "-C", str(repo), "hash-object", "-w", "--stdin"], input=data,
                                      capture_output=True, check=True, timeout=15).stdout.decode().strip()

            first, second = store(b"../outside"), store(b"dir/with space\nand line")
            calls = []
            real = audit.git

            def counted(*args, **kwargs):
                calls.append(args[1:3])
                return real(*args, **kwargs)

            with patch.object(audit, "git", counted):
                self.assertEqual(audit.blobs(repo, [first, second, first]),
                                 {first: b"../outside", second: b"dir/with space\nand line"})
            self.assertEqual(calls, [("cat-file", "--batch")])
            with self.assertRaisesRegex(audit.Unavailable, "could not read"):
                audit.blobs(repo, [first, "0" * 40])
            self.assertEqual(audit.blobs(repo, []), {})
            tree = subprocess.run(["git", "-C", str(repo), "mktree"], input=b"", capture_output=True, check=True,
                                  timeout=15).stdout.decode().strip()
            with self.assertRaisesRegex(audit.Unavailable, "could not read"):
                audit.blobs(repo, [tree])  # Not a blob.
            with (patch.object(audit, "git", return_value=f"{first} blob 10\n../outside\nextra".encode("ascii")),
                  self.assertRaisesRegex(audit.Unavailable, "could not read")):
                audit.blobs(repo, [first])  # Trailing bytes after the last object.

    def test_a_case_only_path_difference_needs_the_same_link_on_disk(self):
        index = f"120000 {TIP} 0\tassets/link\x00120000 {TIP} 0\tother\x00".encode("ascii")
        info = SimpleNamespace(st_mode=stat.S_IFLNK, st_file_attributes=0, st_ino=7, st_dev=1)

        def git_fixture(path, *args, raw=False, input=None):
            if args == ("ls-files", "--stage", "-z"):
                return index
            return f"{TIP} blob 10\n".encode("ascii") + b"../outside\n"

        def lstat_same(self):
            return info

        def lstat_other(self):
            if self.as_posix().endswith("assets/link"):
                return SimpleNamespace(st_mode=stat.S_IFLNK, st_file_attributes=0, st_ino=8, st_dev=1)
            return info

        def lstat_missing(self):
            if self.as_posix().endswith("assets/link"):
                raise FileNotFoundError(self)
            return info

        walk = [(ROOT, ["Assets"], []), (ROOT / "Assets", [], ["link"])]
        dir_info = SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=0, st_ino=6, st_dev=1)
        for label, lstat, listed, reason in (
                ("same link", lstat_same, ["Assets"], None),
                ("different file", lstat_other, ["Assets"], "untracked or changed symlink"),
                ("case-sensitive file system", lstat_missing, ["Assets"], "untracked or changed symlink"),
                ("separate entry, e.g. a hard link", lstat_same, ["Assets", "assets"], "untracked or changed symlink")):
            def lstat_fixture(self, lstat=lstat):
                return dir_info if self.name.casefold() == "assets" else lstat(self)

            with (self.subTest(label=label), patch.object(audit, "git", git_fixture),
                  patch.object(audit.os, "listdir", return_value=listed),
                  patch.object(audit.os, "walk", return_value=[(d, list(ds), fs) for d, ds, fs in walk]),
                  patch.object(Path, "lstat", lstat_fixture), patch.object(audit.os, "readlink", return_value=b"../outside")):
                if reason:
                    with self.assertRaisesRegex(audit.Unavailable, reason):
                        audit.check_worktree_paths(ROOT)
                else:
                    audit.check_worktree_paths(ROOT)

        links = {b"assets/link": TIP, b"ASSETS/link": TIP, b"bad\xff/link": TIP}
        folded = {}
        for name in links:
            folded.setdefault(audit.fold(audit.index_name(name)), []).append(name)
        item = ROOT / "Assets" / "link"
        with patch.object(Path, "lstat", lambda self: info):
            self.assertIsNone(audit.indexed_link(ROOT, item, info, links, folded), "two case-equal entries are ambiguous")
            self.assertIsNone(audit.indexed_link(ROOT, item, SimpleNamespace(**{**vars(info), "st_ino": 0}),
                                                 {b"assets/link": TIP}, {"assets/link": [b"assets/link"]}),
                              "a file system without file IDs cannot prove the same link")

    def test_case_and_unicode_form_fold_to_one_lookup_key(self):
        # macOS can store a decomposed (NFD) name where the index records the precomposed (NFC) form.
        self.assertEqual(audit.fold("Caf\u00e9/Link"), audit.fold("cafe\u0301/link"))
        self.assertNotEqual(audit.fold("cafe/link"), audit.fold("caf\u00e9/link"))

    def test_a_case_only_difference_on_the_real_file_system(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            (root / "Assets").mkdir()
            walked = root / "Assets" / "link"
            walked.write_bytes(b"../outside")  # A regular file stands in for the link; only the names matter here.

            def lookup(indexed):
                return audit.indexed_link(root, walked, walked.lstat(), {indexed: TIP},
                                          {audit.fold(audit.index_name(indexed)): [indexed]})

            if (root / "assets").exists():  # Case-insensitive, as on default Windows and macOS volumes.
                self.assertEqual(lookup(b"assets/link"), TIP)
                self.assertEqual(lookup(b"Assets/LINK"), TIP)
                return
            self.assertIsNone(lookup(b"assets/link"))
            (root / "assets").mkdir()
            os.link(walked, root / "assets" / "link")
            self.assertIsNone(lookup(b"assets/link"), "a hard link in another directory is a different entry")
            os.link(walked, root / "Assets" / "LINK")
            self.assertIsNone(lookup(b"Assets/LINK"), "a hard link in the same directory is a different entry")
            nfd = root / "Assets" / "cafe\u0301"
            nfd.write_bytes(b"../outside")
            if not (root / "Assets" / "caf\u00e9").exists():  # Not a normalizing file system.
                walked = nfd
                self.assertIsNone(lookup("Assets/caf\u00e9".encode()), "an NFC name with no entry of its own is absent")
                (root / "Assets" / "caf\u00e9").write_bytes(b"../outside")
                self.assertIsNone(lookup("Assets/caf\u00e9".encode()), "NFC and NFD names are separate entries here")

    def test_a_parent_directory_is_listed_once_per_scan(self):
        info = SimpleNamespace(st_mode=stat.S_IFLNK, st_file_attributes=0, st_ino=7, st_dev=1)
        names = [f"Link{n}" for n in range(3)]
        links = {f"link{n}".encode(): TIP for n in range(3)}
        folded = {audit.fold(audit.index_name(name)): [name] for name in links}
        listings = {}
        with (patch.object(audit.os, "listdir", return_value=names) as listdir,
              patch.object(Path, "lstat", lambda self: info)):
            for name in names:
                self.assertEqual(audit.indexed_link(ROOT, ROOT / name, info, links, folded, listings), TIP)
        listdir.assert_called_once_with(ROOT)
        listings = {}
        upper, lower = ROOT / "D", ROOT / "d"
        dir_info = SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=0, st_ino=6, st_dev=1)
        with (patch.object(audit.os, "listdir", return_value=["x"]) as listdir,
              patch.object(Path, "lstat", lambda self: dir_info if self.name in ("D", "d") else info)):
            for parent in (upper, lower):
                key = f"{parent.name}/LINK"
                audit.indexed_link(ROOT, parent / "Link", info, {key.encode(): TIP},
                                   {audit.fold(key): [key.encode()]}, listings)
        self.assertEqual([str(call.args[0]) for call in listdir.call_args_list], [str(upper), str(lower)],
                         "parents that differ only in case are listed separately")

    def test_a_submodule_name_that_is_not_utf8_blocks_on_windows(self):
        index = f"160000 {TIP} 0\tbad\udcff".encode("utf-8", "surrogateescape")
        with (patch.object(audit, "git", return_value=index + b"\0"), patch.object(audit.os, "walk", return_value=[]),
              patch.object(audit.os, "name", "nt"), patch.object(audit.os, "lstat", side_effect=FileNotFoundError)):
            with self.assertRaisesRegex(audit.Unavailable, "submodule path"):
                audit.check_worktree_paths(ROOT)
        with (patch.object(audit, "git", return_value=f"160000 {TIP} 0\tplain\0".encode("ascii")),
              patch.object(audit.os, "walk", return_value=[]), patch.object(audit.os, "name", "nt"),
              patch.object(audit.os, "lstat", side_effect=FileNotFoundError)):
            audit.check_worktree_paths(ROOT)  # An absent, valid UTF-8 submodule path is not a checkout.

    def test_only_unchanged_indexed_symlinks_pass_the_worktree_path_check(self):
        def git_fixture(path, *args, raw=False, input=None):
            self.assertTrue(raw)
            if args == ("ls-files", "--stage", "-z"):
                return index
            self.assertEqual((args, input), (("cat-file", "--batch"), f"{TIP}\n".encode("ascii")))
            return f"{TIP} blob 10\n".encode("ascii") + b"../outside\n"

        name = "cache.pyc"  # An ignored cache must not let an untracked link through.
        indexed_link = f"120000 {TIP} 0\t{name}\0".encode("ascii")
        link_info = SimpleNamespace(st_mode=stat.S_IFLNK, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT,
                                    st_reparse_tag=audit.SYMLINK_TAG)
        junction = SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT,
                                   st_reparse_tag=0xA0000003)
        with patch.object(audit, "git", git_fixture):
            for label, index, info, target, reason in (
                    ("unchanged", indexed_link, link_info, b"../outside", None),
                    ("retargeted", indexed_link, link_info, b"../another", "changed symlink"),
                    ("untracked", b"", link_info, b"../outside", "untracked or changed symlink"),
                    ("regular index entry", indexed_link.replace(b"120000", b"100644"), link_info,
                     b"../outside", "untracked or changed symlink"),
                    ("junction", indexed_link, junction, b"../outside", "linked or reparse path"),
                    ("conflicted index entry", indexed_link.replace(b" 0\t", b" 2\t"), link_info, b"../outside",
                     "untracked or changed symlink"),
            ):
                dirs = [name]
                with (self.subTest(label=label), patch.object(audit.os, "walk", return_value=[(ROOT, dirs, [])]),
                      patch.object(Path, "lstat", return_value=info), patch.object(audit.os, "readlink", return_value=target)):
                    if reason:
                        with self.assertRaisesRegex(audit.Unavailable, reason):
                            audit.check_worktree_paths(ROOT)
                    else:
                        audit.check_worktree_paths(ROOT)
                        self.assertEqual(dirs, [], "the audit must not descend through a directory symlink")

            index = indexed_link
            with self.subTest(label="native filesystem"), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                tree = root / "tree"
                tree.mkdir()
                (root / "outside").mkdir()
                try:
                    (tree / name).symlink_to("../outside", target_is_directory=True)
                except OSError as exc:
                    if getattr(exc, "winerror", None) == 1314:
                        self.skipTest("Windows symlink creation needs Developer Mode or symlink privilege; simulated cases ran")
                    raise
                audit.check_worktree_paths(tree)
                (tree / name).unlink()
                (tree / name).symlink_to("../different", target_is_directory=True)
                with self.assertRaisesRegex(audit.Unavailable, "changed symlink"):
                    audit.check_worktree_paths(tree)

    def test_ignored_evidence_and_untracked_files_are_not_regenerable_caches(self):
        with patch.object(audit, "git", side_effect=[b"", "!! .tmp/report.md\0"]):
            self.assertEqual(audit.dirty_status(ROOT), "ignored")
        with patch.object(audit, "git", side_effect=[b"", "!! test/__pycache__/\0?? test/untracked.pyc\0"]):
            self.assertEqual(audit.dirty_status(ROOT), "dirty")
        with patch.object(audit, "git", side_effect=[b"", "!! test/__pycache__/\0!! builtin.pyc\0"]):
            self.assertEqual(audit.dirty_status(ROOT), "clean")

    def test_marker_exclusions_unknowns_and_invalid_names(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            for name in ("msg", "tool-cache", "old", "task", "bad"):
                (root / ".tmp" / name).mkdir(parents=True)
            (root / ".tmp/task/owner.json").write_text(json.dumps(
                {"schema_version": 1, "issue": ISSUE, "pr": 37, "worktrees": ["active"]}))
            (root / ".tmp/bad/owner.json").write_text(json.dumps(
                {"schema_version": 1, "issue": ISSUE, "worktrees": ["../external"]}))
            rows, owners, _ = audit.temp_inventory(root, "test/project", audit.retained_names(["tool-cache"]), set())
            items = {Path(row["path"]).name: row for row in rows}
            self.assertEqual(set(items), {"old", "task", "bad", "msg", "tool-cache"})
            self.assertEqual(items["msg"]["class"], "exclude")
            self.assertEqual(items["tool-cache"]["class"], "exclude")
            self.assertEqual(items["old"]["class"], "confirm")
            self.assertEqual(items["bad"]["class"], "keep")
            self.assertEqual(items["task"]["pr"], {"number": 37, "state": "unknown"})
            self.assertEqual(owners["active"], {ISSUE})
        for bad in ("../other", "foo/bar", "foo\\bar", "name.", ".", "C:"):
            with self.subTest(name=bad), self.assertRaises(audit.Unavailable):
                audit.retained_names([bad])

    def test_uninspectable_temp_is_reported_without_losing_git_inventory(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            (root / ".tmp").touch()
            trees = [{"worktree": str(root), "HEAD": TIP, "branch": "refs/heads/main"}]

            def git_fixture(path, *args, raw=False):
                if args[0] == "for-each-ref":
                    return f"refs/heads/feature/topic\0{TIP}\n"
                raise audit.Unavailable("not available")

            with patch.object(audit, "worktrees", return_value=trees), patch.object(audit, "git", git_fixture):
                main, branch, task = audit.inventory(root, False)["entries"]
                self.assertEqual((main["class"], branch["branch"]), ("exclude", "feature/topic"))
                self.assertEqual((task["kind"], task["path"], task["class"]), ("tmp", str(root / ".tmp"), "keep"))
                self.assertEqual(task["reason"], "not inspectable: not a regular directory")
                with self.assertRaisesRegex(audit.Unavailable, r"\.tmp not inspectable: not a regular directory"):
                    audit.inventory(root, False, ("feature/topic", TIP, 7))

    def test_linked_task_root_is_reported_without_inspecting_its_children(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            parent = root / ".worktrees"
            tree = parent / "checkout"
            notes = root / ".tmp/notes"
            notes.mkdir(parents=True)
            trees = [
                {"worktree": str(root), "HEAD": TIP, "branch": "refs/heads/main"},
                {"worktree": str(tree), "HEAD": TIP, "branch": "refs/heads/feature/topic"},
            ]
            lstat = Path.lstat

            def git_fixture(path, *args, raw=False):
                self.assertEqual(path, root)
                if args[0] == "for-each-ref":
                    return f"refs/heads/feature/topic\0{TIP}\nrefs/heads/feature/other\0{NEW}\n"
                raise audit.Unavailable("not available")

            def path_info(path):
                if path == parent:
                    return info
                self.assertNotIn(parent, path.parents, "the audit must not inspect a path through a linked root")
                return lstat(path)

            for info in (SimpleNamespace(st_mode=stat.S_IFLNK),
                         SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT,
                                         st_reparse_tag=0xA0000003)):
                with (self.subTest(info=info), patch.object(Path, "lstat", path_info),
                      patch.object(audit, "worktrees", return_value=trees), patch.object(audit, "git", git_fixture)):
                    main, blocked, child, branch, task = audit.inventory(root, False)["entries"]
                    self.assertEqual((main["path"], main["class"]), (str(root), "exclude"))
                    self.assertEqual((blocked["path"], blocked["class"]), (str(parent), "keep"))
                    self.assertIn("linked or reparse path", blocked["reason"])
                    self.assertEqual((child["path"], child["class"], child["dirty"]), (str(tree), "keep", "unknown"))
                    self.assertEqual(branch["branch"], "feature/other")
                    self.assertEqual((task["path"], task["class"]), (str(notes), "confirm"))
                    with self.assertRaisesRegex(audit.Unavailable, r"\.worktrees not inspectable: linked or reparse path"):
                        audit.inventory(root, True, ("feature/topic", TIP, 7), tree)

    def test_owned_temp_is_confirm_only_after_merge_and_last_registration_is_gone(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            marker = root / ".tmp/topic/owner.json"
            marker.parent.mkdir(parents=True)
            metadata = {"schema_version": 1, "issue": ISSUE, "pr": 37, "worktrees": ["first", "last"]}
            marker.write_text(json.dumps(metadata))
            prs = audit.PullRequests(root, "test/project", False)
            merged = {"number": 37, "state": "merged"}
            for label, online, reply, registered, expected in (
                    ("finished", True, merged, {root / ".worktrees/unrelated"}, "confirm"),
                    ("one still registered", True, merged, {root / ".worktrees/last"}, "keep"),
                    ("offline", False, merged, set(), "keep"),
                    ("unknown", True, None, set(), "keep"),
                    ("open", True, {**merged, "state": "open"}, set(), "keep"),
                    ("different PR", True, {**merged, "number": 38}, set(), "keep"),
            ):
                with self.subTest(label=label), patch.object(prs, "number", return_value=reply) as lookup:
                    [row], owners, pending = audit.temp_inventory(root, "test/project", {"msg"}, registered)
                    if online:
                        audit.lookup_temp_prs(pending, prs)
                    self.assertEqual(row["class"], expected)
                    self.assertEqual(owners, {"first": {ISSUE}, "last": {ISSUE}})
                    if online and label != "one still registered":
                        lookup.assert_called_once_with(37)
                    else:
                        lookup.assert_not_called()
                        self.assertEqual(row["pr"], {"number": 37, "state": "unknown"})
                    if expected == "confirm":
                        self.assertEqual(row["reason"], "linked PR merged; owner may clean up")
                    self.assertEqual(json.loads(marker.read_text()), metadata)

    def test_branch_pr_lookup_precedes_markers_that_consume_remaining_budget(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            for number in range(37, 41):
                marker = root / ".tmp" / f"task-{number}" / "owner.json"
                marker.parent.mkdir(parents=True)
                marker.write_text(json.dumps({"schema_version": 1, "issue": ISSUE, "pr": number}))
            trees = [{"worktree": str(root), "HEAD": TIP, "branch": "refs/heads/main"}]
            clock = 0.0
            endpoints = []

            def git_fixture(path, *args, raw=False):
                if args[0] == "remote":
                    return "https://github.com/test/project.git"
                if args[0] == "for-each-ref":
                    return f"refs/heads/feature/topic\0{TIP}\nrefs/heads/feature/second\0{TIP}\n"
                raise audit.Unavailable("not available")

            def response(path, args, timeout, allowed):
                nonlocal clock
                endpoint = args[6]
                endpoints.append(endpoint)
                repo = {"full_name": "test/project"}
                merged = {"number": 7, "state": "closed", "merged_at": "2026-12-06T00:00:00Z",
                          "head": {"repo": repo, "ref": "feature/topic", "sha": TIP},
                          "base": {"repo": repo, "ref": "main"}}
                if endpoint == "repos/test/project":
                    clock += 2
                    value = {**repo, "default_branch": "main"}
                elif endpoint == "graphql":
                    clock += 4
                    self.assertEqual(args[5], "POST")
                    self.assertIn('b0:pullRequests(headRefName:"feature/topic"', args[-1])
                    self.assertIn('b1:pullRequests(headRefName:"feature/second"', args[-1])
                    value = {"data": {"repository": {"nameWithOwner": "test/project",
                                                    "b0": pr_page(pr_node("feature/topic")),
                                                    "b1": pr_page(pr_node("feature/second", state="OPEN"))}}}
                else:
                    clock += timeout  # Slow marker lookups together exhaust the 20-second budget.
                    value = {**merged, "number": int(endpoint.rsplit("/", 1)[-1])}
                return SimpleNamespace(stdout=json.dumps(value), returncode=0)

            with (patch.object(audit, "worktrees", return_value=trees),
                  patch.object(audit, "git", git_fixture),
                  patch.object(audit, "command", response),
                  patch.object(audit.time, "monotonic", side_effect=lambda: clock)):
                _, branch, second, *tasks = audit.inventory(root, True)["entries"]
            self.assertEqual((second["class"], second["reason"]), ("keep", "open PR"))
            self.assertEqual(endpoints, ["repos/test/project", "graphql",
                                         "repos/test/project/pulls/37", "repos/test/project/pulls/38",
                                         "repos/test/project/pulls/39"])
            self.assertEqual(clock, 20)
            self.assertEqual(branch["class"], "retire-candidate")
            self.assertEqual([row["class"] for row in tasks], ["confirm", "confirm", "confirm", "keep"])
            self.assertEqual(tasks[-1]["pr"], {"number": 40, "state": "unknown"})

    def test_batch_rejects_incomplete_or_mismatched_alias_without_losing_the_other(self):
        with patch.object(audit.PullRequests, "api", return_value={"full_name": "test/project", "default_branch": "main"}):
            prs = audit.PullRequests(ROOT, "test/project", True)
        good, other = "feature/good", "feature/other"
        node = pr_node(other)
        bad_pages = (
            {**pr_page(node), "pageInfo": {"hasNextPage": True}},
            {**pr_page(node), "totalCount": 2},
            pr_page({k: v for k, v in node.items() if k != "updatedAt"}),
            pr_page({**node, "headRepository": None}),
            pr_page(node, {**node, "headRepository": {"nameWithOwner": "test/fork"}}),
            pr_page({**node, "baseRepository": {"nameWithOwner": "test/wrong"}}),
            pr_page(pr_node(good)), None,
        )
        for page in bad_pages:
            with self.subTest(page=page):
                response = {"data": {"repository": {"nameWithOwner": "test/project",
                                                    "b0": pr_page(pr_node(good)), "b1": page}}}
                with patch.object(prs, "api", return_value=response) as api:
                    pulls = prs.branches([good, other])
                    api.assert_called_once()
                self.assertEqual(pulls[good][0]["state"], "merged")
                self.assertIsNone(pulls.get(other))

    def test_batch_discards_fork_prs_before_classifying_a_branch(self):
        prs = audit.PullRequests(ROOT, "test/project", False)
        branch = "feature/topic"
        merged = pr_node(branch)
        fork = {**pr_node(branch, state="OPEN"), "number": 8, "headRepository": {"nameWithOwner": "test/fork"}}
        entry = {"branch": branch, "head": TIP, "ahead": 1,
                 "activity": {"branch_reflog": "2026-11-01T00:00:00Z"}}
        for nodes, numbers, category in (((fork, merged), [7], "retire-candidate"),
                                         ((fork,), [], "confirm")):
            response = {"data": {"repository": {"nameWithOwner": "test/project", "b0": pr_page(*nodes)}}}
            with self.subTest(nodes=nodes), patch.object(prs, "api", return_value=response):
                pulls = prs.branch_batch([branch])[branch]
                self.assertEqual([pr["number"] for pr in pulls], numbers)
                self.assertEqual(audit.classify(ROOT, entry, pulls, None, "main", "main", NEW, NOW)[0], category)
                # Neither the open fork nor a merged same-repo PR with a different number proves this release.
                self.assertEqual(audit.classify(ROOT, entry, pulls, (8, TIP), "main", "main", NEW, NOW)[0], "keep")

    def test_batch_only_trusts_partial_data_for_untouched_aliases(self):
        with patch.object(audit.PullRequests, "api", return_value={"full_name": "test/project", "default_branch": "main"}):
            prs = audit.PullRequests(ROOT, "test/project", True)
        names = ["feature/empty", "feature/failed"]
        data = {"repository": {"nameWithOwner": "test/project", "b0": pr_page(), "b1": pr_page()}}
        for errors, expected in (([{"path": ["repository", "b1", "nodes"], "message": "timed out"}], []),
                                 ([{"message": "unscoped failure"}], None)):
            with self.subTest(errors=errors), patch.object(audit, "command", return_value=SimpleNamespace(
                    stdout=json.dumps({"data": data, "errors": errors}), returncode=1)):
                pulls = prs.branches(names)
                self.assertEqual(pulls.get(names[0]), expected)
                self.assertIsNone(pulls.get(names[1]))
        with (patch.object(prs, "BATCH_SIZE", 1), patch.object(prs, "api", side_effect=[
                audit.Unavailable("timed out"), {"data": data}])):
            pulls = prs.branches(names)
            self.assertIsNone(pulls.get(names[0]))
            self.assertEqual(pulls.get(names[1]), [])

    def test_pr_lookup_requires_complete_pages_and_github_repository_identity(self):
        with patch.object(audit.PullRequests, "api", return_value={"full_name": "test/project", "default_branch": "main"}):
            prs = audit.PullRequests(ROOT, "test/project", True)
        head = {"repo": {"full_name": "test/project"}, "ref": "feature/x", "sha": TIP}
        base = {"repo": {"full_name": "test/project"}, "ref": "main"}
        opened = {"number": 1, "state": "open", "merged_at": None, "head": head, "base": base}
        merged = {**opened, "number": 2, "state": "closed", "merged_at": "2026-12-06T12:00:00Z"}
        with patch.object(prs, "api", return_value=[[merged], [opened]]):
            self.assertEqual([pr["state"] for pr in prs.branch("feature/x")], ["merged", "open"])
        with patch.object(prs, "api", return_value=[[merged], {"partial": True}]):
            self.assertIsNone(prs.branch("feature/x"))
        foreign_base = {**base, "repo": {"full_name": "test/other"}}
        with patch.object(prs, "api", return_value=[[{**merged, "base": foreign_base}]]):
            self.assertIsNone(prs.branch("feature/x"))
        with patch.object(prs, "api", side_effect=audit.Unavailable("timed out")):
            self.assertIsNone(prs.branch("feature/x"))


PWSH = shutil.which("pwsh") or shutil.which("powershell")


def retirement_env(directory):
    env = os.environ.copy()
    env.pop("OS", None)
    # A discoverable POSIX-style name is not evidence that Python runs under it on Windows.
    if os.name == "nt":
        (directory / "python3.cmd").write_text("@exit /b 99\n", encoding="ascii")
        env["PATH"] = str(directory) + os.pathsep + env["PATH"]
    return env


@unittest.skipUnless(PWSH, "PowerShell is not available")
class RetirementDiagnostics(unittest.TestCase):
    def test_only_safe_diagnostics_escape_the_audit(self):
        # Locate the driver inside a checkout for its read-only rev-parse. No case authorizes removal.
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            root = Path(temp)
            driver = root / "git-safe.ps1"
            shutil.copyfile(SCRIPT.with_name(driver.name), driver)
            audit_file = root / SCRIPT.name
            env = retirement_env(root)
            env["AUDIT_PRIVATE"] = "private-sentinel"
            command = "python" if os.name == "nt" or not shutil.which("python3") else "python3"
            shells = {PWSH, shutil.which("powershell.exe") if os.name == "nt" else None} - {None}

            def check(script, expected, environment=env):
                audit_file.write_text(script, encoding="utf-8")
                result = subprocess.run(
                    [shell, "-NoProfile", "-NonInteractive", "-File", str(driver), "retire-worktree",
                     "feature/absent", TIP, "7", "-WorktreePath", str(root / "absent")],
                    cwd=root, env=environment, capture_output=True, text=True, encoding="utf-8",
                    errors="replace", timeout=30,
                )
                output = result.stdout + result.stderr
                self.assertNotEqual(result.returncode, 0, output)
                self.assertIn("before worktree removal", output)
                self.assertIn(f"({command}, exit {expected}", output)
                self.assertNotIn("private-sentinel", output)
                self.assertNotIn(str(root), output)

            for shell in sorted(shells):
                with self.subTest(shell=shell):
                    check("raise SystemExit(23)", "23): nonzero exit without audit output")
                    check("import os, sys\nprint(os.environ['AUDIT_PRIVATE'], __file__, file=sys.stderr)\n"
                          "raise SystemExit(2)", "2): nonzero exit")
                    check("print('private-sentinel invalid data')", "0): invalid JSON")
                    check("print('null')", "0): invalid JSON")
                    check("print('{\"entries\":[{\"class\":\"keep\",\"reason\":\"private-sentinel\"}]}')\n"
                          "raise SystemExit(1)", "1): nonzero exit")
                    check("print('{\"entries\":[{\"class\":\"keep\",\"reason\":\"open PR\"}]}')\n"
                          "raise SystemExit(1)", "1): open PR")
                    reason = "worktree changes appeared during revalidation"
                    refusal = json.dumps({"entries": [{"class": "keep", "reason": reason}]})
                    check(f"print({refusal!r})\nraise SystemExit(1)", "1): " + reason)
                    for code, reason in (("arguments", "invalid audit arguments"),
                                         ("unavailable", "audit inventory unavailable"),
                                         ("branch-changed", "local branch changed during the PR lookup"),
                                         ("registration-changed", "worktree registration or tip changed during the PR lookup"),
                                         ("mismatch", "release target mismatch")):
                        record = json.dumps({"error": code}, separators=(",", ":"))
                        check(f"print({record!r})\nraise SystemExit(2)", "2): " + reason)
                    for malformed in (
                        '{"retire":"worktree",}',
                        '{"retire":"branch","retire":"worktree"}',
                        '{"retire":"branch"}',
                        '{"entries":[{"class":"retire","path":"/private-sentinel"}]}',
                    ):
                        check(f"print({malformed!r})", "0): invalid JSON")
                    if os.name == "nt":
                        # Limit lookup to Git's directory, with neither Python command available.
                        git_dir = str(Path(shutil.which("git")).parent)
                        if not shutil.which("python", path=git_dir):
                            check("", "unavailable): launch failed", dict(env, PATH=git_dir))


@unittest.skipUnless(PWSH, "PowerShell is not available")
class NativeRetirement(unittest.TestCase):
    """Runs only on an isolated fixture. The caller can select AuditRules for read-only local checks."""

    def test_real_git_remove_preserves_dirty_then_retires_exact_squashed_tip(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            project = root / "repo"
            project.mkdir()

            def git(*args):
                return subprocess.run(
                    ["git", "-C", str(project), "-c", "user.name=Fixture", "-c", "user.email=test@example.invalid",
                     *args], capture_output=True, text=True, encoding="utf-8", check=True, timeout=15,
                ).stdout.strip()

            git("init", "-b", "main")
            git("remote", "add", "origin", "https://github.com/test/project.git")
            (project / ".gitignore").write_text("/.worktrees/\n/.private-result/\n")
            git("add", ".gitignore")
            git("commit", "-m", "base")
            tree = project / ".worktrees" / "checkout"
            tree.parent.mkdir()
            git("worktree", "add", "-b", "feature/topic", str(tree))
            outside = root / "outside"
            outside.mkdir()
            proof = outside / "keep.txt"
            proof.write_text("outside the worktree\n")
            link = tree / "outside-link"
            linked = False
            try:
                link.symlink_to("../../../outside", target_is_directory=True)
            except OSError as exc:
                if getattr(exc, "winerror", None) != 1314:
                    raise  # The focused AuditRules test reports the Windows privilege skip.
            else:
                git("config", "core.symlinks", "true")
                git("-C", str(tree), "add", "outside-link")
                self.assertTrue(git("-C", str(tree), "ls-files", "--stage", "outside-link").startswith("120000 "))
                linked = True
            # A submodule that is not checked out: Git records a commit and leaves an empty directory.
            library = tree / "libs" / ("library" if os.name == "nt" else "libr\rary")  # Text mode would change \r.
            git("-C", str(tree), "update-index", "--add", "--cacheinfo",
                f"160000,{git('rev-parse', 'HEAD')},libs/{library.name}")
            library.mkdir(parents=True)
            git("-C", str(tree), "commit", "--allow-empty", "-m", "feature tip")
            tip = git("rev-parse", "feature/topic")
            git("commit", "--allow-empty", "-m", "different squash commit")
            git("update-ref", "refs/remotes/origin/main", "HEAD")

            scripts = project / "scripts"
            scripts.mkdir()
            driver = scripts / "git-safe.ps1"
            shutil.copyfile(SCRIPT.with_name("git-safe.ps1"), driver)
            # Exercise the actual audit and PowerShell action. Only the GitHub REST reply is supplied by the fixture.
            (scripts / SCRIPT.name).write_text(
                "import runpy\n"
                f"ns = runpy.run_path({str(SCRIPT)!r})\n"
                "def response(self, endpoint, *args):\n"
                "    if endpoint == 'repos/test/project':\n"
                "        return {'full_name': 'test/project', 'default_branch': 'main'}\n"
                "    assert endpoint == 'repos/test/project/pulls' and 'head=test:feature/topic' in args\n"
                f"    head = dict(repo=dict(full_name='test/project'), ref='feature/topic', sha={tip!r})\n"
                "    base = dict(repo=dict(full_name='test/project'), ref='main')\n"
                "    return [[dict(number=7, state='closed', merged_at='2026-12-06T00:00:00Z', head=head, base=base)]]\n"
                "ns['PullRequests'].api = response\n"
                "raise SystemExit(ns['main']())\n", encoding="utf-8",
            )

            env = retirement_env(scripts)

            def retire(path, caller=project):
                return subprocess.run(
                    [PWSH, "-NoProfile", "-NonInteractive", "-File", str(driver), "retire-worktree",
                     "feature/topic", tip, "7", *(["-WorktreePath", str(path)] if path else [])], cwd=caller, env=env,
                    # Replace undecodable bytes: a localized Windows host can print errors in its ANSI code page.
                    text=True, capture_output=True, encoding="utf-8", errors="replace", timeout=60,
                )

            def expect_refusal(path, reason, caller=project):
                result = retire(path, caller)
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn(reason, result.stdout + result.stderr)
                self.assertTrue(tree.is_dir())
                self.assertEqual(git("rev-parse", "feature/topic"), tip)

            git("worktree", "lock", str(tree))
            expect_refusal(tree, "locked or prunable")
            git("worktree", "unlock", str(tree))
            expect_refusal(tree.parent / "different", "path differs")
            expect_refusal(tree, "Leave the released worktree", caller=tree)
            if os.name == "nt":
                alias = tree.with_name(tree.name.upper()).as_posix()
            else:
                alias = root / "alias"
                alias.symlink_to(tree, target_is_directory=True)
            expect_refusal(tree, "Leave the released worktree", caller=alias)

            staged_proof = tree / "draft.md"
            staged_proof.write_text("still working\n")
            expect_refusal(tree, "contains changes or ignored content")
            self.assertTrue(staged_proof.is_file())
            staged_proof.unlink()
            hidden = library / "draft.md"  # Git status does not report a file here.
            hidden.write_text("still working\n")
            expect_refusal(tree, "contains changes or ignored content")
            self.assertTrue(hidden.is_file())
            hidden.unlink()
            # A link on the way there is refused before the audit looks behind it.
            elsewhere = root / "elsewhere"
            (elsewhere / "library").mkdir(parents=True)
            kept = elsewhere / "library" / "keep.md"
            kept.write_text("not part of the worktree\n")
            for link, target in ((library, elsewhere / "library"), (library.parent, elsewhere)):
                link.rmdir()
                if os.name == "nt":
                    import _winapi
                    _winapi.CreateJunction(str(target), str(link))
                else:
                    link.symlink_to(target, target_is_directory=True)
                expect_refusal(tree, "linked or reparse path")
                self.assertTrue(kept.is_file())
                link.rmdir() if os.name == "nt" else link.unlink()
            library.mkdir(parents=True)
            ignored = tree / ".private-result"
            ignored.mkdir()
            (ignored / "receipt.md").write_text("retain this\n")
            expect_refusal(tree, "contains changes or ignored content")
            (ignored / "receipt.md").unlink()
            ignored.rmdir()

            alternate = tree.with_name(tree.name.upper()).as_posix()
            if os.name != "nt":
                expect_refusal(alternate, "path differs")
            # A fresh check after worktree removal must still be able to prevent branch deletion.
            audit_file = scripts / SCRIPT.name
            original = audit_file.read_text(encoding="utf-8")
            audit_file.write_text(
                "import sys\nif '--released-path' not in sys.argv: raise SystemExit(29)\n" + original,
                encoding="utf-8",
            )
            stopped = retire(alternate if os.name == "nt" else tree)
            self.assertNotEqual(stopped.returncode, 0)
            self.assertIn("before branch deletion", stopped.stderr)
            self.assertIn("exit 29", stopped.stderr)
            self.assertFalse(tree.exists())
            self.assertEqual(git("rev-parse", "feature/topic"), tip)
            audit_file.write_text(original, encoding="utf-8")
            git("worktree", "add", str(tree), "feature/topic")
            git("config", "branch.feature/topic.description", "note")
            deleted = retire(alternate if os.name == "nt" else tree)
            self.assertEqual(deleted.returncode, 0, deleted.stdout + deleted.stderr)
            self.assertFalse(tree.exists())
            self.assertEqual(proof.read_text(), "outside the worktree\n")
            self.assertEqual(git("branch", "--list", "feature/topic"), "")
            self.assertEqual(git("branch", "--show-current"), "main")
            self.assertNotIn("branch.feature/topic.", git("config", "--list"))
            with self.subTest("a worktree is rebasing the branch"):
                git("worktree", "add", "-b", "feature/topic", str(tree), tip)
                with self.assertRaises(subprocess.CalledProcessError):  # stops at the failing command, HEAD detached
                    git("-C", str(tree), "rebase", "--exec", "false", "HEAD~1")
                kept = retire(None)
                self.assertNotEqual(kept.returncode, 0, kept.stdout + kept.stderr)
                self.assertIn("used by worktree", kept.stdout + kept.stderr)
                self.assertEqual(git("rev-parse", "feature/topic"), tip)
                git("worktree", "remove", "--force", str(tree))
            with self.subTest("a commit that arrives after the last check"):
                git("branch", "-f", "feature/topic", tip)
                late = git("commit-tree", "-p", tip, "-m", "late", f"{tip}^{{tree}}")
                # A git first on PATH adds the commit right before the deletion, then runs the real git.
                real = shutil.which("git")
                move = f'"{real}" -C "{project}" update-ref refs/heads/feature/topic {late}'
                steps = "branch -D", "update-ref --no-deref -d"
                fake = root / "bin" / ("git.cmd" if os.name == "nt" else "git")
                fake.parent.mkdir()
                if os.name == "nt":
                    find = " ".join(f'/C:"{step}"' for step in steps)
                    fake.write_text(f'@echo off\necho %* | findstr {find} >nul && {move}\n"{real}" %*\n')
                else:
                    find = "|".join(f'*"{step}"*' for step in steps)
                    fake.write_text(f'#!/bin/sh\ncase "$*" in {find}) {move} ;; esac\nexec "{real}" "$@"\n')
                    fake.chmod(0o755)
                env["PATH"] = str(fake.parent) + os.pathsep + env["PATH"]
                raced = retire(None)
                output = raced.stdout + raced.stderr
                self.assertEqual(git("for-each-ref", "--format=%(objectname)", "refs/heads/feature/topic"), late, output)
                self.assertNotEqual(raced.returncode, 0, output)
            with self.subTest("tracked directory symlink"):
                # Report the gap instead of passing silently: the link part proves Git's removal does not follow it.
                if not linked:
                    self.skipTest("Windows symlink creation needs Developer Mode or symlink privilege")


if __name__ == "__main__":
    unittest.main()
