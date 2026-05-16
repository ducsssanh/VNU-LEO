"""VNU-LEO — output writers for JSON/CSV/TLE artefacts."""

import json
import csv
import numpy as np
from pathlib import Path
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any

from skyfield.api import EarthSatellite

from vnu_leo.config import (
    B_FWD_FEEDER_HZ,
    B_FWD_USER_HZ,
    B_RTN_FEEDER_HZ,
    B_RTN_USER_HZ,
    DEFAULT_GATEWAYS,
    DELAY_MAX_MS_ONE_WAY,
    EPOCH_UTC,
    FWD_FEEDER_HZ,
    FWD_USER_HZ,
    MIN_ACCEPTABLE_ANTENNA_GAIN_DB,
    MIN_ELEVATION_DEG_FOR_GW,
    MIN_ELEVATION_DEG_FOR_UT,
    NUMBER_CLOSEST_SATS,
    OUTPUT_MATRIX_GRID_STRIDE,
    OUTPUT_MATRIX_TIME_STRIDE,
    R_FWD_MIN_MBPS,
    R_RTN_MIN_MBPS,
    RTN_FEEDER_HZ,
    RTN_USER_HZ,
    SINR_DETECTION_THRESHOLD_DB,
    SIM_DURATION_S,
    TIME_STEP_S,
)
from vnu_leo.coverage import CoverageMetrics, _visibility, default_gateway_ecef
from vnu_leo.link_budget import evaluate_link_budget
from vnu_leo.propagator import build_time_offsets_s, propagate_walker_ecef, walker_mean_elements
from vnu_leo.propagator import _build_times


def write_parameters(
    result: dict,
    out_dir: Path,
) -> Path:
    """Write optimisation summary to parameters.json.

    Parameters
    ----------
    result : dict
        Output of Optimizer.run().
    out_dir : Path
        Directory to write into.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "parameters.json"
    x = result["best_x"]
    if len(x) >= 6:
        T, P, F, h_km, i_deg = int(round(x[0])), int(round(x[1])), int(round(x[2])), float(x[3]), float(x[5])
    else:
        T, P, F, h_km, i_deg = int(round(x[0])), int(round(x[1])), int(round(x[2])), float(x[3]), float(x[4])
    payload = {
        "timestamp_iso": datetime.now(timezone.utc).isoformat(),
        "best_decision_vector": {
            "T": T,
            "P": P,
            "F": F,
            "h_km": h_km,
            "inclination_deg": i_deg,
            "min_elevation_deg": MIN_ELEVATION_DEG_FOR_UT,
        },
        "best_fitness": result["best_f"],
        "n_generations": result["n_generations"],
        "runtime_s": result["runtime_s"],
        "converged": result["converged"],
        "fitness_history": result["history"],
    }
    if "validation_metrics" in result:
        payload["validation_metrics"] = result["validation_metrics"]
    with open(path, "w") as f:
        json.dump(payload, f, indent=2)
    return path


def write_constellation_config(
    T: int,
    P: int,
    F: int,
    h_km: float,
    i_deg: float,
    out_dir: Path,
) -> Path:
    """Write constellation_config.json in the V3 schema."""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "constellation_config.json"
    payload = {
        "T": int(T),
        "P": int(P),
        "S": int(T // P),
        "F": int(F),
        "h_km": float(h_km),
        "inclination_deg": float(i_deg),
        "epoch": EPOCH_UTC.isoformat().replace("+00:00", "Z"),
        "walker_type": "Walker-Delta",
    }
    with open(path, "w") as f:
        json.dump(payload, f, indent=2)
    return path


def write_orbital_elements(
    T: int,
    P: int,
    F: int,
    h_km: float,
    i_deg: float,
    out_dir: Path,
) -> Path:
    """Write orbital_elements.json with Walker-derived mean elements."""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "orbital_elements.json"
    plane_ids, _, raan_deg, mean_anomaly_deg = walker_mean_elements(T, P, F)
    satellites = []
    for idx in range(T):
        satellites.append(
            {
                "sat_id": f"VNUSAT-{idx + 1:03d}",
                "plane_id": int(plane_ids[idx] + 1),
                "raan_deg": float(raan_deg[idx]),
                "mean_anomaly_deg": float(mean_anomaly_deg[idx]),
                "altitude_km": float(h_km),
                "inclination_deg": float(i_deg),
            }
        )
    with open(path, "w") as f:
        json.dump({"satellites": satellites}, f, indent=2)
    return path


def write_sns3_config_values(out_dir: Path) -> Path:
    """Write SNS-3 evaluator constants used by this run."""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "sns3_config_values.json"
    payload = {
        "thresholds": {
            "min_elevation_deg_for_ut": MIN_ELEVATION_DEG_FOR_UT,
            "min_acceptable_antenna_gain_db": MIN_ACCEPTABLE_ANTENNA_GAIN_DB,
            "sinr_detection_threshold_db": SINR_DETECTION_THRESHOLD_DB,
            "number_closest_sats": NUMBER_CLOSEST_SATS,
        },
        "qos": {
            "delay_max_ms_one_way": DELAY_MAX_MS_ONE_WAY,
            "r_fwd_min_mbps": R_FWD_MIN_MBPS,
            "r_rtn_min_mbps": R_RTN_MIN_MBPS,
        },
        "frequencies": {
            "fwd_feeder_hz": FWD_FEEDER_HZ,
            "fwd_user_hz": FWD_USER_HZ,
            "rtn_user_hz": RTN_USER_HZ,
            "rtn_feeder_hz": RTN_FEEDER_HZ,
        },
        "bandwidths": {
            "fwd_feeder_hz": B_FWD_FEEDER_HZ,
            "fwd_user_hz": B_FWD_USER_HZ,
            "rtn_user_hz": B_RTN_USER_HZ,
            "rtn_feeder_hz": B_RTN_FEEDER_HZ,
        },
    }
    with open(path, "w") as f:
        json.dump(payload, f, indent=2)
    return path


def write_evaluation_summary(metrics: CoverageMetrics, out_dir: Path) -> Path:
    """Write analytical validation summary."""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "qos_pass_fail.json"
    with open(path, "w") as f:
        json.dump(metrics.to_dict(), f, indent=2)
    return path


def write_gateway_locations(out_dir: Path) -> Path:
    """Write configured gateway set."""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "gateway_locations.csv"
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["gateway_id", "name", "lat_deg", "lon_deg"])
        for item in DEFAULT_GATEWAYS:
            writer.writerow(
                [item["gateway_id"], item["name"], item["lat_deg"], item["lon_deg"]]
            )
    return path


def write_tles(
    satellites: List[EarthSatellite],
    out_dir: Path,
) -> Path:
    """Write 3-line TLE records to tle.txt."""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "tle.txt"
    with open(path, "w") as f:
        for sat in satellites:
            f.write(f"{sat.name}\n")
            # Skyfield strips the original line1/line2 after parsing;
            # our walker attaches them as custom attributes.
            line1 = getattr(sat, "tle_line1", sat.model.line1 if hasattr(sat.model, "line1") else "")
            line2 = getattr(sat, "tle_line2", sat.model.line2 if hasattr(sat.model, "line2") else "")
            f.write(f"{line1}\n")
            f.write(f"{line2}\n")
    return path


def write_ephemeris(
    satellites: List[EarthSatellite],
    out_dir: Path,
) -> Path:
    """Write ephemeris CSV with columns:
    timestamp_iso, sat_id, lat_deg, lon_deg, alt_km, vx_kms, vy_kms, vz_kms
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "ephemeris_vnu_leo.csv"
    times = _build_times()

    from skyfield.framelib import itrs
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            "timestamp_iso", "sat_id", "lat_deg", "lon_deg",
            "alt_km", "vx_kms", "vy_kms", "vz_kms",
        ])
        for t in times:
            for sat in satellites:
                geo = sat.at(t)
                sub = geo.subpoint()
                lat = sub.latitude.degrees
                lon = sub.longitude.degrees
                alt = sub.elevation.km
                # Velocity in ITRS / ECEF
                pos, vel = geo.frame_xyz_and_velocity(itrs)
                vx, vy, vz = vel.km_per_s
                writer.writerow([
                    t.utc_iso(), sat.name, f"{lat:.6f}", f"{lon:.6f}",
                    f"{alt:.3f}", f"{vx:.6f}", f"{vy:.6f}", f"{vz:.6f}",
                ])
    return path


def _timestamp_for_offset(seconds: float) -> str:
    return (EPOCH_UTC + timedelta(seconds=float(seconds))).isoformat().replace("+00:00", "Z")


def write_coverage_matrix_sample(
    T: int,
    P: int,
    F: int,
    h_km: float,
    i_deg: float,
    latlon: np.ndarray,
    grid_ecef: np.ndarray,
    out_dir: Path,
    time_stride: int = OUTPUT_MATRIX_TIME_STRIDE,
    grid_stride: int = OUTPUT_MATRIX_GRID_STRIDE,
) -> Path:
    """Write a sampled coverage matrix for SNS-3/tool ingestion tests."""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "coverage_matrix.csv"
    latlon_sample = latlon[::grid_stride]
    grid_sample = grid_ecef[::grid_stride]
    sat_pos = propagate_walker_ecef(T, P, F, h_km, i_deg, time_stride=time_stride)
    offsets = build_time_offsets_s(time_stride)
    visible, slant, sin_elev = _visibility(sat_pos, grid_sample, MIN_ELEVATION_DEG_FOR_UT)
    elev_deg = np.rad2deg(np.arcsin(np.clip(sin_elev, -1.0, 1.0)))
    best_sat = np.argmax(elev_deg, axis=0)
    covered = np.any(visible, axis=0)

    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "timestamp",
                "grid_id",
                "lat",
                "lon",
                "visible_sat_id",
                "elevation_deg",
                "slant_range_km",
                "covered_geo",
            ]
        )
        for e_idx, seconds in enumerate(offsets):
            for g_idx, (lat, lon) in enumerate(latlon_sample):
                sat_idx = int(best_sat[e_idx, g_idx])
                writer.writerow(
                    [
                        _timestamp_for_offset(seconds),
                        f"VN-GRID-{g_idx + 1:05d}",
                        f"{lat:.6f}",
                        f"{lon:.6f}",
                        f"VNUSAT-{sat_idx + 1:03d}" if covered[e_idx, g_idx] else "",
                        f"{elev_deg[sat_idx, e_idx, g_idx]:.3f}",
                        f"{slant[sat_idx, e_idx, g_idx]:.3f}",
                        str(bool(covered[e_idx, g_idx])).lower(),
                    ]
                )
    return path


def write_link_budget_matrix_sample(
    T: int,
    P: int,
    F: int,
    h_km: float,
    i_deg: float,
    latlon: np.ndarray,
    grid_ecef: np.ndarray,
    out_dir: Path,
    time_stride: int = OUTPUT_MATRIX_TIME_STRIDE,
    grid_stride: int = OUTPUT_MATRIX_GRID_STRIDE,
) -> Path:
    """Write sampled user-link budget rows for the best-elevation satellite."""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "link_budget_matrix.csv"
    latlon_sample = latlon[::grid_stride]
    grid_sample = grid_ecef[::grid_stride]
    sat_pos = propagate_walker_ecef(T, P, F, h_km, i_deg, time_stride=time_stride)
    offsets = build_time_offsets_s(time_stride)
    _, slant, sin_elev = _visibility(sat_pos, grid_sample, MIN_ELEVATION_DEG_FOR_UT)
    elev_deg = np.rad2deg(np.arcsin(np.clip(sin_elev, -1.0, 1.0)))
    best_sat = np.argmax(elev_deg, axis=0)
    best_slant = np.take_along_axis(slant, best_sat[np.newaxis, :, :], axis=0)[0]

    link_results = {
        "SAT_TO_UT": evaluate_link_budget(best_slant, "SAT_TO_UT", R_FWD_MIN_MBPS),
        "UT_TO_SAT": evaluate_link_budget(best_slant, "UT_TO_SAT", R_RTN_MIN_MBPS),
    }
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "timestamp",
                "grid_id",
                "sat_id",
                "link_type",
                "frequency_hz",
                "bandwidth_hz",
                "fspl_db",
                "rx_power_dbw",
                "noise_dbw",
                "sinr_db",
                "capacity_bps",
                "pass_fail",
            ]
        )
        from vnu_leo.config import DEFAULT_PHY_BY_LINK

        for link_type, result in link_results.items():
            phy = DEFAULT_PHY_BY_LINK[link_type]
            for e_idx, seconds in enumerate(offsets):
                for g_idx, _ in enumerate(latlon_sample):
                    sat_idx = int(best_sat[e_idx, g_idx])
                    writer.writerow(
                        [
                            _timestamp_for_offset(seconds),
                            f"VN-GRID-{g_idx + 1:05d}",
                            f"VNUSAT-{sat_idx + 1:03d}",
                            link_type,
                            f"{phy['frequency_hz']:.6e}",
                            f"{phy['bandwidth_hz']:.6e}",
                            f"{result.fspl_db[e_idx, g_idx]:.3f}",
                            f"{result.rx_power_dbw[e_idx, g_idx]:.3f}",
                            f"{result.noise_dbw[e_idx, g_idx]:.3f}",
                            f"{result.sinr_db[e_idx, g_idx]:.3f}",
                            f"{result.capacity_bps[e_idx, g_idx]:.3f}",
                            str(bool(result.pass_fail[e_idx, g_idx])).lower(),
                        ]
                    )
    return path


def write_gateway_visibility_sample(
    T: int,
    P: int,
    F: int,
    h_km: float,
    i_deg: float,
    out_dir: Path,
    time_stride: int = OUTPUT_MATRIX_TIME_STRIDE,
) -> Path:
    """Write sampled gateway visibility matrix."""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "gateway_visibility.csv"
    gateway_ids, gateway_ecef = default_gateway_ecef()
    sat_pos = propagate_walker_ecef(T, P, F, h_km, i_deg, time_stride=time_stride)
    offsets = build_time_offsets_s(time_stride)
    visible, slant, sin_elev = _visibility(sat_pos, gateway_ecef, MIN_ELEVATION_DEG_FOR_GW)
    elev_deg = np.rad2deg(np.arcsin(np.clip(sin_elev, -1.0, 1.0)))

    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["timestamp", "sat_id", "gateway_id", "elevation_deg", "slant_range_km", "visible"]
        )
        for e_idx, seconds in enumerate(offsets):
            for sat_idx in range(T):
                for gw_idx, gateway_id in enumerate(gateway_ids):
                    writer.writerow(
                        [
                            _timestamp_for_offset(seconds),
                            f"VNUSAT-{sat_idx + 1:03d}",
                            gateway_id,
                            f"{elev_deg[sat_idx, e_idx, gw_idx]:.3f}",
                            f"{slant[sat_idx, e_idx, gw_idx]:.3f}",
                            str(bool(visible[sat_idx, e_idx, gw_idx])).lower(),
                        ]
                    )
    return path
