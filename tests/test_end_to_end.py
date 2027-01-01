from contextlib import redirect_stdout
from datetime import date
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import json
import re
import unittest

from wirecross.contract import check as check_contract
from wirecross.experiment import run

NEWS = Path(__file__).resolve().parents[1] / "news"
SUBMIT_ON = date(2027, 1, 1)


def quiet_run(out: Path) -> None:
    with redirect_stdout(StringIO()):
        run(NEWS, out, SUBMIT_ON)


class EndToEndTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = TemporaryDirectory()
        cls.out = Path(cls._tmp.name)
        quiet_run(cls.out)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_every_generated_puzzle_satisfies_the_contract(self):
        files = sorted(self.out.glob("training/train-*.json")) + sorted(self.out.glob("final-*.json"))
        files += sorted(self.out.glob("control/cold-*.json"))
        self.assertEqual(len(files), 11)
        for path in files:
            with self.subTest(path=path.name):
                self.assertEqual(check_contract(json.loads(path.read_text(encoding="utf-8"))), [])

    def test_evaluation_matches_final_and_control_files(self):
        evaluation = json.loads((self.out / "evaluation.json").read_text(encoding="utf-8"))
        self.assertEqual(evaluation["results"]["trained"]["in_band"], 9)
        self.assertEqual(evaluation["results"]["cold"]["in_band"], 2)
        for index, day in enumerate(evaluation["days"], 1):
            final = json.loads((self.out / f"final-{index}.json").read_text(encoding="utf-8"))
            cold = json.loads((self.out / "control" / f"cold-{index}.json").read_text(encoding="utf-8"))
            self.assertEqual(day["date"], final["news_date"])
            self.assertEqual(day["trained"], [play["words_solved"] for play in final["plays"]])
            self.assertEqual(day["cold"], [play["words_solved"] for play in cold["plays"]])

    def test_manifest_hashes_match_news_inputs(self):
        manifest = json.loads((self.out / "editions.json").read_text(encoding="utf-8"))
        for path in sorted(NEWS.glob("*.json")):
            self.assertEqual(manifest[path.name], hashlib.sha256(path.read_bytes()).hexdigest())

    def test_play_page_embeds_the_three_final_editions(self):
        page = (self.out / "play.html").read_text(encoding="utf-8")
        self.assertNotIn("__EDITIONS__", page)
        self.assertIn('id="scorecard"', page)
        match = re.search(r'<script type="application/json" id="data">(.*?)</script>', page, re.S)
        self.assertIsNotNone(match)
        embedded = json.loads(match.group(1))
        self.assertEqual([item["puzzle_id"] for item in embedded], ["final-1", "final-2", "final-3"])
        for index, item in enumerate(embedded, 1):
            final = json.loads((self.out / f"final-{index}.json").read_text(encoding="utf-8"))
            self.assertEqual(item, final)

    def test_second_run_is_byte_identical(self):
        with TemporaryDirectory() as directory:
            second = Path(directory)
            quiet_run(second)
            first_files = sorted(p.relative_to(self.out) for p in self.out.rglob("*") if p.is_file())
            second_files = sorted(p.relative_to(second) for p in second.rglob("*") if p.is_file())
            self.assertEqual(first_files, second_files)
            for relative in first_files:
                self.assertEqual((self.out / relative).read_bytes(), (second / relative).read_bytes(),
                                 msg=str(relative))


if __name__ == "__main__":
    unittest.main()
