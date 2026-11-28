import json
import math
from dataclasses import dataclass
from pathlib import Path

from src.game import config


MOVES = tuple((x, y) for x in (-1, 0, 1) for y in (-1, 0, 1))
BULLET_COUNT = 4
OBSERVATION_RADIUS = 160
INPUT_SIZE = 5 + 5 * BULLET_COUNT
HIDDEN_SIZE = 16
DEFAULT_MODEL_PATH = Path(__file__).with_name("movement-v1.json")


def movement_features(position, invulnerability, projectiles, previous_move):
    """Encode the same local observation for training and live play."""
    x, y = position
    features = [
        2 * x / config.SCREEN_WIDTH - 1,
        2 * y / config.SCREEN_HEIGHT - 1,
        invulnerability / config.PLAYER_INVULNERABILITY_TICKS,
        *previous_move,
    ]
    for bullet_x, bullet_y, vx, vy, radius in projectiles:
        dx, dy = bullet_x - x, bullet_y - y
        if dx * dx + dy * dy > OBSERVATION_RADIUS ** 2:
            break
        features.extend((dx / OBSERVATION_RADIUS, dy / OBSERVATION_RADIUS,
                         vx / 400, vy / 400, radius / 8))
        if len(features) == INPUT_SIZE:
            break
    features.extend([0.0] * (INPUT_SIZE - len(features)))
    return features


@dataclass(frozen=True, slots=True)
class MovementModel:
    hidden_weights: tuple[tuple[float, ...], ...]
    output_weights: tuple[tuple[float, ...], ...]

    @staticmethod
    def _layer(weights, inputs):
        return [row[-1] + sum(weight * value for weight, value in zip(row, inputs))
                for row in weights]

    def forward(self, inputs):
        hidden = [math.tanh(value) for value in self._layer(self.hidden_weights, inputs)]
        return hidden, self._layer(self.output_weights, hidden)

    @classmethod
    def load(cls, path: Path = DEFAULT_MODEL_PATH):
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict) or payload.get("version") != 1:
            raise ValueError("Unsupported movement model version.")

        hidden = tuple(tuple(row) for row in payload["hidden_weights"])
        output = tuple(tuple(row) for row in payload["output_weights"])
        if (
            len(hidden) != HIDDEN_SIZE or len(output) != len(MOVES)
            or any(len(row) != INPUT_SIZE + 1 for row in hidden)
            or any(len(row) != HIDDEN_SIZE + 1 for row in output)
            or any(not math.isfinite(value) for row in (*hidden, *output) for value in row)
        ):
            raise ValueError("Invalid movement model weights.")
        return cls(hidden, output)
