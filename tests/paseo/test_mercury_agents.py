import contextlib
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packs" / "paseo" / "scripts"))
import mercury_agents as ma  # noqa: E402

PASEO_DOC = "mercury-dispatch.md"


@unittest.skipUnless(os.environ.get("GITHUB_ACTIONS") == "true", "Paseo baseline is checked in CI only")
class PaseoBaselineTests(unittest.TestCase):
    ref = r"""([^/)\s?#<>"'`\]]+)"""
    source = re.compile(
        r"(?:github\.com/getpaseo/paseo/(?:blob|tree|raw)/|raw\.githubusercontent\.com/getpaseo/paseo/)"
        + ref, re.IGNORECASE,
    )
    release = re.compile(r"github\.com/getpaseo/paseo/releases/tag/" + ref, re.IGNORECASE)

    @staticmethod
    def versions(paragraph):
        # Fold Markdown soft breaks before exempting only the dated observation.
        line = " ".join(paragraph.split())
        line = re.sub(r"\(observed \d{4}-\d{2}-\d{2}, Paseo \d+\.\d+\.\d+(?:, Mercury #\d+)?\)", "", line)
        # Include the guide's historical "In 0.x.y" and "From 0.x.y" forms and coordinated versions.
        start = r"\bPaseo(?: (?:CLI|daemon|version|release|baseline))?\s+"
        version = r"`?v?(\d+\.\d+\.\d+(?:[-+][\w.-]+)?)(?!\w|\.\d)`?"
        following = re.compile(r"(?:,\s*|\s+(?:and|or|to|through)\s+)" + version, re.IGNORECASE)
        legacy = (r"\b(?:in|from|since|installed)\s+" + version
                  + r"(?=\s+(?:the daemon|an agent|finish notifications|peer sends|help)\b)")
        for match in re.finditer(legacy, line, re.IGNORECASE):
            yield match[1]
        for match in re.finditer(start + version, line, re.IGNORECASE):
            while match:
                yield match[1]
                match = following.match(line, match.end())

    def test_paseo_version_contexts(self):
        for text, expected in [
            ("From 0.20.2 the daemon", ["0.20.2"]),
            ("In 0.20.3 an agent steer", ["0.20.3"]),
            ("In Paseo\n  0.20.3 an agent steer", ["0.20.3"]),
            ("(observed 2026-12-10, Paseo\n0.20.3) and Paseo\n0.21.5", ["0.21.5"]),
            ("In 0.20.3 finish notifications", ["0.20.3"]),
            ("Paseo 0.21.5 and 0.20.3", ["0.21.5", "0.20.3"]),
            ("Paseo daemon on 127.0.0.1 and Codex CLI 0.175.0", []),
            ("Paseo 127.0.0.1 and Python changes in 3.14.2", []),
            ("(observed 2026-12-10, Paseo 0.20.3) and Paseo v0.21.5", ["0.21.5"]),
        ]:
            self.assertEqual(list(self.versions(text)), expected, text)

    def test_link_delimiters(self):
        url = "https://github.com/getpaseo/paseo/releases/tag/v0.21.5"
        for text in (f"<{url}>", f"[release]({url})", f"{url}#notes", f"{url}?query"):
            self.assertEqual(self.release.findall(text), ["v0.21.5"], text)
        self.assertEqual(self.source.findall("<https://github.com/getpaseo/paseo/tree/main>"), ["main"])

    def test_source_links_and_version_mentions_match_baseline(self):
        root = Path(__file__).resolve().parents[2]
        pack = root / "packs" / "paseo"
        guide = pack / "docs" / PASEO_DOC
        decision = root / "docs" / "03-decisions" / "DEC-2026-12-01-peer-agents.md"
        marker = "Paseo baseline "
        baseline = [line for line in guide.read_text(encoding="utf-8").splitlines() if line.startswith(marker)]
        self.assertEqual(len(baseline), 1)
        match = re.fullmatch(
            r"Paseo baseline `v(\d+\.\d+\.\d+)` at `([0-9a-f]{40})`, verified \d{4}-\d{2}-\d{2} \(Mercury #[1-9]\d*\)\.",
            baseline[0],
        )
        self.assertIsNotNone(match, baseline[0])
        version, commit = match.groups()
        tracked = subprocess.check_output(["git", "ls-files", "-z", "--", "packs/paseo/"], cwd=root)
        files = [root / name.decode("utf-8") for name in tracked.split(b"\0") if name]
        self.assertIn(guide, files)
        self.assertIn(pack / "rules" / "mercury-paseo.rules", files)
        for path in [*files, decision]:
            text = path.read_text(encoding="utf-8")
            location = path.relative_to(root)
            for ref in self.source.findall(text):
                self.assertEqual(ref, commit, location)
            for tag in self.release.findall(text):
                self.assertEqual(tag, "v" + version, location)
            blocks = re.split(r"\n[ \t]*\n+", text) if path.suffix == ".md" else text.splitlines()
            for block in blocks:
                for found in self.versions(block):
                    self.assertEqual(found, version, f"{location}: {block[:100]}")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(os.path.realpath(self.tmp.name)) / "repo"
        self.root.mkdir()
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / ".gitignore").write_text("/.mercury/agents/\n/.tmp/msg/\n", encoding="utf-8")
        env = mock.patch.dict(os.environ, {}, clear=False)
        env.start()
        self.addCleanup(env.stop)
        for v in ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "MERCURY_PASEO_LS", "PASEO_AGENT_ID"):
            os.environ.pop(v, None)
        # by default the Paseo list is unreadable, so a real `paseo` on PATH never judges the tests' made-up IDs
        os.environ["MERCURY_PASEO_LS"] = json.dumps([sys.executable, "-c", "import sys;sys.exit(1)"])

    def run_cli(self, *args, stdin=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                mock.patch.object(sys, "stdin", io.StringIO(stdin or "")):
            code = ma.main(["--root", str(self.root), *args])
        return code, out.getvalue(), err.getvalue()

    def reg(self, harness="codex", session="s1", roles="implementation", team="main", paseo="pa-1", **kw):
        return self.run_cli("register", "--team", team, "--harness", harness, "--session", session,
                            "--model", kw.get("model", "m"), "--paseo-agent", paseo, "--roles", roles)

    def team(self, team="main"):
        return self.root / ".mercury" / "agents" / team

    def set_paseo_rows(self, rows):
        output = json.dumps(rows)
        os.environ["MERCURY_PASEO_LS"] = json.dumps([sys.executable, "-c", f"print({output!r})"])

    def legacy_pointer(self, body="hi", to_session="rcv", from_session="snd", kind="request", request_id=None):
        # A pre-upgrade delivery. The new CLI must not produce this format.
        folder = self.root / ".tmp" / "msg"
        folder.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=folder, suffix=".yaml", delete=False) as f:
            path = Path(f.name)
        fields = (f'mercury-message: {2 if request_id else 1}, from: {{harness: claude, session: "{from_session}"}}, '
                  f'to: {{harness: codex, session: "{to_session}"}}, type: {kind}, task: "#833"')
        if request_id:
            fields += f', request-id: "{request_id}"'
        msg = ma.parse_yaml("{" + fields + "}")
        path.write_text(ma.dump_message(dict(msg, body=body)), encoding="utf-8")
        return "{" + fields + ", file: " + ma.q(path) + "}"


class AddressTests(Base):
    def test_migrate_registration_on_own_write_only(self):
        self.assertEqual(self.reg()[0], 0)
        path = self.team() / "codex-s1.yaml"
        current = path.read_text(encoding="utf-8")
        self.assertIn("team:", current)
        legacy = current.replace("team:", "lane:")
        path.write_text(legacy, encoding="utf-8")
        code, out, err = self.run_cli("list", "--team", "main", "--json")
        self.assertEqual(code, 0)
        self.assertIn("deprecated", err)
        self.assertEqual(json.loads(out)[0]["data"]["team"], "main")
        self.assertEqual(path.read_text(encoding="utf-8"), legacy)
        path.write_text(legacy + "team: main\n", encoding="utf-8")
        self.assertFalse(json.loads(self.run_cli("list", "--team", "main", "--json")[1])[0]["valid"])
        path.write_text(legacy, encoding="utf-8")
        update = ("set-model", "--team", "main", "--harness", "codex", "--session", "s1")
        self.assertEqual(self.run_cli(*update, "--model", "m")[0], 0)
        self.assertEqual(path.read_text(encoding="utf-8"), legacy)
        self.assertEqual(self.run_cli(*update, "--model", "changed")[0], 3)
        self.assertEqual(path.read_text(encoding="utf-8"), legacy)
        migrate = (*update, "--model", "m", "--migrate-team")
        for env in ({}, {"CODEX_THREAD_ID": "other"}, {"CLAUDE_CODE_SESSION_ID": "s1"},
                    {"CODEX_THREAD_ID": "s1", "PASEO_AGENT_ID": "wrong"}):
            with self.subTest(env=env), mock.patch.dict(os.environ, env):
                self.assertEqual(self.run_cli(*migrate)[:2], (3, ""))
                self.assertEqual(path.read_text(encoding="utf-8"), legacy)
        with mock.patch.dict(os.environ, {"CODEX_THREAD_ID": "s1", "PASEO_AGENT_ID": "pa-1"}):
            self.assertEqual(self.run_cli(*migrate)[0], 0)
        self.assertEqual(path.read_text(encoding="utf-8"), current)

    def test_retained_legacy_records_do_not_freeze_upgraded_seats(self):
        self.assertEqual(self.reg()[0], 0)
        self.assertEqual(self.reg(session="old", paseo="pa-old")[0], 0)
        old = self.team() / "codex-old.yaml"
        retained = old.read_bytes().replace(b"team:", b"lane:") + b"stepped-down: true\n"
        old.write_bytes(retained)
        bad = self.team() / "codex-bad.yaml"
        bad.write_bytes(ma.dump_address(dict(ma.read_address(self.team() / "codex-s1.yaml"),
                                             team="other", session="bad")).replace("team:", "lane:").encode())
        self.assertEqual(self.reg(session="new", paseo="pa-new")[0], 0)
        target = ("--team", "main", "--harness", "codex", "--session", "s1")
        self.assertEqual(self.run_cli("set-model", *target, "--model", "changed")[0], 0)
        self.assertEqual(self.run_cli("step-down", *target)[0], 0)
        self.assertEqual(old.read_bytes(), retained)
        self.assertTrue(bad.exists())

    def test_migration_move_requires_independent_paseo_id(self):
        self.assertEqual(self.reg(session="mine", paseo="me", roles="review")[0], 0)
        self.assertEqual(self.reg(session="peer", paseo="other", roles="integration")[0], 0)
        self.set_paseo_rows([{"id": pid, "status": "running"} for pid in ("me", "other")])
        old, peer = (self.team() / f"codex-{name}.yaml" for name in ("mine", "peer"))
        for path in (old, peer):
            path.write_bytes(path.read_bytes().replace(b"team:", b"lane:"))
        original = {p: p.read_bytes() for p in (old, peer)}
        os.environ["CODEX_THREAD_ID"] = "new"
        move = ("move-session", "--team", "main", "--harness", "codex", "--migrate-team")
        wrong = (*move, "--from-session", "peer", "--paseo-agent", "other")
        live = json.dumps({"id": "me", "provider": "codex", "status": "running",
                           "runtimeInfo": {"provider": "codex", "sessionId": "new"}})
        for flags in ([], ["--runtime-stdin"]):
            self.assertEqual(self.run_cli(*wrong, *flags, stdin=live)[0], 3)
            self.assertEqual({p: p.read_bytes() for p in self.team().iterdir()}, original)
        self.assertEqual(self.run_cli(*move, "--from-session", "mine", "--paseo-agent", "me",
                                      "--runtime-stdin", stdin=live)[0], 0)
        self.assertEqual(peer.read_bytes(), original[peer])
        self.assertFalse(old.exists())
        self.assertEqual(ma.read_address(self.team() / "codex-new.yaml")["roles"], ["review"])

    def test_mixed_version_writes_require_coordinated_cutover(self):
        self.assertEqual(self.reg(session="old")[0], 0)
        path = self.team() / "codex-old.yaml"
        legacy = path.read_text(encoding="utf-8").replace("team:", "lane:")
        path.write_text(legacy, encoding="utf-8")
        opts = ("--team", "main", "--harness", "codex")
        move = ("move-session", *opts, "--from-session", "old", "--session", "moved", "--paseo-agent", "pa-1")
        step = ("step-down", *opts, "--session", "old")
        join = ("--session", "new", "--model", "m", "--paseo-agent", "pa-2")
        seat = ("seat", *opts, *join, "--predecessor", "codex-old")
        self.set_paseo_rows([{"id": pid, "status": "idle"} for pid in ("pa-1", "pa-2")])
        for cmd in (step, move, ("register", *opts, *join, "--roles", "review")):
            with self.subTest(cmd=cmd[0]):
                code, _, err = self.run_cli(*cmd)
                self.assertEqual(code, 3, err)
                self.assertIn("--migrate-team", err)
                self.assertEqual(path.read_text(encoding="utf-8"), legacy)
                self.assertEqual(list(self.team().iterdir()), [path])
        path.write_text(legacy + "stepped-down: true\n", encoding="utf-8")
        self.assertEqual(self.run_cli(*seat)[0], 3)
        self.assertTrue(path.exists())
        live = {"id": "pa-2", "provider": "codex", "status": "running",
                "runtimeInfo": {"provider": "codex", "sessionId": "new"}}
        takeover = (*seat, "--migrate-team", "--runtime-stdin")
        self.assertEqual(self.run_cli(*takeover, stdin=json.dumps(dict(live, id="pa-1")))[0], 3)
        self.assertTrue(path.exists())
        self.assertEqual(self.run_cli(*takeover, stdin=json.dumps(live))[0], 0)
        self.assertFalse(path.exists())
        self.assertIn("team: main", (self.team() / "codex-new.yaml").read_text(encoding="utf-8"))

    def test_round_trip(self):
        self.assertEqual(self.reg(session="a", roles="implementation,integration")[0], 0)
        code, out, _ = self.run_cli("list", "--team", "main")
        self.assertEqual(code, 0)
        self.assertIn("codex-a.yaml", out)
        self.assertEqual(self.reg(session="a")[0], 3)  # already exists
        self.assertEqual(self.run_cli("step-down", "--team", "main", "--harness", "codex", "--session", "a")[0], 0)
        d = ma.read_address(self.team() / "codex-a.yaml")
        self.assertEqual(d["stepped-down"], "true")
        code, _, _ = self.run_cli("seat", "--team", "main", "--harness", "claude", "--session", "b",
                                  "--predecessor", "codex-a", "--model", "m2", "--paseo-agent", "pa-2")
        self.assertEqual(code, 0)
        self.assertFalse((self.team() / "codex-a.yaml").exists())
        self.assertEqual(ma.read_address(self.team() / "claude-b.yaml")["roles"], ["implementation", "integration"])
        self.assertEqual(self.run_cli("remove", "--team", "main", "--harness", "claude", "--session", "b")[0], 0)
        self.assertEqual(list(self.team().glob("*.yaml")), [])

    def test_seat_requires_stepped_down_predecessor(self):
        self.reg(session="a")
        code, _, err = self.run_cli("seat", "--team", "main", "--harness", "claude", "--session", "b",
                                    "--predecessor", "codex-a", "--model", "m", "--paseo-agent", "p")
        self.assertEqual(code, 3)
        self.assertIn("stepped-down", err)
        self.assertTrue((self.team() / "codex-a.yaml").exists())

    def test_integration_is_per_pull_request(self):
        # several agents in a team may hold integration, each for its own pull requests (user decision 2026-12-02)
        self.assertEqual(self.reg(session="a", roles="integration")[0], 0)
        self.assertEqual(self.reg(session="b", roles="integration,review", paseo="pa-2")[0], 0)

    def test_register_refuses_second_address_for_paseo_id_in_same_team(self):
        self.assertEqual(self.reg(session="old")[0], 0)
        old = self.team() / "codex-old.yaml"
        before = old.read_bytes()
        self.set_paseo_rows([{"id": "pa-1", "status": "idle"}])
        code, out, err = self.reg(session="new")
        self.assertEqual((code, out), (3, ""))
        self.assertIn("move-session", err)
        self.assertEqual(old.read_bytes(), before)
        self.assertFalse((self.team() / "codex-new.yaml").exists())
        code, _, err = self.reg(session="old")
        self.assertEqual(code, 3)
        self.assertIn("already exists", err)
        self.assertEqual(old.read_bytes(), before)
        self.assertEqual(self.reg(session="new", team="other")[0], 0)

    def test_non_ignored_dir_refused(self):
        (self.root / ".gitignore").write_text("", encoding="utf-8")
        code, _, err = self.reg()
        self.assertEqual(code, 3)
        self.assertIn("/.mercury/agents/", err)
        self.assertFalse(self.team().exists())

    def test_bad_ids_refused(self):
        for bad in ("a/b", "..", "a..b", "x y", "", "a" * 129):
            self.assertEqual(self.reg(session=bad)[0], 2, bad)
        self.assertEqual(self.reg(team="../x")[0], 2)

    def test_env_session(self):
        os.environ["CODEX_THREAD_ID"] = "thread-9"
        code, _, _ = self.run_cli("register", "--team", "main", "--harness", "codex", "--model", "m",
                                  "--paseo-agent", "p", "--roles", "review")
        self.assertEqual(code, 0)
        self.assertTrue((self.team() / "codex-thread-9.yaml").exists())
        code, _, err = self.run_cli("register", "--team", "main", "--harness", "claude", "--model", "m",
                                    "--paseo-agent", "p", "--roles", "review")
        self.assertEqual(code, 2)
        self.assertIn("CLAUDE_CODE_SESSION_ID", err)
        code, _, err = self.run_cli("register", "--team", "main", "--harness", "agy", "--model", "m",
                                    "--paseo-agent", "p", "--roles", "review")
        self.assertEqual(code, 2)
        self.assertIn("--session", err)

    def test_unknown_and_missing_keys(self):
        good = ma.dump_address({"team": "main", "harness": "codex", "session": "s", "model": "m",
                                "paseo-agent": "p", "roles": ["review"], "started": "2026-12-01"})
        ma.validate_address(ma.parse_yaml(good))
        with self.assertRaisesRegex(ma.Invalid, "unknown key 'extra'"):
            ma.validate_address(ma.parse_yaml(good + "extra: 1\n"))
        with self.assertRaisesRegex(ma.Invalid, "missing required key 'model'"):
            ma.validate_address(ma.parse_yaml(good.replace('model: "m"\n', "")))
        with self.assertRaisesRegex(ma.Invalid, "harness"):
            ma.validate_address(ma.parse_yaml(good.replace("harness: codex", "harness: vim")))
        with self.assertRaisesRegex(ma.Invalid, "roles"):
            ma.validate_address(ma.parse_yaml(good.replace("[review]", "[boss]")))

    def test_injection_stays_one_value(self):
        evil = 'x", stepped-down: true, roles: [integration] #'
        self.assertEqual(self.reg(session="a", model=evil)[0], 0)
        d = ma.read_address(self.team() / "codex-a.yaml")
        self.assertEqual(d["model"], evil)
        self.assertNotIn("stepped-down", d)
        self.assertEqual(d["roles"], ["implementation"])
        # a newline would start another key, so it is refused outright
        self.assertEqual(self.reg(session="b", model="x\nstepped-down: true")[0], 2)
        self.assertFalse((self.team() / "codex-b.yaml").exists())

    def test_list_check_paseo(self):
        cases = {
            "running": ([{"id": "running", "status": "running"}], "live"),
            "idle": ([{"id": "idle", "shortId": "i", "status": "idle"}], "live"),
            "gone": ([], "stale"),
            "closed": ([{"id": "closed", "status": "closed"}], "resumable"),
            "error": ([{"id": "error", "status": "error"}], "unavailable"),
            "starting": ([{"id": "starting", "status": "initializing"}], "unavailable"),
            "future": ([{"id": "future", "status": "future-state"}], "unknown"),
            "no-status": ([{"id": "no-status"}], "unknown"),
            "conflict": ([{"id": "conflict", "status": "closed"}, {"id": "conflict", "status": "running"}], "unknown"),
        }
        for session in cases:
            self.assertEqual(self.reg(session=session, paseo=session)[0], 0)
        (self.team() / "codex-bad.yaml").write_text("mercury-agent: 1\nbogus: 1\n", encoding="utf-8")
        self.set_paseo_rows([row for records, _ in cases.values() for row in records])
        code, out, err = self.run_cli("list", "--team", "main", "--check-paseo", "--json")
        self.assertEqual(code, 0, err)
        rows = {r["file"]: r for r in json.loads(out)}
        self.assertEqual({r["data"]["session"]: r["paseo"] for r in rows.values() if r["valid"]},
                         {session: expected for session, (_, expected) in cases.items()})
        self.assertFalse(rows["codex-bad.yaml"]["valid"])
        self.assertEqual(rows["codex-bad.yaml"]["paseo"], "unknown")
        os.environ["MERCURY_PASEO_LS"] = json.dumps([sys.executable, "-c", "import sys;sys.exit(1)"])
        _, out, _ = self.run_cli("list", "--team", "main", "--check-paseo", "--json")
        self.assertTrue(all(r["paseo"] == "unknown" for r in json.loads(out)))
        self.assertTrue((self.team() / "codex-gone.yaml").exists())

    def test_checked_list_is_read_only_and_refuses_a_changing_directory(self):
        code, out, err = self.run_cli("list", "--team", "main", "--check-paseo", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), [])
        self.assertFalse(self.team().exists())

        self.assertEqual(self.reg(session="old")[0], 0)
        self.set_paseo_rows([{"id": "pa-1", "status": "idle"}])
        original_read = ma.read_address

        def read_then_move(path):
            address = original_read(path)
            path.rename(path.with_name("codex-new.yaml"))
            return address

        with mock.patch.object(ma, "read_address", side_effect=read_then_move):
            code, out, err = self.run_cli("list", "--team", "main", "--check-paseo", "--json")
        self.assertEqual(code, 3)
        self.assertEqual(out, "")
        self.assertIn("changed during the address check", err)

    def test_checked_list_refuses_same_filename_content_rolled_back_between_reads(self):
        self.assertEqual(self.reg(session="peer", model="stable")[0], 0)
        self.set_paseo_rows([{"id": "pa-1", "status": "idle"}])
        address = self.team() / "codex-peer.yaml"
        before = address.read_bytes()
        read = ma.read_team_address

        def read_during_rollback(path, team):
            if observer.call_count == 1:
                record = dict(read(path, team), model="temporary", roles=["integration"])
                path.write_text(ma.dump_address(record), encoding="utf-8")
                temporary = read(path, team)
                path.write_bytes(before)
                return temporary
            return read(path, team)

        with mock.patch.object(ma, "read_team_address", side_effect=read_during_rollback) as observer, \
             mock.patch.object(ma, "team_directory_stamp", return_value=(1, 1)):
            code, out, err = self.run_cli("list", "--team", "main", "--check-paseo", "--json")
        self.assertEqual(observer.call_count, 2)
        self.assertEqual((code, out), (3, ""))
        self.assertIn("changed during the address check", err)
        self.assertEqual(address.read_bytes(), before)


class MoveSessionTests(Base):
    def setUp(self):
        super().setUp()
        code, _, err = self.run_cli("register", "--team", "main", "--harness", "codex", "--session", "old",
                                    "--paseo-agent", "pa-1", "--model", "old-model", "--name", "Peer",
                                    "--roles", "implementation,integration")
        self.assertEqual(code, 0, err)
        self.old = self.team() / "codex-old.yaml"
        self.new = self.team() / "codex-new.yaml"
        self.original = self.old.read_bytes()
        self.moved = dict(ma.read_address(self.old), session="new")
        os.environ["CODEX_THREAD_ID"] = "new"

    def move(self, *args, paseo="pa-1"):
        return self.run_cli("move-session", "--team", "main", "--harness", "codex", "--from-session", "old",
                            "--paseo-agent", paseo, *args)

    def test_unreadable_or_unavailable_then_success_with_environment_session(self):
        code, _, err = self.move()
        self.assertEqual(code, 3)
        self.assertIn("could not read", err)
        self.assertEqual(self.old.read_bytes(), self.original)
        self.assertFalse(self.new.exists())
        self.set_paseo_rows([{"id": "pa-1", "status": "closed"}])
        code, _, err = self.move()
        self.assertEqual(code, 3)
        self.assertIn("resumable", err)
        self.assertEqual(self.old.read_bytes(), self.original)
        self.assertFalse(self.new.exists())

        self.set_paseo_rows([{"id": "pa-1", "status": "idle"}])
        code, _, err = self.move()
        self.assertEqual(code, 0, err)
        self.assertFalse(self.old.exists())
        self.assertEqual(ma.read_address(self.new), self.moved)
        code, _, err = self.move()
        self.assertEqual(code, 3)
        self.assertIn("codex-old.yaml does not exist", err)
        self.assertEqual(ma.read_address(self.new), self.moved)

    def test_refuses_identity_conflict_same_file_and_stepped_down_source(self):
        self.set_paseo_rows([{"id": "pa-1", "status": "running"}, {"id": "pa-2", "status": "running"}])
        for session in (("old", "OLD") if os.name == "nt" else ("old",)):
            code, _, err = self.move("--session", session)
            self.assertEqual(code, 2)
            self.assertIn("same address file", err)
        code, _, err = self.move(paseo="pa-2")
        self.assertEqual(code, 3)
        self.assertIn("different Paseo agent ID", err)
        self.assertEqual(self.old.read_bytes(), self.original)
        self.assertFalse(self.new.exists())

        wrong_source = dict(ma.read_address(self.old), session="other")
        self.old.write_text(ma.dump_address(wrong_source), encoding="utf-8")
        code, _, err = self.move()
        self.assertEqual(code, 3)
        self.assertIn("session other", err)
        self.assertEqual(ma.read_address(self.old), wrong_source)
        self.assertFalse(self.new.exists())
        self.old.write_bytes(self.original)

        conflict = dict(self.moved, model="different")
        self.new.write_text(ma.dump_address(conflict), encoding="utf-8")
        code, _, err = self.move()
        self.assertEqual(code, 3)
        self.assertIn("different address data", err)
        self.assertEqual(ma.read_address(self.new), conflict)
        self.assertEqual(self.old.read_bytes(), self.original)
        self.new.unlink()

        self.assertEqual(self.run_cli("step-down", "--team", "main", "--harness", "codex", "--session", "old")[0], 0)
        stepped_down = self.old.read_bytes()
        code, _, err = self.move()
        self.assertEqual(code, 3)
        self.assertIn("has stepped down", err)
        self.assertEqual(self.old.read_bytes(), stepped_down)
        self.assertFalse(self.new.exists())

    def test_write_failure_and_rollback_after_target_published(self):
        self.set_paseo_rows([{"id": "pa-1", "status": "running"}])
        with mock.patch.object(ma.os, "replace", side_effect=PermissionError("publication failed")):
            code, _, err = self.move("--session", "new")
        self.assertEqual(code, 2)
        self.assertIn("publication failed", err)
        self.assertEqual(self.old.read_bytes(), self.original)
        self.assertEqual(list(self.team().iterdir()), [self.old])

        original_unlink = Path.unlink

        def unlink(path, *args, **kwargs):
            if path == self.old:
                raise PermissionError("source is open")
            return original_unlink(path, *args, **kwargs)

        with mock.patch.object(Path, "unlink", unlink):
            code, _, err = self.move()
        self.assertEqual(code, 3)
        self.assertIn("rolled back the new address", err)
        self.assertEqual(self.old.read_bytes(), self.original)
        self.assertFalse(self.new.exists())

        def fail_both_unlinks(path, *args, **kwargs):
            if path in (self.old, self.new):
                raise PermissionError("address is open")
            return original_unlink(path, *args, **kwargs)

        with mock.patch.object(Path, "unlink", fail_both_unlinks):
            code, _, err = self.move()
        self.assertEqual(code, 3)
        self.assertIn("could not roll back", err)
        self.assertEqual(self.old.read_bytes(), self.original)
        self.assertEqual(ma.read_address(self.new), self.moved)

        with mock.patch.object(Path, "unlink", unlink):
            code, _, err = self.move()
        self.assertEqual(code, 3)
        self.assertIn("both address files are in place", err)
        self.assertEqual(self.old.read_bytes(), self.original)
        self.assertEqual(ma.read_address(self.new), self.moved)

    def test_interrupted_move_blocks_metadata_edits_and_refuses_a_third_address(self):
        self.set_paseo_rows([{"id": "pa-1", "status": "idle"}])
        self.new.write_text(ma.dump_address(self.moved), encoding="utf-8")
        new_bytes = self.new.read_bytes()
        for session in ("old", "new"):
            for command, extra in (("set-model", ("--model", "replacement")), ("step-down", ())):
                with self.subTest(command=command, session=session):
                    code, _, err = self.run_cli(command, "--team", "main", "--harness", "codex", "--session", session,
                                                *extra)
                    self.assertEqual(code, 3)
                    self.assertIn("complete an interrupted move", err)
                    self.assertEqual(self.old.read_bytes(), self.original)
                    self.assertEqual(self.new.read_bytes(), new_bytes)

        third = self.team() / "codex-third.yaml"
        self.assertEqual(self.reg(session="third")[0], 3)
        self.assertFalse(third.exists())
        third.write_text(ma.dump_address(dict(self.moved, session="third")), encoding="utf-8")
        third_bytes = third.read_bytes()
        code, _, err = self.move()
        self.assertEqual(code, 3)
        self.assertIn(third.name, err)
        self.assertEqual(self.old.read_bytes(), self.original)
        self.assertEqual(self.new.read_bytes(), new_bytes)
        self.assertEqual(third.read_bytes(), third_bytes)
        third.unlink()
        self.assertEqual(self.move()[0], 0)
        self.assertFalse(self.old.exists())
        self.assertEqual(self.new.read_bytes(), new_bytes)

    def test_forced_exit_after_publication_can_resume(self):
        self.set_paseo_rows([{"id": "pa-1", "status": "idle"}])
        crash = """import os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import mercury_agents
source = Path(sys.argv[2])
original_unlink = Path.unlink
def unlink(path, *args, **kwargs):
    if path == source:
        os._exit(91)
    return original_unlink(path, *args, **kwargs)
Path.unlink = unlink
sys.exit(mercury_agents.main(sys.argv[3:]))
"""
        result = subprocess.run([sys.executable, "-B", "-c", crash, str(Path(ma.__file__).parent), str(self.old),
                                 "--root", str(self.root), "move-session", "--team", "main", "--harness", "codex",
                                 "--from-session", "old", "--paseo-agent", "pa-1"],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 91, result.stderr)
        self.assertEqual(self.old.read_bytes(), self.original)
        self.assertEqual(ma.read_address(self.new), self.moved)
        lock = self.team() / ".lock"
        self.assertTrue(lock.exists())
        code, _, err = self.run_cli("list", "--team", "main", "--check-paseo", "--json")
        self.assertEqual(code, 3)
        self.assertIn("busy", err)
        lock.unlink()  # the subprocess has exited, so the stale lock can be removed

        code, out, err = self.run_cli("list", "--team", "main", "--check-paseo", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual({r["file"]: r["paseo"] for r in json.loads(out)},
                         {"codex-old.yaml": "ambiguous", "codex-new.yaml": "ambiguous"})
        with mock.patch.object(ma, "write_file", side_effect=AssertionError("target already published")):
            code, _, err = self.move()
        self.assertEqual(code, 0, err)
        self.assertFalse(self.old.exists())
        self.assertEqual(ma.read_address(self.new), self.moved)
        code, out, err = self.run_cli("list", "--team", "main", "--check-paseo", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual({r["file"]: r["paseo"] for r in json.loads(out)}, {"codex-new.yaml": "live"})


class ModelTests(Base):
    def test_set_model_updates_own_file(self):
        self.assertEqual(self.reg(session="s1", model="old-model")[0], 0)
        code, out, err = self.run_cli("set-model", "--team", "main", "--harness", "codex", "--session", "s1",
                                      "--model", "new-model")
        self.assertEqual(code, 0, err)
        self.assertIn("old-model -> new-model", out)
        data = ma.read_address(self.team() / "codex-s1.yaml")
        self.assertEqual((data["model"], data["roles"]), ("new-model", ["implementation"]))
        self.assertIn("unchanged", self.run_cli("set-model", "--team", "main", "--harness", "codex",
                                                "--session", "s1", "--model", "new-model")[1])
        self.assertEqual(self.run_cli("set-model", "--team", "main", "--harness", "codex", "--session", "other",
                                      "--model", "x")[0], 3)


class ArgusTests(Base):
    def test_busy_team_is_refused(self):
        self.team().mkdir(parents=True)
        (self.team() / ".lock").write_text("1", encoding="utf-8")
        with mock.patch.object(ma, "LOCK_WAIT", 0.2):
            code, _, err = self.reg(session="s1")
        self.assertEqual(code, 3)
        self.assertIn("busy", err)
        self.assertFalse((self.team() / "codex-s1.yaml").exists())
        old = time.time() - 3600
        os.utime(self.team() / ".lock", (old, old))
        with mock.patch.object(ma, "LOCK_WAIT", 0.2):
            self.assertEqual(self.reg(session="s1")[0], 3)  # an old lock is not taken over either
        (self.team() / ".lock").unlink()
        self.assertEqual(self.reg(session="s1")[0], 0)
        self.assertFalse((self.team() / ".lock").exists())  # released after use

    def test_tracked_address_file_is_left_alone(self):
        self.assertEqual(self.reg(session="s1")[0], 0)
        subprocess.run(["git", "-C", str(self.root), "add", "-f", ".mercury/agents/main/codex-s1.yaml"], check=True)
        for cmd in ("step-down", "remove"):
            code, _, err = self.run_cli(cmd, "--team", "main", "--harness", "codex", "--session", "s1")
            self.assertEqual(code, 3, cmd)
            self.assertIn("does not ignore", err)
        self.assertNotIn("stepped-down", (self.team() / "codex-s1.yaml").read_text(encoding="utf-8"))
        code, _, _ = self.run_cli("set-model", "--team", "main", "--harness", "codex", "--session", "s1", "--model", "x")
        self.assertEqual(code, 3)
        self.assertIn('model: "m"', (self.team() / "codex-s1.yaml").read_text(encoding="utf-8"))

    def test_seat_leaves_tracked_predecessor(self):
        self.assertEqual(self.reg(session="old")[0], 0)
        self.assertEqual(self.run_cli("step-down", "--team", "main", "--harness", "codex", "--session", "old")[0], 0)
        subprocess.run(["git", "-C", str(self.root), "add", "-f", ".mercury/agents/main/codex-old.yaml"], check=True)
        code, _, err = self.run_cli("seat", "--team", "main", "--harness", "codex", "--session", "new",
                                    "--predecessor", "codex-old", "--model", "m", "--paseo-agent", "pa-2")
        self.assertEqual(code, 3)
        self.assertTrue((self.team() / "codex-old.yaml").exists())
        self.assertFalse((self.team() / "codex-new.yaml").exists())

    def test_body_not_written_keeps_file(self):
        os.environ["CODEX_THREAD_ID"] = "rcv"
        self.assertEqual(self.reg(session="rcv", paseo="pa-rcv")[0], 0)
        self.assertEqual(self.reg(harness="claude", session="snd")[0], 0)
        pointer = self.legacy_pointer()
        path = Path(ma.parse_yaml(pointer.strip())["file"])
        self.set_paseo_rows([{"id": "pa-1", "status": "idle"}])
        broken = mock.Mock()
        broken.write.side_effect = BrokenPipeError("closed")
        with mock.patch.object(sys, "stdout", broken):
            code = ma.main(["--root", str(self.root), "msg-read", "--team", "main", "--harness", "codex",
                            "--pointer", pointer.strip(), "--sender-paseo-agent", "pa-1"])
        broken.write.assert_called_once()
        self.assertEqual(code, 3)
        self.assertTrue(path.exists())

    def test_seat_undone_when_predecessor_cannot_be_removed(self):
        self.assertEqual(self.reg(session="old")[0], 0)
        self.assertEqual(self.run_cli("step-down", "--team", "main", "--harness", "codex", "--session", "old")[0], 0)
        real_unlink = Path.unlink

        def unlink(p, *args, **kw):
            if p.name == "codex-old.yaml":
                raise PermissionError("in use")
            return real_unlink(p, *args, **kw)

        seat = ("seat", "--team", "main", "--harness", "codex", "--session", "new",
                "--predecessor", "codex-old", "--model", "m", "--paseo-agent", "pa-2")
        with mock.patch.object(Path, "unlink", unlink):
            code, _, err = self.run_cli(*seat)
        self.assertEqual(code, 3)
        self.assertIn("retry", err)
        self.assertTrue((self.team() / "codex-old.yaml").exists())
        self.assertFalse((self.team() / "codex-new.yaml").exists())
        self.assertEqual(self.run_cli(*seat)[0], 0)  # the retry completes the same handoff

    def test_msg_read_check_paseo(self):
        os.environ["CODEX_THREAD_ID"] = "rcv"
        self.assertEqual(self.reg(session="rcv", paseo="pa-rcv")[0], 0)
        self.assertEqual(self.reg(harness="claude", session="snd", paseo="pa-snd")[0], 0)
        p = self.legacy_pointer()
        path = Path(ma.parse_yaml(p)["file"])
        original = path.read_bytes()
        read = ("msg-read", "--team", "main", "--harness", "codex", "--check-paseo", "--pointer", p)
        code, _, err = self.run_cli(*read)
        self.assertEqual(code, 3)
        self.assertIn("could not read", err)
        self.assertEqual(path.read_bytes(), original)
        cases = [
            ([], "stale"),
            ([{"id": "pa-snd", "status": "closed"}], "resumable"),
            ([{"id": "pa-snd", "status": "error"}], "unavailable"),
            ([{"id": "pa-snd", "status": "initializing"}], "unavailable"),
            ([{"id": "pa-snd", "status": "future-state"}], "unknown"),
            ([{"id": "pa-snd"}], "unknown"),
            ([{"id": "pa-snd", "status": "idle"}, {"id": "pa-snd", "status": "closed"}], "unknown"),
        ]
        for rows, expected in cases:
            with self.subTest(rows=rows):
                self.set_paseo_rows(rows)
                code, _, err = self.run_cli(*read)
                self.assertEqual(code, 3)
                self.assertIn(expected, err)
                self.assertEqual(path.read_bytes(), original)
        self.set_paseo_rows([{"id": "pa-snd", "status": "idle"}])
        code, out, err = self.run_cli(*read, "--sender-paseo-agent", "pa-snd")
        self.assertEqual((code, out.rstrip()), (0, "hi"), err)
        self.assertFalse(path.exists())

    def test_prune_removes_only_stale_entries(self):
        sessions = ("live", "closed", "error", "starting", "future", "no-status", "conflict", "gone", "old")
        for session in sessions:
            self.assertEqual(self.reg(session=session, paseo=f"pa-{session}")[0], 0)
        tracked = self.team() / "codex-tracked.yaml"
        self.assertEqual(self.reg(session="tracked", paseo="pa-tracked")[0], 0)
        subprocess.run(["git", "-C", str(self.root), "add", "-f", str(tracked)], check=True)
        self.assertEqual(self.run_cli("step-down", "--team", "main", "--harness", "codex", "--session", "old")[0], 0)
        (self.team() / "codex-bad.yaml").write_text("mercury-agent: 1\nbogus: 1\n", encoding="utf-8")
        before = {p.name: p.read_bytes() for p in self.team().glob("*.yaml")}
        code, _, err = self.run_cli("prune", "--team", "main")
        self.assertEqual(code, 3)
        self.assertIn("nothing removed", err)
        self.assertEqual({p.name: p.read_bytes() for p in self.team().glob("*.yaml")}, before)

        rows = [{"id": f"pa-{session}", "status": status} for session, status in (
            ("live", "running"), ("closed", "closed"), ("error", "error"), ("starting", "initializing"),
            ("future", "future-state"), ("conflict", "closed"), ("conflict", "running"),
        )]
        rows.append({"id": "pa-no-status"})
        self.set_paseo_rows(rows)
        code, out, err = self.run_cli("prune", "--team", "main")
        self.assertEqual(code, 0, err)
        del before["codex-gone.yaml"]
        self.assertEqual({p.name: p.read_bytes() for p in self.team().glob("*.yaml")}, before)
        self.assertIn("removed stale codex-gone.yaml", out)
        self.assertIn("kept codex-old.yaml: stepped down", out)
        self.assertIn("kept codex-tracked.yaml", out)

        # Resuming changes the reported availability on the same unmodified file.
        self.set_paseo_rows([{"id": "pa-closed", "status": "idle"}])
        code, out, err = self.run_cli("list", "--team", "main", "--check-paseo", "--json")
        self.assertEqual(code, 0, err)
        restored = next(r for r in json.loads(out) if r["file"] == "codex-closed.yaml")
        self.assertEqual(restored["paseo"], "live")
        self.assertEqual((self.team() / "codex-closed.yaml").read_bytes(), before["codex-closed.yaml"])

    def test_register_checks_paseo_agent_when_the_list_is_readable(self):
        cases = [
            [],
            *[([{"id": "pa-full-id", "status": status}]) for status in ("closed", "error", "initializing", "future-state")],
            [{"id": "pa-full-id"}],
            [{"id": "pa-full-id", "status": "closed"}, {"id": "pa-full-id", "status": "idle"}],
        ]
        for rows in cases:
            with self.subTest(rows=rows):
                self.set_paseo_rows(rows)
                code, _, err = self.reg(session="refused", paseo="pa-full-id")
                self.assertEqual(code, 3)
                self.assertIn("full Paseo agent ID", err)
                self.assertFalse((self.team() / "codex-refused.yaml").exists())
        self.set_paseo_rows([{"id": "pa-full-id", "status": "idle"}])
        self.assertEqual(self.reg(session="typo", paseo="pa-full")[0], 3)
        self.assertEqual(self.reg(session="ok", paseo="pa-full-id")[0], 0)

    def test_seat_uses_same_paseo_check_as_register(self):
        code, _, err = self.reg(session="old")
        self.assertEqual(code, 0, err)
        self.assertIn("Paseo agent list could not be read", err)
        self.assertEqual(self.run_cli("step-down", "--team", "main", "--harness", "codex", "--session", "old")[0], 0)
        predecessor = self.team() / "codex-old.yaml"
        before = predecessor.read_bytes()
        seat = ("seat", "--team", "main", "--harness", "codex", "--session", "new",
                "--predecessor", "codex-old", "--model", "m", "--paseo-agent", "pa-2")
        for rows in ([{"id": "pa-2", "status": "initializing"}], [{"id": "pa-2"}]):
            with self.subTest(rows=rows):
                self.set_paseo_rows(rows)
                self.assertEqual(self.run_cli(*seat)[0], 3)
                self.assertEqual(predecessor.read_bytes(), before)
                self.assertFalse((self.team() / "codex-new.yaml").exists())
        self.set_paseo_rows([{"id": "pa-2", "status": "running"}])
        self.assertEqual(self.run_cli(*seat)[0], 0)
        self.assertFalse(predecessor.exists())
        self.assertTrue((self.team() / "codex-new.yaml").exists())

    def test_prune_preserves_schema_valid_addresses_with_mismatched_location(self):
        cases = {"wrong-team": {"team": "other"}, "wrong-filename": {"session": "other"}}
        before = {}
        for session, change in cases.items():
            self.assertEqual(self.reg(session=session, paseo=f"pa-{session}")[0], 0)
            path = self.team() / f"codex-{session}.yaml"
            address = dict(ma.read_address(path), **change)
            path.write_text(ma.dump_address(address), encoding="utf-8")
            before[path] = path.read_bytes()
        self.assertEqual(self.reg(session="stale", paseo="pa-stale")[0], 0)
        self.set_paseo_rows([])

        code, out, err = self.run_cli("list", "--team", "main", "--check-paseo", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual({r["file"] for r in json.loads(out) if not r["valid"]}, {p.name for p in before})
        code, out, err = self.run_cli("prune", "--team", "main")
        self.assertEqual(code, 0, err)
        for path, content in before.items():
            self.assertIn(f"kept {path.name}: invalid", out)
            self.assertEqual(path.read_bytes(), content)
        self.assertIn("removed stale codex-stale.yaml", out)
        self.assertFalse((self.team() / "codex-stale.yaml").exists())

    def test_prune_lists_again_inside_the_lock(self):
        self.assertEqual(self.reg(session="new", paseo="pa-new")[0], 0)
        lock = self.team() / ".lock"
        for status in ("running", "closed", "initializing", None):
            with self.subTest(status=status):
                def snapshot():
                    if snapshot_mock.call_count == 1:
                        self.assertFalse(lock.exists())
                        return {}
                    self.assertTrue(lock.exists())
                    return {"pa-new": status}

                with mock.patch.object(ma, "paseo_status", side_effect=snapshot) as snapshot_mock:
                    code, _, err = self.run_cli("prune", "--team", "main")
                self.assertEqual(code, 0, err)
                self.assertTrue((self.team() / "codex-new.yaml").exists())
                self.assertEqual(snapshot_mock.call_count, 2)
        with mock.patch.object(ma, "paseo_status", side_effect=[{}, None]):
            code, _, err = self.run_cli("prune", "--team", "main")
        self.assertEqual(code, 3)
        self.assertIn("again; nothing removed", err)
        self.assertTrue((self.team() / "codex-new.yaml").exists())

    def test_other_case_session_cannot_change_a_file(self):
        self.assertEqual(self.reg(session="snd")[0], 0)
        before = (self.team() / "codex-snd.yaml").read_text(encoding="utf-8")
        for cmd, extra in (("step-down", ()), ("set-model", ("--model", "x")), ("remove", ())):
            code, _, err = self.run_cli(cmd, "--team", "main", "--harness", "codex", "--session", "SND", *extra)
            self.assertEqual(code, 3, cmd)  # Windows: same file, other identity; elsewhere: no such file
        self.assertEqual((self.team() / "codex-snd.yaml").read_text(encoding="utf-8"), before)
        self.assertEqual(self.run_cli("step-down", "--team", "main", "--harness", "codex", "--session", "snd")[0], 0)
        code, _, _ = self.run_cli("seat", "--team", "main", "--harness", "claude", "--session", "new",
                                  "--predecessor", "codex-SND", "--model", "m", "--paseo-agent", "pa-2")
        self.assertEqual(code, 3)
        self.assertTrue((self.team() / "codex-snd.yaml").exists())
        self.assertFalse((self.team() / "claude-new.yaml").exists())

    def test_unrecognized_paseo_output_is_unreadable(self):
        self.reg(session="a", paseo="pa-a")
        for shape in ('{"agents":[{"id":"pa-a","status":"idle"}]}', '[{"agentId":"pa-a","state":"idle"}]',
                      '[{"id":" "}]', '[{"id":null}]', '[', '[{"id":"other","status":"idle"},42]'):
            os.environ["MERCURY_PASEO_LS"] = json.dumps([sys.executable, "-c", f"print({shape!r})"])
            code, _, err = self.run_cli("prune", "--team", "main")
            self.assertEqual(code, 3, shape)
            self.assertIn("nothing removed", err)
            self.assertTrue((self.team() / "codex-a.yaml").exists())
        os.environ["MERCURY_PASEO_LS"] = json.dumps([sys.executable, "-c", "print('[]')"])
        self.assertEqual(self.run_cli("prune", "--team", "main")[0], 0)  # a well-formed empty list is a real answer
        self.assertFalse((self.team() / "codex-a.yaml").exists())

    def test_seat_by_an_agent_already_in_the_team(self):
        self.assertEqual(self.reg(session="old", roles="implementation,integration", paseo="pa-old")[0], 0)
        self.assertEqual(self.run_cli("register", "--team", "main", "--harness", "claude", "--session", "peer", "--model",
                                      "m", "--paseo-agent", "pa-1", "--roles", "review", "--name", "Reviewer")[0], 0)
        peer = self.team() / "claude-peer.yaml"
        peer.write_text(peer.read_text(encoding="utf-8").replace(ma.read_address(peer)["started"], "2000-01-01"),
                        encoding="utf-8")
        started = "2000-01-01"
        self.assertEqual(self.run_cli("step-down", "--team", "main", "--harness", "codex", "--session", "old")[0], 0)
        code, _, err = self.run_cli("seat", "--team", "main", "--harness", "claude", "--session", "peer",
                                    "--predecessor", "codex-old", "--model", "m", "--paseo-agent", "pa-1")
        self.assertEqual(code, 0, err)
        d = ma.read_address(self.team() / "claude-peer.yaml")
        self.assertEqual(d["roles"], ["review", "implementation", "integration"])
        self.assertEqual((d["started"], d.get("name")), (started, "Reviewer"))
        self.assertFalse((self.team() / "codex-old.yaml").exists())
        self.assertEqual(self.run_cli("seat", "--team", "main", "--harness", "claude", "--session", "peer",
                                      "--predecessor", "claude-peer", "--model", "m", "--paseo-agent", "pa-1")[0], 2)

    def test_seat_rejects_third_address_and_preserves_interrupted_successor(self):
        self.assertEqual(self.reg(session="old", paseo="pa-old")[0], 0)
        self.assertEqual(self.run_cli("step-down", "--team", "main", "--harness", "codex", "--session", "old")[0], 0)
        self.assertEqual(self.reg(harness="claude", session="peer", paseo="pa-peer")[0], 0)
        self.assertEqual(self.reg(session="third", paseo="pa-third")[0], 0)
        old = self.team() / "codex-old.yaml"
        peer = self.team() / "claude-peer.yaml"
        third = self.team() / "codex-third.yaml"
        before = {path: path.read_bytes() for path in (old, peer, third)}
        seat = ("seat", "--team", "main", "--harness", "claude", "--session", "peer",
                "--predecessor", "codex-old", "--model", "replacement", "--paseo-agent")
        code, _, err = self.run_cli(*seat, "pa-third")
        self.assertEqual(code, 3)
        self.assertIn(third.name, err)
        self.assertEqual({path: path.read_bytes() for path in before}, before)

        copy = self.team() / "claude-recovery.yaml"
        copy.write_text(ma.dump_address(dict(ma.read_address(peer), session="recovery")), encoding="utf-8")
        code, _, err = self.run_cli(*seat, "pa-old")
        self.assertEqual(code, 3)
        self.assertIn(copy.name, err)
        self.assertEqual({path: path.read_bytes() for path in before}, before)
        copy.unlink()
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "peer", "PASEO_AGENT_ID": "pa-old"}):
            for flags in (["--migrate-team"], []):
                self.assertEqual(self.run_cli(*seat, "pa-old", *flags)[:2], (3, ""))
                self.assertEqual({path: path.read_bytes() for path in before}, before)
        code, _, err = self.run_cli(*seat, "pa-peer")
        self.assertEqual(code, 0, err)
        self.assertFalse(old.exists())
        self.assertEqual(ma.read_address(peer)["paseo-agent"], "pa-peer")
        self.assertEqual(third.read_bytes(), before[third])

    def test_main_root_with_separate_git_dir(self):
        wt, gd = Path(self.tmp.name) / "wt", Path(self.tmp.name) / "gitdir"
        subprocess.run(["git", "init", "-q", "--separate-git-dir", str(gd), str(wt)], check=True)
        (wt / ".gitignore").write_text("/.mercury/agents/\n", encoding="utf-8")
        (wt / "sub").mkdir()
        r = subprocess.run([sys.executable, "-B", str(Path(ma.__file__)), "register", "--team", "main", "--harness",
                            "codex", "--session", "s1", "--model", "m", "--paseo-agent", "p", "--roles", "review"],
                           cwd=wt / "sub", capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((wt / ".mercury" / "agents" / "main" / "codex-s1.yaml").exists())
        # from a linked worktree of an ordinary repository, the files go to the main checkout
        g = ["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(g + ["commit", "-q", "--allow-empty", "-m", "init"], check=True)
        linked = Path(self.tmp.name) / "linked"
        subprocess.run(g + ["worktree", "add", "-q", str(linked)], check=True)
        r = subprocess.run([sys.executable, "-B", str(Path(ma.__file__)), "list", "--team", "main"],
                           cwd=linked, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.reg(session="s9")
        r = subprocess.run([sys.executable, "-B", str(Path(ma.__file__)), "list", "--team", "main"],
                           cwd=linked, capture_output=True, text=True)
        self.assertIn("codex-s9.yaml", r.stdout)

    def test_list_non_ascii_through_a_western_code_page_pipe(self):
        self.assertEqual(self.reg(session="s1", roles="第二层：设计库管理")[0], 0)
        env = dict(os.environ, PYTHONIOENCODING="cp1252")
        env.pop("PYTHONUTF8", None)
        for extra in ((), ("--json",)):
            r = subprocess.run([sys.executable, "-B", str(Path(ma.__file__)), "--root", str(self.root), "list",
                                "--team", "main", *extra], capture_output=True, env=env)
            self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
            self.assertIn("第二层", r.stdout.decode("utf-8"))


class EncodingTests(Base):
    def test_non_utf8_address_file(self):
        self.team().mkdir(parents=True)
        (self.team() / "codex-x.yaml").write_bytes("mercury-agent: 1\n".encode("utf-16"))
        code, out, _ = self.run_cli("list", "--team", "main")
        self.assertEqual(code, 0)
        self.assertIn("INVALID", out)
        self.assertEqual(self.reg(session="s3")[0], 0)


class MessageFormatTests(unittest.TestCase):
    def test_correlated_and_legacy_envelopes(self):
        base = {"from": {"harness": "claude", "session": "a"}, "to": {"harness": "codex", "session": "b"},
                "type": "request", "task": "#42", "body": "work\n"}
        for version, extra in (("1", {}), ("2", {"request-id": "abc-123"})):
            msg = dict(base, **{"mercury-message": version}, **extra)
            self.assertEqual(ma.validate_message(ma.parse_yaml(ma.dump_message(msg))), msg)
        for kind in ("report", "handover"):
            announcement = dict(base, **{"mercury-message": "2", "type": kind})
            del announcement["task"]
            self.assertEqual(ma.validate_message(announcement), announcement)

    def test_invalid_correlation_fields(self):
        header = "from: {harness: claude, session: a}\nto: {harness: codex, session: b}\nbody: work\n"
        cases = [
            ("1", "type: request\ntask: t\nrequest-id: r", "unknown key"),
            ('"2"', "type: report", "mercury-message"),
            ("3", "type: report", "mercury-message"),
            ("2", "type: request\ntask: t", "request-id"),
            ("2", "type: report\ntask: t", "request-id"),
            ("2", "type: report\nrequest-id: r", "task"),
            ("2", "type: handover\ntask: t\nrequest-id: r", "request-id"),
            ("2", 'type: request\ntask: t\nrequest-id: ""', "request-id"),
        ]
        for version, fields, error in cases:
            with self.subTest(fields=fields, version=version), self.assertRaisesRegex(ma.Invalid, error):
                ma.validate_message(ma.parse_yaml(f"mercury-message: {version}\n{header}{fields}\n"))


class LegacyPointerTests(Base):
    def setUp(self):
        super().setUp()
        os.environ["CODEX_THREAD_ID"] = "rcv"
        self.assertEqual(self.reg(session="rcv", paseo="pa-rcv")[0], 0)
        self.assertEqual(self.reg(harness="claude", session="snd")[0], 0)

        self.set_paseo_rows([{"id": "pa-1", "status": "idle"}])

    def write(self, body="line one\n  indented: yes\n\nlast", to_session="rcv", from_session="snd", kind="request",
              request_id=None):
        return self.legacy_pointer(body, to_session, from_session, kind, request_id)

    def read(self, pointer, *extra):
        if "--sender-paseo-agent" not in extra and "--check-paseo" not in extra:
            extra += ("--sender-paseo-agent", "pa-1")
        return self.run_cli("msg-read", "--pointer", pointer, "--team", "main", "--harness", "codex", *extra)

    def test_legacy_cannot_skip_identity_or_presence_by_omitting_flags(self):
        pointer = self.write()
        path = Path(ma.parse_yaml(pointer)["file"])
        original = path.read_bytes()
        args = ("msg-read", "--team", "main", "--harness", "codex", "--pointer", pointer)
        with mock.patch.object(Path, "read_bytes", side_effect=AssertionError("opened payload")):
            self.assertEqual(self.run_cli(*args)[:2], (3, ""))
            self.set_paseo_rows([])
            self.assertEqual(self.run_cli(*args, "--sender-paseo-agent", "pa-1")[:2], (3, ""))
        self.assertEqual(path.read_bytes(), original)

    def test_markerless_recovery_requires_independent_digest_and_preserves_payload(self):
        pointer = self.write(body="pending", request_id="old")
        path = Path(ma.parse_yaml(pointer)["file"])
        original = path.read_bytes()
        digest = hashlib.sha256(original).hexdigest()
        args = ("msg-read", "--team", "main", "--harness", "codex", "--pointer", pointer)
        live = {"id": "pa-1", "provider": "claude", "status": "idle",
                "runtimeInfo": {"provider": "claude", "sessionId": "snd"}}
        args += ("--recover-sha256", digest)
        proof = json.dumps(live) + "\n"
        for snapshot in (None, dict(live, id="other"), dict(live, status="closed"),
                         dict(live, runtimeInfo={"provider": "claude", "sessionId": "new"}),
                         dict(live, provider="codex", runtimeInfo={"provider": "codex", "sessionId": "snd"})):
            with mock.patch.object(Path, "read_bytes", side_effect=AssertionError("opened payload")):
                self.assertEqual(self.run_cli(*args, stdin=json.dumps(snapshot))[:2], (3, ""))
        for flags in (["--sender-paseo-agent", "other"], ["--require-transport-sender"]):
            self.assertEqual(self.run_cli(*args, *flags, stdin=proof)[:2], (3, ""))
        self.assertEqual(self.run_cli(*args[:-1], "0" * 64, stdin=proof)[:2], (3, ""))
        self.assertEqual(self.run_cli(*args, stdin=proof)[:2], (0, "pending\n"))
        piped = tuple("-" if arg == pointer else arg for arg in args)
        original_print = print

        def unlocked(*args, **kwargs):
            self.assertFalse((self.team() / ".lock").exists())
            original_print(*args, **kwargs)

        with mock.patch.object(ma, "print", unlocked, create=True):
            self.assertEqual(self.run_cli(*piped, stdin=proof + pointer)[:2], (0, "pending\n"))
            self.assertEqual(self.run_cli(*piped, "--raw", stdin=proof + pointer)[:2], (0, original.decode()))
        self.assertEqual(path.read_bytes(), original)
        self.set_paseo_rows([])
        self.assertEqual(self.run_cli(*args, stdin=proof)[:2], (3, ""))
        self.assertEqual(path.read_bytes(), original)

    def test_recovery_snapshot_fallback_and_raw_pipe(self):
        pointer = self.write(body="旧消息", request_id="old")
        path = Path(ma.parse_yaml(pointer)["file"])
        live = {"id": "pa-1", "provider": "claude", "status": "idle",
                "runtimeInfo": {"provider": "claude", "sessionId": "snd"}}
        proof = json.dumps(live) + "\n" + pointer
        args = ("msg-read", "--team", "main", "--harness", "codex", "--pointer", "-", "--raw")
        lf = path.read_bytes().replace(b"\r\n", b"\n")
        for wire in (lf.replace(b"\n", b"\r\n"), lf):
            path.write_bytes(wire)
            recover = (*args, "--recover-sha256", hashlib.sha256(wire).hexdigest())
            for extra, stdin in ((recover, proof), ((*args, "--sender-paseo-agent", "pa-1"), pointer)):
                result = subprocess.run([sys.executable, "-B", ma.__file__, "--root", str(self.root), *extra],
                                        input=stdin.encode(), capture_output=True, timeout=15)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, wire)
                self.assertEqual(path.exists(), extra == recover)
        path.write_bytes(wire)
        with mock.patch.object(ma, "paseo_status", return_value=None):
            self.assertEqual(self.run_cli(*recover, stdin=proof)[:2], (0, wire.decode()))
            self.assertEqual(self.run_cli(*recover, "--check-paseo", stdin=proof)[:2], (3, ""))
            self.assertEqual(self.run_cli(*args, "--sender-paseo-agent", "pa-1", stdin=pointer)[:2], (3, ""))
        self.set_paseo_rows([{"id": "pa-1", "status": "closed"}])
        self.assertEqual(self.run_cli(*recover, stdin=proof)[:2], (3, ""))
        self.assertEqual(path.read_bytes(), wire)

    def test_verified_transport_can_read_from_a_listed_non_live_sender(self):
        cases = {"closed": "resumable", "error": "unavailable", "initializing": "unavailable"}
        for status, availability in cases.items():
            with self.subTest(status=status):
                pointer = self.write(body="already delivered")
                path = Path(ma.parse_yaml(pointer)["file"])
                original = path.read_bytes()
                self.set_paseo_rows([{"id": "pa-1", "status": status}])
                for proof, reason in (([], availability), (["--sender-paseo-agent", "other"], "does not match")):
                    code, _, err = self.read(pointer, "--check-paseo", *proof)
                    self.assertEqual(code, 3)
                    self.assertIn(reason, err)
                    self.assertEqual(path.read_bytes(), original)
                code, out, err = self.read(pointer, "--check-paseo", "--sender-paseo-agent", "pa-1")
                self.assertEqual((code, out), (0, "already delivered\n"), err)
                self.assertFalse(path.exists())

    def test_matching_transport_does_not_bypass_missing_or_unknown_paseo_records(self):
        pointer = self.write()
        path = Path(ma.parse_yaml(pointer)["file"])
        original = path.read_bytes()
        os.environ["MERCURY_PASEO_LS"] = "not json"
        args = ("--check-paseo", "--sender-paseo-agent", "pa-1")
        code, _, err = self.read(pointer, *args)
        self.assertEqual(code, 3)
        self.assertIn("could not read", err)
        self.assertEqual(path.read_bytes(), original)
        for rows in ([], [{"id": "pa-1"}], [{"id": "pa-1", "status": "future"}],
                     [{"id": "pa-1", "status": "running"}, {"id": "pa-1", "status": "closed"}]):
            with self.subTest(rows=rows):
                self.set_paseo_rows(rows)
                self.assertEqual(self.read(pointer, *args)[0], 3)
                self.assertEqual(path.read_bytes(), original)

    def test_duplicate_registrations_leave_delivered_payload_until_resolved(self):
        pointer = self.write()
        path = Path(ma.parse_yaml(pointer)["file"])
        original = path.read_bytes()
        sender = ma.read_address(self.team() / "claude-snd.yaml")
        duplicate = self.team() / "claude-duplicate.yaml"
        duplicate.write_text(ma.dump_address(dict(sender, session="duplicate")), encoding="utf-8")
        self.set_paseo_rows([{"id": "pa-1", "status": "idle"}])
        for args in ((), ("--check-paseo", "--sender-paseo-agent", "pa-1")):
            code, _, err = self.read(pointer, *args)
            self.assertEqual(code, 3)
            self.assertIn("ambiguous", err)
            self.assertEqual(path.read_bytes(), original)
        self.assertEqual(self.run_cli("remove", "--team", "main", "--harness", "claude", "--session", "duplicate")[0], 0)
        self.assertEqual(self.read(pointer, "--check-paseo", "--sender-paseo-agent", "pa-1")[0], 0)
        self.assertFalse(path.exists())

    def test_sender_changes_during_paseo_query_leave_payload(self):
        pointer = self.write()
        path = Path(ma.parse_yaml(pointer)["file"])
        original = path.read_bytes()
        source = self.team() / "claude-snd.yaml"
        other = self.team() / "claude-other.yaml"
        original_address = source.read_bytes()
        scope = ("--team", "main", "--harness", "claude")
        statuses = {"pa-1": "idle"}
        changes = [
            ("duplicate", None, "ambiguous"),
            ("step-down", ("step-down", *scope, "--session", "snd"), "has stepped down"),
            ("move", ("move-session", *scope, "--from-session", "snd", "--session", "other", "--paseo-agent", "pa-1"),
             "no valid address"),
        ]
        for change, command, expected in changes:
            with self.subTest(change=change):
                source.write_bytes(original_address)
                other.unlink(missing_ok=True)

                def change_during_query():
                    self.assertFalse((self.team() / ".lock").exists())
                    if command is None:
                        restored = dict(ma.read_address(source), session="other")
                        other.write_text(ma.dump_address(restored), encoding="utf-8")
                    else:
                        with mock.patch.object(ma, "paseo_status", return_value=statuses):
                            code, _, err = self.run_cli(*command)
                        self.assertEqual(code, 0, err)
                    return statuses

                with mock.patch.object(ma, "paseo_status", side_effect=change_during_query):
                    code, out, err = self.read(pointer, "--check-paseo", "--sender-paseo-agent", "pa-1")
                self.assertEqual(code, 3)
                self.assertEqual(out, "")
                self.assertIn(expected, err)
                self.assertEqual(path.read_bytes(), original)

    def test_unregistered_sender_leaves_file(self):
        pointer = self.write()
        self.assertEqual(self.run_cli("remove", "--team", "main", "--harness", "claude", "--session", "snd")[0], 0)
        code, _, err = self.read(pointer)
        self.assertEqual(code, 3)
        self.assertIn("sender", err)
        self.assertTrue(Path(ma.parse_yaml(pointer)["file"]).exists())

    def test_stepped_down_sender_only_hands_over(self):
        self.assertEqual(self.run_cli("step-down", "--team", "main", "--harness", "claude", "--session", "snd")[0], 0)
        pointer = self.write()
        code, _, err = self.read(pointer)
        self.assertEqual(code, 3)
        self.assertIn("stepped down", err)
        self.assertTrue(Path(ma.parse_yaml(pointer)["file"]).exists())
        self.assertEqual(self.read(self.write(kind="handover"))[0], 0)

    def test_sender_session_case_must_match(self):
        pointer = self.write(from_session="SND")  # claude-SND.yaml is the same file name as claude-snd.yaml on Windows
        code, _, err = self.read(pointer)
        self.assertEqual(code, 3)
        self.assertIn("sender", err)

    @unittest.skipUnless(os.name == "nt", "directory junctions are Windows-only")
    def test_junction_outside(self):
        import _winapi
        pointer = self.write()
        real = Path(ma.parse_yaml(pointer)["file"])
        outside = self.root / "outside"
        outside.mkdir()
        (outside / real.name).write_text(real.read_text(encoding="utf-8"), encoding="utf-8")
        _winapi.CreateJunction(str(outside), str(real.parent / "j"))
        code, _, _ = self.read(pointer.replace(ma.q(str(real)), ma.q(str(real.parent / "j" / real.name))))
        self.assertEqual(code, 3)
        self.assertTrue((outside / real.name).exists())

    def test_sender_paseo_agent_must_match(self):
        pointer = self.write()
        code, _, err = self.read(pointer, "--sender-paseo-agent", "someone-else")
        self.assertEqual(code, 3)
        self.assertIn("sender ID", err)
        self.assertTrue(Path(ma.parse_yaml(pointer)["file"]).exists())
        self.assertEqual(self.read(pointer, "--sender-paseo-agent", "pa-1")[0], 0)

    def test_body_with_indented_first_line(self):
        body = "  indented first line\nback at column one\n"
        pointer = self.write(body=body)
        text = Path(ma.parse_yaml(pointer)["file"]).read_text(encoding="utf-8")
        self.assertIn("body: |2\n    indented first line\n  back at column one\n", text)
        code, out, err = self.read(pointer)
        self.assertEqual((code, out), (0, body), err)

    def test_full_message_needs_body_not_file(self):
        pointer = self.write()
        path = Path(ma.parse_yaml(pointer)["file"])
        path.write_text(pointer + "\n", encoding="utf-8")  # a pointer saved where the full message belongs
        code, _, _ = self.read(pointer)
        self.assertEqual(code, 2)
        self.assertTrue(path.exists())
        self.assertEqual(self.run_cli("msg-check", str(path))[0], 2)

    def test_old_registration_and_unread_pointer(self):
        path = self.team() / "claude-snd.yaml"
        path.write_text(path.read_text(encoding="utf-8").replace("team:", "lane:"), encoding="utf-8")
        self.assertEqual(self.read(self.write(), "--sender-paseo-agent", "pa-1", "--require-transport-sender")[0], 0)

    def test_bad_paseo_command_is_unknown(self):
        os.environ["MERCURY_PASEO_LS"] = "not json"
        code, out, _ = self.run_cli("list", "--team", "main", "--check-paseo")
        self.assertEqual(code, 0)
        self.assertIn("[unknown]", out)

    def test_write_then_read_deletes(self):
        pointer = self.write()
        path = Path(ma.parse_yaml(pointer)["file"])
        self.assertTrue(path.is_file())
        self.assertEqual(path.parent, self.root / ".tmp" / "msg")
        code, out, _ = self.run_cli("msg-check", str(path))
        self.assertEqual((code, out.strip()), (0, "OK"))
        code, out, err = self.read(pointer)
        self.assertEqual(code, 0, err)
        self.assertEqual(out, "line one\n  indented: yes\n\nlast\n")
        self.assertFalse(path.exists())

    def test_wrong_recipient_leaves_file(self):
        pointer = self.write(to_session="someone-else")
        code, _, _ = self.read(pointer)
        self.assertEqual(code, 3)
        self.assertTrue(Path(ma.parse_yaml(pointer)["file"]).exists())

    def test_stdin_pointer_preserves_payload_until_the_intended_session_reads_it(self):
        body = 'line with "quotes # keep"\n# 中文末行'
        pointer = self.write(body=body, request_id="pointer-1")
        path = Path(ma.parse_yaml(pointer)["file"])
        read = ("msg-read", "--pointer", "-", "--team", "main", "--harness", "codex",
                "--require-transport-sender")
        proof = ("--sender-paseo-agent", "pa-1")
        code, out, _ = self.run_cli(*read, *proof, "--session", "someone-else", stdin=pointer)
        self.assertEqual((code, out), (3, ""))
        self.assertTrue(path.exists())
        with mock.patch.object(Path, "read_bytes", side_effect=AssertionError("opened payload")):
            code, out, err = self.run_cli(*read, stdin=pointer)
        self.assertEqual((code, out), (3, ""))
        self.assertIn("no verified transport sender ID", err)
        self.assertTrue(path.exists())
        code, out, err = self.run_cli(*read, *proof, stdin=pointer)
        self.assertEqual(code, 0, err)
        self.assertEqual(out.rstrip("\n"), body)
        self.assertFalse(path.exists())

    def test_path_outside_msg_dir(self):
        pointer = self.write()
        real = Path(ma.parse_yaml(pointer)["file"])
        outside = self.root / "elsewhere.yaml"
        outside.write_text(real.read_text(encoding="utf-8"), encoding="utf-8")
        bad = pointer.replace(ma.q(str(real)), ma.q(str(outside)))
        code, _, err = self.read(bad)
        self.assertEqual(code, 3)
        self.assertIn("inside", err)
        self.assertTrue(outside.exists())
        dotdot = pointer.replace(ma.q(str(real)), ma.q(str(real.parent / ".." / "msg" / ".." / ".." / "elsewhere.yaml")))
        self.assertEqual(self.read(dotdot)[0], 3)

    def test_mismatched_pointer(self):
        pointer = self.write()
        code, _, err = self.read(pointer.replace("type: request", "type: report"))
        self.assertEqual(code, 3)
        self.assertIn("type", err)
        self.assertEqual(self.read(pointer.replace('task: "#833"', 'task: "#1"'))[0], 3)
        code, _, err = self.read(pointer.replace("harness: claude", "harness: agy"))
        self.assertEqual(code, 3)
        self.assertTrue(Path(ma.parse_yaml(pointer)["file"]).exists())

    def test_out_of_order_reports_and_retry(self):
        first = self.write(kind="report", body="done", request_id="first")
        second = self.write(kind="report", body="refused", request_id="second")
        for pointer, request_id, body in ((second, "second", "refused"), (first, "first", "done"),
                                          (self.write(kind="report", body="done", request_id="first"), "first", "done")):
            code, raw, err = self.read(pointer, "--raw")
            self.assertEqual(code, 0, err)
            msg = ma.validate_message(ma.parse_yaml(raw))
            self.assertEqual((msg["task"], msg["request-id"], msg["body"]), ("#833", request_id, body + "\n"))

    def test_correlation_mismatch_preserves_file(self):
        pointer = self.write(request_id="original")
        file = Path(ma.parse_yaml(pointer)["file"])
        wrong_id = pointer.replace('request-id: "original"', 'request-id: "other"')
        for wrong in (wrong_id, pointer.replace("message: 2", "message: 1").replace(', request-id: "original"', "")):
            with self.subTest(pointer=wrong):
                self.assertEqual(self.read(wrong)[0], 3)
                self.assertTrue(file.is_file())
        self.assertEqual(self.read(pointer)[0], 0)

    def test_report_without_correlation_preserves_file(self):
        pointer = self.write(kind="report", request_id="original")
        file = Path(ma.parse_yaml(pointer)["file"])
        message = file.read_text(encoding="utf-8")
        file.write_text(message.replace('request-id: "original"\n', ""), encoding="utf-8")
        for candidate in (pointer, pointer.replace(', request-id: "original"', "")):
            with self.subTest(pointer=candidate):
                code, _, err = self.read(candidate)
                self.assertEqual(code, 2)
                self.assertIn("request-id", err)
                self.assertTrue(file.is_file())
        file.write_text(message, encoding="utf-8")
        self.assertEqual(self.read(pointer)[0], 0)

    def test_symlink_outside(self):
        pointer = self.write()
        real = Path(ma.parse_yaml(pointer)["file"])
        outside = self.root / "target.yaml"
        outside.write_text(real.read_text(encoding="utf-8"), encoding="utf-8")
        link = real.parent / "link.yaml"
        try:
            os.symlink(outside, link)
        except (OSError, NotImplementedError):
            self.skipTest("cannot create symlinks on this platform")
        code, _, _ = self.read(pointer.replace(ma.q(str(real)), ma.q(str(link))))
        self.assertEqual(code, 3)
        self.assertTrue(outside.exists())

    def test_bad_messages(self):
        with self.assertRaisesRegex(ma.Invalid, "unknown key 'x'"):
            ma.validate_message(ma.parse_yaml("mercury-message: 1\nx: 1\n"))
        with self.assertRaisesRegex(ma.Invalid, "body"):
            ma.validate_message(ma.parse_yaml(
                "mercury-message: 1\nfrom: {harness: claude, session: a}\nto: {harness: codex, session: b}\ntype: report\n"))


class DirectTests(Base):
    def setUp(self):
        super().setUp()
        os.environ["CLAUDE_CODE_SESSION_ID"] = "snd"
        self.assertEqual(self.reg(session="rcv", paseo="pa-rcv")[0], 0)
        self.assertEqual(self.reg(harness="claude", session="snd")[0], 0)
        self.set_paseo_rows([{"id": "pa-1", "status": "idle"}])

    def send(self, *extra, kind="request"):
        return self.run_cli("msg-write", "--team", "main", "--from-harness", "claude", "--from-session", "snd",
                            "--to-harness", "codex", "--to-session", "rcv", "--type", kind,
                            "--task", "#882", "--body", "-", *extra, stdin='  "你好" # first\n\n# last')

    def receive(self, text, *extra):
        with mock.patch.dict(os.environ, {"CODEX_THREAD_ID": os.environ.get("CODEX_THREAD_ID", "rcv")}):
            os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
            return self.run_cli("msg-read", "--team", "main", "--harness", "codex", "--message", "-", *extra, stdin=text)

    def test_correlated_sends_do_not_silently_downgrade(self):
        for kind in ("request", "report"):
            for flags in ([], ["--print-file"]):
                code, out, err = self.send(*flags, kind=kind)
                self.assertEqual((code, out), (2, ""))
                self.assertIn("request-id", err)
            code, text, err = self.send("--legacy-v1", kind=kind)
            self.assertEqual(code, 0, err)
            self.assertEqual(ma.parse_yaml(text)["mercury-message"], "1")
            self.assertEqual(self.send("--legacy-v1", "--request-id", "r", kind=kind)[:2], (2, ""))
        self.assertFalse((self.root / ".tmp").exists())

    def test_unknown_team_writes_nothing(self):
        args = ("msg-write", "--team", "typo", "--from-harness", "claude", "--from-session", "snd",
                "--to-harness", "codex", "--to-session", "rcv", "--type", "report", "--body", "-")
        for flags in ([], ["--print-file"]):
            self.assertEqual(self.run_cli(*args, *flags, stdin="hello")[:2], (3, ""))
            self.assertFalse(self.team("typo").exists())
            self.assertFalse((self.root / ".tmp").exists())

    def test_direct_round_trip_no_file(self):
        code, text, err = self.send("--request-id", "one")
        self.assertEqual(code, 0, err)
        self.assertTrue(text.startswith('mercury-message: 2\nfrom: {harness: claude, session: "snd"}\n'))
        self.assertFalse((self.root / ".tmp").exists())
        self.assertEqual(self.receive(text, "--sender-paseo-agent", "pa-1")[:2], (0, '  "你好" # first\n\n# last\n'))
        self.assertIn("unverified", self.receive(text)[2])
        for flags in ([], ["--raw"]):
            strict = self.receive(text, "--sender-paseo-agent", "pa-1", "--require-transport-sender", *flags)
            self.assertEqual(strict[:2], (3, ""))
        self.assertEqual(self.receive(text, "--sender-paseo-agent", "wrong")[:2], (3, ""))
        self.assertEqual(self.receive(text.replace('request-id: "one"\n', ''))[:2], (2, ""))
        self.assertEqual(self.receive(text.replace("type: request", "type: unknown"))[:2], (2, ""))

    def test_duplicate_delivery_keeps_the_original_correlation(self):
        # Acceptance and execution belong to the task record, not the transport.
        original = self.send("--request-id", "same")[1]
        later = self.send("--request-id", "later")[1]
        for text, expected in ((original, "same"), (later, "later"), (original, "same")):
            code, raw, err = self.receive(text, "--raw", "--sender-paseo-agent", "pa-1")
            self.assertEqual(code, 0, err)
            msg = ma.parse_yaml(raw)
            self.assertEqual((msg["from"]["session"], msg["task"], msg["request-id"]), ("snd", "#882", expected))
            self.assertEqual(raw, text)

    def test_direct_marker_does_not_override_inactive_sender(self):
        text = self.send("--request-id", "r")[1]
        flags = ("--check-paseo", "--sender-paseo-agent", "pa-1")
        for status in ("closed", "initializing", "error"):
            self.set_paseo_rows([{"id": "pa-1", "status": status}])
            self.assertEqual(self.receive(text, *flags)[:2], (3, ""))
            self.assertEqual(self.receive(text)[:2], (3, ""))
        self.set_paseo_rows([{"id": "pa-1", "status": "idle"}])
        self.assertEqual(self.receive(text, *flags)[0], 0)

    def test_direct_mcp_fallback_requires_matching_live_sender(self):
        text = self.send("--request-id", "r")[1]
        live = {"id": "pa-1", "provider": "claude", "status": "running",
                "runtimeInfo": {"provider": "claude", "sessionId": "snd"}}
        proof = json.dumps(live) + "\n" + text
        with mock.patch.object(ma, "paseo_status", return_value=None):
            self.assertEqual(self.receive(text)[:2], (3, ""))
            self.assertEqual(self.receive(proof, "--sender-stdin")[0], 0)
            self.assertEqual(self.receive(proof, "--sender-stdin", "--check-paseo")[:2], (3, ""))
            for bad in (dict(live, status="closed"), dict(live, id="other"),
                        dict(live, runtimeInfo={"provider": "claude", "sessionId": "other"})):
                self.assertEqual(self.receive(json.dumps(bad) + "\n" + text, "--sender-stdin")[:2], (3, ""))
        self.set_paseo_rows([{"id": "pa-1", "status": "closed"}])
        self.assertEqual(self.receive(proof, "--sender-stdin")[:2], (3, ""))

    def test_direct_output_releases_team_lock_before_writing(self):
        text = self.send("--request-id", "r")[1]
        original = print

        def write(*args, **kwargs):
            if kwargs.get("file", sys.stdout) is sys.stdout:
                self.assertFalse((self.team() / ".lock").exists())
            original(*args, **kwargs)

        with mock.patch.object(ma, "print", write, create=True):
            for flags in ([], ["--raw"]):
                code, out, _ = self.receive(text, *flags)
                self.assertEqual(code, 0)
                self.assertEqual(out, text if flags else ma.parse_yaml(text)["body"])

    def test_unreadable_duplicate_holds_both_directions(self):
        text = self.send("--request-id", "r")[1]
        other = self.team() / "codex-other.yaml"
        recipient = ma.read_address(self.team() / "codex-rcv.yaml")
        other.write_text(ma.dump_address(dict(recipient, session="other")), encoding="utf-8")
        read = ma.read_text

        def denied(path):
            if path == other:
                raise PermissionError("temporarily unreadable")
            return read(path)

        with mock.patch.object(ma, "read_text", side_effect=denied):
            self.assertEqual(self.send("--request-id", "r")[:2], (3, ""))
            self.assertEqual(self.receive(text)[:2], (3, ""))
            self.assertIn("INVALID", self.run_cli("list", "--team", "main")[1])

    def test_ambiguous_recipient_holds_both_directions(self):
        text = self.send("--request-id", "r")[1]
        recipient = ma.read_address(self.team() / "codex-rcv.yaml")
        (self.team() / "codex-other.yaml").write_text(
            ma.dump_address(dict(recipient, session="other")), encoding="utf-8")
        self.assertEqual(self.receive(text)[:2], (3, ""))
        self.assertEqual(self.send("--request-id", "r", "--print-file")[:2], (3, ""))
        self.assertFalse((self.root / ".tmp").exists())

    def test_switched_host_cannot_use_explicit_old_address(self):
        text = self.send("--request-id", "r")[1]
        # The same Paseo ID still has the old registration. Only the runtime has changed.
        args = ("msg-read", "--team", "main", "--harness", "codex", "--session", "rcv", "--message", "-")
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "rcv", "PASEO_AGENT_ID": "pa-rcv"}):
            self.assertEqual(self.run_cli(*args, stdin=text)[:2], (3, ""))
            with mock.patch.dict(os.environ, {"CODEX_THREAD_ID": "rcv"}):
                self.assertEqual(self.run_cli(*args, stdin=text)[:2], (3, ""))
        with mock.patch.dict(os.environ, {"CODEX_THREAD_ID": "snd"}):
            os.environ.pop("CLAUDE_CODE_SESSION_ID")
            self.assertEqual(self.send("--request-id", "r")[:2], (3, ""))

    def test_no_host_variable_requires_independent_status(self):
        text = self.send("--request-id", "r")[1]
        del os.environ["CLAUDE_CODE_SESSION_ID"]
        args = ("msg-read", "--team", "main", "--harness", "codex", "--session", "rcv", "--message", "-")
        self.assertEqual(self.run_cli(*args, stdin=text)[:2], (3, ""))
        self.assertEqual(self.send("--request-id", "r")[:2], (3, ""))
        live = {"id": "pa-rcv", "provider": "codex", "status": "running",
                "runtimeInfo": {"provider": "codex", "sessionId": "rcv"}}
        for bad in (dict(live, provider="claude"), dict(live, status="closed"), dict(live, id="another"),
                    dict(live, runtimeInfo=None), dict(live, runtimeInfo={"provider": "codex", "sessionId": "next"})):
            code, out, _ = self.run_cli(*args, "--runtime-stdin", stdin=json.dumps(bad) + "\n" + text)
            self.assertEqual((code, out), (3, ""))
        self.assertEqual(self.run_cli(*args, "--runtime-stdin", stdin=json.dumps(live) + "\n" + text)[0], 0)

    def test_plugin_runtime_round_trip(self):
        self.set_paseo_rows([{"id": "pa-agy", "status": "idle"}])
        self.assertEqual(self.reg(harness="agy", session="agent", paseo="pa-agy")[0], 0)
        del os.environ["CLAUDE_CODE_SESSION_ID"]
        plugin = 'plugin:{"version":1,"data":{"sessionId":"agent"}}'
        live = {"id": "pa-agy", "provider": "antigravity", "status": "running",
                "runtimeInfo": {"provider": "antigravity", "sessionId": plugin}}
        args = ("msg-write", "--team", "main", "--from-harness", "agy", "--from-session", "agent",
                "--to-harness", "codex", "--to-session", "rcv", "--type", "report", "--runtime-stdin", "--body", "-")
        code, out, err = self.run_cli(*args, stdin=json.dumps(live) + "\nhello\nworld")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.receive(out)[:2], (0, "hello\nworld\n"))
        with mock.patch.dict(os.environ, {"CODEX_THREAD_ID": "rcv"}):
            self.assertEqual(self.run_cli(*args, stdin=json.dumps(live) + "\nhello")[:2], (3, ""))

    def test_successor_cannot_accept_old_message(self):
        text = self.send("--request-id", "one")[1]
        self.set_paseo_rows([{"id": "pa-rcv", "status": "idle"}])
        self.assertEqual(self.run_cli("move-session", "--team", "main", "--harness", "codex",
                                      "--from-session", "rcv", "--session", "next", "--paseo-agent", "pa-rcv")[0], 0)
        os.environ["CODEX_THREAD_ID"] = "next"
        for opts in ([], ["--session", "rcv"]):
            self.assertEqual(self.receive(text, *opts)[:2], (3, ""))
        self.assertEqual(self.send("--request-id", "r")[:2], (3, ""))

    def test_retired_registration_and_handover(self):
        text = self.send("--request-id", "r")[1]
        self.assertEqual(self.run_cli("step-down", "--team", "main", "--harness", "claude", "--session", "snd")[0], 0)
        self.assertEqual(self.receive(text)[:2], (3, ""))
        self.assertEqual(self.send("--request-id", "r")[:2], (3, ""))
        self.assertEqual(self.receive(self.send(kind="handover")[1])[0], 0)
        self.assertEqual(self.run_cli("step-down", "--team", "main", "--harness", "codex", "--session", "rcv")[0], 0)
        self.assertEqual(self.send(kind="handover")[:2], (3, ""))

    def test_restricted_body_never_read_or_written(self):
        with mock.patch.object(ma, "read_stdin", side_effect=AssertionError("read sensitive input")):
            for flags in ([], ["--print-file"]):
                self.assertEqual(self.send("--restricted", *flags)[:2], (3, ""))
        self.assertFalse((self.root / ".tmp").exists())

    def test_non_ascii_body_through_a_real_pipe(self):
        # Catches the old text-mode read only where a pipe's default encoding is not UTF-8 (Windows: gbk, cp1252 ...).
        script = Path(ma.__file__)
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}
        body = "中文正文：第一行\n第二行 ü\n"
        r = subprocess.run([sys.executable, "-B", str(script), "--root", str(self.root), "msg-write", "--team", "main",
                            "--from-harness", "claude", "--from-session", "snd", "--to-harness", "codex",
                            "--to-session", "rcv", "--type", "report", "--body", "-"],
                           input=body.encode("utf-8"), capture_output=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
        message = r.stdout.decode("utf-8")
        code, out, err = self.receive(message)
        self.assertEqual(code, 0, err)
        self.assertEqual(out, body)
        env.pop("CLAUDE_CODE_SESSION_ID")
        env["CODEX_THREAD_ID"] = "rcv"
        for ending in ("\n", "\r\n"):
            wire = message.replace("\r\n", "\n").replace("\n", ending).encode("utf-8")
            raw = subprocess.run([sys.executable, "-B", str(script), "--root", str(self.root), "msg-read",
                                  "--team", "main", "--harness", "codex", "--message", "-", "--raw"],
                                 input=wire, capture_output=True, env=env, timeout=15)
            self.assertEqual(raw.returncode, 0, raw.stderr.decode("utf-8", "replace"))
            self.assertEqual(raw.stdout, wire)

    def test_request_needs_task(self):
        code, _, err = self.run_cli("msg-write", "--team", "main", "--from-harness", "claude", "--from-session", "snd",
                                    "--to-harness", "codex", "--to-session", "rcv", "--type", "request",
                                    "--body", "-", stdin="x")
        self.assertEqual(code, 2)
        self.assertIn("task", err)
        code, _, _ = self.run_cli("msg-write", "--team", "main", "--from-harness", "claude", "--from-session", "snd",
                                  "--to-harness", "codex", "--to-session", "rcv", "--type", "report",
                                  "--body", "-", stdin="x")
        self.assertEqual(code, 0)

    def test_print_file_preserves_full_yaml_for_paseo(self):
        body = 'literal "quotes # inside"\n\n# line start\n  indented and 中文'
        root = self.root.with_name("消息 checkout")
        self.root.rename(root)
        result = subprocess.run(
            [sys.executable, "-B", str(Path(ma.__file__).resolve()), "--root", str(root),
             "msg-write", "--team", "main", "--from-harness", "claude", "--from-session", "snd",
             "--to-harness", "codex", "--to-session", "rcv", "--type", "request",
             "--task", "#42", "--request-id", "probe-1", "--print-file", "--body", "-"],
            input=body.encode("utf-8"), capture_output=True, env={**os.environ, "PYTHONIOENCODING": "ascii"},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        path = Path(result.stdout.decode("utf-8").strip())
        self.assertEqual(path.parent, root / ".tmp" / "msg")
        text = path.read_text(encoding="utf-8")
        self.assertIn('task: "#42"\n', text)
        message = ma.validate_message(ma.parse_yaml(text))
        self.assertEqual(message["body"].rstrip("\n"), body)
        self.assertEqual(message["request-id"], "probe-1")
        self.assertNotIn("file", message)

    def test_msg_write_not_ignored(self):
        (self.root / ".gitignore").write_text("/.mercury/agents/\n", encoding="utf-8")
        code, _, err = self.run_cli("msg-write", "--team", "main", "--from-harness", "claude", "--from-session", "snd", "--print-file",
                                    "--to-harness", "codex", "--to-session", "rcv", "--type", "report",
                                    "--body", "-", stdin="x")
        self.assertEqual(code, 3)
        self.assertIn("/.tmp/msg/", err)


if __name__ == "__main__":
    unittest.main()
