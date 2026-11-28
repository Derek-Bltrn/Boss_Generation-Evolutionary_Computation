from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor

from src.bot.controller import CasualBot
from src.bot.movement_model import MovementModel
from src.game.boss import BossConfig
from src.simulation.combat import CombatResult, run_combat


CombatJob = tuple[BossConfig, int]
_worker_model: MovementModel | None = None


def _initialize_worker(movement_model: MovementModel):
    global _worker_model
    _worker_model = movement_model


def _run_job(job: CombatJob, movement_model: MovementModel) -> CombatResult:
    boss_config, seed = job
    return run_combat(boss_config, seed, CasualBot(seed, movement_model))


def _run_worker_job(job: CombatJob) -> CombatResult:
    assert _worker_model is not None
    return _run_job(job, _worker_model)


class CombatPool:
    """Reuse workers across batches and return results in input order."""

    def __init__(self, workers: int = 1, *, movement_model: MovementModel | None = None):
        if workers < 1:
            raise ValueError("At least one combat worker is required.")

        self._movement_model = MovementModel.load() if movement_model is None else movement_model
        self._executor = (
            ProcessPoolExecutor(max_workers=workers, initializer=_initialize_worker,
                                initargs=(self._movement_model,))
            if workers > 1 else None
        )
        self._closed = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self._closed = True
        if self._executor is not None:
            self._executor.shutdown(cancel_futures=True)

    def run_batch(self, jobs: Iterable[CombatJob]) -> list[CombatResult]:
        if self._closed:
            raise RuntimeError("The combat pool has already been closed.")

        if self._executor is None:
            return [_run_job(job, self._movement_model) for job in jobs]

        return list(self._executor.map(_run_worker_job, jobs, chunksize=4))
