"""Input boundary. Readers receive text, never an Article or a solution."""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

BEATS = ("sports", "entertainment", "current_affairs")
SIZE = 9
ENTRIES = 8
Cell = tuple[int, int]


def plain(text: str) -> str:
    text = text.replace("’", "'").replace("‘", "'").replace("–", "-").replace("—", "-")
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()


def tokens(text: str) -> list[str]:
    return re.findall(r"[A-Za-z]+|[0-9]+", plain(text).lower())


@dataclass(frozen=True)
class Article:
    title: str
    published_date: str
    topic: str
    url: str
    body: str

    def source(self) -> dict[str, str]:
        return {"title": self.title, "url": self.url, "published_date": self.published_date}


@dataclass(frozen=True)
class Slot:
    """A player's entire view of one entry, including crossing coordinates."""
    id: str
    clue: str
    cells: tuple[Cell, ...]


FIELDS = ("title", "published_date", "topic", "url", "body")


def read_day(path: Path) -> list[Article]:
    day = date.fromisoformat(path.stem).isoformat()
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{path.name}: invalid JSON: {error}") from error
    if not isinstance(entries, list):
        raise ValueError(f"{day}: news file must contain a JSON list")
    stories = []
    seen = set()
    for item in entries:
        if not isinstance(item, dict) or set(item) != set(FIELDS):
            raise ValueError(f"{day}: each news item needs exactly {', '.join(FIELDS)}")
        if not all(isinstance(item[field], str) for field in FIELDS):
            raise ValueError(f"{day}: news item fields must be strings")
        story = Article(**item)
        if story.published_date != day:
            raise ValueError(f"{day}: wrong publication date for {story.title}")
        if story.topic not in (*BEATS, "other") or not story.body.strip() or not story.title.strip():
            raise ValueError(f"{day}: incomplete news item: {story.title}")
        url = urlsplit(story.url)
        if url.scheme not in ("http", "https") or not url.hostname or story.url in seen:
            raise ValueError(f"{day}: invalid or repeated source {story.url}")
        seen.add(story.url)
        stories.append(story)
    if len(stories) < ENTRIES:
        raise ValueError(f"{day}: need at least {ENTRIES} distinct stories")
    return stories


def reading_list(stories: list[Article], beat: str) -> tuple[str, ...]:
    # Include even the stories the editor didn't choose. No links, topic labels,
    # selected story IDs, or precomputed candidate lists cross this boundary.
    return tuple(s.title + "\n" + s.body if s.topic == beat else s.title for s in stories)
