import heapq
import math
import random

from src.bot.movement_model import BULLET_COUNT, MOVES, MovementModel, movement_features
from src.game import config
from src.game.engine import GameEngine
from src.game.projectile import Projectile
from src.simulation.combat import Controls


DECISION_TICKS = 6
AIM_ERROR_PIXELS = 18
AIM_LEAD_FRACTION = 0.75
ASSIST_HORIZON_SECONDS = 0.16
ASSIST_MOVES = ((0, 0), (-1, 0), (1, 0), (0, -1), (0, 1))


class CasualBot:
    """Combine learned movement, short-horizon dodge assistance and seeded aiming."""

    def __init__(self, seed: int, model: MovementModel):
        self._model = model
        self._aim_rng = random.Random(seed ^ 0x9E3779B9)
        self._movement_rng = random.Random(seed ^ 0xC2B2AE35)
        self._next_decision_tick = 0
        self._last_boss_position: tuple[float, float] | None = None
        self._controls: Controls = (0, 0, False, None)

    def __call__(self, engine: GameEngine) -> Controls:
        if engine.tick < self._next_decision_tick:
            return self._controls

        self._next_decision_tick = engine.tick + DECISION_TICKS
        boss_position = (engine.boss.x, engine.boss.y)
        aim_x, aim_y = self._last_boss_position or boss_position
        if self._last_boss_position is not None:
            distance = math.hypot(engine.player.x - aim_x, engine.player.y - aim_y)
            flight_seconds = distance / config.PLAYER_PROJECTILE_SPEED
            observation_seconds = DECISION_TICKS * config.DELTA_TIME
            lead = flight_seconds * AIM_LEAD_FRACTION / observation_seconds
            aim_x += (boss_position[0] - aim_x) * lead
            aim_y += (boss_position[1] - aim_y) * lead
        self._last_boss_position = boss_position
        target = (
            aim_x + self._aim_rng.uniform(-AIM_ERROR_PIXELS, AIM_ERROR_PIXELS),
            aim_y + self._aim_rng.uniform(-AIM_ERROR_PIXELS, AIM_ERROR_PIXELS),
        )

        move_x, move_y = self._choose_movement(engine)
        self._controls = (move_x, move_y, True, target)
        return self._controls

    def _choose_movement(self, engine: GameEngine) -> tuple[int, int]:
        player = engine.player
        x, y = player.x, player.y
        observation = heapq.nsmallest(
            BULLET_COUNT, engine.boss.projectiles,
            key=lambda bullet: (bullet.x - x) ** 2 + (bullet.y - y) ** 2,
        )
        projectiles = ((bullet.x, bullet.y, bullet.vx, bullet.vy, bullet.radius)
                       for bullet in observation)
        features = movement_features((x, y), player.invulnerability_ticks,
                                     projectiles, self._controls[:2])
        _, logits = self._model.forward(features)
        peak = max(logits)
        weights = [math.exp((logit - peak) / 0.7) for logit in logits]
        proposed = self._movement_rng.choices(MOVES, weights=weights, k=1)[0]
        if observation:
            return self._assist_movement(engine, proposed, observation)
        return proposed

    def _assist_movement(
        self, engine: GameEngine, proposed: tuple[int, int], bullets: list[Projectile]
    ) -> tuple[int, int]:
        player = engine.player
        horizon = ASSIST_HORIZON_SECONDS
        if player.invulnerability_ticks >= horizon * config.TICKS_PER_SECOND:
            return proposed

        nearby = []
        for bullet in bullets:
            dx = player.x - bullet.x
            dy = player.y - bullet.y
            reach = player.radius + bullet.radius
            search_distance = reach + (player.speed + bullet.speed) * horizon
            if dx * dx + dy * dy <= search_distance * search_distance:
                nearby.append((dx, dy, bullet.vx, bullet.vy, reach * reach))

        if not nearby:
            return proposed

        def risk(move: tuple[int, int]) -> float:
            move_x, move_y = move
            speed = player.speed / math.sqrt(2) if move_x and move_y else player.speed
            end_x = min(config.SCREEN_WIDTH - player.radius,
                        max(player.radius, player.x + move_x * speed * horizon))
            end_y = min(config.SCREEN_HEIGHT - player.radius,
                        max(player.radius, player.y + move_y * speed * horizon))
            vx = (end_x - player.x) / horizon
            vy = (end_y - player.y) / horizon
            return self._movement_risk(nearby, vx, vy, horizon)

        best_risk = risk(proposed)
        if best_risk == 0:
            return proposed

        best_move = proposed
        for alternative in ASSIST_MOVES:
            if alternative == proposed:
                continue
            alternative_risk = risk(alternative)
            if alternative_risk == 0:
                return alternative
            if alternative_risk < best_risk:
                best_move, best_risk = alternative, alternative_risk
        return best_move

    @staticmethod
    def _movement_risk(
        nearby: list[tuple[float, float, float, float, float]],
        vx: float,
        vy: float,
        horizon: float,
    ) -> float:
        risk = 0.0
        for dx, dy, bullet_vx, bullet_vy, reach_squared in nearby:
            relative_x = bullet_vx - vx
            relative_y = bullet_vy - vy
            approach = dx * relative_x + dy * relative_y
            if approach > 0:
                speed_squared = relative_x * relative_x + relative_y * relative_y
                time = min(horizon, approach / speed_squared)
                dx -= relative_x * time
                dy -= relative_y * time

            overlap = reach_squared - (dx * dx + dy * dy)
            if overlap > 0:
                risk += overlap / reach_squared
        return risk
