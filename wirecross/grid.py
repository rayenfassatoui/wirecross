"""Generate an unplayed slate. Every insertion crosses a previous word."""
from __future__ import annotations

import random
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional

from .editor import Entry
from .news import Cell, ENTRIES, SIZE, Slot


@dataclass(frozen=True)
class Path:
    across: bool
    cells: tuple[Cell, ...]
    ends: tuple[Cell, Cell]
    sides: tuple[tuple[Cell, Cell], ...]


@lru_cache(maxsize=None)
def trace(anchor: Cell, across: bool, offset: int, length: int) -> Path | None:
    """Geometry depends only on the board, not on words or training state."""
    dr, dc = (0, 1) if across else (1, 0)
    y, x = anchor[0] - offset * dr, anchor[1] - offset * dc
    if y < 0 or x < 0 or y + (length - 1) * dr >= SIZE or x + (length - 1) * dc >= SIZE:
        return None
    cells = tuple((y + k * dr, x + k * dc) for k in range(length))
    ends = ((y - dr, x - dc), (y + length * dr, x + length * dc))
    sides = tuple(((r - dc, c - dr), (r + dc, c + dr)) for r, c in cells)
    return Path(across, cells, ends, sides)


@dataclass(frozen=True)
class Placement:
    entry: Entry
    path: Path


Layout = tuple[Placement, ...]
# Direction None denotes an already crossed tile.
Board = dict[Cell, tuple[str, Optional[bool]]]


@lru_cache(maxsize=4096)
def clue_letters(text: str) -> str:
    """Strip clue punctuation so answer checks also catch cross-word substrings."""
    return re.sub("[^A-Z]", "", text.upper())


def clashes(first: Entry, second: Entry) -> bool:
    """True when either answer is spelled out inside the other clue."""
    return (first.answer in clue_letters(second.clue)
            or second.answer in clue_letters(first.clue))


def fits(board: Board, path: Path, answer: str) -> bool:
    if path.ends[0] in board or path.ends[1] in board:
        return False
    for cell, letter, (left, right) in zip(path.cells, answer, path.sides):
        if cell in board:
            existing, axis = board[cell]
            if letter != existing or axis is None or axis == path.across:
                return False
        elif left in board or right in board:
            return False  # an unlisted two-letter run (or worse)
    return True


def layouts(entries: list[Entry], seed: str, trials: int = 240) -> list[Layout]:
    if len({e.story.url for e in entries}) < ENTRIES:
        raise ValueError("not enough distinct, clueable stories for a grid")
    rng = random.Random(seed)
    index = defaultdict(list)
    for entry in entries:
        for offset, letter in enumerate(entry.answer):
            index[letter].append((entry, offset))
    board: Board = {}
    path: list[Placement] = []
    sources = set()
    answers = set()

    def extend(entry: Entry, route: Path) -> Layout | None:
        nonlocal budget
        budget -= 1
        prior = []
        for cell, letter in zip(route.cells, entry.answer):
            old = board.get(cell)
            prior.append(old)
            board[cell] = (letter, None if old else route.across)
        path.append(Placement(entry, route))
        sources.add(entry.story.url)
        answers.add(entry.answer)
        if len(path) == ENTRIES:
            found = tuple(path)
        else:
            found = search()
        for cell, old in zip(route.cells, prior):
            if old:
                board[cell] = old
            else:
                del board[cell]
        answers.remove(entry.answer)
        sources.remove(entry.story.url)
        path.pop()
        return found

    def search() -> Layout | None:
        anchors = [cell for cell in board if board[cell][1] is not None]
        rng.shuffle(anchors)
        for cell in anchors:
            letter, axis = board[cell]
            for entry, offset in index[letter]:
                if budget <= 0:
                    return None
                if entry.story.url in sources or entry.answer in answers:
                    continue
                route = trace(cell, not axis, offset, len(entry.answer))
                if route is None or not fits(board, route, entry.answer):
                    continue
                if any(clashes(entry, placed.entry) for placed in path):
                    continue  # don't give an answer away in another clue
                result = extend(entry, route)
                if result:
                    return result
        return None

    slate = []
    for _ in range(trials):
        # Different restart orders trade prominent stories for variety. Neither
        # the target nor any player outcome participates in grid generation.
        weight = rng.random()
        for options in index.values():
            options.sort(key=lambda pair: rng.random() + weight * pair[0].quality)
        root = rng.choice(entries)
        across = bool(rng.getrandbits(1))
        start = rng.randrange(SIZE - len(root.answer) + 1)
        line = rng.randrange(1, SIZE - 1)
        route = trace((line, start) if across else (start, line), across, 0, len(root.answer))
        budget = 22  # nodes per restart, including the seed
        found = extend(root, route)
        if found:
            slate.append(found)
    if not slate:
        raise ValueError("search budget exhausted without a connected eight-story layout")
    return slate


def editorial_score(layout: Layout) -> float:
    cells = Counter(cell for p in layout for cell in p.path.cells)
    crossings = sum(n == 2 for n in cells.values())
    rows, cols = zip(*cells)
    span = max(rows) - min(rows) + max(cols) - min(cols)
    topics = Counter(p.entry.story.topic for p in layout)
    return (sum(p.entry.quality for p in layout) / ENTRIES + 0.16 * (crossings - ENTRIES + 1)
            + 0.12 * (span - 2 * (SIZE - 1)) + 0.018 * len(cells)
            - 0.07 * sum((n - ENTRIES / 3) ** 2 for n in topics.values())
            - 0.5 * max(0, 3 - len(topics)))


def number(layout: Layout) -> tuple[list[str], dict[str, Entry], tuple[Slot, ...]]:
    rows = [["#"] * SIZE for _ in range(SIZE)]
    starts = sorted({p.path.cells[0] for p in layout})
    labels = {cell: n for n, cell in enumerate(starts, start=1)}
    # Translate the whole diagram, never individual words. Numbering is invariant.
    ys, xs = zip(*(cell for p in layout for cell in p.path.cells))
    dy = (SIZE - 1 - max(ys) + min(ys)) // 2 - min(ys)
    dx = (SIZE - 1 - max(xs) + min(xs)) // 2 - min(xs)
    entries = {}
    slots = []
    for p in sorted(layout, key=lambda p: (p.path.cells[0], not p.path.across)):
        identifier = str(labels[p.path.cells[0]]) + ("A" if p.path.across else "D")
        cells = tuple((r + dy, c + dx) for r, c in p.path.cells)
        for (r, c), letter in zip(cells, p.entry.answer):
            rows[r][c] = letter
        entries[identifier] = p.entry
        slots.append(Slot(identifier, p.entry.clue, cells))
    return ["".join(row) for row in rows], entries, tuple(slots)
