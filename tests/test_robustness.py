from pathlib import Path
import unittest

from wirecross.learning import Editor
from wirecross.robustness import audit

NEWS = Path(__file__).resolve().parents[1] / "news"


class RobustnessTests(unittest.TestCase):
    def test_audit_pairs_cold_and_trained_on_the_same_alternate_slates(self):
        report = audit(Editor(), [NEWS / "2026-12-29.json"], seeds=1)
        self.assertEqual(report["trials"], 1)
        self.assertEqual(report["results"]["cold"]["plays"], 3)
        self.assertEqual(report["results"]["trained"]["plays"], 3)
        self.assertEqual(len(report["by_seed"]), 1)
        self.assertEqual(sum(report["paired_trials"].values()), 1)
        row = report["rows"][0]
        self.assertEqual((row["date"], row["seed"]), ("2026-12-29", 1))
        self.assertGreaterEqual(row["layouts"], 8)

    def test_audit_requires_at_least_one_seed(self):
        with self.assertRaisesRegex(ValueError, "at least one"):
            audit(Editor(), [NEWS / "2026-12-29.json"], seeds=0)


if __name__ == "__main__":
    unittest.main()
