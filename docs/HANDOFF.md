# Handoff: what is done and what is left

Written 1 January 2027, at the end of the build task. The next agent picks up here.

## State of the work

The engine is finished and the repo is complete as of the last commit: five rounds, two of the three final puzzles, the control arm, the news corpora, the mined pools, the one-pager and the submission email draft.

Verified at handoff: every puzzle file passes the assignment's checker (`tools/check_puzzle.py`), and the test suite passes (`python3 -m unittest discover -s tests`, 9 tests).

## What is left, in order

### 1. Build the third final puzzle

The third final day is 2 January 2027, the day before the deadline. Its news corpus did not exist on 1 January, so `data/news/2027-01-02.json` is empty and `puzzles/final-3.json` does not exist yet.

Check the corpus first:

```bash
python3 -c "import json;c=json.load(open('data/news/2027-01-02.json'));print({k:len(v) for k,v in c['articles'].items()})"
```

If every desk is empty, the day has no news yet: wait and check again later. Early afternoon gives the fullest corpus.

Build the missing day (already-built days are skipped, so this command is safe to re-run):

```bash
python3 -u -m src.final --dates 2026-12-31 2027-01-01 2027-01-02 \
  --policy runs/round-5/policy.after.json \
  --control-policy runs/round-1/policy.before.json
```

It writes `puzzles/final-3.json`, `runs/control/control-3.json` and `runs/final_summary.json`. A single day can take longer than one command window; re-running the same command resumes because existing puzzle files are skipped.

### 2. Regenerate the one-pager

```bash
python3 -m src.report
```

This rewrites the block between `<!-- BEGIN:generated -->` and `<!-- END:generated -->` in `docs/SUBMISSION.md` from the artifacts. Never edit those numbers by hand.

### 3. Verify

```bash
python3 -m unittest discover -s tests
for f in runs/round-*/puzzle.json puzzles/final-*.json runs/control/*.json; do python3 tools/check_puzzle.py "$f"; done
```

Every puzzle must print PASS and every test must pass. `tests/test_puzzles.py` checks every JSON file in `puzzles/`, so nothing that is not a puzzle may live in that folder.

### 4. Push to GitHub

There are no git credentials on this machine. Pushes go through the cloud browser into GitHub's web UI: `tools cloud_browser_scheduler acquire --config config-h --save-cookies`, then the upload page at `https://github.com/elsayedelmandoh/news-crossword-engine/upload/main/<folder>`, one batch per folder.

Files still to push: `puzzles/final-3.json`, `runs/control/control-3.json`, `docs/SUBMISSION.md`, `runs/final_summary.json`.

Two things that will bite:

- GitHub's upload page appends ` (2)`, ` (3)` to a filename already uploaded in the same browser session. Always verify the staged names before committing, and use a fresh lease for a second batch with the same names. If numbered copies do get committed, delete them by opening `https://github.com/elsayedelmandoh/news-crossword-engine/delete/main/<path>` and confirming the commit.
- Read the folder back after committing. A clicked commit button is not proof the files landed.

### 5. Finish the submission email

The draft is at `/workspace/email_draft.md`, outside the repo. It has two placeholder lines:

- `2 January: final FINAL3_LINE, control FINAL3_CONTROL_LINE`

Fill them from the new artifacts:

```bash
python3 -c "import json;d=json.load(open('runs/final_summary.json'));print(d['final'][2]['solved'], d['control'][2]['solved'])"
```

Then bring the final text to the user for approval. The email goes to `supan@godubdub.com` with the subject `Crossword Assignment - Elsayed Elmandoh`, from the address he applied with.

**Nothing is sent to dubdub without his explicit go-ahead.**

## Things worth knowing before changing anything

- The model key lives only in `.env` and is gitignored. It must never enter the repo, a commit or a report.
- The free tier caps every full flash model at 20 requests a day; only the lite models are usable at volume, and `src/llm.py` skips a model once it reports a daily cap. The player's numbers partly measure the lite model's patience, which the one-pager says plainly.
- Editing a file with the editor tool preserves its old timestamp, so Python can run stale bytecode. Clear caches after edits: `find . -name __pycache__ -type d -exec rm -rf {} +`.
- The loop, the final run and the report are all resumable or idempotent. Re-running a command costs nothing it has already done.
- The control arm is the honest part of this submission: the loop's converged policy made puzzles harder than the policy it started from, and the control beats it on the unseen days. Do not paper over that when reporting numbers.

## Where the numbers came from

| File | What it holds |
| --- | --- |
| `runs/round-N/entry.json` | one line per round: solved counts, changes, the reflection's reason |
| `runs/round-N/puzzle.json` | the puzzle with its plays inside it |
| `runs/improvement_log.json` | the improvement log the brief asks for |
| `puzzles/final-N.json` | the final puzzles, each with its plays |
| `runs/control/control-N.json` | the round-one policy on the same days |
| `runs/final_summary.json` | final and control solved counts, regenerated from the puzzle files |
| `docs/SUBMISSION.md` | the one-pager, numbers generated by `src/report.py` |
