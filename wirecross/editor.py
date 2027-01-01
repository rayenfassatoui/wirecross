"""Extract news names and compile clues without asking a model for facts."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .news import Article, SIZE, plain, tokens

# Prefer names to sentence-initial determiners, job titles or mere calendar words.
SKIP = frozenset("""
A An The And That This Her His Their These There Who Where When Which What They You
Its For From With Without About Before After Despite Under Over Through Against While
Later First Last Former New Next Now Both Just Among Another One Two Three Four Five
Six Seven Eight Nine Some Others More Less But How Only During Also Earlier Then Other
Each Every Ahead Even Top All Several Many Nearly Almost Most Since Back Following
However Meanwhile According Already Still Neither Either Formerly Previously
Monday Tuesday Wednesday Thursday Friday Saturday Sunday January February March April
May June July August September October November December Year Day Week Today Yesterday
Prime Chief Deputy Minister Ministers Leader State President National Government Indian
States Assembly House Home Affairs Film Actor Actress Singer Director Coach Captain
Star Fans Series Open Final League Cup Match Team Test Tests Games Ground Stadium
World International Trophy Season Player Bank Office Officials Police Court High Justice
""".upper().split())
NAME = re.compile(r"(?<![\w-])[A-Z][A-Za-z]{2,8}(?![\w-])")
SUBJECT_VERB = re.compile(
    r"(?:won|led|scored|beat|announced|said|called|launched|played|took|"
    r"backed|defeated|signed|returned|shared|made|joined|told|met|urged|"
    r"posted|directed|warned|finished|earned|replaced|named|wrote|hit)\b"
)
PERSON = re.compile(
    r"([A-Z][a-z]{2,}) ([A-Z][a-z]{2,}) "
    r"((?:won|led|scored|beat|said|played|plays|took|signed|shared|made|urged|"
    r"posted|directed|finished|earned|wrote|hit|marked|defended|praised|struck)\b.+)"
)


@dataclass(frozen=True)
class Entry:
    story: Article
    answer: str
    clue: str
    headline: bool
    quality: float
    mentions: frozenset[str]


def phrase(text: str, match: re.Match) -> str:
    """Use a question only when the sentence supports the transformation."""
    before, after = text[:match.start()], text[match.end():]
    if not before and after.startswith("'s "):
        return f"Whose {after[3:]}?"
    if not before and SUBJECT_VERB.match(after.lstrip()):
        return f"Who{after}?"
    person = PERSON.fullmatch(text)
    if person and match.start() in (0, person.start(2)):
        other = person[2] if not before else person[1]
        if other.upper() not in SKIP:
            return f"{other} who {person[3]}"
    return before + "___" + after


def standalone(clue: str, previous: str) -> str:
    """Restore a missing time reference or the unit of an elliptical count."""
    if re.search(r"\bthe (?:following|previous|same|next) (?:morning|day|night|week)\b", clue, re.I):
        if previous and len(previous) + len(clue) <= 160:
            return previous + " " + clue
    number = re.match(r"Another [\d,]+(?= (?:would|will|were|are|have|had)\b)", clue)
    units = re.findall(r"\b\d[\d,]* ([a-z]+)\b", previous) if number else []
    if len(units) == 1 and units[0].endswith("s"):
        return number[0] + " " + units[0] + clue[number.end():]
    return clue


def extract(stories: list[Article]) -> list[Entry]:
    result = []
    for story in stories:
        title = set(tokens(story.title))
        best = {}
        sentences = re.split(r"(?<=[.!?])\s+", plain(story.body))
        for position, sentence in enumerate(sentences):
            text = sentence.strip().rstrip(".?!")
            if not 7 <= len(text.split()) <= 20 or len(text) > 120:
                continue
            if re.match(r"(?:His|Her|Their|He|She|They|It|Its|This|That|There)\b", text):
                continue  # the antecedent wouldn't travel with the clue
            names = list(NAME.finditer(text))
            for match in names:
                answer = match[0].upper()
                if answer in SKIP or len(answer) > SIZE:
                    continue
                clue = phrase(text, match)
                if position:
                    clue = standalone(clue, sentences[position - 1])
                if answer in re.sub("[^A-Z]", "", clue.upper()):
                    continue
                mentions = frozenset(word.upper() for word in tokens(clue))
                # A surviving named anchor or number makes the fact identifiable.
                anchors = {m[0].upper() for m in names} - SKIP - {answer}
                if not anchors and not any(c.isdigit() for c in text):
                    continue
                headline = answer.lower() in title
                context = len({w for w in title if len(w) > 2 and w.upper() in mentions and w.upper() not in SKIP})
                quality = (1.1 * headline + 0.45 * (position == 0) + 0.22 * min(context, 3)
                           + 0.22 * ("___" not in clue) + 0.12 * (4 <= len(answer) <= 7)
                           - 0.008 * max(0, len(clue) - 80))
                if answer not in best or quality > best[answer].quality:
                    best[answer] = Entry(story, answer, clue, headline, quality, mentions)
        result.extend(best.values())
    return result
