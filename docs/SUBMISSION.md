# Crossword Assignment — key choices

Elsayed Elmandoh · AI Engineer (Intern, Content Engine) · dubdub

## What this is

Two agents and a loop. A creator turns one day of news into a 9x9 crossword with exactly eight connected words, every clue and answer from that day. A player solves the same puzzle three times, once per persona, with a fixed reading habit and a fixed patience for misses. After each round the creator reads how the three personas played, changes its own policy, and builds the next puzzle with no hand edits in between. The final creator then builds three puzzles from days it never saw, including the day before submission.

## The choices that shaped it

**The creator improves as a policy, not as a prompt.** Its "self" is a small JSON file: how prominent an answer must be in the article, the longest word allowed, the desk mix, the clue style, the crossing density. The reflection step proposes a patch, code clamps it to declared bounds, and the improvement log records the diff with the reason. A prompt rewrite would have been the obvious reading of "updates itself" and it is unmeasurable: one edit changes five things and nobody can say which one moved the numbers.

**The grid solver prunes with the checker's own rule.** The format checker does not trust the word list: it walks the grid, extracts every maximal run of two or more letters, numbers them in reading order, and requires that set to equal the eight words. So the solver applies that same rule after every placement, which makes a stray letter, a two-letter fragment or two touching words impossible to reach. It reproduces the sample puzzle's ids exactly.

**The player cannot see answers by construction.** The puzzle object is stripped before it is handed over, and a test asserts that no play ever sees an answer field. Each persona reads full text only for its own desk and headlines elsewhere, so a word that lives in one desk's article text is out of reach for the other two.

**Difficulty is measured against a control.** The final command runs the post-loop policy on three unseen days and the round-one policy on the same three days. Without that, "it improved" is a story about five days the creator tuned on.

## What I rejected, and why

- **The creator rewriting its own prompts or code.** Unmeasurable, and a reviewer cannot reproduce it.
- **Fixed hand-made grid templates filled afterwards.** They force generic answers, and generic answers are what "from that day's news" rules out.
- **RSS as the news source for past days.** Tested: feeds carry the latest items, not a chosen date, so a five-round run on past days would have quietly used today's news five times.
- **GDELT for the dated article search.** Built, measured, dropped: one request every five seconds pushed a single day's intake past two minutes.
- **A heuristic dictionary solver as the player.** Cheap and reproducible, but it has no reading habit to model, so the creator would be tuning against a dictionary rather than against a reader.

<!-- BEGIN:generated -->

## What the creator learned

| Round | News date | Sports | Entertainment | Current affairs | Changed |
| --- | --- | --- | --- | --- | --- |
| 1 | 2026-12-26 | 8 | 8 | 8 | crossing_density -> medium; max_word_length -> 7 |

- Round 1: Left clue_style as oblique and answer_obscurity prominence as body because they are already set to the hardest available settings.

## Did it improve?

(final run not done yet)

<!-- END:generated -->

## Where my player is unlike a real person

- **It has read the news before.** A language model has the day's events in its weights, so it can solve a clue from memory even when the article that carried the answer was never in the material it was given. A real persona would not.
- **It never gets tired, bored or lucky.** The miss limit is enforced by code, not by attention.
- **It answers a whole grid in one pass.** It writes a guess for every clue it is shown rather than working one corner and coming back, so its ordering is not a person's ordering.
- **It is either right or empty.** A real solver writes a wrong word and fills the grid with it, which changes what it can solve next.

## How to run it

```bash
pip install -r requirements.txt
export GEMINI_API_KEY=...
python -m src.loop  --dates 2026-12-26 2026-12-27 2026-12-28 2026-12-29 2026-12-30
python -m src.final --dates 2026-12-31 2027-01-01 2027-01-02 \
  --policy runs/round-5/policy.after.json --control-policy runs/round-1/policy.before.json
python tools/check_puzzle.py puzzles/final-1.json puzzles/final-2.json puzzles/final-3.json
```
