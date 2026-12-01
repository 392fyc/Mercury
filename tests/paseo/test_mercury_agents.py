import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packs" / "paseo" / "scripts"))
import mercury_agents as ma  # noqa: E402

PASEO_DOC = "mercury-dispatch.md"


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
        for v in ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "MERCURY_PASEO_LS"):
            os.environ.pop(v, None)

    def run_cli(self, *args, stdin=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                mock.patch.object(sys, "stdin", io.StringIO(stdin or "")):
            code = ma.main(["--root", str(self.root), *args])
        return code, out.getvalue(), err.getvalue()

    def reg(self, harness="codex", session="s1", roles="implementation", lane="main", paseo="pa-1", **kw):
        return self.run_cli("register", "--lane", lane, "--harness", harness, "--session", session,
                            "--model", kw.get("model", "m"), "--paseo-agent", paseo, "--roles", roles)

    def lane(self, lane="main"):
        return self.root / ".mercury" / "agents" / lane


class AddressTests(Base):
    def test_round_trip(self):
        self.assertEqual(self.reg(session="a", roles="implementation,integration")[0], 0)
        code, out, _ = self.run_cli("list", "--lane", "main")
        self.assertEqual(code, 0)
        self.assertIn("codex-a.yaml", out)
        self.assertEqual(self.reg(session="a")[0], 3)  # already exists
        self.assertEqual(self.run_cli("step-down", "--lane", "main", "--harness", "codex", "--session", "a")[0], 0)
        d = ma.read_address(self.lane() / "codex-a.yaml")
        self.assertEqual(d["stepped-down"], "true")
        code, _, _ = self.run_cli("seat", "--lane", "main", "--harness", "claude", "--session", "b",
                                  "--predecessor", "codex-a", "--model", "m2", "--paseo-agent", "pa-2")
        self.assertEqual(code, 0)
        self.assertFalse((self.lane() / "codex-a.yaml").exists())
        self.assertEqual(ma.read_address(self.lane() / "claude-b.yaml")["roles"], ["implementation", "integration"])
        self.assertEqual(self.run_cli("remove", "--lane", "main", "--harness", "claude", "--session", "b")[0], 0)
        self.assertEqual(list(self.lane().glob("*.yaml")), [])

    def test_seat_requires_stepped_down_predecessor(self):
        self.reg(session="a")
        code, _, err = self.run_cli("seat", "--lane", "main", "--harness", "claude", "--session", "b",
                                    "--predecessor", "codex-a", "--model", "m", "--paseo-agent", "p")
        self.assertEqual(code, 3)
        self.assertIn("stepped-down", err)
        self.assertTrue((self.lane() / "codex-a.yaml").exists())

    def test_second_integration_refused(self):
        self.assertEqual(self.reg(session="a", roles="integration")[0], 0)
        self.assertEqual(self.reg(session="b", roles="integration,review")[0], 3)
        self.assertEqual(self.reg(session="c", roles="review")[0], 0)
        # after step-down the seat is vacant
        self.run_cli("step-down", "--lane", "main", "--harness", "codex", "--session", "a")
        self.assertEqual(self.reg(session="b", roles="integration")[0], 0)

    def test_non_ignored_dir_refused(self):
        (self.root / ".gitignore").write_text("", encoding="utf-8")
        code, _, err = self.reg()
        self.assertEqual(code, 3)
        self.assertIn("/.mercury/agents/", err)
        self.assertFalse(self.lane().exists())

    def test_bad_ids_refused(self):
        for bad in ("a/b", "..", "a..b", "x y", "", "a" * 129):
            self.assertEqual(self.reg(session=bad)[0], 2, bad)
        self.assertEqual(self.reg(lane="../x")[0], 2)

    def test_env_session(self):
        os.environ["CODEX_THREAD_ID"] = "thread-9"
        code, _, _ = self.run_cli("register", "--lane", "main", "--harness", "codex", "--model", "m",
                                  "--paseo-agent", "p", "--roles", "review")
        self.assertEqual(code, 0)
        self.assertTrue((self.lane() / "codex-thread-9.yaml").exists())
        code, _, err = self.run_cli("register", "--lane", "main", "--harness", "claude", "--model", "m",
                                    "--paseo-agent", "p", "--roles", "review")
        self.assertEqual(code, 2)
        self.assertIn("CLAUDE_CODE_SESSION_ID", err)
        code, _, err = self.run_cli("register", "--lane", "main", "--harness", "agy", "--model", "m",
                                    "--paseo-agent", "p", "--roles", "review")
        self.assertEqual(code, 2)
        self.assertIn("--session", err)

    def test_unknown_and_missing_keys(self):
        good = ma.dump_address({"lane": "main", "harness": "codex", "session": "s", "model": "m",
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
        d = ma.read_address(self.lane() / "codex-a.yaml")
        self.assertEqual(d["model"], evil)
        self.assertNotIn("stepped-down", d)
        self.assertEqual(d["roles"], ["implementation"])
        # a newline would start another key, so it is refused outright
        self.assertEqual(self.reg(session="b", model="x\nstepped-down: true")[0], 2)
        self.assertFalse((self.lane() / "codex-b.yaml").exists())

    def test_list_check_paseo(self):
        self.reg(session="a", paseo="live-1")
        self.reg(session="b", paseo="gone-2")
        self.reg(session="c", paseo="closed-3")
        (self.lane() / "codex-bad.yaml").write_text("mercury-agent: 1\nbogus: 1\n", encoding="utf-8")
        fake = [sys.executable, "-c",
                'import json;print(json.dumps([{"id":"live-1","shortId":"l1","status":"idle"},{"id":"closed-3","status":"closed"}]))']
        os.environ["MERCURY_PASEO_LS"] = json.dumps(fake)
        _, out, _ = self.run_cli("list", "--lane", "main", "--check-paseo", "--json")
        rows = {r["file"]: r for r in json.loads(out)}
        self.assertEqual(rows["codex-a.yaml"]["paseo"], "live")
        self.assertEqual(rows["codex-b.yaml"]["paseo"], "stale")
        self.assertEqual(rows["codex-c.yaml"]["paseo"], "stale")
        self.assertFalse(rows["codex-bad.yaml"]["valid"])
        os.environ["MERCURY_PASEO_LS"] = json.dumps([sys.executable, "-c", "import sys;sys.exit(1)"])
        _, out, _ = self.run_cli("list", "--lane", "main", "--check-paseo", "--json")
        self.assertTrue(all(r["paseo"] == "unknown" for r in json.loads(out) if r["valid"]))
        self.assertTrue((self.lane() / "codex-b.yaml").exists())  # nothing deleted


class EncodingTests(Base):
    def test_non_utf8_address_file(self):
        self.lane().mkdir(parents=True)
        (self.lane() / "codex-x.yaml").write_bytes("mercury-agent: 1\n".encode("utf-16"))
        code, out, _ = self.run_cli("list", "--lane", "main")
        self.assertEqual(code, 0)
        self.assertIn("INVALID", out)
        self.assertEqual(self.reg(session="s2", roles="integration")[0], 3)  # cannot rule out a holder
        self.assertEqual(self.reg(session="s3")[0], 0)


class MessageTests(Base):
    def setUp(self):
        super().setUp()
        os.environ["CODEX_THREAD_ID"] = "rcv"
        self.assertEqual(self.reg(harness="claude", session="snd")[0], 0)

    def write(self, body="line one\n  indented: yes\n\nlast", to_session="rcv", from_session="snd", kind="request"):
        code, out, err = self.run_cli("msg-write", "--from-harness", "claude", "--from-session", from_session,
                                      "--to-harness", "codex", "--to-session", to_session, "--type", kind,
                                      "--task", "#833", "--body", "-", stdin=body)
        self.assertEqual(code, 0, err)
        return out.strip()

    def read(self, pointer, *extra):
        return self.run_cli("msg-read", "--pointer", pointer, "--lane", "main", "--harness", "codex", *extra)

    def test_unregistered_sender_leaves_file(self):
        pointer = self.write()
        self.assertEqual(self.run_cli("remove", "--lane", "main", "--harness", "claude", "--session", "snd")[0], 0)
        code, _, err = self.read(pointer)
        self.assertEqual(code, 3)
        self.assertIn("sender", err)
        self.assertTrue(Path(ma.parse_yaml(pointer)["file"]).exists())

    def test_stepped_down_sender_only_hands_over(self):
        self.assertEqual(self.run_cli("step-down", "--lane", "main", "--harness", "claude", "--session", "snd")[0], 0)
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

    def test_bad_paseo_command_is_unknown(self):
        os.environ["MERCURY_PASEO_LS"] = "not json"
        code, out, _ = self.run_cli("list", "--lane", "main", "--check-paseo")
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
        code, _, err = self.read(pointer.replace("harness: claude", "harness: agy"))
        self.assertEqual(code, 3)
        self.assertTrue(Path(ma.parse_yaml(pointer)["file"]).exists())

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
                "mercury-message: 1\nfrom: {harness: claude, session: a}\nto: {harness: codex, session: b}\ntype: request\n"))

    def test_msg_write_not_ignored(self):
        (self.root / ".gitignore").write_text("", encoding="utf-8")
        code, _, err = self.run_cli("msg-write", "--from-harness", "claude", "--from-session", "s",
                                    "--to-harness", "codex", "--to-session", "t", "--type", "report",
                                    "--body", "-", stdin="x")
        self.assertEqual(code, 3)
        self.assertIn("/.tmp/msg/", err)


if __name__ == "__main__":
    unittest.main()
