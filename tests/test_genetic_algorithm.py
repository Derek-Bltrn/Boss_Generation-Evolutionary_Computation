import unittest
from dataclasses import replace
from unittest.mock import patch

from src.evolution.chromosome import decode_chromosome
from src.evolution.fitness import FitnessResult
from src.evolution.genetic_algorithm import (
    GeneticSettings, Individual, _next_generation, _select_elites, run_genetic_algorithm,
)


class RecordingEvaluator:
    def __init__(self):
        self.evaluated = []

    def evaluate_many(self, chromosomes):
        for chromosome in chromosomes:
            decode_chromosome(chromosome)
        self.evaluated.extend(chromosomes)
        return [FitnessResult(int(chromosome, 2) % 101) for chromosome in chromosomes]


class GeneticAlgorithmTests(unittest.TestCase):
    def test_run_is_reproducible_and_keeps_elites_and_population_size(self):
        settings = GeneticSettings(population_size=7, generations=4)
        evaluator = RecordingEvaluator()
        progress = []
        first = run_genetic_algorithm(evaluator, settings, seed=42, on_generation=progress.append)
        second = run_genetic_algorithm(RecordingEvaluator(), settings, seed=42)

        self.assertEqual(first, second)
        self.assertEqual(first.history, tuple(progress))
        self.assertEqual(len(first.population), settings.population_size)
        self.assertEqual([summary.generation for summary in first.history], [1, 2, 3, 4])
        best_scores = [summary.best.fitness for summary in first.history]
        self.assertEqual(best_scores, sorted(best_scores))
        self.assertEqual(len(evaluator.evaluated), len(set(evaluator.evaluated)))
        self.assertEqual(first.archive[0].fitness, best_scores[-1])
        self.assertEqual(first.history[-1].evaluations, len(evaluator.evaluated))
        offspring_per_generation = settings.population_size - settings.elite_count
        self.assertLessEqual(len(evaluator.evaluated), 7 + 3 * offspring_per_generation)

        initial = run_genetic_algorithm(RecordingEvaluator(), replace(settings, generations=1), seed=42)
        next_run = run_genetic_algorithm(RecordingEvaluator(), replace(settings, generations=2), seed=42)
        for elite in initial.population[:settings.elite_count]:
            self.assertIn(elite, next_run.population)

    def test_exact_duplicates_reuse_their_fitness(self):
        settings = GeneticSettings(
            population_size=6, generations=3, crossover_probability=0, mutation_probability=0
        )
        evaluator = RecordingEvaluator()
        run = run_genetic_algorithm(evaluator, settings, seed=12)
        self.assertEqual(len(run.archive), settings.population_size)
        self.assertEqual([summary.evaluations for summary in run.history], [6, 6, 6])
        self.assertEqual(len(evaluator.evaluated), 6)

    def test_final_mutation_flag_only_changes_the_last_generation_transition(self):
        settings = GeneticSettings(population_size=6, generations=4, mutate_final_generation=False)
        with patch("src.evolution.genetic_algorithm._next_generation", wraps=_next_generation) as transition:
            run_genetic_algorithm(RecordingEvaluator(), settings, seed=42)

        used_settings = [call.args[1] for call in transition.call_args_list]
        self.assertEqual(used_settings, [settings, settings, replace(settings, mutation_probability=0.0)])

    def test_unique_population_fills_repeated_offspring_slots_with_new_bosses(self):
        settings = GeneticSettings(population_size=5, generations=2, elite_count=1,
                                   crossover_probability=0, mutation_probability=0, unique_population=True)
        evaluator = RecordingEvaluator()
        with patch("src.evolution.genetic_algorithm.tournament_selection", return_value=0):
            run = run_genetic_algorithm(evaluator, settings, seed=42)

        self.assertEqual(len({item.chromosome for item in run.population}), 5)
        self.assertEqual(len(evaluator.evaluated), 9)
        self.assertIn(run.history[0].best, run.population)

    def test_diverse_elites_prefer_new_styles_without_retaining_attack_permutations(self):
        best = Individual("000001010" + "0" * 23, FitnessResult(70))
        permutation = Individual("001000010" + "0" * 23, FitnessResult(70))
        same_style = Individual("000001010" + "0" * 22 + "1", FitnessResult(69))
        different_style = Individual("000001011" + "0" * 23, FitnessResult(68))
        poor = Individual("100101110" + "0" * 23, FitnessResult(30))
        settings = GeneticSettings(population_size=5, generations=2, elite_count=3, diverse_elites=True)

        elites = _select_elites([best, permutation, same_style, different_style, poor], settings)

        self.assertEqual(elites, [best, different_style, same_style])

    def test_evaluation_budget_caps_combats_and_preserves_population_size(self):
        settings = GeneticSettings(population_size=7, generations=10, elite_count=2, mutation_probability=1)
        evaluator = RecordingEvaluator()
        run = run_genetic_algorithm(evaluator, settings, seed=42, evaluation_budget=8)

        self.assertEqual(len(evaluator.evaluated), 8)
        self.assertEqual(len(run.history), 2)
        self.assertEqual(len(run.population), 7)
        self.assertGreater(run.history[-1].parents_retained_for_budget, 0)
        self.assertTrue(all(item.chromosome in evaluator.evaluated for item in run.population))
