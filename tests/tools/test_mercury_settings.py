"""Managed host settings: only edit declared paths, preserving surrounding text."""
import importlib.util
import json
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("installer", Path(__file__).resolve().parents[2] / "tools/mercury.py")
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)

CLAUDE, CODEX, PI = ".claude/settings.json", ".codex/config.toml", ".pi/settings.json"
KEY = ["env", "SUPERPOWERS_DISABLE_TELEMETRY"]
REF = ["marketplaces", "superpowers-dev", "ref"]
PACKAGE = "git:github.com/obra/superpowers@"
IGNORE = ["/.superpowers/", "/.pi/git/", "!/.claude/settings.json", "!/.codex/config.toml", "!/.pi/settings.json"]


def state(rel=CLAUDE, path=KEY, value="1"):
    return {"files": {rel: [{"path": path, "value": value}]}, "ignore": IGNORE}


class Settings(unittest.TestCase):
    def test_json_keeps_everything_else(self):
        new_entry = [{"path": ["env", "SUPERPOWERS_DISABLE_TELEMETRY"], "value": "1"}]
        for eol, indent in (("\n", "  "), ("\r\n", "\t")):
            old = ('{\n%s"permissions": {"deny": ["Bash(x)"]},\n%s"env": {"A": "1"}\n}' % (indent, indent)).replace("\n", eol)
            new = T.edit_json(old, [], new_entry, "s")
            self.assertEqual(json.loads(new), {"permissions": {"deny": ["Bash(x)"]},
                                               "env": {"A": "1", "SUPERPOWERS_DISABLE_TELEMETRY": "1"}})
            self.assertIn('"permissions": {"deny": ["Bash(x)"]}', new)
            self.assertEqual(new.count("\r\n"), new.count("\n") if eol == "\r\n" else 0)
            self.assertFalse(new.endswith("\n"))
            self.assertEqual(T.edit_json(new, new_entry, [], "s"), old)

    def test_toml_keeps_comments_neighbours_and_later_tables(self):
        old = '# top\n[plugins."superpowers@superpowers-dev"] # mine\nenabled = true\nextra = 1\n\n[agents]\nn = 2\n'
        entry = [{"path": ["plugins", "superpowers@superpowers-dev", "enabled"], "value": True}]
        self.assertEqual(T.edit_toml(old, [], entry, "t"), old)                       # 接管
        self.assertEqual(T.edit_toml(old, entry, [], "t"), old.replace("enabled = true\n", ""))

    def test_a_different_value_is_a_conflict_that_hides_it(self):
        data = {CLAUDE: b'{"env":{"SUPERPOWERS_DISABLE_TELEMETRY":"secret-x"}}'}
        result = T.plan_settings(data.get, state(), {})
        self.assertEqual(result.files, {})
        self.assertIn(CLAUDE, str(result.conflicts))
        self.assertIn("env.SUPERPOWERS_DISABLE_TELEMETRY", str(result.conflicts))
        self.assertNotIn("secret-x", str(result.conflicts))

    def test_upgrade_follows_the_lock(self):
        old, new = (state(CODEX, REF, x * 40) for x in "12")
        first = T.plan_settings({}.get, old, {})
        result = T.plan_settings(first.files.get, new, first.lock)
        self.assertEqual(result.files[CODEX], first.files[CODEX].replace(b"1"*40, b"2"*40))
        first.files[CODEX] = first.files[CODEX].replace(b"1"*40, b"3"*40)
        self.assertTrue(T.plan_settings(first.files.get, new, first.lock).conflicts)

    def test_pi_package_forms(self):
        one, two = (PACKAGE + x * 40 for x in "12")
        old, new = ([{"path": ["packages"], "value": x}] for x in (one, two))
        other = "git:github.com/obra/superpowers-extra"
        data = json.dumps({"packages": [other, one]})
        self.assertEqual(T.edit_json(data, [], old, PI), data)
        self.assertEqual(T.edit_json(data, old, new, PI), data.replace(one, two))
        self.assertEqual(json.loads(T.edit_json(data, old, [], PI)), {"packages": [other]})
        mixed = one.replace("obra/superpowers", "Obra/Superpowers")
        for entries in [[one, two], [mixed], [{"source": mixed}], [{"source": one, "skills": []}],
                        ["https://github.com/obra/superpowers.git"]]:
            with self.subTest(entries=entries), self.assertRaises(T.BuildError):
                T.edit_json(json.dumps({"packages": entries}), [], new, PI)

    def test_toml_inline_table(self):
        text = 'marketplaces = { "superpowers-dev" = { ref = "' + "1"*40 + '" } }\n'
        old, new = (state(CODEX, REF, x*40)["files"][CODEX] for x in "12")
        self.assertEqual(T.edit_toml(text, [], old, CODEX), text)
        for before, after in [([], new), (old, new), (old, [])]:
            with self.assertRaises(T.BuildError):
                T.edit_toml(text, before, after, CODEX)

    def test_unreadable_input_is_a_conflict(self):
        for data in [b'{//x\n}', b'{"x":0,"x":1}', b'\xef\xbb\xbf{}', b'\xff', b'[]', b'']:
            with self.subTest(data=data):
                self.assertTrue(T.plan_settings({CLAUDE: data}.get, state(), {}).conflicts)
        self.assertTrue(T.plan_settings({CODEX: b'[bad'}.get, state(CODEX, REF, "1"*40), {}).conflicts)

    def test_ignore_block(self):
        first = "# mine\r\n/.pi/git/\r\n"
        result = T.edit_ignore(first, [], IGNORE, ".gitignore")
        self.assertEqual(result.count("/.pi/git/"), 1)
        self.assertEqual(result.count("\n"), result.count("\r\n"))
        self.assertEqual(T.edit_ignore(result, IGNORE, [], ".gitignore"), "# mine\r\n")
        with self.assertRaises(T.BuildError):
            T.edit_ignore(result.replace("git/", "other/"), IGNORE, IGNORE, ".gitignore")

    def test_created_files_are_removed_when_empty(self):
        for initial in [{}, {CLAUDE: b"{}"}]:
            first = T.plan_settings(initial.get, state(), {})
            result = T.plan_settings(first.files.get, {}, first.lock)
            self.assertEqual(result.files[CLAUDE], initial.get(CLAUDE))
            self.assertIsNone(result.files[".gitignore"])

    def test_second_run_changes_nothing(self):
        first = T.plan_settings({}.get, state(), {})
        self.assertIn(CLAUDE, first.files)
        again = T.plan_settings(first.files.get, state(), first.lock)
        self.assertEqual((again.conflicts, again.actions, again.files, again.lock), ([], [], {}, first.lock))

    def test_only_the_table_is_accepted(self):
        for bad in [state(path=["env", "OTHER"]), state(path=["enabledPlugins", "other"], value=True),
                    state(path=["permissions", "deny"]), state(PI, ["packages"], []),
                    state(CODEX, REF, "123"), dict(state(), ignore=["*"]), dict(state(), created=["other"]),
                    state(path=["enabledPlugins", "superpowers@superpowers-dev"], value=1)]:
            with self.subTest(bad=bad), self.assertRaises(T.BuildError):
                T.check_settings(bad, "test")

    def test_partial_changes_are_not_returned(self):
        declared = state()
        declared["files"][PI] = state(PI, ["packages"], PACKAGE + "1"*40)["files"][PI]
        result = T.plan_settings({PI: b'{"packages":null}'}.get, declared, {})
        self.assertTrue(result.conflicts)
        self.assertFalse(result.files)

    def test_complete_install_upgrade_and_remove(self):
        def release(sha):
            return {"files": {name: [{"path": list(key), "value": json.loads(json.dumps(value).replace("<sha>", sha))}
                                     for key, value in table.items()] for name, table in T.MANAGED_SETTINGS.items()},
                    "ignore": IGNORE}
        old, new = release("a"*40), release("b"*40)
        first = T.plan_settings({}.get, old, {})
        self.assertEqual(first.conflicts, [])
        self.assertEqual(len(first.files), 4)
        upgrade = T.plan_settings(first.files.get, new, first.lock)
        self.assertEqual(upgrade.conflicts, [])
        self.assertEqual(set(upgrade.files), {PI, CODEX, CLAUDE})
        for name, raw in upgrade.files.items():
            self.assertEqual(raw, first.files[name].replace(b"a"*40, b"b"*40))
        remove = T.plan_settings({**first.files, **upgrade.files}.get, {}, upgrade.lock)
        self.assertEqual(remove.files, dict.fromkeys(first.files))

    def test_toml_preserves_multiline_examples(self):
        old, new = (state(CODEX, REF, x*40)["files"][CODEX] for x in "12")
        header = "[marketplaces.superpowers-dev]\n"
        for quote in ('"""', "'" * 3):
            with self.subTest(quote=quote):
                example = quote + "\n" + header + 'ref = "example"\n' + quote + "\n"
                notes = "developer_instructions = " + example
                installed = T.edit_toml(notes, [], old, CODEX)
                self.assertEqual(installed, notes + header + 'ref = "' + "1"*40 + '"\n')
                text = notes + header + "notes = " + example + 'ref = "' + "1"*40 + '"\n'
                self.assertEqual(T.edit_toml(text, old, new, CODEX), text.replace("1"*40, "2"*40))

    def test_toml_upgrade_preserves_comments(self):
        text = "[marketplaces.superpowers-dev]\r\nref = '" + "1"*40 + "'  # project\r\n[agents]\r\nn = 2"
        old, new = (state(CODEX, REF, x*40)["files"][CODEX] for x in "12")
        result = T.edit_toml(text, old, new, CODEX)
        self.assertTrue(result.endswith('  # project\r\n[agents]\r\nn = 2'))
        self.assertIn("2"*40, result)

    def test_preserve_unrelated_nested_keys(self):
        raw = b'{"x": [],"env":{"A": "x\\\"y"},"permissions":{"deny":["Bash(x)"]}}'
        one = T.plan_settings({CLAUDE: raw}.get, state(), {})
        self.assertEqual(T.plan_settings(one.files.get, {}, one.lock).files[CLAUDE], raw)

    def test_integer_is_not_a_boolean_switch(self):
        data = {CLAUDE: b'{"enabledPlugins":{"superpowers@superpowers-dev":1}}'}
        cfg = state(path=["enabledPlugins", "superpowers@superpowers-dev"], value=True)
        self.assertTrue(T.plan_settings(data.get, cfg, {}).conflicts)

    def test_removal_preserves_toml_comments_on_managed_lines(self):
        text = ('# project\r\n[plugins."superpowers@superpowers-dev"] # scope\r\n'
                'enabled = true  # keep this note\r\n[agents]\r\nn = 2')
        old = state(CODEX, ["plugins", "superpowers@superpowers-dev", "enabled"], True)
        self.assertEqual(T.edit_toml(text, old["files"][CODEX], [], CODEX),
                         "# project\r\n# scope\r\n# keep this note\r\n[agents]\r\nn = 2")

    def test_already_absent_key_leaves_an_empty_project_table(self):
        old = state()["files"][CLAUDE] + state(path=["enabledPlugins", "superpowers@superpowers-dev"],
                                              value=True)["files"][CLAUDE]
        result = T.edit_json('{"env": {}, "enabledPlugins": {"superpowers@superpowers-dev": true}}', old, [], CLAUDE)
        self.assertEqual(result, '{"env": {}}')

    def test_an_interrupted_write_can_be_resumed(self):
        files = {name: [{"path": list(key), "value": json.loads(json.dumps(value).replace("<sha>", "a"*40))}
                        for key, value in table.items()] for name, table in T.MANAGED_SETTINGS.items()}
        settings = {"files": files, "ignore": IGNORE}
        initial = {CLAUDE: b'{"user":true}', CODEX: b'# project\n', PI: b'{"packages":["npm:keep"]}',
                   ".gitignore": b"# project\n"}
        first = T.plan_settings(initial.get, settings, {})
        for base, new, old in [(initial, settings, {}), (first.files, {}, first.lock)]:
            expected = T.plan_settings(base.get, new, old)
            self.assertEqual(len(expected.files), 4)
            for n in range(5):
                partial = dict(base, **dict(list(expected.files.items())[:n]))
                resumed = T.plan_settings(partial.get, new, old)
                self.assertFalse(resumed.conflicts, (n, resumed.conflicts))
                self.assertEqual({**partial, **resumed.files}, expected.files)

    def test_only_exact_ignore_block_is_adopted(self):
        block = T.edit_ignore("", [], IGNORE, ".gitignore")
        for invalid in [block + block, block.replace(".pi/", ".other/"), block.splitlines(True)[0]]:
            with self.assertRaises(T.BuildError):
                T.edit_ignore(invalid, [], IGNORE, ".gitignore")
            with self.assertRaises(T.BuildError):
                T.edit_ignore(invalid, IGNORE, [], ".gitignore")
