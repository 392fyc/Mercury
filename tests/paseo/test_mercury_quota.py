import datetime as dt
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packs" / "paseo" / "scripts"))
import mercury_quota as mq  # noqa: E402

NOW = dt.datetime(2030, 1, 10, tzinfo=dt.timezone.utc)


def show(used, reset="2030-01-13T12:00:00Z", **entry):
    window = {"id": "w", "label": "Weekly", "usedPct": used, "resetsAt": reset, "durationSeconds": 7 * 86400}
    return "\n".join(mq.lines([{"sourceId": "codex", "account": {"label": "person@example.com"}, "fetchedAt": "2030-01-10T00:00:00Z",
                                "report": {"status": "available", "windows": [window]}, **entry}], NOW))


class QuotaTests(unittest.TestCase):
    def test_numbers_without_account(self):
        out = show(60)
        self.assertIn("codex (read 0 min ago)\n  Weekly: 60% used, 50% of the period gone, resets 01-1", out)
        self.assertNotIn("person", out)

    def test_low_below_five_percent(self):
        self.assertNotIn("[LOW]", show(95))
        self.assertIn("[LOW]", show(96))

    def test_usage_without_reset(self):
        self.assertIn("Weekly: 97% used [LOW]", show(97, reset=None))
        self.assertIn("Weekly: 0% used", show(0, reset=None))

    def test_old_or_missing_readings_are_not_fresh_quota(self):
        self.assertIn("read 180 min ago", show(60, successfulAt="2030-01-09T21:00:00Z"))
        self.assertIn("reset since this reading", show(60, reset="2030-01-09T23:00:00Z"))
        self.assertEqual(show(60, report={"status": "error", "error": "person@example.com"}), "")

    def test_failure_never_stops_work(self):
        with mock.patch.object(mq, "NOTE") as note, \
                mock.patch.object(mq.subprocess, "run", side_effect=OSError("person@example.com")) as usage, \
                mock.patch("builtins.print") as out, mock.patch.object(mq.sys, "stdout"):
            note.read_text.side_effect = PermissionError("private")
            mq.main()
        usage.assert_called_once()
        self.assertEqual(out.call_args.args, ("quota unknown (OSError), carry on as usual",))


if __name__ == "__main__":
    unittest.main()
