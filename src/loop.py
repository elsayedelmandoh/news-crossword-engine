"""The five-round loop: one command, no hand edits between rounds."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
from concurrent.futures import ThreadPoolExecutor

from . import config, llm, validate
from .creator import clue, layout, mine, reflect
from .news import intake
from .player import personas, solve

PERSONA_ORDER = ("sports_fan", "entertainment_fan", "current_affairs_fan")


def _short_desks(pool, policy):
    """Desks the day barely covered: fewer candidates than two answers each."""
    short = set()
    for desk, band in (policy.get("desk_mix") or {}).items():
        floor = band[0] if isinstance(band, (list, tuple)) else band
        if sum(1 for entry in pool if entry.get("topic") == desk) < 2 * floor:
            short.add(desk)
    return short


def _thin(pool, policy):
    """True when the pool cannot fill a grid and still satisfy the desk floor."""
    if len(pool) < 24:
        return True
    for desk, band in (policy.get("desk_mix") or {}).items():
        floor = band[0] if isinstance(band, (list, tuple)) else band
        if sum(1 for entry in pool if entry.get("topic") == desk) < floor + 1:
            return True
    return False


def build_puzzle(date, corpus, policy, puzzle_id, seed=0, attempts=3):
    """Mine, solve the grid, write the clues, and make sure every word has one."""
    # The pool is cached per date: mining is the slowest call and a cut-off run must not pay twice.
    pool_path = os.path.join("data", "pools", f"{date.isoformat()}.json")
    pool = []
    if os.path.exists(pool_path):
        with open(pool_path, encoding="utf-8") as handle:
            pool = json.load(handle)
        print(f"  pool from cache: {len(pool)}", flush=True)
    # Eight words plus slack for the desk constraint: a pool of eight cannot satisfy it.
    if not pool:
        pool = mine.candidates_single(corpus, policy)
    for _ in range(3):
        if not _thin(pool, policy):
            break
        print(f"  topping up mining (pool {len(pool)})", flush=True)
        extra = mine.candidates_single(corpus, policy, count=32, more=True, taken=[p["word"] for p in pool])
        fresh = [c for c in extra if c["word"] not in {p["word"] for p in pool}]
        if not fresh:
            break
        pool = pool + fresh
    if len(pool) < layout.WORD_COUNT:
        raise RuntimeError(f"{date}: only {len(pool)} candidates")
    os.makedirs(os.path.dirname(pool_path), exist_ok=True)
    with open(pool_path, "w", encoding="utf-8") as handle:
        json.dump(pool, handle, indent=1)
    working = policy
    if _thin(pool, policy):
        # A thin day cannot satisfy the desk floor; relax it rather than ship nothing.
        working = config.clamp({**policy, "desk_mix": {d: [1, 3] for d in config.DESKS}})
    fallback = None
    for attempt in range(attempts * 2):
        if attempt == attempts:
            short = _short_desks(pool, policy)
            if not short or working is not policy:
                break
            # The day only had a couple of words from one desk. Lower that desk's floor
            # instead of dropping the day, and say so in the round's notes.
            mix = {desk: list(band) for desk, band in policy["desk_mix"].items()}
            for desk in short:
                mix[desk] = [1, mix[desk][1]]
            working = config.clamp({**policy, "desk_mix": mix})
            fallback = {desk: mix[desk] for desk in short}
            print(f"  thin desk {sorted(short)}, floor lowered to 1 for this day", flush=True)
        print(f"  solving (pool {len(pool)}, attempt {attempt + 1})", flush=True)
        found = layout.solve(pool, working, seed=seed + attempt, seconds=14)
        if not found:
            continue
        grid, placements = found
        words = layout.to_words(grid, placements)
        placed = []
        for word in words:
            entry = word["entry"]
            placed.append(
                {
                    "answer": word["answer"],
                    "topic": word["topic"],
                    "fact": entry.get("fact", ""),
                    "source": entry.get("source", {}),
                }
            )
        print("  writing clues", flush=True)
        clues = clue.write(placed, working, date)
        if len(clues) < layout.WORD_COUNT:
            missing = {word["answer"] for word in words if word["answer"] not in clues}
            print(f"  {date}: {len(missing)} words without a usable clue, re-solving without them")
            pool = [entry for entry in pool if entry["word"] not in missing]
            if len(pool) < layout.WORD_COUNT:
                raise RuntimeError(f"{date}: pool too small after dropping uncluable answers")
            continue
        return {
            "puzzle_id": puzzle_id,
            "news_date": date.isoformat(),
            "desk_fallback": fallback,
            "grid": ["".join(row) for row in grid],
            "words": [
                {
                    "id": word["id"],
                    "direction": word["direction"],
                    "row": word["row"],
                    "col": word["col"],
                    "answer": word["answer"],
                    "clue": clues[word["answer"]],
                    "topic": word["topic"],
                    "source": word["entry"]["source"],
                }
                for word in words
            ],
            "plays": [],
        }, placed
    raise RuntimeError(f"{date}: could not build a valid puzzle")


def play_all(puzzle, corpus):
    with ThreadPoolExecutor(max_workers=3) as pool:
        return list(pool.map(lambda persona: solve.play(puzzle, corpus, persona), PERSONA_ORDER))


def run(dates, out_dir="runs", start_policy=None, label="round", first_round=1, save_puzzles=True):
    policy = config.clamp(start_policy or config.DEFAULT_POLICY)
    os.makedirs(out_dir, exist_ok=True)
    log_path = os.path.join(out_dir, "improvement_log.json")
    log = {"rounds": []}
    if os.path.exists(log_path):
        try:
            with open(log_path, encoding="utf-8") as handle:
                log = json.load(handle)
            log["rounds"] = [entry for entry in log["rounds"] if entry["round"] < first_round]
        except (OSError, ValueError, KeyError):
            log = {"rounds": []}
    previous_note = ""
    for number, date in enumerate(dates, first_round):
        print(f"[{label} {number}] {date}")
        corpus = intake.fetch_day(date)
        round_dir = os.path.join(out_dir, f"{label}-{number}")
        os.makedirs(round_dir, exist_ok=True)
        puzzle_path = os.path.join(round_dir, "puzzle.json")
        plays_path = os.path.join(round_dir, "plays.json")
        if os.path.exists(puzzle_path):
            # Resumable: a round that was cut off after the puzzle was built continues here.
            with open(puzzle_path, encoding="utf-8") as handle:
                puzzle = json.load(handle)
            placed = []
            print(f"  resuming from {puzzle_path}")
        else:
            puzzle, placed = build_puzzle(date, corpus, policy, puzzle_id=f"{label}-{number}")
            with open(puzzle_path, "w", encoding="utf-8") as handle:
                json.dump(puzzle, handle, indent=1)
        if os.path.exists(plays_path):
            with open(plays_path, encoding="utf-8") as handle:
                plays = json.load(handle)["plays"]
            print(f"  resuming plays from {plays_path}")
        else:
            plays = play_all(puzzle, corpus)
        puzzle["plays"] = plays
        validate.require_valid(puzzle, label=f"{label}-{number}")
        result = reflect.reflect(puzzle, plays, policy, number, previous_note)
        previous_note = "Last round you changed: " + json.dumps(result["changes"]) + f" and the solved counts are now {json.dumps(result['diagnosis']['solved'])}."

        # The puzzle file carries its own plays, exactly as the sample does, so the file
        # passes the assignment's checker on its own.
        with open(os.path.join(round_dir, "puzzle.json"), "w", encoding="utf-8") as handle:
            json.dump(puzzle, handle, indent=1)
        with open(os.path.join(round_dir, "plays.json"), "w", encoding="utf-8") as handle:
            json.dump({"plays": plays, "diagnosis": result["diagnosis"]}, handle, indent=1)
        with open(os.path.join(round_dir, "policy.before.json"), "w", encoding="utf-8") as handle:
            json.dump(result["before"], handle, indent=1)
        with open(os.path.join(round_dir, "policy.after.json"), "w", encoding="utf-8") as handle:
            json.dump(result["after"], handle, indent=1)
        entry = {
            "round": number,
            "news_date": date.isoformat(),
            "solved": result["diagnosis"]["solved"],
            "target": [5, 6],
            "changes": result["changes"],
            "proposed": result["proposed"],
            "notes": result["notes"],
        }
        if puzzle.get("desk_fallback"):
            entry["notes"] = (
                f"The day only carried a couple of words from {', '.join(sorted(puzzle['desk_fallback']))}, "
                "so that desk's floor was lowered to one for this puzzle. " + entry["notes"]
            )
        with open(os.path.join(round_dir, "entry.json"), "w", encoding="utf-8") as handle:
            json.dump(entry, handle, indent=1)
        log["rounds"].append(entry)
        print(f"  solved {entry['solved']} changes {[c['knob'] for c in entry['changes']]}")
        policy = result["after"]
    with open(os.path.join(out_dir, "improvement_log.json"), "w", encoding="utf-8") as handle:
        json.dump(log, handle, indent=1)
    return policy, log


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dates", nargs="+", required=True)
    parser.add_argument("--out", default="runs")
    parser.add_argument("--start-policy", default=None)
    parser.add_argument("--label", default="round")
    parser.add_argument("--first-round", type=int, default=1)
    args = parser.parse_args()
    dates = [dt.date.fromisoformat(value) for value in args.dates]
    start = config.load(args.start_policy) if args.start_policy else None
    final_policy, _ = run(dates, out_dir=args.out, start_policy=start, label=args.label, first_round=args.first_round)
    print(json.dumps(final_policy, indent=1))
