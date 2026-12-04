import random
import re
import unittest

from archive import puzzles
from tests.solvers import SOLVERS

ROUNDS = 600


class PuzzleBank(unittest.TestCase):
    def test_every_template_is_solvable_from_what_the_player_sees(self):
        for category, bank in puzzles.BANK.items():
            for name, make in bank.items():
                rng = random.Random(name)
                for round_ in range(ROUNDS):
                    made = make(rng)
                    with self.subTest(template=name, round=round_):
                        solved = SOLVERS[name](made)
                        norm = made["norm"]
                        self.assertIn(puzzles.normalise(solved, norm), {puzzles.normalise(a, norm) for a in made["answers"]})

    def test_hints_never_contain_the_answer(self):
        for bank in puzzles.BANK.values():
            for name, make in bank.items():
                rng = random.Random(name + "hint")
                for _ in range(ROUNDS):
                    made = make(rng)
                    answer = re.sub(r"[^a-z0-9]", "", made["answers"][0].lower())
                    if made["norm"] != "number" and len(answer) > 3:
                        self.assertNotIn(answer, re.sub(r"[^a-z0-9]", "", made["hint"].lower()), name)

    def test_games_cover_ten_categories_in_difficulty_order_without_repeats(self):
        rng, use, seen = random.Random(7), {}, set()
        previous = set()
        for _ in range(3):
            game = puzzles.build_game(rng, use, seen)
            self.assertEqual({c["category"] for c in game}, set(puzzles.CATEGORIES))
            levels = [c["category"] for c in game]
            self.assertEqual(set(levels[:3]), set(puzzles.TIERS[0][2]))
            self.assertEqual(set(levels[-3:]), set(puzzles.TIERS[2][2]))
            prints = {c["fingerprint"] for c in game}
            self.assertFalse(prints & seen)
            names = {c["template"] for c in game}
            self.assertFalse(names & previous, "a template repeated in back-to-back games")
            previous = names
            seen |= prints
            for c in game:
                use[c["template"]] = use.get(c["template"], 0) + 1


if __name__ == "__main__":
    unittest.main()
