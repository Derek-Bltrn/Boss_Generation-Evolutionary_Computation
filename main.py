import argparse
import os
from pathlib import Path
from time import perf_counter

import pygame

from src.bot.controller import CasualBot
from src.bot.movement_model import DEFAULT_MODEL_PATH, MovementModel
from src.bot.recording import DemonstrationRecorder
from src.evolution.chromosome import decode_chromosome
from src.game import config
from src.game.boss import BossConfig
from src.game.engine import GameEngine
from src.game.renderer import Renderer
from src.simulation.batch import CombatPool
from src.simulation.combat import CombatResult, Controller, Controls


def human_controls(_engine: GameEngine) -> Controls:
    keys = pygame.key.get_pressed()
    move_x = int(keys[pygame.K_d]) - int(keys[pygame.K_a])
    move_y = int(keys[pygame.K_s]) - int(keys[pygame.K_w])
    return move_x, move_y, pygame.mouse.get_pressed()[0], pygame.mouse.get_pos()


def main(
    *,
    boss_config: BossConfig = BossConfig(),
    seed: int | None = None,
    controller: Controller = human_controls,
    recorder: DemonstrationRecorder | None = None,
) -> CombatResult | None:
    renderer = Renderer()
    engine = GameEngine(boss_config=boss_config, seed=seed)

    while not engine.finished:
        if any(event.type == pygame.QUIT for event in pygame.event.get()):
            break

        controls = controller(engine)
        if recorder is not None:
            recorder.record(engine, controls)
        engine.update(*controls)
        renderer.draw(engine.player, engine.boss)
        renderer.clock.tick(config.TICKS_PER_SECOND)

    result = None
    if engine.winner is not None:
        result = CombatResult(engine.winner, engine.tick)
        print(f"Winner: {engine.winner}")
        print(f"Elapsed time: {engine.elapsed_seconds:.2f}s ({engine.tick} ticks)")

    pygame.quit()
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Play or simulate a boss fight.")
    parser.add_argument("--bot", action="store_true", help="Watch the casual bot play.")
    parser.add_argument("--headless", action="store_true", help="Run the casual bot without a window.")
    parser.add_argument("--seed", type=int, help="Set the combat seed.")
    parser.add_argument("--chromosome", help="Load a 32-bit boss chromosome.")
    parser.add_argument("--games", type=int, help="Run this many games with consecutive seeds.")
    parser.add_argument("--workers", type=int, help="Set the number of headless worker processes.")
    parser.add_argument("--record", type=Path, help="Save a human movement demonstration to a new JSONL file.")
    parser.add_argument("--movement-model", type=Path, help="Load alternative weights for the hybrid bot.")
    args = parser.parse_args()

    if args.record is not None and (args.bot or args.headless):
        parser.error("--record requires a human-controlled game.")
    if args.movement_model is not None and not (args.bot or args.headless):
        parser.error("--movement-model requires --bot or --headless.")
    if not args.headless and (args.games is not None or args.workers is not None):
        parser.error("--games and --workers require --headless.")
    games = 1 if args.games is None else args.games
    workers = min(os.cpu_count() or 1, 61) if args.workers is None else args.workers
    if games < 1 or workers < 1:
        parser.error("--games and --workers must both be positive.")
    if os.name == "nt" and min(games, workers) > 61:
        parser.error("Windows supports at most 61 worker processes.")

    try:
        boss_config = BossConfig() if args.chromosome is None else decode_chromosome(args.chromosome)
        if args.bot or args.headless:
            movement_model = MovementModel.load(args.movement_model or DEFAULT_MODEL_PATH)
    except (KeyError, OSError, TypeError, ValueError) as error:
        parser.error(str(error))

    if args.headless:
        seed = 0 if args.seed is None else args.seed
        workers = min(games, workers)
        os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
        started = perf_counter()
        with CombatPool(workers, movement_model=movement_model) as pool:
            results = pool.run_batch((boss_config, game_seed) for game_seed in range(seed, seed + games))
        seconds = perf_counter() - started
        if games == 1:
            result = results[0]
            print(f"Winner: {result.winner}")
            print(f"Elapsed time: {result.ticks / config.TICKS_PER_SECOND:.2f}s ({result.ticks} ticks)")
        else:
            wins = sum(result.winner == "player" for result in results)
            print(f"Player wins: {wins}/{games} ({wins / games:.1%})")
            print(f"Wall time: {seconds:.2f}s with {workers} workers ({games / seconds:.1f} games/s)")
    elif args.bot:
        seed = 0 if args.seed is None else args.seed
        main(boss_config=boss_config, seed=seed, controller=CasualBot(seed, movement_model))
    elif args.record is not None:
        seed = 0 if args.seed is None else args.seed
        try:
            args.record.parent.mkdir(parents=True, exist_ok=True)
            with args.record.open("x", encoding="utf-8") as output:
                recorder = DemonstrationRecorder(output, boss_config, seed)
                result = main(boss_config=boss_config, seed=seed, recorder=recorder)
                recorder.finish(result)
        except OSError as error:
            parser.error(str(error))
        print(f"Demonstration saved to {args.record}")
    else:
        main(boss_config=boss_config, seed=args.seed)
