"""End-to-end integration test."""

import numpy as np
import pytest
from vnu_leo.grid import build_vietnam_grid
from vnu_leo.fitness import FitnessEvaluator
from vnu_leo.optimizer import Optimizer


@pytest.mark.slow
def test_tiny_problem_converges():
    """Smoke-test: tiny population, few gens, ensure no crash."""
    _, grid_ecef = build_vietnam_grid()
    # Subsample grid for speed
    grid_sub = grid_ecef[::10]
    evaluator = FitnessEvaluator(grid_sub)
    opt = Optimizer(
        fitness_evaluator=evaluator,
        pop_size=10,
        max_gen=5,
        stagnation_gens=3,
    )
    result = opt.run()
    assert result["n_generations"] > 0
    assert result["runtime_s"] > 0
    # Fitness should be either a valid T or a large penalty
    assert result["best_f"] > 0


def test_fitness_evaluator_penalty_for_infeasible():
    """An obviously infeasible vector should receive a large penalty."""
    _, grid_ecef = build_vietnam_grid()
    evaluator = FitnessEvaluator(grid_ecef)
    # Very few satellites, very low altitude
    x = np.array([2.0, 1.0, 0.0, 300.0, 40.0, 25.0])
    f = evaluator(x)
    assert f > 1e5
