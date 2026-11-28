import argparse
import json
import math
import random
from collections import Counter
from pathlib import Path

from src.bot.controller import DECISION_TICKS
from src.bot.movement_model import HIDDEN_SIZE, INPUT_SIZE, MOVES, MovementModel, movement_features


def load_examples(path: Path):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    if (
        len(rows) < 3 or rows[0].get("type") != "header" or rows[0].get("version") != 1
        or rows[0].get("sample_interval_ticks") != DECISION_TICKS
        or rows[-1].get("type") != "result" or rows[-1].get("combat") is None
    ):
        raise ValueError(f"Expected a complete version 1 demonstration: {path}")

    previous = (0, 0)
    examples = []
    for index, row in enumerate(rows[1:-1]):
        if row.get("type") != "sample" or row.get("tick") != index * DECISION_TICKS:
            raise ValueError(f"Invalid sample sequence in {path}")
        features = movement_features(row["player_position"], row["invulnerability_ticks"],
                                     row["projectiles"], previous)
        previous = tuple(row["movement"])
        examples.append((features, MOVES.index(previous)))
    return examples


def train(examples) -> MovementModel:
    rng = random.Random(42)
    hidden_weights = [[rng.uniform(-0.2, 0.2) for _ in range(INPUT_SIZE + 1)]
                      for _ in range(HIDDEN_SIZE)]
    output_weights = [[rng.uniform(-0.2, 0.2) for _ in range(HIDDEN_SIZE + 1)]
                      for _ in MOVES]
    frequencies = Counter(label for _, label in examples)
    largest_class = max(frequencies.values())
    order = list(range(len(examples)))

    for epoch in range(50):
        rng.shuffle(order)
        learning_rate = 0.035 / (1 + epoch / 25)
        for index in order:
            features, label = examples[index]
            hidden = [math.tanh(value) for value in MovementModel._layer(hidden_weights, features)]
            logits = MovementModel._layer(output_weights, hidden)
            peak = max(logits)
            probabilities = [math.exp(logit - peak) for logit in logits]
            normalizer = sum(probabilities)
            output_gradients = [probability / normalizer for probability in probabilities]
            output_gradients[label] -= 1
            step = learning_rate * (largest_class / frequencies[label]) ** 0.25

            for hidden_index, (row, activation) in enumerate(zip(hidden_weights, hidden)):
                gradient = sum(weights[hidden_index] * output_gradient
                               for weights, output_gradient in zip(output_weights, output_gradients))
                adjustment = step * gradient * (1 - activation * activation)
                for column, value in enumerate(features):
                    row[column] -= adjustment * value
                row[-1] -= adjustment

            for row, gradient in zip(output_weights, output_gradients):
                adjustment = step * gradient
                for column, value in enumerate(hidden):
                    row[column] -= adjustment * value
                row[-1] -= adjustment

    return MovementModel(tuple(map(tuple, hidden_weights)), tuple(map(tuple, output_weights)))


def report(model: MovementModel, path: Path, examples):
    correct = idle_correct = previous_correct = 0
    idle_label = MOVES.index((0, 0))
    for features, label in examples:
        _, logits = model.forward(features)
        correct += max(range(len(MOVES)), key=logits.__getitem__) == label
        idle_correct += label == idle_label
        previous_correct += MOVES[label] == tuple(features[3:5])
    count = len(examples)
    print(f"{path.name}: {count} samples; model {correct / count:.1%}, "
          f"stay still {idle_correct / count:.1%}, repeat last move {previous_correct / count:.1%}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train the experimental movement policy from demonstrations.")
    parser.add_argument("recordings", nargs="+", type=Path, help="Completed demonstrations for training.")
    parser.add_argument("--validate", nargs="+", type=Path, default=[], help="Hold out these demonstrations.")
    parser.add_argument("--output", type=Path, required=True, help="Write weights to a new JSON file.")
    args = parser.parse_args()

    if set(map(Path.resolve, args.recordings)) & set(map(Path.resolve, args.validate)):
        parser.error("Training and validation demonstrations must be separate.")
    if args.output.exists():
        parser.error("The output file already exists.")

    training = [example for path in args.recordings for example in load_examples(path)]
    model = train(training)
    print(f"Trained on {len(training)} samples from {len(args.recordings)} demonstrations.")
    for path in args.validate:
        report(model, path, load_examples(path))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as output:
        json.dump({"version": 1, "hidden_weights": model.hidden_weights,
                   "output_weights": model.output_weights}, output)
