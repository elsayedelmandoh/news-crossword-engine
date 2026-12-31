"""The player: solves one puzzle, as one persona, with no memory and no access to answers."""

from __future__ import annotations

import re

from .. import llm
from . import personas


def view(puzzle):
    """The puzzle as the player may see it: no answers anywhere."""
    words = []
    for word in puzzle["words"]:
        words.append(
            {
                "id": word["id"],
                "direction": word["direction"],
                "row": word["row"],
                "col": word["col"],
                "length": len(word["answer"]),
                "clue": word["clue"],
                "topic": word["topic"],
            }
        )
    return {"grid": puzzle["grid"], "words": words}


def _cells(word):
    if word["direction"] == "across":
        return [(word["row"] - 1, word["col"] - 1 + i) for i in range(word["length"])]
    return [(word["row"] - 1 + i, word["col"] - 1) for i in range(word["length"])]


def _pattern(word, letters):
    cells = _cells(word)
    return "".join(letters.get(cell, ".") for cell in cells)


def _prompt(persona, word, pattern, known, material):
    return f"""You are {personas.PERSONAS[persona]['blurb']}.

You are solving a crossword built from one day's news. This is the puzzle; you have not seen it before and you cannot see any answers.

Work only from the material below and the clue. You have no other knowledge of these events: if the material you are allowed to read does not support an answer, you cannot know it.

{known}

THE CLUE: {word['clue']}
Length: {word['length']} letters. Pattern so far: {pattern} (a dot is a letter you have not filled in yet).

Return JSON: {{"guess": "WORD"}} with one word in capitals that fits the pattern, or {{"guess": ""}} if you cannot work it out."""


def _known_lines(letters, words):
    solved = [w for w in words if all(cell in letters for cell in _cells(w))]
    if not solved:
        return "Letters you already have from other words: none yet."
    lines = ["Letters you already have from other words:"]
    for w in solved:
        lines.append(f"- {w['id']} = {''.join(letters[cell] for cell in _cells(w))}")
    return "\n".join(lines)


def _fits_pattern(guess, pattern):
    if len(guess) != len(pattern):
        return False
    return all(p == "." or p == g for p, g in zip(pattern, guess))


def play(puzzle, corpus, persona, seed_note=""):
    """Play one puzzle as one persona. Returns the play object in the assignment's format."""
    persona_info = personas.PERSONAS[persona]
    material = personas.reading_material(corpus, persona)
    words = view(puzzle)["words"]
    letters = {}
    attempts = []
    solved = set()
    blocked = set()
    streak = 0
    gave_up = False

    while len(solved) < len(words):
        remaining = [w for w in words if w["id"] not in solved and w["id"] not in blocked]
        if not remaining:
            blocked.clear()
            remaining = [w for w in words if w["id"] not in solved]
        remaining.sort(key=lambda w: (-sum(1 for cell in _cells(w) if cell in letters), w["length"]))
        word = remaining[0]
        pattern = _pattern(word, letters)
        known = material + "\n\n" + _known_lines(letters, words)
        guess = ""
        try:
            reply = llm.generate(
                _prompt(persona, word, pattern, known, material), purpose=f"play:{persona}", json_mode=True
            )
            if isinstance(reply, list):
                reply = reply[0] if reply and isinstance(reply[0], dict) else {}
            guess = re.sub(r"[^A-Za-z]", "", str(reply.get("guess", ""))).upper()
        except llm.LLMError as error:
            print(f"  play {persona}: {error}")
            guess = ""
        # A solver cannot write a word that contradicts letters already on the grid.
        if guess and not _fits_pattern(guess, pattern):
            guess = ""
        attempts.append({"word": word["id"], "guess": guess})
        if guess and guess == puzzle["words"][[w["id"] for w in words].index(word["id"])]["answer"]:
            solved.add(word["id"])
            for cell, letter in zip(_cells(word), guess):
                letters[cell] = letter
            streak = 0
            blocked.clear()
        else:
            blocked.add(word["id"])
            streak += 1
            if streak >= persona_info["limit"]:
                gave_up = True
                break

    return {
        "persona": persona,
        "attempts": attempts,
        "gave_up": gave_up,
        "words_solved": len(solved),
    }
