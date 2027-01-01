"""Only the referee compares an attempt to the hidden key."""
from __future__ import annotations

from .news import Article, Slot, reading_list
from .player import Reader

LIMITS = {"sports": 3, "entertainment": 4, "current_affairs": 6}


def referee(beat: str, turns, key: dict[str, str]) -> dict:
    attempts = []
    misses = solved = 0
    result = None
    while misses < LIMITS[beat]:
        try:
            word, guess = turns.send(result)
        except StopIteration:
            break
        attempts.append({"word": word, "guess": guess})
        result = guess == key[word]
        solved += int(result)
        misses = 0 if result else misses + 1
    return {"persona": beat + "_fan", "attempts": attempts,
            "gave_up": misses == LIMITS[beat], "words_solved": solved}


def play_all(stories: list[Article], slots: tuple[Slot, ...], key: dict[str, str]) -> list[dict]:
    plays = []
    for beat in LIMITS:
        reader = Reader(reading_list(stories, beat))
        plays.append(referee(beat, reader.play(slots), key))
    return plays
