"""The CI workflow runs the plan generator directly. Check the adapter size here."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "ci"))
from unittest_shard import load_tests  # noqa: E402,F401  CI runs one part per job (#806)


class PackGeneratorsTest(unittest.TestCase):
    def test_generator_code_size(self):
        for script in (ROOT / "packs").glob("*/build/generate.py"):
            with self.subTest(pack=script.parent.parent.name):
                lines = sum(len(p.read_text(encoding="utf-8").splitlines()) for p in script.parent.glob("*.py"))
                self.assertLessEqual(lines, 200)


if __name__ == "__main__":
    unittest.main()
