"""Every puzzle file must pass the assignment's own checker on its own."""

import glob
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src import validate  # noqa: E402


def puzzle_files():
    return sorted(glob.glob(os.path.join(ROOT, "puzzles", "*.json")) + glob.glob(os.path.join(ROOT, "runs", "round-*", "puzzle.json")))


class Checker(unittest.TestCase):
    def test_every_puzzle_passes(self):
        files = puzzle_files()
        if not files:
            self.skipTest("no puzzle files yet")
        for path in files:
            with self.subTest(path=os.path.relpath(path, ROOT)):
                import json

                puzzle = json.load(open(path, encoding="utf-8"))
                self.assertEqual(validate.errors(puzzle), [], path)


if __name__ == "__main__":
    unittest.main()
