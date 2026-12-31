# Project plan: a self-improving news crossword engine

This document is the full description of the project: what the assignment constrains, how the engine is put together, what the creator is allowed to change about itself, and how the result is measured. It is written before the code so that the design can be reviewed first.

## 1. The problem, stated plainly

Take one day of news. Produce a crossword: nine by nine, exactly eight words, all connected, every answer and every clue taken from that day's news. Then play that crossword three times as three readers with different habits: a sports fan, an entertainment fan and a current affairs fan. Each reads full articles only in their own area, reads everything else as headlines, and gives up after 3, 4 or 6 consecutive misses. The target is that each of them solves 5 or 6 of the 8 words.

Then do it again on another day, with a creator that has read how they played and changed itself because of it. Five rounds, no human edits in between. Finally run the last creator on three days it has not seen and ship those three puzzles.

The crossword is the easy half. The control problem is the hard half: the same eight words have to sit in a narrow band of difficulty for three readers who know different things, and the only lever the creator has is what it chooses to write.

## 2. The hard constraints, read off the brief and the checker

These are non-negotiable, and several of them are stricter than they look.

**Grid and words**
1. Nine rows of nine characters, `A-Z` or `#`.
2. Exactly eight words, with unique ids and unique answers.
3. Every answer is at least three letters, A to Z only.
4. All letter cells form one connected block (four-way adjacency).
5. The set of maximal letter runs in the grid must equal the eight listed words, exactly.

Constraint 5 is the one that catches generators. The checker does not read the word list and trust it; it walks the grid, finds every run of two or more letters in both directions, numbers them in reading order, and compares that set against the `words` array. Consequences:

- A stray letter outside any word is a failure, either as an extra run or as a disconnected cell.
- A run of two letters is a failure, because every run must match a listed word and listed answers must be at least three letters.
- Two words placed side by side with no `#` between them merge into one run and fail.
- Word ids are not free text: the number is the order of the start cell in a top-to-bottom, left-to-right scan, and the letter is `A` for across or `D` for down. So `1D` means "the run that starts at the first numbered cell, going down".

**Clues and sources**
6. A clue may not contain its own answer as a substring once non-letters are stripped. "Budget" cannot appear in a clue for `BUDGET`.
7. Every word carries a source with an `http` url and a `published_date` equal to the puzzle's `news_date`.

**Plays**
8. Exactly one play per persona, and only the three named personas.
9. The attempts stop at the persona's miss limit: no attempt may follow the miss that triggers giving up.
10. `gave_up` must equal whether the streak reached the limit, and `words_solved` must equal the number of correct guesses in the attempts.

**Process**
11. One command runs all five rounds; no edits to prompts, code or settings between rounds.
12. The final three puzzles come from days the creator has not seen.

## 3. System overview

```
                    ┌──────────────────────── creator (per round) ────────────────────────┐
  news feeds ──────▶│ intake ──▶ answer mining ──▶ grid solver ──▶ clue writing ──▶ puzzle │
   (per desk)       │   │             ▲                │               ▲                  │
                    │   │        policy.json           │          policy.json             │
                    └───┼─────────────┼────────────────┼───────────────┼──────────────────┘
                        │             │                │               │
                        │        ┌────┴────────────────┴───────────────┴────┐
                        │        │ reflection: read plays, diagnose, patch │
                        │        └────────────────────▲────────────────────┘
                        │                             │
                        └──────────────▶ player agent (3 personas) ── plays.json
```

Round `n` writes a puzzle, the player plays it three times, the reflection step patches the policy, and round `n+1` uses the patched policy. The player is never patched. The puzzles are the only thing that crosses from the creator to the player, and the plays are the only thing that crosses back.

## 4. Components

### 4.1 News intake

The five rounds run on past days, so the intake cannot depend on a feed that only carries the latest items. It works in three layers:

1. **The day's spine: Wikipedia's Current Events portal.** Each date has a page that groups the day's events by desk (armed conflicts and politics, business, sport, entertainment), each line citing the outlet that reported it. That gives the day's actual events, per desk, for any past date, and it is stable enough to cache.
2. **Article discovery: Google News' dated search.** For each desk, a query with `after:` and `before:` returns that day's real headlines with their outlet and publication date, and each Google link is decoded to the publisher's own url. This is what turns "an event happened" into "these articles covered it", with a url the puzzle can cite. (GDELT was tried first and dropped: one request every five seconds pushed a single day's intake past two minutes.)
3. **Bodies: extracted and cached.** Article text is pulled and cached as `data/news/<date>.json`, so a re-run of the loop is reproducible and does not re-fetch.

RSS feeds are kept only as a freshness check for the current date, never as the source for a past round. If a desk comes back thin on a given day (holidays are real), the intake widens to the desk's backup queries and records what it used. A day that cannot fill all three desks is a hard error, not a silently degraded puzzle.

### 4.2 Answer mining

The creator needs eight answers that a person could plausibly know from that day's news. Mining is a language model pass over each article: headline, standfirst and first paragraphs, asked for candidate answers that are specific to the event, not the general subject. Each candidate comes back with the word, the desk, and the fact from the article that makes it cluable.

The filter is where most of the quality lives, and it is one of the things the creator can change about itself:

- single token, 3 to 9 letters, A to Z only, no proper-noun fragments, no abbreviations that need punctuation;
- not a stopword, not a generic news word (`MINISTER`, `SEASON`, `MARKET`), which is measured by how many of the day's articles contain it;
- cluable from one sentence of the article without naming the word;
- a letter-coverage bonus for words containing rare letters, because crossings need overlap.

The pool matters more than it sounds: crossings are letter constraints, and eight answers that share almost no letters cannot interlock. Mining aims for 60 to 150 usable candidates per day so the grid solver has room.

### 4.3 Grid solver

The solver builds the layout and the fill together, because they constrain each other.

1. Pick a target shape family from the policy: for example four across and four down, or three across and five down.
2. Place the first word, then each next word must cross a letter already on the grid at a matching letter.
3. After every placement, run the checker's own run extraction on the partial grid. If it already shows a run that is not one of the placed words, or a two-letter fragment, or a letter that can never join a run, prune the branch.
4. Fill each slot from the candidate pool that matches the letters fixed by crossings. No candidate means backtrack.
5. Stop at exactly eight runs, one connected block, all runs three letters or longer.

A node budget and a restart policy keep this bounded: if a shape family cannot be filled in the budget, the solver moves to the next family and finally relaxes the pool filters (shorter words, more headline words), recording the relaxation in the round's log. The finished grid is validated with the assignment's own checker before it leaves the creator, so an invalid puzzle can never reach the player.

### 4.4 Clue writing

Each clue is written from the sentence that made the word cluable, in the voice of a newspaper crossword: short, definite, about the event of that day rather than the general topic. Hard rules are enforced after generation, not trusted: no answer substring, no answer anagram spelled out, no "starts with", 6 to 16 words.

Clue style is a policy knob with three settings: direct (the clue states the fact the article states), oblique (the clue gives a consequence or a number and the solver has to make the last step), and mixed. This is the main lever for the "too easy" side of the calibration.

### 4.5 What the creator's "self" is

The creator does not edit its own prompts by hand and it does not rewrite its code. It carries a policy file: a JSON object of bounded knobs.

| Knob | What it controls | Direction |
| --- | --- | --- |
| `answer_obscurity` | how prominent the word has to be in the article (headline, standfirst, body) | lower is easier |
| `max_word_length` | longest answer allowed | shorter is easier |
| `desk_mix` | minimum and maximum words per desk | more of a persona's own desk is easier for them |
| `clue_style` | direct, oblique or mixed | direct is easier |
| `crossing_density` | preferred shape family | more crossings is easier |
| `persona_floor` | minimum words per persona's own desk | protects the weakest persona |

Every knob has a type, a range and a step. The reflection step may only move knobs within those ranges, and the code clamps whatever comes back. That is what makes "it improves itself" checkable: the change is a diff on a small file with declared bounds, not a rewritten prompt that nobody can audit.

### 4.6 Player agent

The player is a separate process from the creator and shares no state with it beyond the puzzle file.

**Reading model.** The day's corpus is split by desk. A persona gets full bodies for its own desk and headline plus standfirst for every other desk. The sports fan never reads the politics article in full; the current affairs fan never reads the match report in full.

**Solving.** The player keeps the grid state. At each step it takes the unsolved word with the most revealed letters (ties broken by its own desk first, then by longest word, which is how a person fills a grid), and asks for one answer given the clue, the pattern with revealed letters, and the material it is allowed to read. The answer must match the pattern; anything else, including an empty answer, is a miss. A solve resets the miss streak. At the persona's limit the play ends with `gave_up: true`.

**No memory, no change, no answers.** Each play starts from an empty grid and an empty streak counter. The persona's prompt is fixed for the whole run. The player is handed a puzzle view that has no `answer` field at all: the answers are dropped from the object before it is passed, so "the player cannot cheat" is a property of the data flow, not of an instruction.

### 4.7 Reflection

After each round the reflection step gets three things: the puzzle, the three play logs, and the current policy. It produces a diagnosis and a patch.

Diagnosis per word: solved by all three (too easy), solved by none (too hard), solved only by the persona whose desk it came from (well placed), solved by a persona whose desk it did not come from (either the clue is general knowledge or the word is famous), unsolved by its own desk owner (clue and article disagree, or the answer is not really in the article).

Diagnosis per persona: solved count against the target band of 5 to 6, and the shape of the failure, for example "gave up after three misses on entertainment words while reading entertainment in full", which points at clue style rather than at the answer pool.

Patch: one to three knob changes, each with the reason and the evidence, plus a note on what was deliberately left alone. The patch is applied by code, written to the improvement log with the before and after values, and used by the next round. If the diagnosis says the previous change made things worse, the reflection may revert it, and the log records the reversal.

## 5. The five-round loop

One command:

```bash
python -m src.loop --dates 2026-12-25 2026-12-26 2026-12-27 2026-12-28 2026-12-29
```

For each date it runs: intake, mining, grid, clues, validation, three plays, reflection, policy patch. Each round writes:

```
runs/round-3/
├── policy.before.json     the policy the round started from
├── policy.after.json      the policy the reflection produced
├── puzzle.json            the puzzle, already validated
├── plays.json             the three play logs
└── entry.json             solved counts per persona, the diagnosis, the patch
```

and appends one entry to `runs/improvement_log.json`: date, per-persona solved counts, the target band, every knob changed with its old and new value, and the reasoning in one sentence per change. The log is written by the code from the round artifacts, not assembled by hand.

Nothing in the loop is edited between rounds. The only state that carries forward is the policy file, which is exactly the thing the creator is supposed to be improving.

## 6. The final run, and an honest check on the improvement

```bash
python -m src.final --dates 2026-12-31 2027-01-01 2027-01-02
```

This loads the policy the loop ended on, builds three puzzles from days the loop never touched (the third is the day before submission), plays each one, validates each file with `tools/check_puzzle.py`, and writes `puzzles/final-1.json`, `final-2.json`, `final-3.json`.

Five rounds of feedback will produce a nicer story than a nicer number unless it is tested properly. So the same command runs a control arm: the round-one policy, unchanged, on the same three dates. The write-up reports both, which turns "the creator improved" into "the policy after five rounds produced X solves per persona on unseen days, and the policy before the loop produced Y". If the control arm does better, the write-up says so; a loop that overfits five days is a real finding, and hiding it would be the one thing that makes the whole exercise pointless.

## 7. Difficulty model

What actually makes one of these puzzles hard, in the order the creator can control it:

1. **Whether the answer is in the news the persona read in full.** A sports word for the current affairs fan is a headline-only word, which is a different and much harder task.
2. **Whether the clue states the fact or points at it.** The same answer can be a giveaway or a puzzle.
3. **Word length and how much of it the crossings reveal.** A long word with two crossing letters is easier than a short word with none.
4. **How famous the underlying event is.** A World Cup final is not the same as a county match.
5. **Miss budget.** The same puzzle is easier for the current affairs fan at six misses than for the sports fan at three, which is why the same puzzle has to be written for the strictest reader without being trivial for the loosest.

The target band of 5 to 6 out of 8 is narrow on purpose: it means roughly two or three words per persona should be genuinely unsolvable, and the rest should fall with effort. The loop's objective is the mean absolute distance from that band across the three personas, with a penalty for any persona outside 4 to 7.

## 8. Failure modes and how the design handles them

| Failure | Handling |
| --- | --- |
| A day with thin news for one desk | backup feeds per desk; a day that cannot fill all three is an error, not a degraded puzzle |
| Answers that cannot interlock | letter-coverage scoring in mining; solver restarts with a different pool subset |
| No valid grid within budget | relax shape family, then pool filters; record the relaxation in the round log |
| A clue that leaks its answer | post-generation check against the answer, regenerated once, then the word is dropped |
| A model that returns prose instead of JSON | strict parse, one retry with the error quoted back, then the item is dropped and the loss is logged |
| Reflection that changes too much at once | bounded knobs, at most three changes per round, revert allowed and logged |
| Overfitting five days | control arm on the final dates with the round-one policy |
| Reviewer cannot run it without a key | dry-run mode with a built-in solver, and the key is one environment variable |

## 9. Guardrails

- The player never receives answers: the puzzle object is stripped before it is handed over, and a test asserts that no play ever sees a field named `answer`.
- The player is fixed for the whole run: one module, one prompt, no per-round edits, and the loop cannot import the player's internals to change them.
- The creator can only change its policy file, within declared bounds.
- Every puzzle is validated with the assignment's checker before it is played, so an invalid puzzle cannot influence the loop.
- Every round is reproducible from its artifacts: the news cache, the policy before, the seed and the puzzle.

## 10. Out of scope

- A web UI. The deliverables are files and a command.
- Human solvers in the loop. The brief says the creator improves from how the player plays, and adding a human would change the experiment.
- Fine-tuning. Prompting plus a bounded policy is enough for eight words, and a fine-tune would not be reproducible for a reviewer.
- More than three personas. The three named ones are the assignment.

## 11. Order of work

1. News intake and the news cache, with a fixture day committed so the pipeline can be tested offline.
2. Grid solver with the checker's run rule, tested against the sample puzzle and against generated grids.
3. Answer mining and clue writing, with the dry-run solver behind the same interface.
4. Player and personas, including the three miss limits and the reading split.
5. Loop runner, artifacts and the improvement log.
6. Reflection and the policy patch, with the bounds and the revert path.
7. Five-round run, then the final run with the control arm.
8. The one-page write-up, the three puzzle files, and the submission email.
