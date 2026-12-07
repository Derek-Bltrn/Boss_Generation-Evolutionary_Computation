import argparse
import os
from collections.abc import Callable
from dataclasses import dataclass, replace
from random import Random
from time import perf_counter

from src.evolution.chromosome import decode_chromosome
from src.evolution.fitness import EVALUATION_SEEDS, FitnessEvaluator, FitnessResult
from src.evolution.operators import (
    five_bit_mutation,
    mixed_mutation,
    one_point_crossover,
    random_chromosome,
    tournament_selection,
)


ELITE_STYLE_FITNESS_WINDOW = 5.0
DUPLICATE_ATTEMPT_LIMIT = 12


@dataclass(frozen=True, slots=True)
class GeneticSettings:
    population_size: int = 40
    generations: int = 20
    elite_count: int = 3
    tournament_size: int = 3
    crossover_probability: float = 1.0
    mutation_probability: float = 0.05
    diverse_elites: bool = False
    local_mutation_share: float = 0.0
    unique_population: bool = False
    mutate_final_generation: bool = True

    def __post_init__(self):
        if self.population_size < 2 or self.generations < 1:
            raise ValueError("Use at least two individuals and one generation.")
        if not 0 <= self.elite_count < self.population_size:
            raise ValueError("Elitism must leave at least one position for offspring.")
        if not 1 <= self.tournament_size <= self.population_size:
            raise ValueError("Tournament size must fit within the population.")
        if not 0 <= self.crossover_probability <= 1 or not 0 <= self.mutation_probability <= 1:
            raise ValueError("Crossover and mutation probabilities must be between zero and one.")
        if not 0 <= self.local_mutation_share <= 1:
            raise ValueError("Local mutation share must be between zero and one.")


@dataclass(frozen=True, slots=True)
class Individual:
    chromosome: str
    result: FitnessResult

    @property
    def fitness(self) -> float:
        return self.result.fitness


@dataclass(frozen=True, slots=True)
class GenerationSummary:
    generation: int
    best: Individual
    mean_fitness: float
    evaluations: int
    parents_retained_for_budget: int = 0


@dataclass(frozen=True, slots=True)
class GeneticRun:
    population: tuple[Individual, ...]
    archive: tuple[Individual, ...]
    history: tuple[GenerationSummary, ...]


def _select_elites(population: list[Individual], settings: GeneticSettings) -> list[Individual]:
    if not settings.diverse_elites or settings.elite_count == 0:
        return population[:settings.elite_count]

    candidates = []
    duplicates = []
    configurations = set()
    for individual in population:
        boss = decode_chromosome(individual.chromosome)
        attacks = tuple(sorted(boss.attack_patterns))
        count = 1 if attacks == (0, 5, 6) else boss.projectile_count
        equivalent = replace(boss, attack_patterns=attacks, projectile_count=count)
        if equivalent in configurations:
            duplicates.append(individual)
            continue
        configurations.add(equivalent)
        candidates.append((individual, (boss.movement_pattern, attacks)))

    elites = []
    styles = set()
    while candidates and len(elites) < settings.elite_count:
        minimum_fitness = candidates[0][0].fitness - ELITE_STYLE_FITNESS_WINDOW
        index = next((index for index, (individual, style) in enumerate(candidates)
                      if individual.fitness >= minimum_fitness and style not in styles), 0)
        individual, style = candidates.pop(index)
        elites.append(individual)
        styles.add(style)

    return elites + duplicates[:settings.elite_count - len(elites)]


def _random_unused_chromosome(rng: Random, occupied: set[str]) -> str:
    chromosome = random_chromosome(rng)
    while chromosome in occupied:
        chromosome = random_chromosome(rng)
    return chromosome


def _next_generation(
    population: list[Individual], settings: GeneticSettings, rng: Random
) -> list[str]:
    chromosomes = [individual.chromosome for individual in _select_elites(population, settings)]
    occupied = set(chromosomes)
    duplicate_attempts = 0
    scores = [individual.fitness for individual in population]
    while len(chromosomes) < settings.population_size:
        parents = [
            population[tournament_selection(scores, rng, tournament_size=settings.tournament_size)].chromosome
            for _ in range(2)
        ]
        children = one_point_crossover(*parents, rng, probability=settings.crossover_probability)
        free_positions = settings.population_size - len(chromosomes)
        for child in children[:free_positions]:
            if settings.local_mutation_share:
                child = mixed_mutation(child, rng, probability=settings.mutation_probability,
                                       local_share=settings.local_mutation_share)
            else:
                child = five_bit_mutation(child, rng, probability=settings.mutation_probability)
            if settings.unique_population and child in occupied:
                duplicate_attempts += 1
                if duplicate_attempts < DUPLICATE_ATTEMPT_LIMIT:
                    continue
                child = _random_unused_chromosome(rng, occupied)
            chromosomes.append(child)
            occupied.add(child)
            duplicate_attempts = 0
    return chromosomes


def run_genetic_algorithm(
    evaluator: FitnessEvaluator,
    settings: GeneticSettings,
    *,
    seed: int,
    evaluation_budget: int | None = None,
    on_generation: Callable[[GenerationSummary], None] | None = None,
) -> GeneticRun:
    """Search by fitness while evaluating each distinct chromosome once per run."""
    if evaluation_budget is not None and evaluation_budget < settings.population_size:
        raise ValueError("The evaluation budget must cover the initial population.")
    rng = Random(seed)
    chromosomes = []
    occupied = set()
    for _ in range(settings.population_size):
        bits = _random_unused_chromosome(rng, occupied) if settings.unique_population else random_chromosome(rng)
        chromosomes.append(bits)
        occupied.add(bits)
    cache: dict[str, FitnessResult] = {}
    history = []
    population: list[Individual] = []

    for generation in range(1, settings.generations + 1):
        pending = list(dict.fromkeys(bits for bits in chromosomes if bits not in cache))
        parents_retained_for_budget = 0
        if evaluation_budget is not None:
            remaining = evaluation_budget - len(cache)
            if len(pending) > remaining:
                skipped = set(pending[remaining:])
                pending = pending[:remaining]
                chromosomes = [bits for bits in chromosomes if bits not in skipped]
                parents_retained_for_budget = settings.population_size - len(chromosomes)
                occupied = set(chromosomes)
                parents = sorted(population, key=lambda item: item.chromosome in occupied)
                chromosomes.extend(item.chromosome for item in parents[:parents_retained_for_budget])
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
            parents_retained_for_budget,
        )
        history.append(summary)
        if on_generation is not None:
            on_generation(summary)
        if len(cache) == evaluation_budget:
            break
        if generation < settings.generations:
            offspring_settings = settings
            if generation == settings.generations - 1 and not settings.mutate_final_generation:
                offspring_settings = replace(settings, mutation_probability=0.0)
            chromosomes = _next_generation(population, offspring_settings, rng)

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
    parser.add_argument("--elite-count", type=int, default=defaults.elite_count)
    parser.add_argument("--diverse-elites", action="store_true", help="Prefer distinct attack and movement styles among high-fitness elites.")
    parser.add_argument("--evaluation-budget", type=int, help="Limit the number of distinct chromosomes evaluated.")
    parser.add_argument("--local-mutation-share", type=float, default=defaults.local_mutation_share,
                        help="Fraction of mutation attempts using a one-step numeric change.")
    parser.add_argument("--unique-population", action="store_true", help="Keep only one copy of each chromosome per generation.")
    parser.add_argument("--no-final-mutation", action="store_true",
                        help="Disable offspring mutation when producing the last scheduled generation.")
    args = parser.parse_args()
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

    def print_generation(summary: GenerationSummary):
        print(
            f"Generation {summary.generation:2d}/{args.generations}: "
            f"best {summary.best.fitness:.2f}/100 ({summary.best.result.wins} player wins), "
            f"mean {summary.mean_fitness:.2f}, evaluated {summary.evaluations} unique bosses",
            flush=True,
        )

    try:
        settings = GeneticSettings(population_size=args.population, generations=args.generations,
                                   elite_count=args.elite_count, diverse_elites=args.diverse_elites,
                                   local_mutation_share=args.local_mutation_share,
                                   unique_population=args.unique_population,
                                   mutate_final_generation=not args.no_final_mutation)
        started = perf_counter()
        with FitnessEvaluator(workers=args.workers) as evaluator:
            run = run_genetic_algorithm(
                evaluator, settings, seed=args.seed, evaluation_budget=args.evaluation_budget,
                on_generation=print_generation,
            )
    except ValueError as error:
        parser.error(str(error))

    evaluations = len(run.archive)
    print(f"\nEvaluated {evaluations} unique bosses in {perf_counter() - started:.2f}s "
          f"({evaluations * len(EVALUATION_SEEDS)} fights).")
    if run.history[-1].parents_retained_for_budget:
        print(f"The final generation retained {run.history[-1].parents_retained_for_budget} "
              "extra parents to stay within the evaluation budget.")
    print(f"Final population ({len(run.population)} individuals):")
    for individual in run.population:
        print(f"  {individual.chromosome}  fitness {individual.fitness:.2f}/100  "
              f"player wins {individual.result.wins}/{len(EVALUATION_SEEDS)}")
