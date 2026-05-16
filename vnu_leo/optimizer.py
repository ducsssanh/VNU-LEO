"""VNU-LEO — PyGMO-based genetic algorithm runner.

Encapsulates the optimisation problem as a `pygmo.problem` and runs a
mixed-integer capable genetic algorithm.
"""

import numpy as np
from typing import Optional, Tuple

from vnu_leo.config import (
    GA_POP_SIZE,
    GA_MAX_GEN,
    GA_STAGNATION_GENS,
    GA_WALL_CLOCK_S,
    GA_SEED,
    H_KM_LOW,
    H_KM_HIGH,
    I_DEG_LOW,
    I_DEG_HIGH,
    T_MIN,
    T_MAX,
    P_MIN,
    P_MAX,
)

try:
    import pygmo as pg

    HAS_PYGMO = True
except ImportError:
    HAS_PYGMO = False


class VNULeoProblem:
    """PyGMO UDP (User-Defined Problem) for VNU-LEO constellation design.

    Decision vector:
        x = [T, P, F, h, i]
    with T, P, F treated as integer-valued during search.
    """

    def __init__(self, fitness_evaluator):
        """Parameters
        ----------
        fitness_evaluator : callable
            A callable that takes a np.ndarray of shape (5,) and returns a
            scalar fitness to minimise.
        """
        self.fitness_evaluator = fitness_evaluator
        self._nobj = 1
        self._nec = 0
        self._nic = 0
        self._nxd = 5  # dimension

    def fitness(self, x: np.ndarray) -> list:
        """Return [fitness_value]."""
        # Enforce integer rounding for discrete variables inside the
        # evaluator; here we just pass through.
        return [self.fitness_evaluator(x)]

    def get_bounds(self) -> tuple:
        """Return (lb, ub)."""
        lb = np.array(
            [float(T_MIN), float(P_MIN), 0.0, H_KM_LOW, I_DEG_LOW]
        )
        ub = np.array(
            [
                float(T_MAX),
                float(P_MAX),
                float(P_MAX) - 1.0,
                H_KM_HIGH,
                I_DEG_HIGH,
            ]
        )
        return (lb, ub)

    # PyGMO optional hooks
    def get_nobj(self) -> int:
        return self._nobj

    def get_nec(self) -> int:
        return self._nec

    def get_nic(self) -> int:
        return self._nic

    def gradient(self, x):
        return np.zeros(self._nxd)

    def has_gradient(self):
        return False


class Optimizer:
    """High-level driver for the GA search."""

    def __init__(
        self,
        fitness_evaluator,
        pop_size: int = GA_POP_SIZE,
        max_gen: int = GA_MAX_GEN,
        stagnation_gens: int = GA_STAGNATION_GENS,
        wall_clock_s: int = GA_WALL_CLOCK_S,
        seed: int = GA_SEED,
    ):
        if not HAS_PYGMO:
            raise RuntimeError(
                "PyGMO is not installed. Install it via: conda install pygmo "
                "or build from source."
            )
        self.fitness_evaluator = fitness_evaluator
        self.pop_size = pop_size
        self.max_gen = max_gen
        self.stagnation_gens = stagnation_gens
        self.wall_clock_s = wall_clock_s
        self.seed = seed

    def run(self) -> dict:
        """Execute the genetic algorithm and return results.

        Returns
        -------
        dict with keys:
            best_x, best_f, history (list of best_f per gen),
            n_generations, runtime_s, converged
        """
        import time

        prob = pg.problem(VNULeoProblem(self.fitness_evaluator))
        algo = pg.algorithm(pg.sga(gen=1, seed=self.seed))
        # sga = simple genetic algorithm; we drive the loop manually
        # to implement stagnation & wall-clock stopping.
        seed_vectors = [
            [72.0, 6.0, 1.0, 1200.0, 53.0],
            [60.0, 6.0, 1.0, 1200.0, 53.0],
            [48.0, 6.0, 1.0, 1200.0, 53.0],
            [96.0, 8.0, 1.0, 1000.0, 53.0],
            [120.0, 10.0, 1.0, 800.0, 53.0],
        ][: self.pop_size]
        n_random = max(0, self.pop_size - len(seed_vectors))
        print(
            f"  -> Evaluating initial population of {self.pop_size} individuals "
            f"({len(seed_vectors)} seeded, {n_random} random)..."
        )
        pop = pg.population(prob, n_random, seed=self.seed)
        for vec in seed_vectors:
            pop.push_back(vec)

        best_f = pop.champion_f[0]
        best_x = pop.champion_x.copy()
        history = [best_f]
        stagnation_count = 0
        t0 = time.time()

        print(f"  -> Initial population evaluated. Best initial fitness: {best_f:,.2f}")

        for gen in range(1, self.max_gen + 1):
            if time.time() - t0 > self.wall_clock_s:
                print(f"[VNU-LEO] Wall clock limit reached after {gen-1} loops.")
                break

            pop = algo.evolve(pop)
            current_best = pop.champion_f[0]
            history.append(current_best)

            if current_best < best_f - 1e-6:
                best_f = current_best
                best_x = pop.champion_x.copy()
                stagnation_count = 0
            else:
                stagnation_count += 1

            print(
                f"  -> Gen {gen:03d}/{self.max_gen} | Best: {best_f:,.2f} | Stagnation: {stagnation_count}/{self.stagnation_gens}"
            )

            if stagnation_count >= self.stagnation_gens:
                print(
                    f"[VNU-LEO] Converged after {gen} loops: stagnation threshold reached."
                )
                break

        runtime = time.time() - t0
        return {
            "best_x": best_x.tolist(),
            "best_f": float(best_f),
            "history": history,
            "n_generations": gen,
            "runtime_s": runtime,
            "converged": stagnation_count >= self.stagnation_gens,
        }
