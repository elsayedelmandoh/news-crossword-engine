"""The final run: three unseen days with the policy the loop ended on, plus a control arm."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os

from . import config, validate
from .loop import build_puzzle, play_all
from .news import intake

CONTROL_DIR = "runs/control"


def run_final(dates, policy, out_dir="puzzles", label="final"):
    os.makedirs(out_dir, exist_ok=True)
    results = []
    for number, date in enumerate(dates, 1):
        print(f"[{label} {number}] {date}")
        path = os.path.join(out_dir, f"final-{number}.json")
        if os.path.exists(path):
            # Resumable: a run cut off by a call limit continues with the next day.
            with open(path, encoding="utf-8") as handle:
                puzzle = json.load(handle)
            solved = {play["persona"]: play["words_solved"] for play in puzzle["plays"]}
            results.append({"puzzle": path, "news_date": date.isoformat(), "solved": solved})
            print(f"  {path} already built, solved {solved}")
            continue
        corpus = intake.fetch_day(date)
        puzzle, placed = build_puzzle(date, corpus, policy, puzzle_id=f"final-{number}")
        plays = play_all(puzzle, corpus)
        puzzle["plays"] = plays
        validate.require_valid(puzzle, label=f"{label}-{number}")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(puzzle, handle, indent=1)
        solved = {play["persona"]: play["words_solved"] for play in plays}
        results.append({"puzzle": path, "news_date": date.isoformat(), "solved": solved})
        print(f"  {path} solved {solved}")
    return results


def control(dates, policy, out_dir=CONTROL_DIR):
    os.makedirs(out_dir, exist_ok=True)
    results = []
    for number, date in enumerate(dates, 1):
        print(f"[control {number}] {date}")
        path = os.path.join(out_dir, f"control-{number}.json")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as handle:
                puzzle = json.load(handle)
            solved = {play["persona"]: play["words_solved"] for play in puzzle["plays"]}
            results.append({"puzzle": path, "news_date": date.isoformat(), "solved": solved})
            print(f"  {path} already built, solved {solved}")
            continue
        corpus = intake.fetch_day(date)
        puzzle, placed = build_puzzle(date, corpus, policy, puzzle_id=f"control-{number}", seed=100 + number)
        plays = play_all(puzzle, corpus)
        puzzle["plays"] = plays
        validate.require_valid(puzzle, label=f"control-{number}")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(puzzle, handle, indent=1)
        solved = {play["persona"]: play["words_solved"] for play in plays}
        results.append({"puzzle": path, "news_date": date.isoformat(), "solved": solved})
        print(f"  {path} solved {solved}")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dates", nargs="+", required=True)
    parser.add_argument("--policy", required=True)
    parser.add_argument("--control-policy", default=None)
    parser.add_argument("--out", default="puzzles")
    args = parser.parse_args()
    dates = [dt.date.fromisoformat(value) for value in args.dates]
    policy = config.load(args.policy)
    summary = {"final": run_final(dates, policy, out_dir=args.out), "policies": {"final": policy}}
    if args.control_policy:
        control_policy = config.load(args.control_policy)
        summary["control"] = control(dates, control_policy)
        summary["policies"]["control"] = control_policy
    with open(os.path.join("runs", "final_summary.json"), "w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=1)
    print(json.dumps(summary, indent=1))
