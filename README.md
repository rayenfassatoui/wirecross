# Wirecross

[![CI](https://github.com/rayenfassatoui/wirecross/actions/workflows/ci.yml/badge.svg)](https://github.com/rayenfassatoui/wirecross/actions/workflows/ci.yml)

An eight-story news crossword that learns which details readers can solve. The editor learns from recorded play; the three simulated readers do not learn, remember previous puzzles or see the answers.

Everything runs offline with **Python 3.9+ and its standard library**. No packages, model downloads, network calls or API keys are needed.

## Quick start

From the repository root:

```sh
python3 -m wirecross --submit-on 2027-01-01
```

This trains on **24–28 December 2026**, freezes the editor and evaluates it on **29–31 December 2026**. The date guard checks that the last edition is the day before submission; it does not depend on the machine clock. For an ordinary replay without the date guard, run `python3 -m wirecross`.

| Command | Purpose |
|---|---|
| `python3 -m wirecross --submit-on 2027-01-01` | Reproduce the five training rounds and three final editions |
| `python3 -m wirecross --submit-on 2027-01-01 --robustness 5` | Also run the five-seed stability audit |
| `python3 -m unittest discover -s tests -v` | Run all 22 regression, robustness and end-to-end tests |
| `python3 -m wirecross --news path/to/editions --out another-run` | Run on another set of eight daily news files |

To repeat the assignment's external format check, put the supplied `check_puzzle.py` alongside this README and run:

```sh
python3 check_puzzle.py build/final-1.json build/final-2.json build/final-3.json
```

The original checker, sample and assignment PDF are not redistributed. This repository includes its own contract check in `wirecross/contract.py` and validates every generated puzzle before writing it.

## What to inspect

| Path | What it contains |
|---|---|
| `build/play.html` | Offline player. Play any edition manually or choose **Watch a reader** to step through a recorded attempt. Works locally with no server. |
| `build/final-1.json`, `final-2.json`, `final-3.json` | Final grids, clues, sources and complete plays for 29–31 December. |
| `build/improvement-log.txt` | The five online feedback updates, including what changed and the cold comparison. |
| `build/evaluation.json` | Paired cold-start vs trained evaluation summary. |
| `build/robustness.json` | Five-seed stability audit of the frozen editor. |
| `build/training/`, `build/control/` | Training puzzles and cold-start control puzzles behind the logs. |
| `build/submission/` | Final three puzzles, improvement log and one-page summary PDF. |
| `tests/` | 22 tests, including a byte-identical rebuild check. |
| `news/` | 96 curated short news briefs across eight days. |

## Results

### Final paired evaluation

Scores are words solved per persona in the order **sports / entertainment / current affairs**.

| Date | Cold start | Trained editor |
|---|---|---|
| 29 Dec 2026 | 8 / 7 / 7 | 6 / 6 / 6 |
| 30 Dec 2026 | 8 / 7 / 7 | 6 / 5 / 6 |
| 31 Dec 2026 | 8 / 6 / 6 | 5 / 5 / 6 |

- **Cold start:** 2/9 plays in the 5–6 target band, mean distance 1.111, worst distance 2.
- **Trained editor:** 9/9 plays in band, mean distance 0.000, worst distance 0.

The cold and trained choices are both locked before either puzzle is played, and both pick from the same candidate slate.

### Five-seed robustness audit

The frozen editor is replayed on the same three final dates under five extra deterministic candidate seeds, with no retuning:

- Cold: **32/45** plays in band, mean distance **0.311**.
- Trained: **42/45** plays in band, mean distance **0.067**.
- Paired slates: trained better on **10/15**, tied on **5/15**, worse on **0/15**.
- Every seed improved on the cold baseline.

These are simulator results on three dates, not a human trial.

### What the training rounds learned

Across the five training rounds, the four evidence cells ended at:

| Feature cell | Correct / attempts | Learned probability |
|---|---:|---:|
| Headline / own beat | 22 / 22 | 96.0% |
| Headline / other beat | 38 / 44 | 85.1% |
| Detail / own beat | 18 / 18 | 95.2% |
| Detail / other beat | 0 / 35 | 5.3% |

Only attempted clues update the model. A blank guess is a miss; an unattempted clue is not an observation.

## How it works

1. **News to entries (`wirecross/editor.py`).** Finds 3–9 letter capitalised terms in each report, keeps a grounded question or a single blank in the source sentence, restores previous-sentence context for relative dates and counts, and rejects answers that leak into their own clue. `wirecross/contract.py` checks every generated puzzle against the submission format before writing.
2. **Entries to grids (`wirecross/grid.py`).** Uses a letter index, dated deterministic restarts and bounded backtracking. Every inserted word crosses a placed word. The search rejects side contact, merged ends, reuse of a story or answer, and clues that contain another answer even as a substring across punctuation. Grid numbering follows reading order.
3. **A blind reader (`wirecross/news.py`, `wirecross/player.py`).** Every persona sees all twelve headlines; only its own beat includes the article bodies. The reader folds common English suffixes so singular and plural forms can meet, ranks candidate words of the right length by inverse document frequency, adjacent clue words and confirmed crossing letters, and tries its most confident remaining clue. The referee (`wirecross/referee.py`) returns only correct/incorrect. Only a correct guess writes letters to the board. Three, four or six consecutive misses end the respective plays; every play starts from scratch.
4. **A small online model (`wirecross/learning.py`).** Four Beta–Bernoulli cells start at Beta(2,1), indexed by whether the answer is in the headline and whether the reader follows the story's beat. Each observed attempt updates one hit or miss count. Neither dates, answers, nor round numbers are memorised.
5. **Selection (`wirecross/learning.py`).** For each candidate layout it convolves the eight per-persona solve probabilities into an expected distance from the 5–6 target band, then ranks layouts by editorial quality minus four times the sum of average and worst-persona risk. The cold editor starts with identical priors and choices are locked before any play. The selection path never calls the reader or sees guesses for an unplayed grid.

## Honest limits

- The risk calculation treats attempts as independent and does not predict the exact quitting order; the actual evaluation does enforce consecutive-miss limits.
- The reader is a lexical model, not a language model: it has no world knowledge and attempts each clue at most once. For example, on 30 December it ranked `HOME` above `PUNE` for a Pune traffic clue because of word overlap, even though `PUNE` was in a headline.
- The news inputs are short curated local briefs rather than full publisher articles, and final evaluation covers three dates and simulated readers only.
- Improvement is real inside this simulator and survives the five-seed audit, but should still be validated with fresh dates and human solvers.

## Repository map

```text
wirecross/
  __main__.py     CLI and --submit-on / --robustness options
  news.py         Input validation, Article/Slot types and reading-list boundary
  editor.py       Clue and answer extraction
  grid.py         Layout search, leak checks, editorial score and numbering
  player.py       Deterministic retrieval reader
  referee.py      Persona limits and play loop
  learning.py     Beta–Bernoulli evidence and risk-aware selection
  experiment.py   Training rounds, frozen evaluation and output writing
  robustness.py   Five-seed stability audit
  contract.py     Built-in puzzle format validator
  play.html       Offline browser viewer/player template
news/             Eight YYYY-MM-DD.json files, 12 briefs each
tests/            Unit, end-to-end and robustness tests
build/            Generated artifacts and submission bundle
.github/          CI workflow (Python 3.9 and 3.12)
```

## Bring another week of news

```sh
python3 -m wirecross --news path/to/editions --out another-run
```

Supply exactly eight `YYYY-MM-DD.json` files, each a JSON array of distinct reports with fields `title`, `topic`, `published_date`, `url` and `body`. Allowed topics are `sports`, `entertainment`, `current_affairs` and `other`. The first five dates train the model; the final three evaluate it. Malformed or impossible editions raise a clear error instead of silently substituting a date.

## Data and provenance

The included wire consists of **96 original short English news briefs** based on reporting by *The Indian Express*. Each includes the publication date, source headline and article URL. The body is the complete local brief, **not** a copy of the publisher's full article. They are curated news inputs, not prewritten clues, target words, difficulty labels or player answers. The engine never scrapes sites during a run.
