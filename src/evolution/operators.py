from collections.abc import Sequence
from random import Random

from src.evolution.chromosome import (
    ATTACK_BITS,
    ATTACK_GENE_WIDTH,
    ATTACK_ID_COUNT,
    ATTACK_SLOT_COUNT,
    CHROMOSOME_LENGTH,
    GENE_SLICES,
    decode_attack_patterns,
    split_chromosome,
)


def random_chromosome(rng: Random) -> str:
    """Generate a chromosome with three distinct attack IDs."""
    attacks = rng.sample(range(ATTACK_ID_COUNT), ATTACK_SLOT_COUNT)
    attack_bits = "".join(f"{attack:0{ATTACK_GENE_WIDTH}b}" for attack in attacks)
    remaining_width = CHROMOSOME_LENGTH - ATTACK_BITS
    return attack_bits + f"{rng.getrandbits(remaining_width):0{remaining_width}b}"


def tournament_selection(scores: Sequence[float], rng: Random, *, tournament_size: int = 3) -> int:
    """Return the index of the best individual in a sampled tournament."""
    if not 1 <= tournament_size <= len(scores):
        raise ValueError("Tournament size must be between one and the population size.")
    competitors = rng.sample(range(len(scores)), tournament_size)
    return max(competitors, key=scores.__getitem__)


def _parent_genes(chromosome: str) -> tuple[str, ...]:
    genes = split_chromosome(chromosome)
    decode_attack_patterns(chromosome[:ATTACK_BITS])
    return genes


def _repair_attack_slots(chromosome: str, rng: Random) -> str:
    attacks = [int(chromosome[gene], 2) for gene in GENE_SLICES[:ATTACK_SLOT_COUNT]]
    available = [attack for attack in range(ATTACK_ID_COUNT) if attack not in attacks]
    seen = set()
    for slot, attack in enumerate(attacks):
        if attack in seen:
            attack = rng.choice(tuple(available))
            attacks[slot] = attack
            available.remove(attack)
        seen.add(attack)

    attack_bits = "".join(f"{attack:0{ATTACK_GENE_WIDTH}b}" for attack in attacks)
    return attack_bits + chromosome[ATTACK_BITS:]


def bit_flip_mutation(chromosome: str, rng: Random, *, probability: float = 0.03) -> str:
    """Flip each bit independently and repair only duplicate attack slots."""
    if not 0 <= probability <= 1:
        raise ValueError("Mutation probability must be between zero and one.")
    _parent_genes(chromosome)
    mutation = []
    for bit in chromosome:
        if rng.random() < probability:
            bit = "1" if bit == "0" else "0"
        mutation.append(bit)
    return _repair_attack_slots("".join(mutation), rng)


def one_point_crossover(
    first: str, second: str, rng: Random, *, probability: float = 1.0
) -> tuple[str, str]:
    """Recombine two parents at one uniformly selected gene boundary."""
    if not 0 <= probability <= 1:
        raise ValueError("Crossover probability must be between zero and one.")
    first_genes = _parent_genes(first)
    second_genes = _parent_genes(second)
    if probability < 1 and rng.random() >= probability:
        return first, second

    cut = rng.randrange(1, len(first_genes))
    return (
        _repair_attack_slots("".join(first_genes[:cut] + second_genes[cut:]), rng),
        _repair_attack_slots("".join(second_genes[:cut] + first_genes[cut:]), rng),
    )


def five_bit_mutation(chromosome: str, rng: Random, *, probability: float = 0.05) -> str:
    """With one Bernoulli trial per offspring, flip five bits to form a valid boss."""
    if not 0 <= probability <= 1:
        raise ValueError("Mutation probability must be between zero and one.")
    _parent_genes(chromosome)
    if rng.random() >= probability:
        return chromosome

    while True:
        mutation = list(chromosome)
        for index in rng.sample(range(CHROMOSOME_LENGTH), 5):
            mutation[index] = "0" if mutation[index] == "1" else "1"
        candidate = "".join(mutation)
        try:
            decode_attack_patterns(candidate[:ATTACK_BITS])
        except ValueError:
            continue
        return candidate


def mixed_mutation(
    chromosome: str, rng: Random, *, probability: float, local_share: float
) -> str:
    """Mix bit flips with a one-step change to a single numeric gene."""
    if not 0 <= local_share <= 1 or not 0 <= probability <= 1:
        raise ValueError("Mutation probability and local share must be between zero and one.")
    if local_share == 0 or rng.random() >= local_share:
        return bit_flip_mutation(chromosome, rng, probability=probability)

    genes = list(_parent_genes(chromosome))
    if rng.random() >= 1 - (1 - probability) ** CHROMOSOME_LENGTH:
        return chromosome

    # Count, projectile speed, fire interval, movement speed, radius, and health.
    index = rng.choice((3, 4, 5, 7, 8, 9))
    width = len(genes[index])
    value = int(genes[index], 2)
    neighbors = tuple(candidate for candidate in (value - 1, value + 1) if 0 <= candidate < 2 ** width)
    genes[index] = f"{rng.choice(neighbors):0{width}b}"
    return "".join(genes)
