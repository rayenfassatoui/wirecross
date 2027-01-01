"""An online calibration model; there is no player in the selection path."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from .editor import Entry
from .grid import Layout, editorial_score
from .news import BEATS, ENTRIES

FEATURES = ("headline / own beat", "headline / other beat", "detail / own beat", "detail / other beat")


def feature(entry: Entry, beat: str) -> int:
    return 2 * int(not entry.headline) + int(entry.story.topic != beat)


def distance(score: int) -> int:
    return max(0, 5 - score, score - 6)


@dataclass(frozen=True)
class Evidence:
    hits: int = 0
    attempts: int = 0

    @property
    def probability(self) -> float:
        # Same weak Beta(2,1) prior in every cell; no initial difficulty order.
        return (2 + self.hits) / (3 + self.attempts)


@lru_cache(maxsize=4096)
def expected_miss(probs: tuple[float, ...]) -> float:
    """Poisson-binomial expected distance from the 5–6 band, not just its mean.

    Independence and full completion are approximations. We evaluate real stops
    against the band and do not label the remaining, unattempted clues as misses.
    """
    dist = [1.0] + [0.0] * ENTRIES
    for i, p in enumerate(probs, 1):
        for n in range(i, 0, -1):
            dist[n] = dist[n] * (1 - p) + dist[n - 1] * p
        dist[0] *= 1 - p
    return sum(mass * distance(n) for n, mass in enumerate(dist))


@dataclass(frozen=True)
class Editor:
    evidence: tuple[Evidence, ...] = (Evidence(),) * len(FEATURES)

    def learn(self, entries: dict[str, Entry], plays: list[dict]) -> Editor:
        counts = list(self.evidence)
        for play in plays:
            beat = play["persona"].removesuffix("_fan")
            for attempt in play["attempts"]:
                entry = entries[attempt["word"]]
                k = feature(entry, beat)
                hit = int(attempt["guess"] == entry.answer)
                counts[k] = Evidence(counts[k].hits + hit, counts[k].attempts + 1)
        return Editor(tuple(counts))

    def risks(self, layout: Layout) -> list[float]:
        probabilities = [e.probability for e in self.evidence]
        return [expected_miss(tuple(sorted(probabilities[feature(p.entry, beat)] for p in layout)))
                for beat in BEATS]

    def choose(self, slate: list[Layout]) -> Layout:
        def value(layout):
            risks = self.risks(layout)
            # Avoid buying a good average by sacrificing a single persona.
            return editorial_score(layout) - 4 * (sum(risks) / len(risks) + max(risks))
        return max(slate, key=value)
