"""VNU-LEO — Ray-based parallel fitness evaluation.

If Ray is unavailable, falls back to sequential evaluation.
"""

import numpy as np
from typing import List, Optional

from vnu_leo.fitness import FitnessEvaluator

try:
    import ray
    HAS_RAY = True
except ImportError:
    HAS_RAY = False


def _make_evaluator(grid_ecef: np.ndarray):
    """Factory for a Ray-remote fitness evaluator."""
    fe = FitnessEvaluator(grid_ecef)
    return fe


class ParallelEvaluator:
    """Wraps fitness evaluation with optional Ray parallelism."""

    def __init__(self, grid_ecef: np.ndarray, num_cpus: Optional[int] = None):
        self._grid_ecef = grid_ecef
        self._num_cpus = num_cpus
        self._local_evaluator = FitnessEvaluator(grid_ecef)
        self._ray_initialized = False

    def evaluate_population(self, population: List[np.ndarray]) -> List[float]:
        """Evaluate a list of candidate vectors.

        Uses Ray if available, otherwise falls back to a process pool or
        sequential execution.
        """
        if HAS_RAY:
            return self._evaluate_ray(population)
        return self._evaluate_sequential(population)

    def _evaluate_sequential(self, population: List[np.ndarray]) -> List[float]:
        return [self._local_evaluator(x) for x in population]

    def _evaluate_ray(self, population: List[np.ndarray]) -> List[float]:
        if not self._ray_initialized:
            ray.init(
                ignore_reinit_error=True,
                num_cpus=self._num_cpus,
                runtime_env={"py_modules": ["vnu_leo"]},
            )
            self._ray_initialized = True
        # Define remote evaluator lazily so Ray can serialise it
        @ray.remote
        def _remote_eval(x, grid_ecef):
            fe = FitnessEvaluator(grid_ecef)
            return fe(x)

        refs = [_remote_eval.remote(x, self._grid_ecef) for x in population]
        return ray.get(refs)

    def shutdown(self):
        if self._ray_initialized:
            ray.shutdown()
            self._ray_initialized = False


# For use inside PyGMO problem when running single-threaded
class SimpleEvaluator:
    """Thin wrapper identical API to ParallelEvaluator but no Ray."""

    def __init__(self, grid_ecef: np.ndarray):
        self._local = FitnessEvaluator(grid_ecef)

    def evaluate_population(self, population: List[np.ndarray]) -> List[float]:
        return [self._local(x) for x in population]

    def shutdown(self):
        pass
