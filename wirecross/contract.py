"""Built-in submission contract check for generated puzzle dictionaries.

This mirrors the assignment's external checker so the engine fails fast rather
than writing a puzzle that cannot be reviewed. It intentionally depends only on
the standard library and on engine constants.
"""
from __future__ import annotations

import re
from datetime import date as date_type

from .news import ENTRIES, SIZE
from .referee import LIMITS

TOPICS = frozenset(("sports", "entertainment", "current_affairs", "other"))
PERSONA_LIMITS = {f"{beat}_fan": limit for beat, limit in LIMITS.items()}
GRID_PATTERN = re.compile(r"[A-Z#]+")


def _normalized(text: str) -> str:
    return re.sub(r"[^a-z]", "", text.lower())


def _runs(grid: list[str]) -> dict[str, tuple[str, int, int, str]]:
    def at(row: int, col: int) -> str:
        return grid[row][col] if 0 <= row < SIZE and 0 <= col < SIZE else "#"

    runs: dict[str, tuple[str, int, int, str]] = {}
    number = 0
    for row in range(SIZE):
        for col in range(SIZE):
            if at(row, col) == "#":
                continue
            starts = []
            for direction, dr, dc in (("across", 0, 1), ("down", 1, 0)):
                if at(row - dr, col - dc) == "#" and at(row + dr, col + dc) != "#":
                    word, y, x = "", row, col
                    while at(y, x) != "#":
                        word += at(y, x)
                        y += dr
                        x += dc
                    starts.append((direction, word))
            if starts:
                number += 1
                for direction, word in starts:
                    runs[f"{number}{direction[0].upper()}"] = (direction, row + 1, col + 1, word)
    return runs


def check(puzzle: dict) -> list[str]:
    errors: list[str] = []
    if not isinstance(puzzle, dict):
        return ["puzzle must be an object"]

    grid = puzzle.get("grid")
    if not (isinstance(grid, list) and len(grid) == SIZE
            and all(isinstance(row, str) and len(row) == SIZE and GRID_PATTERN.fullmatch(row)
                    for row in grid)):
        return ["grid must be 9 strings of 9 characters, A-Z or #"]
    runs = _runs(grid)

    raw_words = puzzle.get("words")
    if not isinstance(raw_words, list):
        raw_words = []
    if len(raw_words) != ENTRIES:
        errors.append(f"need exactly {ENTRIES} words")
    words: dict[str, dict] = {}
    for item in raw_words:
        if not isinstance(item, dict) or "id" not in item:
            errors.append("every word must be an object with an id")
            continue
        if item["id"] in words:
            errors.append(f"duplicate word id {item['id']}")
        words[item["id"]] = item
    if len({w.get("answer") for w in words.values() if isinstance(w, dict)}) != len(words):
        errors.append("duplicate answer")
    listed = {}
    for key, item in words.items():
        try:
            value = (item["direction"], item["row"], item["col"], item["answer"])
        except KeyError:
            errors.append(f"{key}: missing required word field")
            continue
        listed[key] = value
    for key in runs.keys() | listed.keys():
        if runs.get(key) != listed.get(key):
            errors.append(f"{key}: grid has {runs.get(key)}, words has {listed.get(key)}")

    cells = {(r, c) for r in range(SIZE) for c in range(SIZE) if grid[r][c] != "#"}
    seen, todo = set(), list(cells)[:1]
    while todo:
        r, c = todo.pop()
        if (r, c) in seen or (r, c) not in cells:
            continue
        seen.add((r, c))
        todo += [(r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)]
    if seen != cells:
        errors.append("words are not all connected")

    try:
        date_type.fromisoformat(puzzle.get("news_date", ""))
    except (TypeError, ValueError):
        errors.append("news_date must be an ISO date")
    if not puzzle.get("puzzle_id"):
        errors.append("puzzle_id is empty")

    for key, item in words.items():
        answer = item.get("answer", "")
        clue = item.get("clue", "")
        if not isinstance(answer, str) or len(answer) < 3:
            errors.append(f"{key}: answer shorter than 3 letters")
        if item.get("topic") not in TOPICS:
            errors.append(f"{key}: unknown topic")
        if not isinstance(clue, str) or not isinstance(answer, str) or answer.lower() in _normalized(clue):
            errors.append(f"{key}: clue contains the answer")
        source = item.get("source") or {}
        if not isinstance(source, dict) or not str(source.get("url", "")).startswith("http"):
            errors.append(f"{key}: bad source url")
        if not isinstance(source, dict) or source.get("published_date") != puzzle.get("news_date"):
            errors.append(f"{key}: source is not from news_date")

    raw_plays = puzzle.get("plays")
    if not isinstance(raw_plays, list):
        raw_plays = []
        errors.append("plays must be a list")
    personas = sorted(play.get("persona") for play in raw_plays if isinstance(play, dict))
    if personas != sorted(PERSONA_LIMITS):
        errors.append("need one play per persona")
    for play in raw_plays:
        if not isinstance(play, dict):
            continue
        who = play.get("persona")
        if who not in PERSONA_LIMITS:
            continue
        limit = PERSONA_LIMITS[who]
        streak = 0
        solved: set[str] = set()
        for attempt in play.get("attempts", []):
            if not isinstance(attempt, dict):
                errors.append(f"{who}: malformed attempt")
                continue
            word = attempt.get("word")
            if word not in words:
                errors.append(f"{who}: unknown word {word}")
                continue
            if streak >= limit:
                errors.append(f"{who}: kept playing after giving up")
                break
            if attempt.get("guess") == words[word].get("answer"):
                solved.add(word)
                streak = 0
            else:
                streak += 1
        if play.get("gave_up") != (streak >= limit):
            errors.append(f"{who}: gave_up does not match attempts")
        if play.get("words_solved") != len(solved):
            errors.append(f"{who}: words_solved should be {len(solved)}")
    return errors
