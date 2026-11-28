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


def tournament_selection(scores: Sequence[int], rng: Random, *, tournament_size: int = 3) -> int:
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


def uniform_crossover(
    first: str, second: str, rng: Random, *, probability: float = 0.80
) -> tuple[str, str]:
    """Swap complete genes between two parents and repair duplicate attacks."""
    if not 0 <= probability <= 1:
        raise ValueError("Crossover probability must be between zero and one.")
    first_genes = _parent_genes(first)
    second_genes = _parent_genes(second)
    if rng.random() >= probability:
        return first, second

    first_child, second_child = [], []
    for first_gene, second_gene in zip(first_genes, second_genes):
        if rng.random() < 0.5:
            first_gene, second_gene = second_gene, first_gene
        first_child.append(first_gene)
        second_child.append(second_gene)
    return (
        _repair_attack_slots("".join(first_child), rng),
        _repair_attack_slots("".join(second_child), rng),
    )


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
