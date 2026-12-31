"""Reflection: read the plays, diagnose, and patch the creator's own policy."""

from __future__ import annotations

import json

from .. import config, llm


def diagnose(puzzle, plays):
    by_id = {word["id"]: word for word in puzzle["words"]}
    rows = []
    for word in puzzle["words"]:
        solved_by = []
        for play in plays:
            for attempt in play["attempts"]:
                if attempt["word"] == word["id"] and attempt["guess"] == word["answer"]:
                    solved_by.append(play["persona"])
        rows.append(
            {
                "id": word["id"],
                "answer": word["answer"],
                "topic": word["topic"],
                "length": len(word["answer"]),
                "clue": word["clue"],
                "solved_by": solved_by,
            }
        )
    counts = {play["persona"]: play["words_solved"] for play in plays}
    return {"words": rows, "solved": counts, "by_id": by_id}


def _prompt(diagnosis, policy, round_number, previous):
    return f"""You are the creator agent of a news crossword engine. You improve yourself only by changing your own policy, and only inside the bounds below. You cannot change the player.

Round: {round_number}
Target: each persona solves 5 or 6 of the 8 words. Fewer means too hard, more means too easy.

Solved counts this round: {json.dumps(diagnosis['solved'])}

Word by word:
{json.dumps(diagnosis['words'], indent=1)}

Your policy now:
{json.dumps(policy, indent=1)}

Bounds (you may not leave these):
- answer_obscurity.prominence: one of headline, standfirst, body (headline is easiest to know)
- answer_obscurity.min_articles: 1 to 4
- max_word_length: 6 to 9
- clue_style: one of direct, mixed, oblique
- crossing_density: one of low, medium, high
- persona_floor: 1 to 3
- desk_mix.<desk>: [low, high] each 1 to 4, low <= high

{previous}

Diagnose: which words were too easy (all three solved), too hard (nobody solved), misjudged (the persona whose desk it came from missed it). Then propose at most 3 knob changes that would move the next puzzle towards the target band.

Return JSON: {{"changes": [{{"knob": "clue_style", "to": "direct", "why": "one sentence"}}], "notes": "one sentence on what you deliberately left alone"}}"""


def _apply(policy, changes):
    updated = json.loads(json.dumps(policy))
    applied = []
    for change in changes[:3]:
        knob = str(change.get("knob", ""))
        value = change.get("to")
        if knob.startswith("desk_mix."):
            desk = knob.split(".", 1)[1]
            if desk in config.DESKS and isinstance(value, (list, tuple)) and len(value) == 2:
                pair = [config._clamp_value("desk_mix", value[0]), config._clamp_value("desk_mix", value[1])]
                if pair[0] > pair[1]:
                    pair = [pair[1], pair[0]]
                updated["desk_mix"][desk] = pair
                applied.append({"knob": knob, "to": pair, "why": change.get("why", "")})
        elif knob == "answer_obscurity.prominence":
            updated["answer_obscurity"]["prominence"] = config._clamp_value(knob, value)
            applied.append({"knob": knob, "to": updated["answer_obscurity"]["prominence"], "why": change.get("why", "")})
        elif knob in ("max_word_length", "clue_style", "crossing_density", "persona_floor", "answer_obscurity.min_articles"):
            if knob == "answer_obscurity.min_articles":
                updated["answer_obscurity"]["min_articles"] = config._clamp_value(knob, value)
                applied.append({"knob": knob, "to": updated["answer_obscurity"]["min_articles"], "why": change.get("why", "")})
            else:
                updated[knob] = config._clamp_value(knob, value)
                applied.append({"knob": knob, "to": updated[knob], "why": change.get("why", "")})
    return config.clamp(updated), applied


def reflect(puzzle, plays, policy, round_number, previous_note=""):
    diagnosis = diagnose(puzzle, plays)
    try:
        reply = llm.generate(_prompt(diagnosis, policy, round_number, previous_note), purpose="reflect")
    except llm.LLMError as error:
        print(f"  reflect: {error}")
        reply = {"changes": [], "notes": "reflection failed, policy unchanged"}
    if isinstance(reply, list):
        reply = {"changes": reply, "notes": ""}
    updated, applied = _apply(policy, reply.get("changes", []))

    # A reflection that proposes nothing while every persona is off the band is a wasted
    # round, so the loop falls back to the direction the numbers demand.
    solved = list(diagnosis["solved"].values())
    if not applied and solved:
        mean = sum(solved) / len(solved)
        if mean > 6:
            fallback = [
                {"knob": "answer_obscurity.prominence", "to": "body",
                 "why": f"fallback: every persona averaged {mean:.1f} solves, above the 5-6 band"},
                {"knob": "clue_style", "to": "oblique",
                 "why": "fallback: the clues gave too much away"},
            ]
        elif mean < 5:
            fallback = [
                {"knob": "answer_obscurity.prominence", "to": "headline",
                 "why": f"fallback: every persona averaged {mean:.1f} solves, below the 5-6 band"},
                {"knob": "clue_style", "to": "direct",
                 "why": "fallback: the clues asked for too much"},
            ]
        else:
            fallback = []
        if fallback:
            updated, applied = _apply(updated, fallback)
            reply["notes"] = (reply.get("notes", "") + " fallback applied").strip()
    updated["version"] = int(policy.get("version", 1)) + 1
    return {
        "diagnosis": diagnosis,
        "before": policy,
        "after": updated,
        "changes": config.diff(policy, updated),
        "proposed": applied,
        "notes": reply.get("notes", ""),
    }
