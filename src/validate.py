"""Run the assignment's own checker against a puzzle, in-process."""

from __future__ import annotations

import importlib.util
import os

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "check_puzzle.py")


def _checker():
    spec = importlib.util.spec_from_file_location("check_puzzle", PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def errors(puzzle):
    return _checker().check(puzzle)


def require_valid(puzzle, label=""):
    found = errors(puzzle)
    if found:
        raise ValueError(f"{label}: " + "; ".join(found))
    return True
