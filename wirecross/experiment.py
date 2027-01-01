"""Prequential training and a paired, frozen evaluation on later editions."""
from __future__ import annotations

import hashlib
import json
from datetime import date, timedelta
from pathlib import Path

from .contract import check as check_contract
from .editor import extract
from .grid import Layout, layouts, number
from .learning import Editor, FEATURES, distance
from .news import Article, BEATS, read_day
from .referee import play_all


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def play(edition: str, stories: list[Article], layout: Layout):
    grid, entries, slots = number(layout)
    key = {label: e.answer for label, e in entries.items()}
    plays = play_all(stories, slots, key)
    words = []
    for s in slots:
        entry = entries[s.id]
        r, c = s.cells[0]
        words.append({"id": s.id, "direction": "across" if s.id.endswith("A") else "down",
                      "row": r + 1, "col": c + 1, "answer": entry.answer, "clue": s.clue,
                      "topic": entry.story.topic, "source": entry.story.source()})
    puzzle = {"puzzle_id": edition, "news_date": stories[0].published_date, "grid": grid,
              "words": words, "plays": plays}
    errors = check_contract(puzzle)
    if errors:
        raise ValueError(f"{edition}: generated puzzle failed format check: {'; '.join(errors)}")
    return puzzle, entries


def scores(puzzle: dict) -> list[int]:
    return [p["words_solved"] for p in puzzle["plays"]]


def mix(layout: Layout) -> str:
    headline = sum(p.entry.headline for p in layout)
    details = [sum(not p.entry.headline and p.entry.story.topic == beat for p in layout) for beat in BEATS]
    return f"{headline} headline names, details S/E/C = {'/'.join(map(str, details))}"


def report_round(i: int, puzzle: dict, previous: Editor, current: Editor,
                 selected: Layout, cold: Layout) -> str:
    results = []
    for p in puzzle["plays"]:
        suffix = f"quit after {len(p['attempts'])}" if p["gave_up"] else "finished"
        results.append(f"{p['persona']}: {p['words_solved']}/8 ({suffix})")
    lines = [f"ROUND {i}  |  {puzzle['news_date']}", "  " + "; ".join(results)]
    for name, before, after in zip(FEATURES, previous.evidence, current.evidence):
        hits = after.hits - before.hits
        attempts = after.attempts - before.attempts
        observation = f"{hits}/{attempts} right" if attempts else "not attempted"
        lines.append(f"  {name:23} {observation:15} {before.probability:.1%} -> {after.probability:.1%}")
    changed = {p.entry.answer for p in selected} - {p.entry.answer for p in cold}
    old = previous.risks(selected)
    new = current.risks(selected)
    shifts = ", ".join(f"{a:.2f} -> {b:.2f}" for a, b in zip(old, new))
    lines += [f"  Played: {mix(selected)}.",
              f"  With no earlier learning: {mix(cold)}; {len(changed)} answers differ.",
              f"  Estimated risk on this grid before -> after update (S/E/C): {shifts}."]
    return "\n".join(lines)


def train(paths: list[Path], out: Path) -> Editor:
    editor = Editor()
    log = ["WIRECROSS / FIVE ONLINE UPDATES\n"
           "Each row shows this round's hits/attempts and the change in estimated solve probability.\n"
           "Headline = answer in the story title. Other answers are details. S/E/C = sports,\n"
           "entertainment, current affairs. No update for clues left untried after a quit.\n"
           "The cold comparison uses the same candidate grids without past feedback; it is not replayed.\n"
           "Risk = expected words outside 5-6. Selection penalizes mean and worst-reader risk.\n"
           "Only updated estimates carry forward; the next edition has different stories."]
    for i, path in enumerate(paths, 1):
        stories = read_day(path)
        slate = layouts(extract(stories), path.stem)
        selected = editor.choose(slate)
        puzzle, entries = play(f"train-{i}", stories, selected)
        updated = editor.learn(entries, puzzle["plays"])
        log.append(report_round(i, puzzle, editor, updated, selected, Editor().choose(slate)))
        editor = updated
        write_json(out / "training" / f"train-{i}.json", puzzle)
        print(f"Train {i}  {path.stem}  {scores(puzzle)}  {mix(selected)}")
    (out / "improvement-log.txt").write_text("\n\n".join(log) + "\n", encoding="utf-8")
    return editor


def stats(values: list[int]) -> dict:
    misses = [distance(n) for n in values]
    return {"in_band": misses.count(0), "plays": len(values),
            "mean_distance": round(sum(misses) / len(misses), 3), "worst_distance": max(misses)}


def evaluate(editor: Editor, paths: list[Path], out: Path) -> list[dict]:
    # Freeze both choices before any guesses. The cold editor differs only in
    # its prior; it cannot benefit from a luckier date, seed or search budget.
    cold = Editor()
    finals = []
    days = []
    for i, path in enumerate(paths, 1):
        stories = read_day(path)
        slate = layouts(extract(stories), path.stem)
        selected, control = editor.choose(slate), cold.choose(slate)
        final, _ = play(f"final-{i}", stories, selected)
        baseline, _ = play(f"cold-{i}", stories, control)
        write_json(out / f"final-{i}.json", final)
        write_json(out / "control" / f"cold-{i}.json", baseline)
        finals.append(final)
        days.append({"date": path.stem, "layouts": len(slate), "cold": scores(baseline),
                     "trained": scores(final), "cold_mix": mix(control), "trained_mix": mix(selected)})
        print(f"Final {i}  {path.stem}  cold {scores(baseline)}  trained {scores(final)}")
    results = {k: stats([x for d in days for x in d[k]]) for k in ("cold", "trained")}
    counts = {feature: {"correct": e.hits, "attempts": e.attempts}
              for feature, e in zip(FEATURES, editor.evidence)}
    write_json(out / "evaluation.json", {"beats": BEATS, "training_counts": counts,
                                         "days": days, "results": results})
    for label, row in results.items():
        print(f"{label}: {row['in_band']}/{row['plays']} in band, mean distance {row['mean_distance']}")
    return finals


def run(news: Path, out: Path, submit_on: date | None = None, robustness: int = 0) -> None:
    if robustness < 0:
        raise ValueError("robustness seed count cannot be negative")
    paths = sorted(news.glob("*.json"))
    if len(paths) != 8:
        raise ValueError("supply exactly eight YYYY-MM-DD.json editions (five training, three unseen)")
    dates = [date.fromisoformat(p.stem) for p in paths]
    if len(set(dates)) != 8 or dates != sorted(dates):
        raise ValueError("the eight editions must be on different days")
    if submit_on and dates[-1] != submit_on - timedelta(days=1):
        raise ValueError("last news date must be the day before submission")
    if out.resolve() == news.resolve():
        raise ValueError("output must not overwrite the input directory")
    editor = train(paths[:5], out)
    finals = evaluate(editor, paths[5:], out)
    template = Path(__file__).with_name("play.html").read_text(encoding="utf-8")
    payload = json.dumps(finals, ensure_ascii=False).replace("<", "\\u003c")
    (out / "play.html").write_text(template.replace("__EDITIONS__", payload), encoding="utf-8")
    manifest = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    write_json(out / "editions.json", manifest)
    if robustness:
        from .robustness import audit

        report = audit(editor, paths[5:], robustness)
        write_json(out / "robustness.json", report)
        cold_row, trained_row = report["results"]["cold"], report["results"]["trained"]
        print(f"Robustness ({robustness} seeds, {report['trials']} paired slates): "
              f"cold {cold_row['in_band']}/{cold_row['plays']} in band, "
              f"trained {trained_row['in_band']}/{trained_row['plays']} in band")
