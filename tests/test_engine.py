from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from wirecross.contract import check as check_contract
from wirecross.editor import Entry, extract, standalone
from wirecross.experiment import play, run
from wirecross.grid import clashes, clue_letters, fits, layouts, trace
from wirecross.learning import Editor, expected_miss
from wirecross.news import Article, Slot, read_day, reading_list
from wirecross.player import Guess, Reader, stem
from wirecross.referee import referee


NEWS = Path(__file__).resolve().parents[1] / "news"


def attempts(letters):
    for i, word in enumerate(letters, start=1):
        yield f"{i}A", word


class ReaderTests(unittest.TestCase):
    def test_same_clue_two_reading_permissions(self):
        article = Article("Rovers reach the cup final", "2026-12-24", "sports",
                          "https://example.org/match", "Rovers beat London thanks to a goal by Alice.")
        slot = Slot("1A", "Rovers beat London thanks to a goal by ___", tuple((0, i) for i in range(5)))
        fan = Reader(reading_list([article], "sports"))
        other = Reader(reading_list([article], "entertainment"))
        self.assertEqual(next(fan.play((slot,))), ("1A", "ALICE"))
        self.assertEqual(next(other.play((slot,))), ("1A", ""))
        # Reusing the same reader on a second puzzle cannot carry over a guess.
        self.assertEqual(next(other.play((slot,))), ("1A", ""))

    def test_singular_and_plural_forms_share_evidence(self):
        self.assertEqual(stem("satellites"), stem("satellite"))
        self.assertEqual(stem("stories"), "story")
        self.assertEqual(stem("news"), "news")
        reader = Reader(("The satellite network will reach the Moon.",))
        slot = Slot("1A", "A new satellites plan aims for the ___", tuple((0, i) for i in range(4)))
        self.assertEqual(reader.retrieve(slot)[0].text, "MOON")

    def test_confirmed_crossing_overturns_an_initial_preference(self):
        slot = Slot("2D", "City", ((1, 2), (2, 2), (3, 2), (4, 2)))
        choices = [Guess("ROME", 5.5), Guess("RIGA", 4.1)]
        self.assertEqual(Reader.propose(slot, choices, {}).text, "ROME")
        self.assertEqual(Reader.propose(slot, choices, {(2, 2): "I"}).text, "RIGA")
        self.assertEqual(Reader.propose(slot, choices, {(1, 2): "A"}).text, "")

    def test_quit_is_consecutive_even_on_the_last_clue(self):
        key = {f"{i}A": "HIT" for i in range(1, 9)}
        for beat, limit in (("sports", 3), ("entertainment", 4), ("current_affairs", 6)):
            with self.subTest(beat=beat):
                # A miss, a success, then six misses. Blanks count; no play past the limit.
                log = referee(beat, attempts(["", "HIT", "BAD", "", "BAD", "", "", ""]), key)
                self.assertTrue(log["gave_up"])
                self.assertEqual(log["words_solved"], 1)
                self.assertEqual(log["attempts"][-1]["word"], f"{limit + 2}A")
        log = referee("sports", attempts(["", "", "HIT", "", ""]), key)
        self.assertFalse(log["gave_up"])


class CalibrationTests(unittest.TestCase):
    def test_only_tried_clues_update_and_opposite_results_reverse_the_preference(self):
        a = Article("Delhi wins", "2026-12-24", "sports", "https://example.org/game", "Delhi beat Surat.")
        public = Entry(a, "DELHI", "___ wins", True, 0, frozenset())
        detail = Entry(a, "SURAT", "Delhi beat ___", False, 0, frozenset())
        entries = {"1A": public, "2D": detail, "3A": detail}
        def update(first, second):
            return Editor().learn(entries, [{"persona": "entertainment_fan", "attempts": [
                {"word": "1A", "guess": first}, {"word": "2D", "guess": second}]}])
        one = update("DELHI", "")
        two = update("", "SURAT")
        self.assertGreater(one.evidence[1].probability, one.evidence[3].probability)
        self.assertLess(two.evidence[1].probability, two.evidence[3].probability)
        self.assertEqual(one.evidence[3].attempts, 1)
        self.assertEqual(one.evidence[0].attempts, 0)

    def test_too_easy_is_also_a_loss(self):
        self.assertEqual(expected_miss((1.0,) * 8), 2)
        self.assertEqual(expected_miss((1.0,) * 5 + (0.5, 0.0, 0.0)), 0)
        self.assertEqual(expected_miss((0.0,) * 8), 5)


class GridTests(unittest.TestCase):
    def test_no_side_contact_overrun_or_letter_conflict(self):
        route = trace((2, 2), False, 1, 3)
        self.assertTrue(fits({(2, 2): ("A", True)}, route, "CAT"))
        self.assertFalse(fits({(2, 2): ("O", True)}, route, "CAT"))
        self.assertFalse(fits({(2, 2): ("A", True), (1, 1): ("X", False)}, route, "CAT"))
        self.assertFalse(fits({(2, 2): ("A", True), (4, 2): ("X", True)}, route, "CAT"))
        self.assertIsNone(trace((0, 0), False, 1, 3))

    def test_dangling_references_and_sentence_openers_do_not_become_clues(self):
        story = Article("Bose wins a final", "2026-12-24", "sports", "https://example.org/play",
                        "Every song on the Kolkata record reached the top 20. "
                        "Her uncle Rahul made a surprise appearance in Kanpur. "
                        "Maya Bose won her first title in Delhi on Saturday.")
        options = {e.answer: e.clue for e in extract([story])}
        self.assertNotIn("EVERY", options)
        self.assertNotIn("RAHUL", options)
        self.assertEqual(options["BOSE"], "Maya who won her first title in Delhi on Saturday")

    def test_cross_clue_answers_are_checked_across_punctuation(self):
        story = Article("Delhi wins", "2026-12-24", "sports", "https://example.org/a", "Delhi beat Surat.")
        other = Article("Device news", "2026-12-24", "current_affairs", "https://example.org/b", "Device test.")
        india = Entry(story, "INDIA", "A different clue", False, 0, frozenset())
        idol = Entry(other, "CONTEST", "An Indian Idol winner, 2026", False, 0, frozenset())
        devi = Entry(story, "DEVI", "Another different clue", False, 0, frozenset())
        device = Entry(other, "TOOL", "Device information was collected", False, 0, frozenset())
        self.assertTrue(clashes(india, idol))
        self.assertTrue(clashes(devi, device))
        self.assertEqual(clue_letters("An Indian Idol, 2026!"), "ANINDIANIDOL")
        self.assertFalse(clashes(devi, Entry(other, "PLANET", "A different clue", False, 0, frozenset())))

    def test_time_references_and_missing_units_keep_their_context(self):
        self.assertEqual(standalone("The final in ___ was the following day", "Heats began on May 12."),
                         "Heats began on May 12. The final in ___ was the following day")
        self.assertEqual(standalone("Another 15 will leave for ___", "The transit agency ordered 20 buses."),
                         "Another 15 buses will leave for ___")
        self.assertEqual(standalone("Another 15 will leave for ___", "There were 10 vans and 12 cars."),
                         "Another 15 will leave for ___")

    def test_reconstruct_a_training_puzzle_from_the_grid_alone(self):
        stories = read_day(NEWS / "2026-12-24.json")
        slate = layouts(extract(stories), "2026-12-24", trials=36)
        puzzle, _ = play("practice", stories, Editor().choose(slate))
        self.assertEqual(check_contract(puzzle), [])
        grid = puzzle["grid"]
        cells = {(r, c): ch for r, row in enumerate(grid) for c, ch in enumerate(row) if ch != "#"}
        reached = set()
        stack = [next(iter(cells))]
        while stack:
            pos = r, c = stack.pop()
            if pos in cells and pos not in reached:
                reached.add(pos)
                stack.extend(((r+1, c), (r-1, c), (r, c+1), (r, c-1)))
        self.assertEqual(reached, set(cells))
        starts = {}
        actual = {}
        for r, c in sorted(cells):
            for suffix, dy, dx in (("A", 0, 1), ("D", 1, 0)):
                if (r-dy, c-dx) in cells or (r+dy, c+dx) not in cells:
                    continue
                number = starts.setdefault((r,c), len(starts)+1)
                seq = []
                while (r+len(seq)*dy, c+len(seq)*dx) in cells:
                    seq.append(cells[r+len(seq)*dy, c+len(seq)*dx])
                actual[str(number)+suffix] = (r+1, c+1, "".join(seq))
        self.assertEqual(len(actual), 8)
        self.assertEqual(actual, {w["id"]: (w["row"], w["col"], w["answer"]) for w in puzzle["words"]})
        self.assertEqual(len({w["source"]["url"] for w in puzzle["words"]}), 8)

    def test_reject_stale_submission_before_training(self):
        with TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "day before submission"):
                run(NEWS, Path(directory), date(2027, 1, 2))
            self.assertFalse(list(Path(directory).iterdir()))

    def test_mismatched_source_day_is_rejected(self):
        with TemporaryDirectory() as directory:
            misleading = Path(directory) / "2026-12-25.json"
            misleading.write_bytes((NEWS / "2026-12-24.json").read_bytes())
            with self.assertRaisesRegex(ValueError, "wrong publication date"):
                read_day(misleading)

    def test_malformed_news_files_fail_with_clear_value_errors(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "2026-12-25.json"
            cases = [
                ("not json", "invalid JSON"),
                ("{}", "JSON list"),
                (json.dumps([{"title": "Only a title"}]), "needs exactly"),
                (json.dumps([{**item, "extra": "x"} for item in
                             json.loads((NEWS / "2026-12-25.json").read_text())[:1]]), "needs exactly"),
                (json.dumps([{**item, "body": 7} for item in
                             json.loads((NEWS / "2026-12-25.json").read_text())[:1]]), "must be strings"),
            ]
            for text, message in cases:
                with self.subTest(message=message):
                    path.write_text(text, encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, message):
                        read_day(path)

    def test_contract_rejects_tampered_puzzle(self):
        stories = read_day(NEWS / "2026-12-24.json")
        slate = layouts(extract(stories), "2026-12-24", trials=36)
        puzzle, _ = play("practice", stories, Editor().choose(slate))
        puzzle["words"][0]["clue"] += " " + puzzle["words"][0]["answer"]
        self.assertTrue(any("contains the answer" in error for error in check_contract(puzzle)))
