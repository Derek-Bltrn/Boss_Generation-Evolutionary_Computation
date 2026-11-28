import unittest
from dataclasses import replace

from src.evolution.chromosome import decode_chromosome
from src.evolution.fitness import FitnessResult
from src.evolution.genetic_algorithm import GeneticSettings, run_genetic_algorithm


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
        self.assertLessEqual(len(evaluator.evaluated), 7 + 3 * 5)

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
