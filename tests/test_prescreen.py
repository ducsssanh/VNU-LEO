"""Tests for vnu_leo.prescreen."""

import pytest
from vnu_leo.prescreen import is_algebraically_feasible, evaluate_constraints


def test_feasible_reference():
    """A reasonable LEO design should pass algebraic screening."""
    feasible, penalty, _ = evaluate_constraints(
        T=24, P=6, F=1, h_km=550.0, eps_min_deg=25.0, i_deg=30.0
    )
    assert feasible is True
    assert penalty == 0.0


def test_latency_violation():
    """Latency constraint logic is correct at extreme distances.

    Within the production bounds (h≤1200 km) the latency constraint is
    never active (max latency is below the configured VoIP bound), so we test the raw
    formula directly with an extreme altitude.
    """
    from vnu_leo.geometry import d_max_km
    from vnu_leo.config import C_KMS, TAU_REQ_MS
    d = d_max_km(20000.0, 0.0)   # far outside production bounds
    latency_ms = 1000.0 * d / C_KMS
    assert latency_ms > TAU_REQ_MS


def test_link_budget_violation():
    """Link-budget logic is correct at extreme distances.

    Within production bounds (h≤1200 km) the link budget is satisfied,
    so we test the raw formula directly with an extreme slant range.
    """
    from vnu_leo.link_budget import link_budget_satisfied
    assert link_budget_satisfied(1000.0) == True
    assert link_budget_satisfied(20000.0) == False


def test_inclination_upper_bound_inclusive():
    """V3 allows inclination up to 70 deg."""
    feasible, _, violations = evaluate_constraints(
        T=24, P=6, F=1, h_km=550.0, eps_min_deg=25.0, i_deg=70.0
    )
    assert feasible is True
    assert "i_bounds" not in violations


def test_bounds_violation_high_inclination():
    """Out-of-bounds i should be caught."""
    feasible, _, violations = evaluate_constraints(
        T=24, P=6, F=1, h_km=550.0, eps_min_deg=25.0, i_deg=75.0
    )
    assert feasible is False
    assert "i_bounds" in violations


def test_t_mod_p_violation():
    """T not divisible by P must fail."""
    feasible, _, violations = evaluate_constraints(
        T=25, P=6, F=1, h_km=550.0, eps_min_deg=25.0, i_deg=30.0
    )
    assert feasible is False
    assert "T_mod_P" in violations
