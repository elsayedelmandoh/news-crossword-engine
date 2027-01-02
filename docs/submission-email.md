To: supan@godubdub.com
Subject: Crossword Assignment - Elsayed Elmandoh

Hi Supan,

The assignment is done and lives in one repo: https://github.com/elsayedelmandoh/news-crossword-engine

What it is: a creator reads one day of news and builds a 9x9 crossword whose eight answers and eight clues come from that day only. A player then solves it three times, once as a sports fan, once as an entertainment fan, once as a current affairs fan, each reading its own desk in full and only the headlines elsewhere. After every round the creator reads how the three of them played, writes a patch to its own policy, and builds the next day with no hand edits in between. The final creator then built puzzles from days it had never seen.

Running it: pip install -r requirements.txt, put a GEMINI_API_KEY in .env (it is not in the repo), then python -m src.loop --dates 2026-12-26 2026-12-27 2026-12-28 2026-12-29 2026-12-30 for the rounds, and python -m src.final with --policy runs/round-5/policy.after.json and --control-policy runs/round-1/policy.before.json for the final run and its control. The README has the exact commands and the layout.

What is where: runs/round-1 to runs/round-5 hold each round's puzzle, its plays, the policy before and after, and the reflection's reasoning. runs/improvement_log.json is the improvement log, written by the code. puzzles/final-1.json to final-3.json are the three final puzzles, each carrying how all three personas played it. runs/control holds the control arm. docs/SUBMISSION.md is a one-page write-up of the choices.

Every puzzle file passes the assignment's own checker on its own, and the unit tests are green.

How it went, including the part that did not go the way I wanted. Five rounds on 26 to 30 December, words solved by the sports fan, entertainment fan and current affairs fan: 0/6/6, then 2/5/5, then 1/1/2, then 3/3/3, then 1/1/4.

Then the final run on three unseen days, with the round-one policy run on the same three days as a control:

31 December: final 0/1/1, control 4/5/5
1 January: final 1/1/7, control 0/3/7
2 January: final 2/2/5, control 2/6/5

The target was five or six solved per persona. Result: on the unseen days the final policy solved fewer words than the round-one policy, 2.22 per persona against 4.11, even though the final policy is the easier of the two on paper, headline answers with direct clues against body answers with oblique clues. Cause: three days is a small sample where one grid can swing a persona by three or four words, and the player is a lite model on a small daily quota that sometimes returns nothing even when the answer is sitting in the paragraph it just read, so these counts measure the player as much as the puzzle. What I would change: a wider final arm before trusting the comparison, and a stronger player for the rounds, which is a small change to the loop and a bigger one to the budget.

The part I would most want to talk through is the calibration problem underneath that: the same eight words have to be reachable for three readers with different reading habits, and the thing measuring reachability is itself a model with its own quirks. That is where I would take this next.

Thanks for the brief. It was a good one.

Elsayed Elmandoh
