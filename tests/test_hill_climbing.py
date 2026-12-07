import unittest
from random import Random
from unittest.mock import Mock, patch

from src.evolution.chromosome import decode_chromosome
from src.evolution.fitness import FitnessResult
from src.evolution.hill_climbing import random_neighbor, run_hill_climbing


class HillClimbingTests(unittest.TestCase):
    def test_neighbors_change_exactly_one_bit_and_remain_valid(self):
        start = "000001010" + "0" * 23
        rng = Random(42)
        for _ in range(200):
            candidate = random_neighbor(start, rng)
            self.assertEqual(sum(a != b for a, b in zip(start, candidate)), 1)
            self.assertEqual(len(set(decode_chromosome(candidate).attack_patterns)), 3)

    def test_only_strict_improvements_are_accepted_and_repeats_are_evaluated(self):
        start = "000001010" + "0" * 23
        worse = start[:-1] + "1"
        tied = start[:-2] + "10"
        better = start[:-3] + "100"
        evaluator = Mock()
        evaluator.evaluate_many.side_effect = [
            [FitnessResult(wins)] for wins in (50, 40, 40, 50, 70)
        ]
        with patch("src.evolution.hill_climbing.random_chromosome", return_value=start), patch(
            "src.evolution.hill_climbing.random_neighbor", side_effect=[worse, worse, tied, better]
        ) as neighbor:
            climb, = run_hill_climbing(evaluator, budget=5, runs=1, seed=42)

        self.assertEqual([call.args[0] for call in evaluator.evaluate_many.call_args_list],
                         [[start], [worse], [worse], [tied], [better]])
        self.assertTrue(all(call.args[0] == start for call in neighbor.call_args_list))
        self.assertEqual((climb.chromosome, climb.result.wins, climb.accepted_moves), (better, 70, 1))

    def test_budget_is_distributed_exactly(self):
        evaluator = Mock()
        evaluator.evaluate_many.side_effect = lambda candidates: [FitnessResult(70) for _ in candidates]
        climbs = run_hill_climbing(evaluator, budget=4239, runs=13, seed=42)
        self.assertEqual([climb.budget for climb in climbs], [327] + [326] * 12)
        self.assertEqual(sum(len(call.args[0]) for call in evaluator.evaluate_many.call_args_list), 4239)
