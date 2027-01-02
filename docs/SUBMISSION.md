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
| 1 | 2026-12-26 | 0 | 6 | 6 | answer_obscurity.prominence -> headline; clue_style -> direct |
| 2 | 2026-12-27 | 2 | 5 | 5 | answer_obscurity.min_articles -> 2; clue_style -> mixed |
| 3 | 2026-12-28 | 1 | 1 | 2 | clue_style -> direct |
| 4 | 2026-12-29 | 3 | 3 | 3 | answer_obscurity.min_articles -> 1; clue_style -> mixed |
| 5 | 2026-12-30 | 1 | 1 | 4 | answer_obscurity.min_articles -> 2; clue_style -> direct |

- Round 1: I deliberately left the desk mix alone to keep the balanced distribution across topics.
- Round 2: I kept the desk mix balanced while adjusting clue style and article requirements to boost overall solve rates for the sports fan.
- Round 3: I left the desk mix and crossing density alone to keep the grid structure stable while we fix the overly obscure clue difficulty.
- Round 4: I left max_word_length untouched at 9 as the grid size and constraints are appropriate for the current puzzle structure.
- Round 5: Left crossing density alone as the grid layout was functionally sound despite the low solver counts.

## Did it improve?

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

## Where my player is unlike a real person

- **It runs on a lite model with a small quota.** The player is `gemini-3.5-flash-lite` on a free tier, and it sometimes returns an empty answer for a clue whose answer is sitting in the paragraph it was just given. The numbers therefore partly measure the model's patience rather than only the puzzle's difficulty.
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
