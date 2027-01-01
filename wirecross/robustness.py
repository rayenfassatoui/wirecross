"""Stability audit: replay the frozen editor against alternate deterministic slates.

The main run uses one seed per date. This audit leaves the trained evidence and
the cold prior untouched, regenerates candidate grids under extra date-derived
seeds, and replays both choices on each final edition for a paired comparison.
"""
from __future__ import annotations

from pathlib import Path

from .editor import extract
from .grid import layouts
from .learning import Editor, distance
from .news import read_day
from .experiment import play, scores, stats


def audit(editor: Editor, paths: list[Path], seeds: int = 5) -> dict:
    if seeds < 1:
        raise ValueError("robustness audit needs at least one alternate seed")
    cold = Editor()
    rows = []
    for path in paths:
        stories = read_day(path)
        entries = extract(stories)
        for seed in range(1, seeds + 1):
            slate = layouts(entries, f"{path.stem}#seed-{seed}")
            trained_layout, cold_layout = editor.choose(slate), cold.choose(slate)
            trained_puzzle, _ = play(f"audit-trained-{path.stem}-{seed}", stories, trained_layout)
            cold_puzzle, _ = play(f"audit-cold-{path.stem}-{seed}", stories, cold_layout)
            rows.append({"date": path.stem, "seed": seed, "layouts": len(slate),
                         "cold": scores(cold_puzzle), "trained": scores(trained_puzzle)})
    results = {
        label: stats([value for row in rows for value in row[label]])
        for label in ("cold", "trained")
    }
    by_seed = []
    for seed in range(1, seeds + 1):
        subset = [row for row in rows if row["seed"] == seed]
        by_seed.append({"seed": seed, **{
            label: stats([value for row in subset for value in row[label]])
            for label in ("cold", "trained")
        }})
    paired = {"trained_better": 0, "tied": 0, "trained_worse": 0}
    for row in rows:
        cold_distance = sum(distance(value) for value in row["cold"])
        trained_distance = sum(distance(value) for value in row["trained"])
        if trained_distance < cold_distance:
            paired["trained_better"] += 1
        elif trained_distance > cold_distance:
            paired["trained_worse"] += 1
        else:
            paired["tied"] += 1
    return {"seeds": seeds, "dates": [path.stem for path in paths], "trials": len(rows),
            "results": results, "by_seed": by_seed, "paired_trials": paired, "rows": rows}
