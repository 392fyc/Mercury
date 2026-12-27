"""The paseo pack names one verified Paseo version: the guide's baseline line. Links and version mentions follow it."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACK = ROOT / "packs" / "paseo"
FILES = [*(p for p in PACK.rglob("*") if p.suffix in (".md", ".rules", ".py")), ROOT / "packs" / "paseo.md",
         ROOT / "docs" / "03-decisions" / "DEC-2026-12-01-peer-agents.md"]
BASELINE = r"(?m)^Paseo baseline `v([\d.]+)` at `([0-9a-f]{40})`, verified \d{4}-\d\d-\d\d \(Mercury #\d+\)\.$"
LINK = r"getpaseo/paseo/(?:(?:blob|tree|raw)|releases/tag)/([\w.-]+)"
MENTION = r"\bPaseo\b[^.\n]{0,20}?\bv?(\d+\.\d+\.\d+)\b"
OBSERVATION = r"\(observed [^)]*\)"  # a dated observation keeps the version it was made with


class PaseoBaselineTests(unittest.TestCase):
    def test_links_and_version_mentions_name_the_baseline(self):
        found = re.findall(BASELINE, (PACK / "docs" / "mercury-dispatch.md").read_text(encoding="utf-8"))
        self.assertEqual(len(found), 1)
        version, commit = found[0]
        links = 0
        for path in FILES:
            text = path.read_text(encoding="utf-8")
            for ref in re.findall(LINK, text):
                links += 1
                self.assertIn(ref, (commit, "v" + version), path)
            for mention in re.findall(MENTION, re.sub(OBSERVATION, "", text)):
                self.assertEqual(mention, version, path)
        self.assertGreater(links, 0)


if __name__ == "__main__":
    unittest.main()
