import unittest
from random import Random
from unittest.mock import Mock

from src.evolution.chromosome import decode_chromosome
from src.evolution.operators import (
    bit_flip_mutation,
    five_bit_mutation,
    mixed_mutation,
    one_point_crossover,
    random_chromosome,
    tournament_selection,
)


class GeneticOperatorTests(unittest.TestCase):
    def test_five_bit_mutation_draws_once_and_retries_invalid_combinations(self):
        chromosome = "000001010" + "0" * 23
        rng = Mock(spec=Random)
        rng.random.return_value = 0.02
        rng.sample.side_effect = [[2, 9, 10, 11, 12], [10, 12, 15, 20, 31]]
        result = five_bit_mutation(chromosome, rng)
        self.assertEqual([index for index, (a, b) in enumerate(zip(chromosome, result)) if a != b],
                         [10, 12, 15, 20, 31])
        decode_chromosome(result)
        rng.random.assert_called_once_with()

    def test_five_bit_mutation_does_not_sample_bits_when_inactive(self):
        chromosome = "000001010" + "0" * 23
        rng = Mock(spec=Random)
        rng.random.return_value = 0.05
        self.assertEqual(five_bit_mutation(chromosome, rng), chromosome)
        rng.sample.assert_not_called()

    def test_one_point_crossover_uses_one_internal_gene_boundary(self):
        first = "001100111" + "0" * 23
        second = "001100111" + "1" * 23
        rng = Mock(spec=Random)
        rng.randrange.return_value = 4

        self.assertEqual(one_point_crossover(first, second, rng),
                         (first[:13] + second[13:], second[:13] + first[13:]))
        rng.randrange.assert_called_once_with(1, 10)
        rng.random.assert_not_called()

    def test_optional_mixed_mutation_changes_one_numeric_gene_or_uses_bit_flips(self):
        chromosome = "001000111" + "0" * 23
        rng = Mock(spec=Random)
        rng.random.side_effect = [0.1, 0.1]
        rng.choice.side_effect = [9, 1]
        self.assertEqual(mixed_mutation(chromosome, rng, probability=0.03, local_share=0.5),
                         chromosome[:-1] + "1")
        self.assertEqual(mixed_mutation(chromosome, Random(9), probability=0.03, local_share=0),
                         bit_flip_mutation(chromosome, Random(9)))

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
        rng.randrange.return_value = 1
        rng.choice.side_effect = [3, 4]

        first_child, second_child = one_point_crossover(first, second, rng)

        self.assertEqual(first_child, "001111011" + "1" * 23)
        self.assertEqual(second_child, "010100111" + "0" * 23)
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
                children.extend(five_bit_mutation(child, rng) for child in one_point_crossover(*parents, rng))
            return children

        first_run = population(18)
        self.assertEqual(first_run, population(18))
        for chromosome in first_run:
            self.assertEqual(len(set(decode_chromosome(chromosome).attack_patterns)), 3)
