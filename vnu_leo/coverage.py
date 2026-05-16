"""VNU-LEO — vectorised coverage, QoS and service-path checks.

The old implementation used a surface chord heuristic. This module now tests
the actual line-of-sight elevation angle and, for the optimiser, evaluates
QoS-aware UT-SAT-GW paths with fixed SNS-3-style PHY parameters.
"""

import numpy as np
from dataclasses import dataclass, asdict
from typing import List
from skyfield.api import EarthSatellite

from vnu_leo.config import (
    C_KMS,
    DELAY_MAX_MS_ONE_WAY,
    DEFAULT_GATEWAYS,
    FULL_GRID_STRIDE,
    FULL_TIME_STRIDE,
    MAX_OUTAGE_SECONDS,
    MIN_ELEVATION_DEG_FOR_GW,
    MIN_ELEVATION_DEG_FOR_UT,
    NUMBER_CLOSEST_SATS,
    PROCESSING_MARGIN_MS,
    QUEUEING_MARGIN_MS,
    R_FWD_MIN_MBPS,
    R_RTN_MIN_MBPS,
    SEARCH_GRID_STRIDE,
    SEARCH_TIME_STRIDE,
    SINR_DETECTION_THRESHOLD_DB,
    TIME_STEP_S,
    USE_GATEWAY_CONSTRAINT,
    USE_HANDOVER_CONSTRAINT,
)
from vnu_leo.geometry import latlon_to_ecef
from vnu_leo.link_budget import evaluate_link_budget
from vnu_leo.propagator import (
    build_time_offsets_s,
    propagate_ecef_array,
    propagate_walker_ecef,
)


@dataclass
class CoverageMetrics:
    """Summary returned by the analytical evaluator."""

    pass_constraints: bool
    availability_fraction: float
    geometric_coverage_fraction: float
    max_outage_seconds: float
    max_delay_ms: float
    min_elevation_margin_deg: float
    min_sinr_margin_db: float
    min_capacity_margin_mbps: float
    redundancy_fraction: float
    min_usable_satellites: int
    n_grid: int
    n_epochs: int
    use_gateway_constraint: bool
    use_handover_constraint: bool

    def to_dict(self) -> dict:
        return asdict(self)


def default_gateway_ecef() -> tuple[list[str], np.ndarray]:
    """Return default gateway ids and ECEF positions."""
    ids = [item["gateway_id"] for item in DEFAULT_GATEWAYS]
    lat = np.array([item["lat_deg"] for item in DEFAULT_GATEWAYS], dtype=np.float64)
    lon = np.array([item["lon_deg"] for item in DEFAULT_GATEWAYS], dtype=np.float64)
    return ids, latlon_to_ecef(lat, lon)


def _observer_unit_vectors(observer_ecef: np.ndarray) -> np.ndarray:
    return observer_ecef / np.linalg.norm(observer_ecef, axis=1, keepdims=True)


def _visibility(
    sat_chunk_ecef: np.ndarray,
    observer_ecef: np.ndarray,
    min_elevation_deg: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return elevation pass, slant range and sine(elevation).

    Parameters
    ----------
    sat_chunk_ecef : np.ndarray, shape (N_sat, N_epoch_chunk, 3)
    observer_ecef : np.ndarray, shape (N_obs, 3)
    """
    observer_unit = _observer_unit_vectors(observer_ecef)
    los = sat_chunk_ecef[:, :, np.newaxis, :] - observer_ecef[np.newaxis, np.newaxis, :, :]
    slant_km = np.linalg.norm(los, axis=3)
    sin_elevation = np.einsum(
        "scog,og->sco",
        los,
        observer_unit,
        optimize=True,
    ) / np.maximum(slant_km, 1e-12)
    min_sin = np.sin(np.deg2rad(min_elevation_deg))
    return sin_elevation >= min_sin, slant_km, sin_elevation


def _max_outage_seconds(unavailable: np.ndarray, step_seconds: float) -> float:
    """Return the longest consecutive unavailable run over any grid point."""
    current = np.zeros(unavailable.shape[1], dtype=np.int32)
    longest = np.zeros(unavailable.shape[1], dtype=np.int32)
    for row in unavailable:
        current = np.where(row, current + 1, 0)
        longest = np.maximum(longest, current)
    return float(np.max(longest) * step_seconds)


def is_continuous_coverage(
    satellites: List[EarthSatellite],
    h_km: float,
    eps_min_deg: float,
    grid_ecef: np.ndarray,
    chunk_epochs: int = 20,
) -> bool:
    """Return True if every grid point is covered at every epoch.

    Uses exact elevation-angle geometry. This compatibility function accepts
    Skyfield satellites; the optimiser uses ``evaluate_walker_service`` below
    to avoid rebuilding and propagating TLEs for every candidate.

    Parameters
    ----------
    satellites : List[EarthSatellite]
    h_km : float
        Altitude (km) — used to compute coverage radius.
    eps_min_deg : float
        Minimum elevation angle (degrees).
    grid_ecef : np.ndarray, shape (N_grid, 3)
        Precomputed ECEF coordinates of ground grid.
    chunk_epochs : int
        Number of epochs to process per chunk to bound memory.

    Returns
    -------
    bool
        True if zero uncovered samples across the full 24 h.
    """
    sat_pos = propagate_ecef_array(satellites)
    n_sat, n_epoch, _ = sat_pos.shape

    for start in range(0, n_epoch, chunk_epochs):
        end = min(start + chunk_epochs, n_epoch)
        visible, _, _ = _visibility(sat_pos[:, start:end, :], grid_ecef, eps_min_deg)
        covered = np.any(visible, axis=0)
        if not np.all(covered):
            return False
    return True


def coverage_fraction_per_epoch(
    satellites: List[EarthSatellite],
    h_km: float,
    eps_min_deg: float,
    grid_ecef: np.ndarray,
    chunk_epochs: int = 20,
) -> np.ndarray:
    """Return the fraction of grid points covered at each epoch.

    Useful for diagnostics / penalty shaping.
    """
    sat_pos = propagate_ecef_array(satellites)
    n_sat, n_epoch, _ = sat_pos.shape
    fractions = []
    for start in range(0, n_epoch, chunk_epochs):
        end = min(start + chunk_epochs, n_epoch)
        visible, _, _ = _visibility(sat_pos[:, start:end, :], grid_ecef, eps_min_deg)
        covered = np.any(visible, axis=0)
        fractions.extend(np.mean(covered, axis=1).tolist())
    return np.array(fractions)


def evaluate_walker_service(
    T: int,
    P: int,
    F: int,
    h_km: float,
    i_deg: float,
    grid_ecef: np.ndarray,
    gateway_ecef: np.ndarray | None = None,
    time_stride: int = SEARCH_TIME_STRIDE,
    grid_stride: int = SEARCH_GRID_STRIDE,
    chunk_epochs: int = 2,
    use_gateway_constraint: bool = USE_GATEWAY_CONSTRAINT,
    use_handover_constraint: bool = USE_HANDOVER_CONSTRAINT,
    max_outage_seconds: float = MAX_OUTAGE_SECONDS,
    return_sat_positions: bool = False,
) -> CoverageMetrics | tuple[CoverageMetrics, np.ndarray]:
    """Evaluate a Walker candidate with QoS-aware coverage.

    The service path is:
        GW -> SAT -> UT for forward traffic and UT -> SAT -> GW for return
        traffic when gateway constraint is enabled.
    """
    if gateway_ecef is None:
        _, gateway_ecef = default_gateway_ecef()

    grid_eval = grid_ecef[::grid_stride]
    sat_pos = propagate_walker_ecef(T, P, F, h_km, i_deg, time_stride=time_stride)
    n_sat, n_epoch, _ = sat_pos.shape
    n_grid = len(grid_eval)

    total_samples = n_epoch * n_grid
    available_samples = 0
    geometric_samples = 0
    redundancy_samples = 0
    min_usable_satellites = np.iinfo(np.int32).max
    current_outage = np.zeros(n_grid, dtype=np.int32)
    longest_outage = np.zeros(n_grid, dtype=np.int32)

    min_elev_margin = np.inf
    min_sinr_margin = np.inf
    min_capacity_margin = np.inf
    max_delay_ms = 0.0

    step_seconds = TIME_STEP_S * time_stride
    delay_margin_ms = PROCESSING_MARGIN_MS + QUEUEING_MARGIN_MS

    for start in range(0, n_epoch, chunk_epochs):
        end = min(start + chunk_epochs, n_epoch)
        sat_chunk = sat_pos[:, start:end, :]

        user_geo_ok, user_slant, user_sin_elev = _visibility(
            sat_chunk,
            grid_eval,
            MIN_ELEVATION_DEG_FOR_UT,
        )
        geometric = np.any(user_geo_ok, axis=0)
        geometric_samples += int(np.sum(geometric))

        sat_to_ut = evaluate_link_budget(user_slant, "SAT_TO_UT", R_FWD_MIN_MBPS)
        ut_to_sat = evaluate_link_budget(user_slant, "UT_TO_SAT", R_RTN_MIN_MBPS)
        user_qos_ok = user_geo_ok & sat_to_ut.pass_fail & ut_to_sat.pass_fail

        if use_gateway_constraint:
            gw_geo_ok, gw_slant, _ = _visibility(
                sat_chunk,
                gateway_ecef,
                MIN_ELEVATION_DEG_FOR_GW,
            )
            gw_to_sat = evaluate_link_budget(gw_slant, "GW_TO_SAT", R_FWD_MIN_MBPS)
            sat_to_gw = evaluate_link_budget(gw_slant, "SAT_TO_GW", R_RTN_MIN_MBPS)
            gw_qos_ok = gw_geo_ok & gw_to_sat.pass_fail & sat_to_gw.pass_fail
            sat_has_gateway = np.any(gw_qos_ok, axis=2)
            best_gateway_slant = np.min(np.where(gw_qos_ok, gw_slant, np.inf), axis=2)
            gateway_sinr_pair = np.minimum(
                gw_to_sat.sinr_db - SINR_DETECTION_THRESHOLD_DB,
                sat_to_gw.sinr_db - SINR_DETECTION_THRESHOLD_DB,
            )
            gateway_capacity_pair = np.minimum(
                gw_to_sat.capacity_bps / 1e6 - R_FWD_MIN_MBPS,
                sat_to_gw.capacity_bps / 1e6 - R_RTN_MIN_MBPS,
            )
            gateway_sinr_margin = np.max(
                np.where(gw_qos_ok, gateway_sinr_pair, -np.inf),
                axis=2,
            )
            gateway_capacity_margin = np.max(
                np.where(gw_qos_ok, gateway_capacity_pair, -np.inf),
                axis=2,
            )
            path_qos = user_qos_ok & sat_has_gateway[:, :, np.newaxis]
            delay_ms = (
                1000.0
                * (user_slant + best_gateway_slant[:, :, np.newaxis])
                / C_KMS
                + delay_margin_ms
            )
            path_sinr_margin = np.minimum(
                np.minimum(
                    sat_to_ut.sinr_db - SINR_DETECTION_THRESHOLD_DB,
                    ut_to_sat.sinr_db - SINR_DETECTION_THRESHOLD_DB,
                ),
                gateway_sinr_margin[:, :, np.newaxis],
            )
            path_capacity_margin = np.minimum(
                np.minimum(
                    sat_to_ut.capacity_bps / 1e6 - R_FWD_MIN_MBPS,
                    ut_to_sat.capacity_bps / 1e6 - R_RTN_MIN_MBPS,
                ),
                gateway_capacity_margin[:, :, np.newaxis],
            )
        else:
            path_qos = user_qos_ok
            delay_ms = 1000.0 * (2.0 * user_slant) / C_KMS + delay_margin_ms
            path_sinr_margin = np.minimum(
                sat_to_ut.sinr_db - SINR_DETECTION_THRESHOLD_DB,
                ut_to_sat.sinr_db - SINR_DETECTION_THRESHOLD_DB,
            )
            path_capacity_margin = np.minimum(
                sat_to_ut.capacity_bps / 1e6 - R_FWD_MIN_MBPS,
                ut_to_sat.capacity_bps / 1e6 - R_RTN_MIN_MBPS,
            )

        path_ok = path_qos & (delay_ms <= DELAY_MAX_MS_ONE_WAY)
        service_available = np.any(path_ok, axis=0)
        usable_count = np.sum(path_ok, axis=0)
        available_samples += int(np.sum(service_available))
        redundancy_samples += int(np.sum(usable_count >= NUMBER_CLOSEST_SATS))
        min_usable_satellites = min(min_usable_satellites, int(np.min(usable_count)))

        unavailable = ~service_available
        for row in unavailable:
            current_outage = np.where(row, current_outage + 1, 0)
            longest_outage = np.maximum(longest_outage, current_outage)

        if np.any(path_ok):
            elev_deg = np.rad2deg(np.arcsin(np.clip(user_sin_elev, -1.0, 1.0)))
            min_elev_margin = min(
                min_elev_margin,
                float(np.min(np.where(path_ok, elev_deg - MIN_ELEVATION_DEG_FOR_UT, np.inf))),
            )
            min_sinr_margin = min(
                min_sinr_margin,
                float(np.min(np.where(path_ok, path_sinr_margin, np.inf))),
            )
            min_capacity_margin = min(
                min_capacity_margin,
                float(np.min(np.where(path_ok, path_capacity_margin, np.inf))),
            )
            best_delay = np.min(np.where(path_ok, delay_ms, np.inf), axis=0)
            finite_delay = best_delay[np.isfinite(best_delay)]
            if finite_delay.size:
                max_delay_ms = max(max_delay_ms, float(np.max(finite_delay)))

    max_outage = float(np.max(longest_outage) * step_seconds)
    availability = available_samples / total_samples if total_samples else 0.0
    geometric_fraction = geometric_samples / total_samples if total_samples else 0.0
    redundancy_fraction = redundancy_samples / total_samples if total_samples else 0.0

    if not np.isfinite(min_elev_margin):
        min_elev_margin = -np.inf
    if not np.isfinite(min_sinr_margin):
        min_sinr_margin = -np.inf
    if not np.isfinite(min_capacity_margin):
        min_capacity_margin = -np.inf
    if min_usable_satellites == np.iinfo(np.int32).max:
        min_usable_satellites = 0

    pass_constraints = max_outage <= max_outage_seconds

    metrics = CoverageMetrics(
        pass_constraints=bool(pass_constraints),
        availability_fraction=float(availability),
        geometric_coverage_fraction=float(geometric_fraction),
        max_outage_seconds=max_outage,
        max_delay_ms=float(max_delay_ms),
        min_elevation_margin_deg=float(min_elev_margin),
        min_sinr_margin_db=float(min_sinr_margin),
        min_capacity_margin_mbps=float(min_capacity_margin),
        redundancy_fraction=float(redundancy_fraction),
        min_usable_satellites=int(min_usable_satellites),
        n_grid=int(n_grid),
        n_epochs=int(n_epoch),
        use_gateway_constraint=bool(use_gateway_constraint),
        use_handover_constraint=bool(use_handover_constraint),
    )
    if return_sat_positions:
        return metrics, sat_pos
    return metrics


def full_resolution_service_check(
    T: int,
    P: int,
    F: int,
    h_km: float,
    i_deg: float,
    grid_ecef: np.ndarray,
    use_gateway_constraint: bool = USE_GATEWAY_CONSTRAINT,
) -> CoverageMetrics:
    """Validate a final candidate at full configured resolution."""
    return evaluate_walker_service(
        T,
        P,
        F,
        h_km,
        i_deg,
        grid_ecef,
        time_stride=FULL_TIME_STRIDE,
        grid_stride=FULL_GRID_STRIDE,
        chunk_epochs=1,
        use_gateway_constraint=use_gateway_constraint,
    )
