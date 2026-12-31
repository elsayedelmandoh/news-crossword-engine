"""The player must never see an answer, and the miss limits must hold."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.player import solve  # noqa: E402


PUZZLE = {
    "grid": ["CAT", "###", "###"],
    "words": [
        {"id": "1A", "direction": "across", "row": 1, "col": 1, "answer": "CAT", "clue": "A small animal that purrs", "topic": "other"},
    ],
}


class View(unittest.TestCase):
    def test_view_has_no_answers(self):
        view = solve.view(PUZZLE)
        self.assertNotIn("answer", str(view))
        self.assertEqual(view["words"][0]["length"], 3)


class Pattern(unittest.TestCase):
    def test_pattern_check(self):
        self.assertTrue(solve._fits_pattern("CAT", "..."))
        self.assertTrue(solve._fits_pattern("CAT", "C.T"))
        self.assertFalse(solve._fits_pattern("DOG", "C.T"))
        self.assertFalse(solve._fits_pattern("CATS", "..."))


class MissLimit(unittest.TestCase):
    def test_gives_up_after_the_limit(self):
        class FakeLLM:
            LLMError = RuntimeError

            @staticmethod
            def generate(*args, **kwargs):
                return {"guesses": [{"word": "1A", "guess": "DOG"}]}

        original = solve.llm
        solve.llm = FakeLLM
        try:
            corpus = {"articles": {}, "events": {}}
            play = solve.play(PUZZLE, corpus, "sports_fan")
        finally:
            solve.llm = original
        self.assertTrue(play["gave_up"])
        self.assertEqual(play["words_solved"], 0)
        self.assertLessEqual(len(play["attempts"]), 3)


if __name__ == "__main__":
    unittest.main()
