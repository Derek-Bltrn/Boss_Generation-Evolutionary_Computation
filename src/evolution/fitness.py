import argparse
import os
from collections.abc import Iterable
from dataclasses import dataclass

from src.evolution.chromosome import decode_chromosome
from src.simulation.batch import CombatPool


# This benchmark is permanent. Every search method uses all 100 seeds in this set.
EVALUATION_SEEDS = tuple(range(100))
TARGET_WINS = 70


@dataclass(frozen=True, slots=True)
class FitnessResult:
    wins: int

    @property
    def win_rate(self) -> float:
        return self.wins / len(EVALUATION_SEEDS)

    @property
    def fitness(self) -> float:
        if self.wins <= TARGET_WINS:
            return 100 * self.wins / TARGET_WINS

        total_fights = len(EVALUATION_SEEDS)
        return 100 * (total_fights - self.wins) / (total_fights - TARGET_WINS)


class FitnessEvaluator:
    """Evaluate chromosomes with the fixed seeds and the bundled hybrid bot."""

    def __init__(self, *, workers: int = 1):
        self._pool = CombatPool(workers)

    def __enter__(self):
        self._pool.__enter__()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self._pool.__exit__(exc_type, exc_value, traceback)

    def evaluate(self, chromosome: str) -> FitnessResult:
        return self.evaluate_many((chromosome,))[0]

    def evaluate_many(self, chromosomes: Iterable[str]) -> list[FitnessResult]:
        configurations = [decode_chromosome(chromosome) for chromosome in chromosomes]
        if not configurations:
            return []

        results = self._pool.run_batch(
            (configuration, seed)
            for seed in EVALUATION_SEEDS
            for configuration in configurations
        )
        batch_size = len(configurations)
        return [
            FitnessResult(sum(result.winner == "player" for result in results[index::batch_size]))
            for index in range(batch_size)
        ]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Evaluate a boss on the 100 fixed benchmark seeds.")
    parser.add_argument("chromosome", help="A 32-bit boss chromosome.")
    parser.add_argument("--workers", type=int, default=min(os.cpu_count() or 1, 61),
                        help="Set the number of combat workers.")
    args = parser.parse_args()
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

    try:
        with FitnessEvaluator(workers=args.workers) as evaluator:
            result = evaluator.evaluate(args.chromosome)
    except ValueError as error:
        parser.error(str(error))

    print(f"Player wins: {result.wins}/{len(EVALUATION_SEEDS)} ({result.win_rate:.1%})")
    print(f"Fitness: {result.fitness:.2f}/100")
