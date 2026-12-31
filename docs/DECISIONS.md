# Decisions

What was chosen, what was rejected, and what is still open. The one-page submission summary is distilled from this file at the end.

## 1. What the creator improves

**Chosen: a policy file with bounded knobs.** The creator's "self" is a small JSON file: answer prominence, longest word, desk mix, clue style, crossing density, persona floor. The reflection step proposes a patch, the code clamps it, and the improvement log records the diff. Every change is inspectable and reversible, and a revert is a first-class outcome.

**Rejected: the creator rewriting its own prompts.** It is the obvious reading of "updates itself", and it is unmeasurable: a prompt edit can change five things at once and nobody can say which one moved the numbers. It also invites the model to narrate improvement it did not make.

**Rejected: the creator rewriting its own code.** Same problem, with more ways to fail silently, and a reviewer cannot reproduce it.

## 2. How the grid is built

**Chosen: place and fill together, with the checker's own run rule as a pruning test.** Answers come from one day's news, so the pool is small and the crossing letters are whatever they are. Interleaving placement with filling lets a dead crossing kill a branch immediately. Running the checker's run extraction on partial grids is what prevents the failure modes the format punishes: a stray letter, a two-letter fragment, two words touching.

**Rejected: fixed hand-made templates with a slot pattern, filled afterwards.** Easier to write, but the fill either fails often or forces generic answers, and generic answers are exactly what "from that day's news" rules out.

**Rejected: a generative layout model.** Nothing about this needs a model, and a solver that can be unit-tested is worth more than a model that usually works.

## 3. How the player guesses

**Chosen: an LLM persona with a reading model and a pattern check.** Each persona gets full bodies for its own desk and headlines for the rest, sees the clue and the revealed letters, and has to return a word that fits the pattern. That reproduces the part of a solver the brief cares about: what you can work out from what you happened to read.

**Rejected: a heuristic solver over a word list.** It would be reproducible and cheap, but it does not have a "reading habit" to model, so the creator would be tuning against a dictionary rather than against a reader. It stays as the offline dry-run stand-in, never as the measured player.

**Rejected: letting the player see answers to score itself.** The player must never see them; the puzzle object is stripped before the hand-off, and a test enforces it.

## 4. What counts as improvement

**Chosen: distance from the target band on unseen days, with a control arm.** Report the per-persona solved counts for the final three puzzles, and the same three puzzles played against the round-one policy. The delta is the claim.

**Rejected: mean solved count across the five rounds.** The creator is tuning on those days, so the number goes up by construction. Reporting only that would be a story, not a result.

## 5. The player's reading split

**Chosen: desk by desk.** Sports articles to the sports fan, film, music and celebrity to the entertainment fan, politics, business and tech to the current affairs fan, each in full; everything else as headline and standfirst.

**Rejected: a shared corpus with a relevance filter per persona.** Closer to how a person actually skims, but it makes the persona boundary a model decision, and then a bad play is ambiguous: was the puzzle too hard, or did the filter hand the wrong articles over?

## 6. Where the news comes from

**Chosen: Google News' dated search for the day's headlines per desk, Wikipedia's per-day Current Events page for the day's events, and the article body fetched from the publisher for every item.** The loop runs on past days, so the source has to answer "what was published on 26 December" later, not "what is happening now". Google News accepts `after:` and `before:` operators and returns real headlines with a publication date; each link is decoded to the publisher's own url, so the puzzle cites the article itself, and the body is extracted and cached per date.

**Rejected: GDELT for the article search.** It answers the same question and it works, but it allows one request every five seconds and it rate-limited a single day's intake past two minutes, which makes a five-round run unreliable. It was built, measured and dropped.

**Rejected: RSS feeds as the source of a past day.** They carry the latest items, not a chosen date. A five-round run on past days would have quietly produced today's news five times, which is the kind of failure that looks fine until someone reads the clues.

**Rejected: RSS feeds as the source of a past day.** Tested, and they carry the latest items, not a chosen date. A five-round run on past days would have quietly produced today's news five times, which is the kind of failure that looks fine until someone reads the clues.

**Rejected: a news API.** A key the reviewer does not have, and rate limits in the middle of a five-round run.

## 7. Model provider

**Chosen: Gemini, with a fallback chain inside the client.** The engine runs on `gemini-3.1-flash-lite-preview`; when a model returns a quota error the client moves to the next name in its chain for that call instead of failing the round. The newest flash model is capped at 20 requests on the free tier and ran out on the first round, which is why the default is the lite model.

**Rejected: one hard-coded model.** A single 429 would have stopped a five-round run mid-way; the chain plus the per-call log makes the cost visible instead.

**Rejected: hard-coding one provider.** The reviewer should be able to run this with whatever key they already have.

## 8. Open questions for review

1. **Which key do you have?** The run needs one. If you have none, I will set up a free-tier key under an account you own and keep it out of the repo, or use a local model for the dry run and leave the measured run for a key you provide.
2. **Repository visibility.** It is public now so the link can be sent as it is. Say if you want it private until submission.
3. **Name.** `news-crossword-engine`. The brief has no naming requirement.
4. **Scope of the write-up.** The brief asks for one page. The plan is one page of decisions plus the tables, with the longer reasoning left in `docs/`.
