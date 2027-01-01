"""Grid construction: place eight news answers on a 9x9 grid and fill it.

The assignment's checker does not trust the word list. It walks the grid, extracts
every maximal run of two or more letters, numbers them in reading order, and requires
that set to equal the eight listed words. So the only safe way to build a grid is to
apply that same rule while building: after every placement, the runs already on the
grid must be exactly the words already placed.
"""

from __future__ import annotations

import random

SIZE = 9
WORD_COUNT = 8
MIN_LEN = 3
MAX_LEN = 9

ACROSS = "across"
DOWN = "down"


def empty_grid():
    return [["#"] * SIZE for _ in range(SIZE)]


def _cell(grid, r, c):
    if 0 <= r < SIZE and 0 <= c < SIZE:
        return grid[r][c]
    return "#"


def runs_of(grid):
    """Every maximal run of 2+ letters, numbered the way the checker numbers them.

    Returns {id: (direction, row, col, cells, word)} with row and col 1-based.
    """
    runs = {}
    number = 0
    for r in range(SIZE):
        for c in range(SIZE):
            if grid[r][c] == "#":
                continue
            started = False
            number += 1
            for direction, dr, dc in ((ACROSS, 0, 1), (DOWN, 1, 0)):
                if _cell(grid, r - dr, c - dc) == "#" and _cell(grid, r + dr, c + dc) != "#":
                    cells = []
                    y, x = r, c
                    while _cell(grid, y, x) != "#":
                        cells.append((y, x))
                        y += dr
                        x += dc
                    runs[f"{number}{direction[0].upper()}"] = (
                        direction,
                        r + 1,
                        c + 1,
                        tuple(cells),
                        "".join(grid[y][x] for y, x in cells),
                    )
                    started = True
            if not started:
                number -= 1
    return runs


def placements_ok(grid, placements):
    """True when the grid's runs are exactly the placed words, nothing more."""
    runs = runs_of(grid)
    if len(runs) != len(placements):
        return False
    by_cells = {p["cells"]: p for p in placements}
    for direction, row, col, cells, word in runs.values():
        placed = by_cells.get(cells)
        if placed is None:
            return False
        if placed["word"] != word or placed["dir"] != direction:
            return False
        if (placed["row"], placed["col"]) != (row, col):
            return False
    return True


def _fits(grid, word, direction, row, col):
    """Cheap checks before the full run comparison."""
    dr, dc = (0, 1) if direction == ACROSS else (1, 0)
    end_r = row + dr * (len(word) - 1)
    end_c = col + dc * (len(word) - 1)
    if not (0 <= row < SIZE and 0 <= col < SIZE and 0 <= end_r < SIZE and 0 <= end_c < SIZE):
        return False
    # The cells just before the start and just after the end must be empty, or the
    # word would merge into a neighbouring run.
    if _cell(grid, row - dr, col - dc) != "#":
        return False
    if _cell(grid, end_r + dr, end_c + dc) != "#":
        return False
    for i, letter in enumerate(word):
        r, c = row + dr * i, col + dc * i
        current = grid[r][c]
        if current != "#" and current != letter:
            return False
    return True


def _place(grid, word, direction, row, col):
    dr, dc = (0, 1) if direction == ACROSS else (1, 0)
    new = [list(line) for line in grid]
    cells = []
    for i, letter in enumerate(word):
        r, c = row + dr * i, col + dc * i
        new[r][c] = letter
        cells.append((r, c))
    return new, tuple(cells)


def _candidates(grid, placements, pool, used, policy, rng, limit, deadline=None):
    """Placements for the next word, scored and capped.

    The scan is the expensive part of the search, so it is indexed by letter: for each
    filled cell we only look at the words that carry that letter in a matching position,
    and the deadline is checked here rather than once per DFS node.
    """
    import time

    out = []
    desk_quota = policy.get("desk_mix", {})
    counts = {}
    for placed in placements:
        counts[placed["topic"]] = counts.get(placed["topic"], 0) + 1
    index = {}
    for entry in pool:
        if entry["word"] in used:
            continue
        for position, letter in enumerate(entry["word"]):
            index.setdefault(letter, []).append((entry, position))
    checked = 0
    for placed in placements:
        for (cr, cc) in placed["cells"]:
            letter = grid[cr][cc]
            for entry, position in index.get(letter, ()):
                word = entry["word"]
                if word in used:
                    continue
                lo, hi = desk_quota.get(entry["topic"], [0, 8])
                # Desk balance is a constraint, not a preference: a persona can only
                # solve words from the desk it actually reads in full.
                if counts.get(entry["topic"], 0) >= hi:
                    continue
                for direction in (ACROSS, DOWN):
                    if direction == placed["dir"]:
                        continue
                    row, col = (cr, cc - position) if direction == ACROSS else (cr - position, cc)
                    checked += 1
                    if deadline is not None and checked % 400 == 0 and time.time() > deadline:
                        out.sort(key=lambda item: item[0], reverse=True)
                        return out[:limit]
                    if not _fits(grid, word, direction, row, col):
                        continue
                    new_grid, cells = _place(grid, word, direction, row, col)
                    crossings = sum(1 for r, c in cells if grid[r][c] != "#")
                    placement = {
                        "word": word,
                        "dir": direction,
                        "row": row + 1,
                        "col": col + 1,
                        "cells": cells,
                        "topic": entry["topic"],
                        "fact": entry.get("fact", ""),
                        "source": entry.get("source") or {},
                    }
                    trial = placements + [placement]
                    if not placements_ok(new_grid, trial):
                        continue
                    balance = 40.0 if counts.get(entry["topic"], 0) < lo else 0.0
                    score = crossings * 6 + balance + rng.random() * 4 - abs(len(word) - 5) * 0.2
                    out.append((score, new_grid, trial, word))
    out.sort(key=lambda item: item[0], reverse=True)
    return out[:limit]


def solve(pool, policy, seed=0, node_budget=25000, restarts=16, branch=24, seconds=18.0):
    """Return (grid, placements) or None. Randomised restarts, bounded in nodes and in time."""
    import time

    deadline = time.time() + seconds
    rng = random.Random(seed)
    usable = {}
    max_len = policy.get("max_word_length", MAX_LEN)
    for entry in pool:
        word = entry["word"]
        if not (MIN_LEN <= len(word) <= max_len):
            continue
        if not word.isalpha() or not word.isupper():
            continue
        usable.setdefault(word, entry)
    pool = list(usable.values())
    if len(pool) < WORD_COUNT:
        return None

    for attempt in range(restarts):
        if time.time() > deadline:
            return None
        order = pool[:]
        rng.shuffle(order)
        first = max(order[: max(4, len(order) // 4)], key=lambda e: len(e["word"]))
        placements = []
        grid = empty_grid()
        for direction in (ACROSS, DOWN):
            for _ in range(12):
                word = first["word"]
                if direction == ACROSS:
                    row = rng.randrange(0, SIZE)
                    col = rng.randrange(0, SIZE - len(word) + 1)
                else:
                    row = rng.randrange(0, SIZE - len(word) + 1)
                    col = rng.randrange(0, SIZE)
                if not _fits(grid, word, direction, row, col):
                    continue
                new_grid, cells = _place(grid, word, direction, row, col)
                placement = {
                    "word": word,
                    "dir": direction,
                    "row": row + 1,
                    "col": col + 1,
                    "cells": cells,
                    "topic": first["topic"],
                    "fact": first.get("fact", ""),
                    "source": first.get("source") or {},
                }
                if placements_ok(new_grid, [placement]):
                    grid, placements = new_grid, [placement]
                    break
            if placements:
                break
        if not placements:
            continue
        nodes = [0]
        result = _dfs(grid, placements, pool, {first["word"]}, policy, rng, nodes, node_budget, branch, deadline)
        if result:
            return result
    return None


def _dfs(grid, placements, pool, used, policy, rng, nodes, node_budget, branch, deadline=None):
    nodes[0] += 1
    if nodes[0] > node_budget:
        return None
    if deadline is not None and nodes[0] % 20 == 0:
        import time

        if time.time() > deadline:
            return None
    if len(placements) == WORD_COUNT:
        quota = policy.get("desk_mix", {})
        counts = {}
        for placed in placements:
            counts[placed["topic"]] = counts.get(placed["topic"], 0) + 1
        for desk, pair in quota.items():
            if counts.get(desk, 0) < pair[0] or counts.get(desk, 0) > pair[1]:
                return None
        return (grid, placements) if placements_ok(grid, placements) else None
    for score, new_grid, trial, word in _candidates(grid, placements, pool, used, policy, rng, branch, deadline):
        found = _dfs(new_grid, trial, pool, used | {word}, policy, rng, nodes, node_budget, branch, deadline)
        if found:
            return found
        if nodes[0] > node_budget:
            return None
    return None


def to_words(grid, placements):
    """Numbered word objects in the assignment's shape (no answers yet filled in)."""
    runs = runs_of(grid)
    by_cells = {p["cells"]: p for p in placements}
    words = []
    for run_id, (direction, row, col, cells, answer) in sorted(
        runs.items(), key=lambda item: (int(item[0][:-1]), item[0][-1])
    ):
        placed = by_cells[cells]
        words.append(
            {
                "id": run_id,
                "direction": direction,
                "row": row,
                "col": col,
                "answer": answer,
                "topic": placed["topic"],
                "entry": placed,
            }
        )
    return words
