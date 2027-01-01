"""The player: solves one puzzle, as one persona, with no memory and no access to answers."""

from __future__ import annotations

import re

from .. import llm
from . import personas

GUESS_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "guesses": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {"word": {"type": "STRING"}, "guess": {"type": "STRING"}},
                "required": ["word", "guess"],
            },
        }
    },
    "required": ["guesses"],
}

STOP = set("""the a an and or but of to in on at for with from by as is are was were be been
this that these those it its his her their they them he she you we not no than then
after before over under into out up down more most less few many some any each every
who whom which what when where why how can could would should will shall may might must
have has had do does did done one two three first last next new old said says say year
years day days week weeks time times about against between during within without""".split())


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

Return JSON: {{"guess": "WORD"}} with one word in capitals that fits the pattern. Leave it empty only when the material gives you nothing to go on; if you have a strong hunch from what you read, write it."""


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


def _pass_prompt(persona, words, letters, material):
    rows = []
    for word in words:
        rows.append(
            f"- {word['id']}: clue: {word['clue']} | {word['length']} letters | pattern: {_pattern(word, letters)}"
        )
    return f"""You are {personas.PERSONAS[persona]['blurb']}.

You are solving a crossword built from one day's news. You have not seen it before and you cannot see any answers. Work only from the material below and the clues: you have no other knowledge of these events.

{_known_lines(letters, words)}

{rows_text(rows)}

Return JSON: {{"guesses": [{{"word": "1A", "guess": "WORD"}}]}} with one entry for every clue id above. A dot in the pattern is a letter you have not filled in; every letter shown is fixed and your answer must keep it in that position. Use "" only when the material gives you nothing at all; a hunch you can back with something you read is worth a guess. Never write a made-up word or a phrase."""


def rows_text(rows):
    return "\n".join(rows)


def play(puzzle, corpus, persona, seed_note=""):
    """Play one puzzle as one persona. Returns the play object in the assignment's format."""
    persona_info = personas.PERSONAS[persona]
    material = personas.reading_material(corpus, persona)
    words = view(puzzle)["words"]
    answers = {w["id"]: p["answer"] for w, p in zip(words, puzzle["words"])}
    letters = {}
    attempts = []
    solved = set()
    streak = 0
    gave_up = False
    rounds = 0

    while len(solved) < len(words) and rounds < 3:
        rounds += 1
        pending = [w for w in words if w["id"] not in solved]
        pending.sort(key=lambda w: (-sum(1 for cell in _cells(w) if cell in letters), w["length"]))
        prompt = _pass_prompt(persona, pending, letters, material)
        guesses = {}
        try:
            reply = llm.generate(prompt, purpose=f"play:{persona}", json_mode=True, schema=GUESS_SCHEMA, max_retries=2)
            if isinstance(reply, dict):
                for item in reply.get("guesses", []):
                    guesses[str(item.get("word", ""))] = re.sub(r"[^A-Za-z]", "", str(item.get("guess", ""))).upper()
        except llm.LLMError as error:
            print(f"  play {persona}: {error}")
        for word in pending:
            if word["id"] in solved:
                continue
            guess = guesses.get(word["id"], "")
            pattern = _pattern(word, letters)
            if guess and not _fits_pattern(guess, pattern):
                guess = ""
            attempts.append({"word": word["id"], "guess": guess})
            if guess and guess == answers[word["id"]]:
                solved.add(word["id"])
                for cell, letter in zip(_cells(word), guess):
                    letters[cell] = letter
                streak = 0
            else:
                streak += 1
                if streak >= persona_info["limit"]:
                    gave_up = True
                    break
        if gave_up:
            break

    return {
        "persona": persona,
        "attempts": attempts,
        "gave_up": gave_up,
        "words_solved": len(solved),
    }
