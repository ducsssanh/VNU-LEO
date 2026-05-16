"""VNU-LEO — algebraic pre-screening.

Evaluates cheap constraints without any orbit propagation.
Returns a penalty score (0 = feasible, >0 = infeasible with magnitude
proportional to violation).
"""

import numpy as np
from vnu_leo.config import (
    R_E_KM,
    C_KMS,
    TAU_REQ_MS,
    MIN_ELEVATION_DEG_FOR_UT,
    H_KM_LOW,
    H_KM_HIGH,
    I_DEG_LOW,
    I_DEG_HIGH,
    T_MIN,
    T_MAX,
    P_MIN,
    P_MAX,
)
from vnu_leo.geometry import d_max_km
from vnu_leo.link_budget import link_budget_satisfied


def evaluate_constraints(
    T: int,
    P: int,
    F: int,
    h_km: float,
    eps_min_deg: float | None,
    i_deg: float,
) -> tuple:
    """Evaluate algebraic constraints.

    ``eps_min_deg`` is accepted for compatibility with the old six-variable
    interface, but V3 keeps the elevation threshold fixed in config.

    Returns
    -------
    feasible : bool
    penalty : float
        0.0 if feasible; otherwise positive violation score.
    violations : dict
        Which constraints failed (for diagnostics).
    """
    penalty = 0.0
    violations = {}

    # --- Constraint 1: Walker integrity + bounds ---
    if T < T_MIN or T > T_MAX:
        penalty += 1e4 * max(T_MIN - T, T - T_MAX)
        violations["T_bounds"] = True
    if P < P_MIN or P > P_MAX:
        penalty += 1e4 * max(P_MIN - P, P - P_MAX)
        violations["P_bounds"] = True
    if T % P != 0:
        penalty += 5e3
        violations["T_mod_P"] = True
    if not (0 <= F < P):
        penalty += 5e3
        violations["F_bounds"] = True
    if h_km < H_KM_LOW or h_km > H_KM_HIGH:
        penalty += 1e4 * max(H_KM_LOW - h_km, h_km - H_KM_HIGH)
        violations["h_bounds"] = True
    if i_deg < I_DEG_LOW or i_deg > I_DEG_HIGH:
        penalty += 1e3 * max(I_DEG_LOW - i_deg, i_deg - I_DEG_HIGH)
        violations["i_bounds"] = True

    # --- Cheap latency lower-bound ---
    eps = MIN_ELEVATION_DEG_FOR_UT
    d = d_max_km(h_km, eps)
    latency_ms = 1000.0 * d / C_KMS
    if latency_ms > TAU_REQ_MS:
        penalty += 1e3 * (latency_ms - TAU_REQ_MS)
        violations["latency"] = True

    # --- Legacy one-hop link-budget lower-bound ---
    if not link_budget_satisfied(d):
        penalty += 2e3
        violations["link_budget"] = True

    feasible = len(violations) == 0
    return feasible, penalty, violations


def is_algebraically_feasible(
    T: int,
    P: int,
    F: int,
    h_km: float,
    eps_min_deg: float | None,
    i_deg: float,
) -> bool:
    """Convenience wrapper returning only the feasibility flag."""
    feasible, _, _ = evaluate_constraints(T, P, F, h_km, eps_min_deg, i_deg)
    return feasible
