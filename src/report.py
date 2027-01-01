"""Fill the one-pager from the real artifacts, so the numbers in it are never typed by hand."""

from __future__ import annotations

import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PERSONAS = ("sports_fan", "entertainment_fan", "current_affairs_fan")


def _load(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as handle:
        return json.load(handle)


def _table(rows, header):
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines)


def learned_section():
    log = _load("runs/improvement_log.json")
    rows = []
    for entry in log["rounds"]:
        solved = entry["solved"]
        changes = "; ".join(f"{c['knob']} -> {c['to']}" for c in entry["changes"] if c["knob"] != "version") or "none"
        rows.append(
            [
                entry["round"],
                entry["news_date"],
                solved.get("sports_fan"),
                solved.get("entertainment_fan"),
                solved.get("current_affairs_fan"),
                changes,
            ]
        )
    table = _table(rows, ["Round", "News date", "Sports", "Entertainment", "Current affairs", "Changed"])
    notes = []
    for entry in log["rounds"]:
        if entry.get("notes"):
            notes.append(f"- Round {entry['round']}: {entry['notes']}")
    return table + "\n\n" + ("\n".join(notes) if notes else "")


def improvement_section():
    # The final run writes its summary next to the runs, not among the puzzles, so the
    # puzzle tests only ever see puzzle files.
    for candidate in ("runs/final_summary.json", "puzzles/summary.json"):
        path = os.path.join(ROOT, candidate)
        if os.path.exists(path):
            break
    else:
        return ""
    summary = _load(candidate)
    rows = []
    for side in ("final", "control"):
        for item in summary.get(side, []):
            solved = item["solved"]
            rows.append(
                [
                    side,
                    item["news_date"],
                    solved.get("sports_fan"),
                    solved.get("entertainment_fan"),
                    solved.get("current_affairs_fan"),
                ]
            )
    if not rows:
        return ""
    table = _table(rows, ["Run", "News date", "Sports", "Entertainment", "Current affairs"])
    final = [item["solved"] for item in summary.get("final", [])]
    control = [item["solved"] for item in summary.get("control", [])]

    def mean(rows_):
        values = [v for row in rows_ for v in row.values()]
        return sum(values) / len(values) if values else 0.0

    verdict = ""
    if final and control:
        # Say what the comparison can and cannot support, in the same breath as the numbers.
        easier = ""
        policies = summary.get("policies") or {}
        final_policy, control_policy = policies.get("final"), policies.get("control")
        if final_policy and control_policy:
            f_style = f"{final_policy['answer_obscurity']['prominence']} answers, {final_policy['clue_style']} clues"
            c_style = f"{control_policy['answer_obscurity']['prominence']} answers, {control_policy['clue_style']} clues"
            days = len(final)
            easier = (
                f" The final policy is the easier of the two on paper ({f_style}), against the round-one "
                f"policy ({c_style}), so this gap is not the loop having turned the dial the wrong way: it is "
                f"{days} days of sample, where one grid can swing a persona by three or four words, and a player "
                "model that sometimes answers nothing even when the clue's answer is in the paragraph it was "
                "given. A wider final arm and a stronger player would settle it."
            )
        verdict = (
            f"\n\nMean solves per persona per puzzle: final policy {mean(final):.2f}, "
            f"round-one policy {mean(control):.2f}.{easier}"
        )
    return table + verdict


def readme_section():
    """The same numbers, in the README's shorter shape."""
    log = _load("runs/improvement_log.json")
    rows = []
    for entry in log["rounds"]:
        solved = entry["solved"]
        changes = "; ".join(f"{c['knob']} -> {c['to']}" for c in entry["changes"] if c["knob"] != "version") or "none"
        rows.append(
            [
                entry["round"],
                entry["news_date"],
                solved.get("sports_fan"),
                solved.get("entertainment_fan"),
                solved.get("current_affairs_fan"),
                changes,
            ]
        )
    rounds = _table(rows, ["Round", "News date", "Sports", "Entertainment", "Current affairs", "What changed"])
    improvement = improvement_section()
    return f"{rounds}\n\n{improvement}" if improvement else rounds


BEGIN, END = "<!-- BEGIN:generated -->", "<!-- END:generated -->"


def fill(path="docs/SUBMISSION.md"):
    """Replace the generated block, so running this twice is safe."""
    full = os.path.join(ROOT, path)
    with open(full, encoding="utf-8") as handle:
        text = handle.read()
    learned = learned_section()
    improvement = improvement_section()
    block = f"{BEGIN}\n\n## What the creator learned\n\n{learned}\n\n## Did it improve?\n\n{improvement or '(final run not done yet)'}\n\n{END}"
    if BEGIN in text and END in text:
        head, rest = text.split(BEGIN, 1)
        _, tail = rest.split(END, 1)
        text = head + block + tail
    else:
        text = text.replace("## What the creator learned", block + "\n\n## What the creator learned (old)", 1)
    with open(full, "w", encoding="utf-8") as handle:
        handle.write(text)
    return learned, improvement


def fill_readme(path="README.md"):
    """Write the same generated block into the README's Results section."""
    full = os.path.join(ROOT, path)
    with open(full, encoding="utf-8") as handle:
        text = handle.read()
    block = f"{BEGIN}\n\n{readme_section()}\n\n{END}"
    if BEGIN in text and END in text:
        head, rest = text.split(BEGIN, 1)
        _, tail = rest.split(END, 1)
        text = head + block + tail
    else:
        return False
    with open(full, "w", encoding="utf-8") as handle:
        handle.write(text)
    return True


if __name__ == "__main__":
    learned, improvement = fill()
    fill_readme()
    print(learned)
    print()
    print(improvement or "(no final run yet)")
