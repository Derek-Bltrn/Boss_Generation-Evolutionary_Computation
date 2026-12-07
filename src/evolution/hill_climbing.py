import argparse
import json
import os
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from random import Random
from time import perf_counter

from src.evolution.chromosome import ATTACK_BITS, decode_attack_patterns, decode_chromosome
from src.evolution.fitness import EVALUATION_SEEDS, FitnessEvaluator, FitnessResult
from src.evolution.operators import random_chromosome


def random_neighbor(chromosome: str, rng: Random) -> str:
    """Sample uniformly among valid neighbors exactly one bit away."""
    while True:
        index = rng.randrange(len(chromosome))
        flipped = "0" if chromosome[index] == "1" else "1"
        candidate = chromosome[:index] + flipped + chromosome[index + 1:]
        if index < ATTACK_BITS:
            try:
                decode_attack_patterns(candidate[:ATTACK_BITS])
            except ValueError:
                continue
        return candidate


@dataclass(slots=True)
class Climb:
    seed: int
    rng: Random
    budget: int
    initial_chromosome: str
    initial_result: FitnessResult
    chromosome: str
    result: FitnessResult
    accepted_moves: int = 0
    evaluated: set[str] = field(default_factory=set)

    def consider(self, candidate: str, result: FitnessResult):
        self.evaluated.add(candidate)
        if result.fitness > self.result.fitness:
            self.chromosome = candidate
            self.result = result
            self.accepted_moves += 1


def run_hill_climbing(
    evaluator: FitnessEvaluator,
    *,
    budget: int,
    runs: int,
    seed: int,
    on_progress: Callable[[int, list[Climb]], None] | None = None,
) -> list[Climb]:
    """Run independent climbs in batches, evaluating every proposed neighbor."""
    if not 1 <= runs <= budget:
        raise ValueError("The budget must allow at least one evaluation for each run.")

    per_run, extra = divmod(budget, runs)
    master_rng = Random(seed)
    seeds = [master_rng.getrandbits(64) for _ in range(runs)]
    generators = [Random(run_seed) for run_seed in seeds]
    starts = [random_chromosome(rng) for rng in generators]
    initial_results = evaluator.evaluate_many(starts)
    climbs = [
        Climb(run_seed, rng, per_run + (index < extra), bits, result, bits, result, evaluated={bits})
        for index, (run_seed, rng, bits, result) in enumerate(
            zip(seeds, generators, starts, initial_results, strict=True)
        )
    ]
    used = runs
    if on_progress is not None:
        on_progress(used, climbs)

    for step in range(1, max(climb.budget for climb in climbs)):
        active = [climb for climb in climbs if step < climb.budget]
        candidates = [random_neighbor(climb.chromosome, climb.rng) for climb in active]
        results = evaluator.evaluate_many(candidates)
        for climb, candidate, result in zip(active, candidates, results, strict=True):
            climb.consider(candidate, result)
        used += len(active)
        if on_progress is not None:
            on_progress(used, climbs)
    return climbs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run independent single-bit hill climbs.")
    parser.add_argument("--budget", type=int, required=True, help="Total evaluations, including each starting boss.")
    parser.add_argument("--runs", type=int, required=True, help="Number of independent random starts.")
    parser.add_argument("--seed", type=int, default=42, help="Seed for starting bosses and neighbor proposals.")
    parser.add_argument("--workers", type=int, default=min(os.cpu_count() or 1, 61))
    parser.add_argument("--output", type=Path, help="Save the run results to a new JSON file.")
    args = parser.parse_args()
    if args.output is not None and args.output.exists():
        parser.error("The output file already exists.")
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

    started = perf_counter()
    def progress(evaluations: int, climbs: list[Climb]):
        if evaluations not in (args.runs, args.budget) and evaluations % 200 >= args.runs:
            return
        scores = [climb.result.fitness for climb in climbs]
        elapsed = perf_counter() - started
        print(f"{evaluations}/{args.budget} evaluations; mean {sum(scores) / len(scores):.2f}, "
              f"best {max(scores):.2f}; {elapsed:.1f}s elapsed", flush=True)

    try:
        with FitnessEvaluator(workers=args.workers) as evaluator:
            climbs = run_hill_climbing(evaluator, budget=args.budget, runs=args.runs,
                                       seed=args.seed, on_progress=progress)
    except ValueError as error:
        parser.error(str(error))

    elapsed = perf_counter() - started
    rows = []
    for index, climb in enumerate(climbs, start=1):
        rows.append({
            "run": index, "seed": climb.seed, "evaluations": climb.budget,
            "distinct_chromosomes": len(climb.evaluated), "accepted_moves": climb.accepted_moves,
            "initial_chromosome": climb.initial_chromosome, "initial_wins": climb.initial_result.wins,
            "initial_fitness": climb.initial_result.fitness,
            "chromosome": climb.chromosome, "wins": climb.result.wins, "fitness": climb.result.fitness,
            "boss": asdict(decode_chromosome(climb.chromosome)),
        })
        print(f"Run {index:02d}: {climb.chromosome}  fitness {climb.result.fitness:.2f}/100  "
              f"player wins {climb.result.wins}/{len(EVALUATION_SEEDS)}")

    print(f"Evaluated {args.budget} bosses in {elapsed:.2f}s "
          f"({args.budget * len(EVALUATION_SEEDS)} fights).")
    if args.output is not None:
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump({"search_seed": args.seed, "workers": args.workers, "evaluation_budget": args.budget,
                       "combat_seeds": EVALUATION_SEEDS, "elapsed_seconds": round(elapsed, 3),
                       "runs": rows}, stream, indent=2)
            stream.write("\n")
