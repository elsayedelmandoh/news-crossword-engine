"""Clues: one sentence per answer, written from the fact that made the word usable."""

from __future__ import annotations

import re

from .. import llm

STYLES = {
    "direct": "state the fact plainly: the clue should read like a news summary of the event.",
    "mixed": "state the fact, but make the solver choose the word that fits: the clue may lean on a number, a place or a consequence.",
    "oblique": "point at the fact rather than state it: the clue gives a consequence, a detail or a number, and the solver has to make the last step.",
}


def _prompt(placed, style, date):
    lines = []
    for index, word in enumerate(placed):
        fact = word.get("fact") or word["source"]["title"]
        lines.append(f"[{index}] ANSWER: {word['answer']} | FACT: {fact} | HEADLINE: {word['source']['title']}")
    return f"""You are writing clues for a newspaper crossword built from the news of {date}.

For each answer below, write one clue.

{chr(10).join(lines)}

Style: {STYLES.get(style, STYLES['mixed'])}

Rules for every clue:
- 6 to 14 words, one clean sentence, no full stop needed;
- never write the answer, or a plural or inflected form of it, anywhere in the clue;
- never say "starts with", "ends with", "sounds like", or give the letter count;
- it must be solvable by someone who read that day's coverage of the event;
- no quotation marks, no semicolons, no trailing ellipsis;
- name the thing that happened, not the outlet and not the article's structure;
- never name the person, club, film, city or company the answer refers to: describe it instead,
  because a proper name in the clue hands the answer over.

For each clue also decide whether it could be solved by someone who had not read that day's news.
A clue like "a direction on a compass" for NORTH is solvable without the news, so it is useless
here: set needs_news to false for those.

Return JSON: {{"clues": [{{"index": 0, "clue": "...", "needs_news": true}}]}}"""


def _clean(clue, answer):
    clue = re.sub(r"\s+", " ", str(clue or "")).strip().strip('"')
    if not clue:
        return None
    letters = re.sub(r"[^a-z]", "", clue.lower())
    if answer.lower() in letters:
        return None
    # A proper name in the clue that shares the answer's opening is a giveaway.
    for name in re.findall(r"\b[A-Z][a-z]{2,}\b", clue)[1:]:
        if len(name) >= 4 and answer.lower().startswith(name.lower()[:4]):
            return None
    words = len(clue.split())
    if words < 3 or words > 22:
        return None
    return clue


BATCH = 4


def write(placed, policy, date):
    """Return {answer: clue}. Written in small batches: one big call outruns a short window."""
    style = policy.get("clue_style", "mixed")
    clues = {}
    for start in range(0, len(placed), BATCH):
        batch = placed[start:start + BATCH]
        try:
            reply = llm.generate(_prompt(batch, style, date), purpose="clues")
        except llm.LLMError as error:
            print(f"  clues: {error}")
            continue
        if isinstance(reply, list):
            reply = {"clues": reply}
        for item in reply.get("clues", []):
            index = item.get("index")
            if not isinstance(index, int) or not (0 <= index < len(batch)):
                continue
            answer = batch[index]["answer"]
            cleaned = _clean(item.get("clue"), answer)
            if cleaned and item.get("needs_news", True) is not False:
                clues[answer] = cleaned
    missing = [word for word in placed if word["answer"] not in clues]
    if missing:
        try:
            retry = llm.generate(_prompt(missing, style, date), purpose="clues:retry")
            if isinstance(retry, list):
                retry = {"clues": retry}
            for item in retry.get("clues", []):
                index = item.get("index")
                if isinstance(index, int) and 0 <= index < len(missing):
                    answer = missing[index]["answer"]
                    cleaned = _clean(item.get("clue"), answer)
                    if cleaned:
                        clues[answer] = cleaned
        except llm.LLMError:
            pass
    return clues
