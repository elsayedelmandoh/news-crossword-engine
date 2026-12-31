"""The grid solver must agree with the assignment's checker, not with itself."""

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.creator import layout  # noqa: E402


class RunExtraction(unittest.TestCase):
    def test_sample_ids_and_cells(self):
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "sample_puzzle.json")
        puzzle = json.load(open(path, encoding="utf-8"))
        grid = [list(row) for row in puzzle["grid"]]
        runs = layout.runs_of(grid)
        self.assertEqual(len(runs), 8)
        for word in puzzle["words"]:
            direction, row, col, _cells, answer = runs[word["id"]]
            self.assertEqual((direction, row, col, answer), (word["direction"], word["row"], word["col"], word["answer"]))

    def test_stray_letter_breaks_the_placement_check(self):
        grid = layout.empty_grid()
        grid[0][0] = "A"
        grid[0][1] = "B"
        self.assertFalse(layout.placements_ok(grid, []))

    def test_two_letter_run_is_not_a_word(self):
        grid = layout.empty_grid()
        grid[4][4] = "A"
        grid[4][5] = "B"
        runs = layout.runs_of(grid)
        self.assertEqual(runs["1A"][4], "AB")


class Solver(unittest.TestCase):
    def test_solves_a_pool_and_places_eight_words(self):
        words = ["CRICKET", "CABINET", "TRAILER", "SINGER", "BUDGET", "MERGER", "WICKET", "MEDAL",
                 "STADIUM", "CONCERT", "VERDICT", "TREATY", "SUMMIT", "RECORD", "SCREEN", "NOVEL",
                 "PARLIAMENT", "COACH", "STRIKER", "ENCORE", "PREMIERE"]
        topics = ["sports", "entertainment", "current_affairs"]
        pool = [{"word": w, "topic": topics[i % 3]} for i, w in enumerate(words)]
        found = layout.solve(pool, {"max_word_length": 9, "desk_mix": {"sports": [2, 3], "entertainment": [2, 3], "current_affairs": [2, 3]}}, seed=3, seconds=20)
        self.assertIsNotNone(found)
        grid, placements = found
        self.assertEqual(len(placements), 8)
        self.assertTrue(layout.placements_ok(grid, placements))


class DeskMix(unittest.TestCase):
    def test_desk_mix_is_enforced(self):
        pairs = [("CRICKET", "sports"), ("WICKET", "sports"), ("MEDAL", "sports"), ("STADIUM", "sports"),
                 ("ALBUM", "entertainment"), ("SINGER", "entertainment"), ("TRAILER", "entertainment"),
                 ("SCREEN", "entertainment"), ("ENCORE", "entertainment"), ("BUDGET", "current_affairs"),
                 ("MERGER", "current_affairs"), ("SUMMIT", "current_affairs"), ("TREATY", "current_affairs"),
                 ("VERDICT", "current_affairs")]
        pool = [{"word": w, "topic": t} for w, t in pairs]
        policy = {"max_word_length": 9, "desk_mix": {"sports": [2, 3], "entertainment": [2, 3], "current_affairs": [2, 3]}}
        found = layout.solve(pool, policy, seed=1, seconds=20)
        self.assertIsNotNone(found)
        counts = {}
        for placed in found[1]:
            counts[placed["topic"]] = counts.get(placed["topic"], 0) + 1
        for desk, (low, high) in policy["desk_mix"].items():
            self.assertGreaterEqual(counts.get(desk, 0), low, desk)
            self.assertLessEqual(counts.get(desk, 0), high, desk)


if __name__ == "__main__":
    unittest.main()
