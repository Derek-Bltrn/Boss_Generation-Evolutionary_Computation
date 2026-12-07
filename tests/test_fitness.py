import unittest
from unittest.mock import patch

from src.evolution.chromosome import decode_chromosome
from src.evolution.fitness import FitnessEvaluator, FitnessResult
from src.simulation.combat import CombatResult


OVAL = "10011001110001011110111001011010"
ZIGZAG = "00101011111110101111001111111111"


class FitnessEvaluatorTests(unittest.TestCase):
    def test_every_chromosome_uses_the_same_permanent_seeds(self):
        oval, zigzag = map(decode_chromosome, (OVAL, ZIGZAG))
        wins_by_boss = {oval: 70, zigzag: 25}
        with patch("src.evolution.fitness.CombatPool") as pool_class:
            pool = pool_class.return_value

            def run_batch(jobs):
                jobs = list(jobs)
                self.assertEqual(jobs, [(boss, seed) for seed in range(100) for boss in (oval, zigzag)])
                return [
                    CombatResult("player" if seed < wins_by_boss[boss] else "boss", 300)
                    for boss, seed in jobs
                ]

            pool.run_batch.side_effect = run_batch
            with FitnessEvaluator(workers=4) as evaluator:
                expected = [FitnessResult(70), FitnessResult(25)]
                self.assertEqual(evaluator.evaluate_many(iter((OVAL, ZIGZAG))), expected)
                self.assertEqual(evaluator.evaluate_many((OVAL, ZIGZAG)), expected)

            pool_class.assert_called_once_with(4)
            self.assertEqual(pool.run_batch.call_count, 2)

    def test_empty_or_invalid_batches_do_not_run_combats(self):
        duplicate_attack = "001001111" + OVAL[9:]
        with patch("src.evolution.fitness.CombatPool") as pool_class:
            with FitnessEvaluator() as evaluator:
                self.assertEqual(evaluator.evaluate_many([]), [])
                with self.assertRaises(ValueError):
                    evaluator.evaluate_many((OVAL, duplicate_attack))
            pool_class.return_value.run_batch.assert_not_called()

    def test_fitness_normalizes_distance_to_either_extreme(self):
        cases = ((0, 0), (35, 50), (60, 600 / 7), (70, 100), (80, 200 / 3), (85, 50), (100, 0))
        for wins, score in cases:
            with self.subTest(wins=wins):
                result = FitnessResult(wins)
                self.assertEqual(result.win_rate, wins / 100)
                self.assertAlmostEqual(result.fitness, score)

        scores = [FitnessResult(wins).fitness for wins in range(101)]
        self.assertTrue(all(first < second for first, second in zip(scores[:70], scores[1:71])))
        self.assertTrue(all(first > second for first, second in zip(scores[70:100], scores[71:])))
