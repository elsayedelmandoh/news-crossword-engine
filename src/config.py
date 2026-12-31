"""The creator's policy: the thing the creator is allowed to change about itself."""

from __future__ import annotations

import copy
import json

DESKS = ("sports", "entertainment", "current_affairs")

DEFAULT_POLICY = {
    "version": 1,
    "answer_obscurity": {"prominence": "standfirst", "min_articles": 1},
    "max_word_length": 9,
    "desk_mix": {"sports": [2, 3], "entertainment": [2, 3], "current_affairs": [2, 3]},
    "clue_style": "mixed",
    "crossing_density": "medium",
    "persona_floor": 2,
}

BOUNDS = {
    "answer_obscurity.prominence": ["headline", "standfirst", "body"],
    "answer_obscurity.min_articles": (1, 4),
    "max_word_length": (6, 9),
    "clue_style": ["direct", "mixed", "oblique"],
    "crossing_density": ["low", "medium", "high"],
    "persona_floor": (1, 3),
    "desk_mix": (1, 4),
}


def load(path):
    with open(path, encoding="utf-8") as handle:
        return clamp(json.load(handle))


def save(path, policy):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(policy, handle, indent=2)
        handle.write("\n")


def _clamp_value(name, value):
    rule = BOUNDS.get(name)
    if rule is None:
        return value
    if isinstance(rule, list):
        return value if value in rule else rule[0]
    low, high = rule
    try:
        number = int(value)
    except (TypeError, ValueError):
        return low
    return max(low, min(high, number))


def clamp(policy):
    """Force every knob inside its declared range. Code, not trust."""
    out = copy.deepcopy(DEFAULT_POLICY)
    out.update({k: v for k, v in policy.items() if k in DEFAULT_POLICY})
    out["version"] = int(policy.get("version", 1))
    obscurity = dict(DEFAULT_POLICY["answer_obscurity"])
    obscurity.update(policy.get("answer_obscurity", {}) or {})
    obscurity["prominence"] = _clamp_value("answer_obscurity.prominence", obscurity.get("prominence"))
    obscurity["min_articles"] = _clamp_value("answer_obscurity.min_articles", obscurity.get("min_articles"))
    out["answer_obscurity"] = obscurity
    out["max_word_length"] = _clamp_value("max_word_length", out.get("max_word_length"))
    out["clue_style"] = _clamp_value("clue_style", out.get("clue_style"))
    out["crossing_density"] = _clamp_value("crossing_density", out.get("crossing_density"))
    out["persona_floor"] = _clamp_value("persona_floor", out.get("persona_floor"))
    mix = {}
    given = policy.get("desk_mix", {}) or {}
    for desk in DESKS:
        pair = given.get(desk) or DEFAULT_POLICY["desk_mix"][desk]
        low = _clamp_value("desk_mix", pair[0])
        high = _clamp_value("desk_mix", pair[1])
        if low > high:
            low, high = high, low
        mix[desk] = [low, high]
    out["desk_mix"] = mix
    return out


def diff(before, after):
    """Human-readable list of knob changes."""
    changes = []

    def walk(a, b, prefix=""):
        if isinstance(a, dict) and isinstance(b, dict):
            for key in sorted(set(a) | set(b)):
                walk(a.get(key), b.get(key), f"{prefix}{key}.")
        elif a != b:
            changes.append({"knob": prefix.rstrip("."), "from": a, "to": b})

    walk(before, after)
    return changes
