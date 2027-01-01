"""A fixed retrieval player. No import of the editor, referee or learner."""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

from .news import Cell, Slot, plain, tokens

COMMON = frozenset("""
a an the with for of and but not to on in at as from by is are has had have was were
its his her she he their they that this it him who where which when what how did all
or after about while during before into out over up will would than also said more new whose
""".split())


def stem(word: str) -> str:
    """Fold common English suffixes so singular/plural clues can meet in the text."""
    lowered = word.lower()
    if len(lowered) > 4 and lowered.endswith("ies"):
        folded = lowered[:-3] + "y"
    elif len(lowered) > 4 and lowered.endswith(("ses", "xes", "zes", "ches", "shes")):
        folded = lowered[:-2]
    elif len(lowered) > 3 and lowered.endswith("s") and not lowered.endswith(("ss", "us", "is")):
        folded = lowered[:-1]
    elif len(lowered) > 5 and lowered.endswith("ing"):
        folded = lowered[:-3]
    elif len(lowered) > 4 and lowered.endswith("ed"):
        folded = lowered[:-2]
    else:
        folded = lowered
    return lowered if len(folded) < 3 or folded in COMMON else folded


@dataclass(frozen=True)
class Guess:
    text: str
    confidence: float


class Reader:
    def __init__(self, articles: tuple[str, ...]):
        sentences = [line for article in articles for line in re.split(r"\n|(?<=[.!?])\s+", article)]
        self.passages = [re.findall(r"[A-Za-z]+|[0-9]+", plain(s)) for s in sentences]
        self.terms = [{stem(word) for word in words if word.lower() not in COMMON}
                      for words in self.passages]
        df = Counter(t for terms in self.terms for t in terms)
        self.idf = {t: 1 + math.log((1 + len(sentences)) / (1 + count)) for t, count in df.items()}

    def retrieve(self, slot: Slot) -> list[Guess]:
        """Score visible tokens by lexical evidence and the neighbours of a gap."""
        query = {stem(word) for word in tokens(slot.clue)}
        left, gap, right = slot.clue.partition("___")
        left_words, right_words = tokens(left), tokens(right)
        prior = stem(left_words[-1]) if gap and left_words else None
        following = stem(right_words[0]) if right_words else None
        scores = {}
        for words, terms in zip(self.passages, self.terms):
            overlap = query & terms
            if not overlap:
                continue
            relevance = sum(self.idf[w] for w in sorted(overlap)) / math.sqrt(len(terms))
            for i, raw in enumerate(words):
                word = raw.lower()
                if len(word) != len(slot.cells) or not raw.isalpha() or stem(word) in query or word in COMMON:
                    continue
                neighbours = int(i > 0 and stem(words[i - 1]) == prior)
                neighbours += int(i + 1 < len(words) and stem(words[i + 1]) == following)
                score = relevance + 1.7 * neighbours + 0.6 * raw[0].isupper()
                if score >= 2.0:
                    scores[word] = max(scores.get(word, 0), score)
        return [Guess(w.upper(), score) for w, score in sorted(scores.items(), key=lambda p: -p[1])]

    @staticmethod
    def propose(slot: Slot, options: list[Guess], ink: dict[Cell, str]) -> Guess:
        fixed = [(i, ink[cell]) for i, cell in enumerate(slot.cells) if cell in ink]
        valid = (g for g in options if all(g.text[i] == letter for i, letter in fixed))
        top = next(valid, None)
        if not top:
            return Guess("", 0)
        runner_up = next(valid, Guess("", 0))
        margin = top.confidence - runner_up.confidence
        if margin < 0.01 and not fixed:
            return Guess("", 0)
        return Guess(top.text, top.confidence + 0.4 * margin + len(fixed))

    def play(self, slots: tuple[Slot, ...]):
        """Yield one attempt, receive just a boolean. Ink is private to this play."""
        untried = {slot: self.retrieve(slot) for slot in slots}
        ink = {}
        while untried:
            choices = ((s, self.propose(s, guesses, ink)) for s, guesses in untried.items())
            slot, guess = max(choices, key=lambda choice: choice[1].confidence)
            del untried[slot]
            correct = yield slot.id, guess.text
            if correct:
                ink.update(zip(slot.cells, guess.text))
