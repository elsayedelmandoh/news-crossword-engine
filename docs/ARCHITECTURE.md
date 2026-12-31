# Architecture

Modules, data contracts, model calls and run artifacts. This is the contract the code is written against; where it and the code disagree later, the code wins and this file gets corrected in the same commit.

## 1. Module layout

```
src/
├── llm.py                 one client for every model call: provider pick, JSON mode, retries, cost log
├── config.py              policy schema: knobs, types, ranges, steps, defaults
├── news/
│   ├── wikipedia.py       the per-day Current Events spine: event, outlet, cited url
│   ├── discover.py        Google News dated search per desk, plus link decoding to the publisher
│   └── intake.py          merge, body extraction, cache to data/news/<date>.json
├── creator/
│   ├── mine.py            candidate answers per desk, filters, letter coverage
│   ├── layout.py          placement plus fill, run extraction, pruning, budget
│   ├── clue.py            clue generation and the leak checks
│   ├── policy.py          load, clamp, patch, diff
│   └── reflect.py         diagnosis from plays, patch proposal, revert path
├── player/
│   ├── personas.py        the three reading models and their miss limits
│   ├── view.py            strips answers, builds the persona's reading material
│   └── solve.py           word order, pattern check, streaks, play log
├── validate.py            wraps tools/check_puzzle.py and raises on failure
├── loop.py                five rounds, one command
├── final.py               three unseen days, plus the control arm
└── dryrun.py              deterministic stand-in solver for offline runs
```

## 2. Data contracts

**News cache, `data/news/<date>.json`**

```json
{
  "date": "2026-12-30",
  "feeds_used": ["..."],
  "articles": [
    {
      "id": "a17",
      "desk": "sports",
      "headline": "...",
      "standfirst": "...",
      "url": "https://...",
      "published_date": "2026-12-30",
      "body": "..."
    }
  ]
}
```

**Puzzle, `runs/round-N/puzzle.json` and `puzzles/final-N.json`** — exactly the assignment's format: `puzzle_id`, `news_date`, `grid` (nine strings), `words` (eight objects with `id`, `direction`, `row`, `col`, `answer`, `clue`, `topic`, `source`), `plays` (three objects with `persona`, `attempts`, `gave_up`, `words_solved`). The internal puzzle object carries extra fields during the round (candidate provenance, mining score) and they are dropped before the file is written, so the output matches the checker without extra keys.

**Play log, `runs/round-N/plays.json`** — the three plays plus a `diagnostics` block per persona: which desk each attempt came from, the number of revealed letters at the time of the guess, and the pattern shown. This is what the reflection reads; the puzzle file keeps only the fields the format allows.

**Policy, `runs/round-N/policy.before.json` and `policy.after.json`**

```json
{
  "version": 3,
  "answer_obscurity": {"prominence": "standfirst", "min_article_count": 1},
  "max_word_length": 8,
  "desk_mix": {"sports": [2, 3], "entertainment": [2, 3], "current_affairs": [2, 3]},
  "clue_style": "mixed",
  "crossing_density": "high",
  "persona_floor": 2
}
```

**Improvement log, `runs/improvement_log.json`**

```json
{
  "rounds": [
    {
      "round": 1,
      "news_date": "2026-12-25",
      "solved": {"sports_fan": 4, "entertainment_fan": 5, "current_affairs_fan": 6},
      "target": [5, 6],
      "changes": [
        {"knob": "clue_style", "from": "oblique", "to": "mixed", "why": "all three personas missed three of the four oblique clues"}
      ],
      "notes": "left the desk mix alone: the current affairs fan already at target"
    }
  ]
}
```

## 3. Model calls

One client, `src/llm.py`, wraps every call so the rest of the code never talks to a provider directly.

- Provider: Gemini, key from `GEMINI_API_KEY`, sent as a header, never in the repo.
- Model: `gemini-3.1-flash-lite-preview` by default (`GEMINI_MODEL` overrides), with a fallback chain. The free tier caps the newest flash model at 20 requests, so a 429 rotates to the next model in the chain for that call instead of failing the round.
- Every call is JSON-mode with a schema, temperature 0, a fixed seed where the provider supports one, and a capped retry (one retry with the parse error quoted back).
- Every call appends to `runs/llm_calls.jsonl`: purpose, model, prompt hash, tokens in and out, latency, whether the parse succeeded. That file is how the write-up can say what the loop actually cost.

Call budget for one round, roughly: 3 mining calls (one per desk, batched articles), 1 to 2 clue calls (eight clues per call), 24 player calls (eight words times three personas, fewer when a persona gives up early), 1 reflection call. Three final puzzles add about 84 calls. The whole exercise sits comfortably inside a free tier.

## 4. Determinism

- Seeds: `--seed` sets the candidate sampling, the shape family order and any model sampling.
- The news cache is committed per date, so the same date always yields the same corpus even if a feed later changes.
- The player is deterministic at temperature 0; a rerun of the same puzzle produces the same plays, which is what makes the control arm meaningful.

## 5. Validation

`src/validate.py` imports the assignment's `check_puzzle.py` and calls its `check()` directly, so the engine cannot drift from the official rules. It runs at three points: after grid construction, after the puzzle file is written, and as a pre-commit check over `puzzles/`. A GitHub Actions workflow runs it on every push, plus the test suite.

## 6. Tests

- Grid solver: the sample puzzle is parsed and re-derived; the run extractor agrees with the checker on a set of hand-built grids including the failure cases (stray letter, two-letter run, two words touching).
- Player: a play never sees an `answer` field; the miss limits hold; `gave_up` and `words_solved` agree with the attempts.
- Policy: every patch stays inside its declared bounds; a revert produces the earlier file exactly.
- Loop: a two-round offline run with the dry-run solver produces two round folders and two log entries.

## 7. Run artifacts

```
runs/
├── llm_calls.jsonl
├── improvement_log.json
├── round-1/ ... round-5/
└── control/               the round-one policy on the final dates
puzzles/
├── final-1.json
├── final-2.json
└── final-3.json
```
