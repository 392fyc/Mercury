import contextlib
import datetime as dt
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packs" / "paseo" / "scripts"))
import mercury_quota as mq  # noqa: E402

FAKE = """import json,sys
data=json.load(open(sys.argv[1],encoding='utf-8'))
one=[v for k,v in data.get('by_id',{}).items() if k in sys.argv]
print(json.dumps((one or [data.get('inspect')])[0] if 'inspect' in sys.argv else data['list']))
sys.exit(data.get('exit',0))"""


def iso(hours):
    return (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=hours)).isoformat().replace("+00:00", "Z")


def window(used, reset=84, days=7, label="Weekly"):
    return {"id": "w", "label": label, "usedPct": used, "resetsAt": reset if reset is None else iso(reset),
            "durationSeconds": days * 86400}


def entry(*windows, source="codex", read=-0.1, **kw):
    return {"id": source + ":secret-id", "sourceId": source, "account": {"label": "person@example.com"},
            "icon": "<svg/>", "fetchedAt": iso(read), "report": {"status": "available", "windows": list(windows)}, **kw}


class QuotaTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        (self.dir / "fake.py").write_text(FAKE, encoding="utf-8")
        self.exceptions = self.dir / "exceptions.json"
        env = mock.patch.dict(os.environ, {
            "MERCURY_PASEO_USAGE": json.dumps([sys.executable, str(self.dir / "fake.py"), str(self.dir / "data.json")]),
            "MERCURY_QUOTA_EXCEPTIONS": str(self.exceptions)})
        env.start()
        self.addCleanup(env.stop)

    def show(self, entries, *args, **data):
        (self.dir / "data.json").write_text(json.dumps({"list": entries, **data}), encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = mq.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_pace_and_no_identity(self):
        code, out, _ = self.show([entry(window(60))])
        self.assertEqual(code, 0)
        self.assertIn("Weekly: 60% used, 50% of window elapsed, gap +10, resets", out)
        for private in ("person", "secret-id", "svg"):
            self.assertNotIn(private, out)

    def test_old_reading_is_compared_with_its_own_time(self):
        out = self.show([entry(window(40, reset=60), read=-24)])[1]
        self.assertIn("40% used, 50% of window elapsed, gap -10", out)

    def test_unknown_reading_time_has_no_pace(self):
        out = self.show([{**entry(window(40)), "fetchedAt": None}])[1]
        self.assertIn("reading time unknown", out)
        self.assertIn("40% used, resets", out)

    def test_window_id_is_not_printed(self):
        self.assertIn("  window: 5% used", self.show([entry({**window(5), "label": None, "id": "limit:person"})])[1])

    def test_stop_line_is_below_five_percent(self):
        for used, mark in ((79, None), (80, "[CLOSE]"), (95, "[CLOSE]"), (95.1, "[STOP]"), (100, "[STOP]")):
            line = self.show([entry(window(used))])[1].splitlines()[-1]
            self.assertEqual(line.rsplit(" ", 1)[-1] if line.endswith("]") else None, mark, line)

    def test_missing_readings_are_unknown(self):
        self.assertIn("codex: unknown (not_fetched)", self.show([entry(report={"status": "not_fetched"})])[1])
        self.assertIn("Weekly: unknown (this window reset", self.show([entry(window(10, reset=-1), read=-2)])[1])
        self.assertIn("Weekly: unknown", self.show([entry(window(None))])[1])
        self.assertIn("unknown: no quota window reported", self.show([entry()])[1])
        for used in (False, -1, float("nan"), "10"):
            self.assertIn("Weekly: unknown", self.show([entry(window(used))])[1])
        for report in (None, [], "x", {"status": "available", "windows": {"a": 1}}, {"status": "available", "windows": [None]}):
            out = self.show([entry(report=report)])[1]
            self.assertIn("unknown", out, report)
            self.assertNotIn("used", out, report)
        code, _, err = self.show([])
        self.assertEqual(code, 3)
        self.assertIn("quota unknown", err)

    def test_unexpected_content_is_never_printed(self):
        odd = {"account": "person@example.com"}
        ok = entry(window(3), source="antigravity")
        for value in (odd, "person@example.com", ["person"], 10**320):
            for bad in (entry(window(1), source=value) if isinstance(value, str) else {**entry(window(1)), "sourceId": value},
                        entry(report={"status": value}), entry(window(value)), entry(window(1, label=value)),
                        entry(window(1), successfulAt=value), entry(window(1), refreshDeferred=value),
                        entry(report={"status": "error"}, lastSuccessful=value)):
                for args in ((), ("--refresh", "antigravity")):
                    code, out, err = self.show([bad, ok], *args, inspect=ok)
                    self.assertEqual(code, 0, err)
                    self.assertNotIn("person", out + err)
                    self.assertIn("Weekly: 3% used", out)
        self.assertIn("Weekly: unknown", self.show([entry(window(10**320))])[1])
        self.assertIn("unrecognized source: unknown", self.show([{**entry(window(0)), "sourceId": odd}])[1])

    def test_failed_attempt_shows_dated_last_success(self):
        last = {"fetchedAt": iso(-3), "report": {"status": "available", "windows": [window(40)]}}
        out = self.show([entry(report={"status": "error", "error": "person@example.com"}, lastSuccessful=last)])[1]
        self.assertIn("latest attempt: error", out)
        self.assertRegex(out, r"read (3h|180m) ago")
        self.assertIn("40% used", out)
        self.assertNotIn("person", out)

    def test_deferred_refresh_shows_age_of_last_success(self):
        out = self.show([entry(window(78), read=0, successfulAt=iso(-3), refreshDeferred={"reason": "person@example.com"})])[1]
        self.assertRegex(out, r"read (3h|180m) ago, refresh deferred")
        self.assertNotIn("person", out)

    def test_timeout_is_bounded(self):
        slow = [sys.executable, "-c", "import subprocess,sys; subprocess.run([sys.executable,'-c','import time; time.sleep(20)'])"]
        with mock.patch.dict(os.environ, {"MERCURY_PASEO_USAGE": json.dumps(slow)}), mock.patch.object(mq, "TIMEOUT", 1):
            start = time.monotonic()
            code, _, err = self.show([])
        self.assertEqual(code, 3)
        self.assertIn("TimeoutExpired", err)
        if os.name == "nt":  # elsewhere `paseo` is one process
            self.assertLess(time.monotonic() - start, 12)

    def test_window_without_reset_has_no_pace(self):
        self.assertTrue(self.show([entry(window(0, reset=None))])[1].endswith("  Weekly: 0% used\n"))

    def test_second_account_is_numbered(self):
        out = self.show([entry(window(1)), entry(window(2))])[1]
        self.assertIn("codex (", out)
        self.assertIn("codex #2 (", out)

    def test_refresh_replaces_one_source(self):
        entries = [entry(window(1)), entry(window(2), source="antigravity")]
        code, out, _ = self.show(entries, "--refresh", "antigravity", inspect=entry(window(77), source="antigravity"))
        self.assertEqual(code, 0)
        self.assertIn("1% used", out)
        self.assertIn("77% used", out)
        self.assertNotIn("Weekly: 2% used", out)
        self.assertEqual(self.show(entries, "--refresh", "other")[0], 2)
        for got in ([], None, {}, entry(window(1))):  # nothing usable must not pass off the old reading as refreshed
            code, out, err = self.show(entries, "--refresh", "antigravity", inspect=got)
            self.assertEqual(code, 3, got)
            self.assertIn("quota unknown", err)
            self.assertRegex(out, r"antigravity \(read \d+m ago, refresh failed\)\n  Weekly: 2% used")
            self.assertRegex(out, r"codex \(read \d+m ago\)\n  Weekly: 1% used")  # the other source stays visible
        for key in ("", None, 7, "a&b", "a b", "%PATH%", "--all", "a\n"):
            self.assertEqual(self.show([{**entries[1], "id": key}], "--refresh", "antigravity", inspect=entries[1])[0], 3, key)

    def test_failed_report_does_not_hide_the_stop_line(self):
        old = entry(window(97), source="antigravity", read=-0.25)
        other = {**entry(window(96), source="antigravity"), "id": "antigravity:other"}
        bad = {**old, "report": {"status": "error"}, "fetchedAt": iso(0)}
        last = {"fetchedAt": iso(-0.25), "report": old["report"]}
        for got in (bad, {**bad, "lastSuccessful": last}, {**bad, "report": None}, {**old, "id": "antigravity:x"},
                    {**old, "report": {"status": "available"}}, entry(source="antigravity"),
                    entry(None, source="antigravity"), entry({}, source="antigravity"),
                    entry(window(None), source="antigravity"), {k: v for k, v in old.items() if k != "report"}):
            code, out, err = self.show([old, other], "--refresh", "antigravity", inspect=got)
            self.assertEqual(code, 3, got)
            self.assertRegex(out, r"antigravity \(read 1\dm ago, refresh failed\)\n  Weekly: 97% used.*\[STOP\]")
            self.assertRegex(out, r"antigravity #2 \(.*\n  Weekly: 96% used.*\[STOP\]")
            self.assertIn("quota unknown", err)
        good = {**entry(window(88), source="antigravity"), "id": "antigravity:other"}
        code, out, _ = self.show([old, other], "--refresh", "antigravity", by_id={old["id"]: bad, good["id"]: good})
        self.assertEqual((code, "97% used" in out, "88% used" in out, out.count("refresh failed")), (3, True, True, 1), out)
        code, out, _ = self.show([old], "--refresh", "antigravity",
                                 inspect=entry(window(None), window(0), source="antigravity"))  # one real number is enough
        self.assertEqual((code, "0% used" in out, "refresh failed" in out), (0, True, False), out)
        none = {**old, "report": {"status": "not_fetched"}}
        code, out, _ = self.show([none], "--refresh", "antigravity", inspect=bad)
        self.assertEqual((code, "antigravity: unknown (error, refresh failed)" in out), (3, True), out)
        code, out, _ = self.show([none], "--refresh", "antigravity", inspect={**bad, "lastSuccessful": last})
        self.assertEqual((code, "97% used" in out, "refresh failed" in out), (3, True, True), out)
        deferred = {**old, "successfulAt": iso(-0.25), "refreshDeferred": {"reason": "limited"}}
        code, out, _ = self.show([old], "--refresh", "antigravity", inspect=deferred)
        self.assertEqual((code, "refresh deferred" in out, "refresh failed" in out), (0, True, False), out)

    def test_paseo_failure_is_not_free_quota(self):
        code, out, err = self.show([entry(window(1))], exit=1)
        self.assertEqual((code, out), (3, "no user exception in force\n"))
        self.assertIn("reported an error", err)
        with mock.patch.dict(os.environ, {"MERCURY_PASEO_USAGE": json.dumps(
                [sys.executable, "-c", "import sys; sys.exit('person@example.com')"])}):  # stderr only, no stdout
            code, _, err = self.show([])
        self.assertEqual(code, 3)
        self.assertIn("reported an error", err)
        self.assertNotIn("person", err)
        code, _, err = self.show({"error": {"message": "person@example.com"}})
        self.assertEqual(code, 3)
        self.assertNotIn("person", err)
        with mock.patch.dict(os.environ, {"MERCURY_PASEO_USAGE": '["no-such-paseo-cli"]'}):
            self.assertEqual(self.show([])[0], 3)

    def test_exceptions(self):
        good = {"source": "claude", "until": iso(24), "reset_by": iso(5), "said": "use\nit up", "recorded": "today"}
        self.exceptions.write_text(json.dumps([good, {**good, "source": "codex", "until": iso(-1)}]), encoding="utf-8")
        out = self.show([])[1]
        self.assertIn("EXCEPTION: favor claude until", out)
        for private in ("use", "today"):  # the user's words may hold anything and other projects read this output
            self.assertNotIn(private, out.replace("remind the user, never", "").replace("the user can reset", ""))
        self.assertIn("never do it yourself", out)
        self.assertNotIn("codex", out)
        self.exceptions.write_text(json.dumps([good]), encoding="utf-8-sig")  # as Windows PowerShell 5.1 writes it
        self.assertIn("favor claude", self.show([])[1])
        for bad in ({**good, "until": "2099-01-01T00:00:00"}, {**good, "until": "9999-12-31T23:59:59-12:00"}, {**good, "said": ""}, {**good, "reset_by": "soon"}, 1):
            self.exceptions.write_text(json.dumps([bad]), encoding="utf-8")
            out = self.show([])[1]
            self.assertIn("malformed exception ignored", out)
            self.assertNotIn("favor", out)
        self.exceptions.write_text(json.dumps([good]), encoding="utf-8")
        self.assertIn("favor claude", self.show([], exit=1)[1])  # still shown when Paseo cannot be read
        self.exceptions.write_text("{", encoding="utf-8")
        self.assertIn("exceptions unknown", self.show([])[1])

    def test_reservation(self):
        item = {"source": "antigravity", "reserve_for": "design work", "said": "keep it", "recorded": "today"}
        for extra, text in (({}, "RESERVED: antigravity only for design work\n"),
                            ({"until": iso(5)}, "RESERVED: antigravity only for design work until "),
                            ({"until": iso(-5)}, "no user exception in force"),
                            ({"until": "later"}, "malformed exception ignored"),
                            ({"reserve_for": ""}, "malformed exception ignored")):
            self.exceptions.write_text(json.dumps([{**item, **extra}]), encoding="utf-8")
            out = self.show([])[1]
            self.assertIn(text, out)
            self.assertNotIn("favor", out)
        self.exceptions.write_text(json.dumps([{**item, "reset_by": iso(5)}]), encoding="utf-8")
        self.assertIn("the user can reset antigravity until", self.show([])[1])


if __name__ == "__main__":
    unittest.main()
