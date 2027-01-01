# Wirecross

An eight-story news crossword that learns which details readers can solve. The editor learns; the three readers do not. Everything runs offline with Python 3.9+ and its standard library. No packages, model downloads, network calls or API keys.

## Reproduce the submission

From the repository root:

```sh
python3 -m wirecross --submit-on 2027-01-01
```

The command trains on 24–28 December 2026, freezes the editor and evaluates it on 29–31 December. The date guard checks the inclusion of the day before submission, not the machine's current clock. For an ordinary replay, `python3 -m wirecross` works on any date.

- Open **`build/play.html`** in a browser. Play any edition or choose **Watch a reader** to step through a recorded attempt, including misses and early quits; the reader scorecard appears above the clue list. The page works locally. Opening a source link is optional.
- **`build/final-1.json`**, **`final-2.json`** and **`final-3.json`** contain the grids, clues, sources and complete plays. The files contain solutions; the reader process never takes these files as input.
- **`build/improvement-log.txt`** shows the five feedback updates. **`build/evaluation.json`** compares each frozen choice with a cold start on the same slate. `training/` and `control/` under `build/` contain the underlying attempts. `editions.json` records the input hashes.
- Add `--robustness 5` to the command, or run `python3 -m wirecross --submit-on 2027-01-01 --robustness 5`, to also write **`build/robustness.json`**. The frozen editor and cold prior are replayed against the same final dates under five extra date-derived candidate seeds, with no retuning. On the included wire the trained choice is in band on **42/45** plays versus **32/45** cold (mean distance 0.067 vs 0.311; better on 10 of 15 paired slates, tied on 5, worse on none).

Run the regression, robustness and end-to-end tests with `python3 -m unittest discover -s tests -v`. They include a byte-for-byte rebuild check, a built-in copy of the puzzle contract and the multi-seed audit structure. To repeat the external format check, put the original `check_puzzle.py` from the assignment alongside this README, then run:

```sh
python3 check_puzzle.py build/final-1.json build/final-2.json build/final-3.json
```

The original checker and example are not redistributed. Neither is needed to generate or play the puzzles.

## What actually learns?

1. **News to entries.** `editor.py` looks for 3–9 letter capitalised terms in each report, retaining a grounded question or a single blank in the source sentence. It favours short clues with identifiable context and restores the previous sentence for relative dates when space allows. An answer must not appear inside any clue, its own or another, even across punctuation. `contract.py` checks every generated puzzle against the submission format before it is written.
2. **Entries to grids.** `grid.py` uses a letter index, dated random restarts and bounded backtracking. Every insertion crosses a placed word. The search rules out side contact, merged ends, a second use of a story and giving away an answer in another clue, including substrings across punctuation. It numbers shared starts once, in reading order. The resulting layouts have not been played.
3. **A blind reader.** `news.py` hands out every headline from the edition, even those that did not make the grid. Only a reader's own beat includes the article bodies. `player.py` folds common English suffixes so singular and plural forms meet, then ranks visible words of the right length by inverse document frequency, nearby words and confirmed crossings. It tries the most confident remaining clue. The referee sends back one bit, correct or not. Only a correct guess adds its own letters to the reader's board. Three, four or six consecutive misses end the respective plays. Each play starts from scratch.
4. **A small online model.** `learning.py` pools evidence by two observable features: is the name in its headline, and does this reader follow the story's beat? Four Beta–Bernoulli cells start identically at Beta(2,1). A right or wrong attempt increments one count. A blank is a miss; an unattempted clue is not an observation. Neither the date, the answer itself nor the round number is memorised.
5. **The selection decision.** Convolve eight Bernoulli probabilities per persona to estimate the expected distance of its score from the interval [5,6]. Rank by editorial quality minus four times the sum of average and worst-persona risk. This discourages making one reader miserable to flatter the average. The cold editor starts with identical risks for all grids. Selection never calls the reader or sees guesses for an unplayed grid.

The risk model approximates attempts as independent and does not predict the precise quitting order. The actual evaluation does enforce it. The log shows how the estimated risk changes, and what the editor would have chosen without previous rounds. Only the three later dates measure improvement, with both decisions locked before either grid is played.

## Bring another week of news

Use `python3 -m wirecross --news path/to/editions --out another-run`. Supply eight `YYYY-MM-DD.json` files, each an array of distinct reports with the fields `title`, `topic`, `published_date`, `url` and `body`. Allowed topics: `sports`, `entertainment`, `current_affairs`, `other`. The first five dates train the model, the final three evaluate it. Use enough short reports with named people, places and teams to fit eight distinct stories. An impossible edition reports an error instead of substituting a different date.

The included wire consists of 96 original short English news briefs based on reporting by *The Indian Express*. Each includes the publication date, source headline and article URL. The body is the complete local brief, **not** a copy of the publisher's full article. These are curated news inputs, not prewritten clues, target words, difficulty labels or player answers. The engine does not scrape sites during a run. Its quality depends on what the news desk includes and on the limits of English name extraction.
