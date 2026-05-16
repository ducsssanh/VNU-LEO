"""VNU-LEO — fitness function for the optimiser.

Maps the V3 decision vector X = [T, P, F, h, i] to a scalar fitness value.
For compatibility, the old six-value vector [T, P, F, h, eps_min, i] is also
accepted, but eps_min is ignored because V3 fixes it in config.
"""

import numpy as np

from vnu_leo.config import (
    DELAY_MAX_MS_ONE_WAY,
    H_KM_SEARCH_STEP,
    I_DEG_SEARCH_STEP,
    LARGE_PENALTY,
    MAX_OUTAGE_SECONDS,
    P_MAX,
    P_MIN,
    SEARCH_GRID_STRIDE,
    SEARCH_TIME_STRIDE,
    USE_GATEWAY_CONSTRAINT,
)
from vnu_leo.prescreen import evaluate_constraints
from vnu_leo.coverage import CoverageMetrics, evaluate_walker_service


class FitnessEvaluator:
    """Callable evaluator that encapsulates the prebuilt ground grid.

    The expensive work is vectorised and cached by a quantised candidate key so
    repeated GA visits do not rebuild the same constellation.
    """

    def __init__(
        self,
        grid_ecef: np.ndarray,
        time_stride: int = SEARCH_TIME_STRIDE,
        grid_stride: int = SEARCH_GRID_STRIDE,
        use_gateway_constraint: bool = USE_GATEWAY_CONSTRAINT,
    ):
        self.grid_ecef = grid_ecef
        self.time_stride = time_stride
        self.grid_stride = grid_stride
        self.use_gateway_constraint = use_gateway_constraint
        self._cache: dict[tuple, tuple[float, CoverageMetrics | None]] = {}
        self.last_metrics: CoverageMetrics | None = None

    def __call__(self, x: np.ndarray) -> float:
        """Evaluate fitness for a single candidate vector.

        Parameters
        ----------
        x : np.ndarray, shape (5,) or legacy shape (6,)
            [T, P, F, h_km, i_deg]

        Returns
        -------
        float
            Fitness to minimise. Any feasible T always beats any larger
            feasible T; margins only act as a sub-unit tie-breaker.
        """
        T, P, F, h_km, i_deg = self.normalize_candidate(x)
        key = self._candidate_key(T, P, F, h_km, i_deg)
        T, P, F, h_km, i_deg = key
        cached = self._cache.get(key)
        if cached is not None:
            score, metrics = cached
            self.last_metrics = metrics
            return score

        # --- Algebraic pre-screen ---
        feasible, penalty, violations = evaluate_constraints(
            T, P, F, h_km, None, i_deg
        )
        if not feasible:
            score = LARGE_PENALTY + penalty
            self._cache[key] = (score, None)
            self.last_metrics = None
            return score

        try:
            metrics = evaluate_walker_service(
                T,
                P,
                F,
                h_km,
                i_deg,
                self.grid_ecef,
                time_stride=self.time_stride,
                grid_stride=self.grid_stride,
                use_gateway_constraint=self.use_gateway_constraint,
            )
        except (ValueError, FloatingPointError):
            score = LARGE_PENALTY + 5e3
            self._cache[key] = (score, None)
            self.last_metrics = None
            return score

        if not metrics.pass_constraints:
            score = self._infeasible_score(metrics)
        else:
            score = float(T) + self._tie_breaker(metrics)

        self._cache[key] = (score, metrics)
        self.last_metrics = metrics
        return score

    def evaluate_metrics(self, x: np.ndarray) -> CoverageMetrics | None:
        """Evaluate and return metrics for diagnostics."""
        self(x)
        return self.last_metrics

    @classmethod
    def normalize_candidate(cls, x: np.ndarray) -> tuple[int, int, int, float, float]:
        """Round, repair and quantise a raw optimiser vector."""
        T, P, F, h_km, i_deg = cls._parse_candidate(x)
        if T > 0:
            upper = max(P_MIN, min(P_MAX, T))
            divisors = [p for p in range(P_MIN, upper + 1) if T % p == 0]
            if divisors:
                P = min(divisors, key=lambda item: (abs(item - P), item))
        if P > 0:
            F = F % P
        key = cls._candidate_key(T, P, F, h_km, i_deg)
        return key

    @staticmethod
    def _parse_candidate(x: np.ndarray) -> tuple[int, int, int, float, float]:
        arr = np.asarray(x, dtype=np.float64)
        if arr.size >= 6:
            T, P, F, h_km, i_deg = arr[0], arr[1], arr[2], arr[3], arr[5]
        elif arr.size >= 5:
            T, P, F, h_km, i_deg = arr[0], arr[1], arr[2], arr[3], arr[4]
        else:
            raise ValueError("candidate vector must contain at least 5 values")
        return int(round(T)), int(round(P)), int(round(F)), float(h_km), float(i_deg)

    @staticmethod
    def _candidate_key(T: int, P: int, F: int, h_km: float, i_deg: float) -> tuple:
        h_q = round(h_km / H_KM_SEARCH_STEP) * H_KM_SEARCH_STEP
        i_q = round(i_deg / I_DEG_SEARCH_STEP) * I_DEG_SEARCH_STEP
        return T, P, F, round(h_q, 6), round(i_q, 6)

    @staticmethod
    def _infeasible_score(metrics: CoverageMetrics) -> float:
        availability_gap = max(0.0, 1.0 - metrics.availability_fraction)
        geo_gap = max(0.0, 1.0 - metrics.geometric_coverage_fraction)
        outage_excess = max(0.0, metrics.max_outage_seconds - MAX_OUTAGE_SECONDS)
        return (
            LARGE_PENALTY / 2.0
            + 2e5 * availability_gap
            + 5e4 * geo_gap
            + 500.0 * outage_excess
        )

    @staticmethod
    def _tie_breaker(metrics: CoverageMetrics) -> float:
        delay_ratio = min(1.0, metrics.max_delay_ms / DELAY_MAX_MS_ONE_WAY)
        outage_ratio = min(1.0, metrics.max_outage_seconds / max(1.0, MAX_OUTAGE_SECONDS))
        redundancy_gap = 1.0 - min(1.0, metrics.redundancy_fraction)
        margin_credit = 0.0
        if np.isfinite(metrics.min_sinr_margin_db):
            margin_credit += min(0.10, max(0.0, metrics.min_sinr_margin_db) / 200.0)
        if np.isfinite(metrics.min_capacity_margin_mbps):
            margin_credit += min(0.10, max(0.0, metrics.min_capacity_margin_mbps) / 5000.0)
        if np.isfinite(metrics.min_elevation_margin_deg):
            margin_credit += min(0.05, max(0.0, metrics.min_elevation_margin_deg) / 200.0)
        raw = 0.45 * delay_ratio + 0.25 * outage_ratio + 0.30 * redundancy_gap
        return float(np.clip(raw - margin_credit, 0.0, 0.999))
