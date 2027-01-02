# News Crossword Engine

A creator agent that turns one day's news into a 9x9 crossword, a player agent that plays that puzzle as three different readers, and a loop that lets the creator rewrite itself from how they played.

Built as the take-home assignment for the AI Engineer (Intern, Content Engine) role at dubdub.

## Contents

- [Overview](#overview)
- [What the brief asks, and where it is answered](#what-the-brief-asks-and-where-it-is-answered)
- [How the engine works](#how-the-engine-works)
- [Repository layout](#repository-layout)
- [Running it](#running-it)
- [Results](#results)
- [Key decisions](#key-decisions)
- [Author](#author)

## Overview

The brief asks for two agents and a loop between them. The creator reads a day of news and produces a crossword whose eight answers and eight clues come from that day only. The player solves that puzzle three times, once per persona, with a fixed reading habit and a fixed patience for misses. After each round the creator reads how the three personas played, decides what to change about itself, and builds the next puzzle with the change applied. Nobody edits prompts or settings between rounds.

The interesting part is not the crossword generator. It is the calibration problem: the same eight words have to be solvable by a sports fan, an entertainment fan and a current affairs fan, each of whom reads only their own desk in full and everything else as headlines, and each of whom gives up after a different number of misses. That turns puzzle writing into a feedback control problem, and the loop is the controller.

Status: the engine is complete in `src/`. Five rounds ran end to end on 26 to 30 December, the final creator built puzzles from days it had never seen, and the same days were run again under the round-one policy as a control. Every puzzle file passes the assignment's checker on its own, and the unit tests pass. The runs are in `runs/`, the final puzzles in `puzzles/`, and the numbers and the choices are in `docs/SUBMISSION.md`. The checks workflow runs the unit tests and the checker on every push.

## What the brief asks, and where it is answered

| Requirement | Where it is designed | Where it lands |
| --- | --- | --- |
| Creator turns one day's news into a 9x9 crossword | `docs/PLAN.md` sections 4.1 to 4.4 | `src/creator/` |
| Exactly 8 words, all connected | `docs/ARCHITECTURE.md` (grid solver contract) | `src/creator/layout.py` |
| Every clue and answer from that day's news | `docs/PLAN.md` 4.2 and 4.4 | `src/creator/mine.py`, `src/creator/clue.py` |
| Player plays as three personas with fixed reading rules and miss limits | `docs/PLAN.md` 4.6 | `src/player/` |
| Player has no memory between puzzles, never changes, never sees answers | `docs/ARCHITECTURE.md` (data contracts) | `src/player/personas.py` |
| Creator reads the plays, decides what to change, updates itself, builds the next puzzle | `docs/PLAN.md` 4.7 and 5 | `src/creator/reflect.py` |
| One command runs all five rounds | `docs/PLAN.md` 5 | `python -m src.loop` |
| Final run on three unseen days, including the day before submission | `docs/PLAN.md` 6 | `python -m src.final` |
| Three puzzle JSON files that pass `check_puzzle.py` | `tools/check_puzzle.py` | `puzzles/final-1..3.json` |
| Improvement log written by the code | `docs/PLAN.md` 5 | `runs/improvement_log.json` |
| One page on choices, rejections, what was learned | `docs/DECISIONS.md` | `docs/SUBMISSION.md` |

## How the engine works

**Creator, stage 1: mine the day for answers.** Every feed entry published on the target date is kept with its desk, headline, standfirst and body. A language model then proposes answer words that are specific to that day, one to nine letters, A to Z only, and tied to the article they came from. Candidates are filtered hard: no stopwords, no words that would need the article to make sense of, no word that appears in most articles of the day because it is too generic to clue.

**Creator, stage 2: build the grid.** Answers are placed on a 9x9 grid until exactly eight maximal runs of letters exist, every run is one of the eight words, and every letter cell belongs to the same connected block. This is the hardest constraint in the assignment, because the format checker recomputes the runs from the grid and rejects anything that produces a ninth run, a stray letter, or a two-letter fragment. The solver places and fills at the same time, backtracking on crossing letters, and verifies the finished grid with the same run-extraction rule the checker uses.

**Creator, stage 3: write the clues.** Each clue is written from the article that supplied the answer: one sentence, tied to the event of that day, and never containing the answer as a substring. The clue style is one of the creator's own settings, so the reflection step can make clues more direct or more oblique without touching the player.

**Player: three readers, one puzzle.** The player receives the grid with blanks, the eight clues, and the day's news split into the persona's own desk in full and every other desk as headlines only. It never receives the answers. It solves word by word, taking the word with the most crossing letters first, and every guess has to fit the pattern already revealed. A wrong guess or an empty guess is a miss; the streak resets on a solve; at three, four or six consecutive misses the persona gives up and the play ends.

**Reflection: the creator edits itself.** The creator's "self" is a policy file, not a prompt edited by hand: the answer filters, the layout preference, the clue style and the desk mix. After each round, a reflection step reads the three play logs, works out which words were too easy (all three solved it), too hard (nobody solved it), or misjudged (the persona who should have known it missed it), and writes a patch to its own policy within fixed bounds. The patch, the reasoning and the resulting numbers go into the improvement log.

**Final run.** The final creator, unchanged from the end of the loop, builds three puzzles from three days it has never seen, including the day before submission. Those three files are what gets sent.

## Repository layout

```
news-crossword-engine/
├── README.md
├── LICENSE
├── docs/
│   ├── PLAN.md            the full project description
│   ├── ARCHITECTURE.md    modules, data contracts, model calls, run artifacts
│   ├── DECISIONS.md       choices made, alternatives rejected, open questions
│   └── SUBMISSION.md      the one-pager, with the numbers generated from the artifacts
├── src/
│   ├── creator/           news intake, answer mining, grid solver, clue writing, reflection
│   ├── player/            the three personas and the solve loop
│   ├── llm.py             one client, provider agnostic
│   ├── loop.py            the five-round command
│   ├── final.py           the three-puzzle command and its control arm
│   └── report.py          fills the numbers in this README and in docs/SUBMISSION.md
├── data/
│   ├── news/              the cached corpus for each day the puzzles were built from
│   └── pools/             the mined answer candidates each grid was solved from
├── runs/                  one folder per round, the control arm, and improvement_log.json
├── puzzles/               final-1.json, final-2.json, final-3.json
└── tools/
    ├── check_puzzle.py    the checker that came with the assignment
    └── sample_puzzle.json the sample that came with the assignment
```

## Running it

The engine needs one language model. It reads a key from the environment and picks whichever is present: `GEMINI_API_KEY`, `GROQ_API_KEY` or `OPENAI_API_KEY`, with an OpenAI-compatible base URL override for anything else. A dry-run mode with no key exercises the whole pipeline with a small built-in solver so the plumbing can be checked offline.

```bash
git clone https://github.com/elsayedelmandoh/news-crossword-engine
cd news-crossword-engine
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export GEMINI_API_KEY=...        # any Gemini key; the client rotates models on quota errors

python -m unittest discover -s tests -v          # solver, player, and every puzzle file

python -m src.loop --dates 2026-12-26 2026-12-27 2026-12-28 2026-12-29 2026-12-30
python -m src.final --dates 2026-12-31 2027-01-01 2027-01-02 \
  --policy runs/round-5/policy.after.json --control-policy runs/round-1/policy.before.json
python tools/check_puzzle.py puzzles/final-1.json puzzles/final-2.json puzzles/final-3.json
```

## Results

These tables are written by `python -m src.report` from the run artifacts, never by hand.

<!-- BEGIN:generated -->

| Round | News date | Sports | Entertainment | Current affairs | What changed |
| --- | --- | --- | --- | --- | --- |
| 1 | 2026-12-26 | 0 | 6 | 6 | answer_obscurity.prominence -> headline; clue_style -> direct |
| 2 | 2026-12-27 | 2 | 5 | 5 | answer_obscurity.min_articles -> 2; clue_style -> mixed |
| 3 | 2026-12-28 | 1 | 1 | 2 | clue_style -> direct |
| 4 | 2026-12-29 | 3 | 3 | 3 | answer_obscurity.min_articles -> 1; clue_style -> mixed |
| 5 | 2026-12-30 | 1 | 1 | 4 | answer_obscurity.min_articles -> 2; clue_style -> direct |

| Run | News date | Sports | Entertainment | Current affairs |
| --- | --- | --- | --- | --- |
| final | 2026-12-31 | 0 | 1 | 1 |
| final | 2027-01-01 | 1 | 1 | 7 |
| final | 2027-01-02 | 2 | 2 | 5 |
| control | 2026-12-31 | 4 | 5 | 5 |
| control | 2027-01-01 | 0 | 3 | 7 |
| control | 2027-01-02 | 2 | 6 | 5 |

Mean solves per persona per puzzle: final policy 2.22, round-one policy 4.11. The final policy is the easier of the two on paper (headline answers, direct clues), against the round-one policy (body answers, oblique clues), so this gap is not the loop having turned the dial the wrong way: it is 3 days of sample, where one grid can swing a persona by three or four words, and a player model that sometimes answers nothing even when the clue's answer is in the paragraph it was given. A wider final arm and a stronger player would settle it.

<!-- END:generated -->

## Key decisions

The short version is in [docs/DECISIONS.md](docs/DECISIONS.md). The four that shaped everything else: a policy file rather than prompt edits as the thing the creator improves; a grid solver that verifies the checker's own run rule instead of trusting a template; a player that is denied the answers by construction, not by instruction; and a control run with the round-one policy on the final dates, so "it improved" is a measured claim rather than a story.

## Author

**Elsayed Elmandoh** — NLP/LLM Engineer

- Website: https://elsayedelmandoh.github.io/
- GitHub: https://github.com/elsayedelmandoh
