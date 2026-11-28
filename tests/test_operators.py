import unittest
from random import Random
from unittest.mock import Mock

from src.evolution.chromosome import decode_chromosome, split_chromosome
from src.evolution.operators import (
    bit_flip_mutation,
    random_chromosome,
    tournament_selection,
    uniform_crossover,
)


class GeneticOperatorTests(unittest.TestCase):
    def test_uniform_crossover_swaps_whole_genes(self):
        first = "001100111" + "0" * 23
        second = "001100111" + "1" * 23
        rng = Mock(spec=Random)
        rng.random.side_effect = [0.0] + [0.25, 0.75] * 5

        first_child, second_child = uniform_crossover(first, second, rng)

        for index, (first_gene, second_gene, first_result, second_result) in enumerate(
            zip(*(split_chromosome(bits) for bits in (first, second, first_child, second_child)))
        ):
            expected = (second_gene, first_gene) if index % 2 == 0 else (first_gene, second_gene)
            self.assertEqual((first_result, second_result), expected)
        rng.choice.assert_not_called()

    def test_mutation_repairs_only_duplicate_slots(self):
        chromosome = "001000111" + "0" * 23
        rng = Mock(spec=Random)
        rng.random.side_effect = [0.0 if index in (5, 9) else 0.9 for index in range(32)]
        rng.choice.return_value = 2

        result = bit_flip_mutation(chromosome, rng)

        self.assertEqual(result, "0010101111" + "0" * 22)
        rng.choice.assert_called_once_with((0, 2, 3, 4, 5, 6))

    def test_crossover_repairs_two_duplicates_without_replacing_any_other_gene(self):
        first = "001010111" + "0" * 23
        second = "010111001" + "1" * 23
        rng = Mock(spec=Random)
        rng.random.side_effect = [0.0, 0.9, 0.9, 0.0] + [0.9] * 7
        rng.choice.side_effect = [3, 4]

        first_child, second_child = uniform_crossover(first, second, rng)

        self.assertEqual(first_child, "001010011" + "0" * 23)
        self.assertEqual(second_child, "010111100" + "1" * 23)
        self.assertEqual(rng.choice.call_count, 2)

    def test_tournament_selects_best_sampled_individual(self):
        rng = Mock(spec=Random)
        rng.sample.return_value = [0, 2, 3]
        self.assertEqual(tournament_selection([30, 100, 90, 50], rng), 2)
        rng.sample.assert_called_once_with(range(4), 3)

    def test_seeded_operators_always_produce_valid_chromosomes(self):
        def population(seed):
            rng = Random(seed)
            children = []
            for _ in range(100):
                parents = (random_chromosome(rng), random_chromosome(rng))
                children.extend(bit_flip_mutation(child, rng) for child in uniform_crossover(*parents, rng))
            return children

        first_run = population(18)
        self.assertEqual(first_run, population(18))
        for chromosome in first_run:
            self.assertEqual(len(set(decode_chromosome(chromosome).attack_patterns)), 3)
