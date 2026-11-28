import heapq
import json
from dataclasses import asdict
from typing import TextIO

from src.bot.controller import DECISION_TICKS
from src.game.boss import BossConfig
from src.game.config import TICKS_PER_SECOND
from src.game.engine import GameEngine
from src.simulation.combat import CombatResult, Controls


class DemonstrationRecorder:
    """Record observations and human movement before each sampled game update."""

    def __init__(self, output: TextIO, boss_config: BossConfig, seed: int):
        self._output = output
        self._write({
            "type": "header",
            "version": 1,
            "seed": seed,
            "boss_config": asdict(boss_config),
            "ticks_per_second": TICKS_PER_SECOND,
            "sample_interval_ticks": DECISION_TICKS,
            "projectile_fields": ["x", "y", "vx", "vy", "radius"],
        })

    def record(self, engine: GameEngine, controls: Controls):
        if engine.tick % DECISION_TICKS:
            return

        player = engine.player
        boss = engine.boss
        near_projectiles = heapq.nsmallest(
            12,
            boss.projectiles,
            key=lambda bullet: (bullet.x - player.x) ** 2 + (bullet.y - player.y) ** 2,
        )
        self._write({
            "type": "sample",
            "tick": engine.tick,
            "player_position": [player.x, player.y],
            "player_health": player.health,
            "invulnerability_ticks": player.invulnerability_ticks,
            "boss_position": [boss.x, boss.y],
            "projectiles": [
                [bullet.x, bullet.y, bullet.vx, bullet.vy, bullet.radius]
                for bullet in near_projectiles
            ],
            "movement": controls[:2],
        })

    def finish(self, result: CombatResult | None):
        self._write({"type": "result", "combat": asdict(result) if result is not None else None})

    def _write(self, record: dict):
        self._output.write(json.dumps(record, separators=(",", ":")) + "\n")
