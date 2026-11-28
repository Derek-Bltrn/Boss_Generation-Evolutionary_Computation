import argparse
import os
from collections.abc import Callable
from dataclasses import dataclass
from random import Random
from time import perf_counter

from src.evolution.fitness import EVALUATION_SEEDS, FitnessEvaluator, FitnessResult
from src.evolution.operators import (
    bit_flip_mutation,
    random_chromosome,
    tournament_selection,
    uniform_crossover,
)


@dataclass(frozen=True, slots=True)
class GeneticSettings:
    population_size: int = 40
    generations: int = 20
    elite_count: int = 2
    tournament_size: int = 3
    crossover_probability: float = 0.80
    mutation_probability: float = 0.03

    def __post_init__(self):
        if self.population_size < 2 or self.generations < 1:
            raise ValueError("Use at least two individuals and one generation.")
        if not 0 <= self.elite_count < self.population_size:
            raise ValueError("Elitism must leave at least one position for offspring.")
        if not 1 <= self.tournament_size <= self.population_size:
            raise ValueError("Tournament size must fit within the population.")
        if not 0 <= self.crossover_probability <= 1 or not 0 <= self.mutation_probability <= 1:
            raise ValueError("Crossover and mutation probabilities must be between zero and one.")


@dataclass(frozen=True, slots=True)
class Individual:
    chromosome: str
    result: FitnessResult

    @property
    def fitness(self) -> int:
        return self.result.fitness


@dataclass(frozen=True, slots=True)
class GenerationSummary:
    generation: int
    best: Individual
    mean_fitness: float
    evaluations: int


@dataclass(frozen=True, slots=True)
class GeneticRun:
    population: tuple[Individual, ...]
    archive: tuple[Individual, ...]
    history: tuple[GenerationSummary, ...]


def _next_generation(
    population: list[Individual], settings: GeneticSettings, rng: Random
) -> list[str]:
    chromosomes = [individual.chromosome for individual in population[:settings.elite_count]]
    scores = [individual.fitness for individual in population]
    while len(chromosomes) < settings.population_size:
        parents = [
            population[tournament_selection(scores, rng, tournament_size=settings.tournament_size)].chromosome
            for _ in range(2)
        ]
        children = uniform_crossover(*parents, rng, probability=settings.crossover_probability)
        free_positions = settings.population_size - len(chromosomes)
        chromosomes.extend(
            bit_flip_mutation(child, rng, probability=settings.mutation_probability)
            for child in children[:free_positions]
        )
    return chromosomes


def run_genetic_algorithm(
    evaluator: FitnessEvaluator,
    settings: GeneticSettings,
    *,
    seed: int,
    on_generation: Callable[[GenerationSummary], None] | None = None,
) -> GeneticRun:
    """Search by fitness while evaluating each distinct chromosome once per run."""
    rng = Random(seed)
    chromosomes = [random_chromosome(rng) for _ in range(settings.population_size)]
    cache: dict[str, FitnessResult] = {}
    history = []

    for generation in range(1, settings.generations + 1):
        pending = list(dict.fromkeys(bits for bits in chromosomes if bits not in cache))
        if pending:
            results = evaluator.evaluate_many(pending)
            cache.update(zip(pending, results, strict=True))

        population = [Individual(bits, cache[bits]) for bits in chromosomes]
        population.sort(key=lambda individual: individual.fitness, reverse=True)
        summary = GenerationSummary(
            generation,
            population[0],
            sum(individual.fitness for individual in population) / len(population),
            len(cache),
        )
        history.append(summary)
        if on_generation is not None:
            on_generation(summary)
        if generation < settings.generations:
            chromosomes = _next_generation(population, settings, rng)

    archive = sorted(
        (Individual(bits, result) for bits, result in cache.items()),
        key=lambda individual: individual.fitness,
        reverse=True,
    )
    return GeneticRun(tuple(population), tuple(archive), tuple(history))


if __name__ == "__main__":
    defaults = GeneticSettings()
    parser = argparse.ArgumentParser(description="Evolve bosses against the fixed 100-fight benchmark.")
    parser.add_argument("--population", type=int, default=defaults.population_size)
    parser.add_argument("--generations", type=int, default=defaults.generations)
    parser.add_argument("--seed", type=int, default=0, help="Seed for the search and genetic operators.")
    parser.add_argument("--workers", type=int, default=min(os.cpu_count() or 1, 61))
    args = parser.parse_args()
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

    def print_generation(summary: GenerationSummary):
        print(
            f"Generation {summary.generation:2d}/{args.generations}: "
            f"best {summary.best.fitness}/100 ({summary.best.result.wins} player wins), "
            f"mean {summary.mean_fitness:.2f}, evaluated {summary.evaluations} unique bosses",
            flush=True,
        )

    try:
        settings = GeneticSettings(population_size=args.population, generations=args.generations)
        started = perf_counter()
        with FitnessEvaluator(workers=args.workers) as evaluator:
            run = run_genetic_algorithm(
                evaluator, settings, seed=args.seed, on_generation=print_generation
            )
    except ValueError as error:
        parser.error(str(error))

    evaluations = len(run.archive)
    print(f"\nEvaluated {evaluations} unique bosses in {perf_counter() - started:.2f}s "
          f"({evaluations * len(EVALUATION_SEEDS)} fights).")
    print("Highest scoring chromosomes:")
    for individual in run.archive[:5]:
        print(f"  {individual.chromosome}  fitness {individual.fitness}/100  "
              f"player wins {individual.result.wins}/{len(EVALUATION_SEEDS)}")
