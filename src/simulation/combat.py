from collections.abc import Callable
from dataclasses import dataclass

from src.game.boss import BossConfig
from src.game.engine import GameEngine


Controls = tuple[int, int, bool, tuple[float, float] | None]
Controller = Callable[[GameEngine], Controls]


@dataclass(frozen=True, slots=True)
class CombatResult:
    winner: str
    ticks: int


def run_combat(boss_config: BossConfig, seed: int, controller: Controller) -> CombatResult:
    """Run one unpaced combat with a fresh controller supplied by the caller."""
    engine = GameEngine(boss_config=boss_config, seed=seed)
    while not engine.finished:
        engine.update(*controller(engine))

    assert engine.winner is not None
    return CombatResult(winner=engine.winner, ticks=engine.tick)
