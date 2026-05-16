"""VNU-LEO — orbit propagation helpers.

The optimiser uses the fast NumPy circular-Walker propagator. Skyfield/SGP4 is
kept for TLE-based output and compatibility checks.
"""

import numpy as np
import math
from datetime import datetime, timezone
from typing import List, Iterator
from skyfield.api import EarthSatellite, load

from vnu_leo.config import (
    EPOCH_UTC,
    SIM_DURATION_S,
    TIME_STEP_S,
    NUM_EPOCHS,
    R_E_KM,
    MU_E_KM3S2,
    RAAN_REF_DEG,
    MEAN_ANOMALY_REF_DEG,
)


def _build_times():
    """Build Skyfield Time objects for the simulation grid."""
    ts = load.timescale()
    # Uniform grid from epoch to epoch + SIM_DURATION_S
    seconds = np.arange(0, SIM_DURATION_S + TIME_STEP_S, TIME_STEP_S)
    times = ts.utc(
        EPOCH_UTC.year,
        EPOCH_UTC.month,
        EPOCH_UTC.day,
        EPOCH_UTC.hour,
        EPOCH_UTC.minute,
        EPOCH_UTC.second + seconds,
    )
    return times


def propagate_ecef_generator(
    satellites: List[EarthSatellite],
) -> Iterator[np.ndarray]:
    """Yield ECEF positions one epoch at a time to keep memory bounded.

    Yields
    ------
    np.ndarray, shape (N_sat, 3)
        ECEF [x, y, z] in km for each satellite at the current epoch.
    """
    times = _build_times()
    n_sats = len(satellites)
    # Skyfield's .at() is vectorised over time; we iterate epochs manually
    # to avoid materialising a (n_sats, n_epochs, 3) array.
    for t in times:
        pos = np.empty((n_sats, 3), dtype=np.float64)
        for i, sat in enumerate(satellites):
            geocentric = sat.at(t)
            # ITRS xyz is ECEF in km
            itrs = geocentric.itrf_xyz().km
            pos[i, :] = itrs
        yield pos


def propagate_ecef_array(
    satellites: List[EarthSatellite],
) -> np.ndarray:
    """Materialise the full (N_sat, N_epochs, 3) ECEF array.

    Uses Skyfield's vectorised time API for efficiency.
    """
    times = _build_times()
    n_sats = len(satellites)
    n_epochs = len(times)
    pos = np.empty((n_sats, n_epochs, 3), dtype=np.float64)
    for i, sat in enumerate(satellites):
        geocentric = sat.at(times)
        itrs = geocentric.itrf_xyz().km
        pos[i, :, :] = itrs.T  # Skyfield returns (3, N_epochs)
    return pos


def build_time_offsets_s(time_stride: int = 1) -> np.ndarray:
    """Return simulation time offsets in seconds."""
    if time_stride < 1:
        raise ValueError("time_stride must be >= 1")
    return np.arange(0, SIM_DURATION_S + TIME_STEP_S, TIME_STEP_S * time_stride)


def walker_mean_elements(
    T: int,
    P: int,
    F: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Return Walker-Delta plane/satellite ids, RAAN and mean anomaly arrays."""
    if T % P != 0:
        raise ValueError(f"Walker integrity violated: T={T} not divisible by P={P}")
    if not (0 <= F < P):
        raise ValueError(f"Walker integrity violated: F={F} not in [0, P-1]")

    sats_per_plane = T // P
    plane_ids = np.repeat(np.arange(P), sats_per_plane)
    slot_ids = np.tile(np.arange(sats_per_plane), P)
    raan_deg = RAAN_REF_DEG + plane_ids * (360.0 / P)
    mean_anomaly_deg = (
        MEAN_ANOMALY_REF_DEG
        + slot_ids * (360.0 * P / T)
        + plane_ids * F * (360.0 / T)
    )
    return plane_ids, slot_ids, raan_deg % 360.0, mean_anomaly_deg % 360.0


def julian_date(dt: datetime) -> float:
    """Convert a timezone-aware datetime to Julian Date."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    dt = dt.astimezone(timezone.utc)
    year = dt.year
    month = dt.month
    day = dt.day
    hour = dt.hour + dt.minute / 60.0 + (dt.second + dt.microsecond / 1e6) / 3600.0
    if month <= 2:
        year -= 1
        month += 12
    a = year // 100
    b = 2 - a + a // 4
    return (
        math.floor(365.25 * (year + 4716))
        + math.floor(30.6001 * (month + 1))
        + day
        + b
        - 1524.5
        + hour / 24.0
    )


def gmst_rad(dt: datetime) -> float:
    """Greenwich mean sidereal time at ``dt`` in radians."""
    jd = julian_date(dt)
    t_centuries = (jd - 2451545.0) / 36525.0
    gmst_deg = (
        280.46061837
        + 360.98564736629 * (jd - 2451545.0)
        + 0.000387933 * t_centuries**2
        - t_centuries**3 / 38710000.0
    )
    return math.radians(gmst_deg % 360.0)


def propagate_walker_ecef(
    T: int,
    P: int,
    F: int,
    h_km: float,
    i_deg: float,
    time_stride: int = 1,
) -> np.ndarray:
    """Propagate a circular Walker-Delta constellation to ECEF.

    Returns
    -------
    np.ndarray, shape (T, N_epoch, 3)
        Satellite ECEF positions in km.
    """
    _, _, raan_deg, mean_anomaly_deg = walker_mean_elements(T, P, F)

    times_s = build_time_offsets_s(time_stride)
    radius_km = R_E_KM + h_km
    mean_motion_rad_s = math.sqrt(MU_E_KM3S2 / radius_km**3)

    raan = np.deg2rad(raan_deg)[:, np.newaxis]
    inc = math.radians(i_deg)
    u = np.deg2rad(mean_anomaly_deg)[:, np.newaxis] + mean_motion_rad_s * times_s

    cos_raan = np.cos(raan)
    sin_raan = np.sin(raan)
    cos_u = np.cos(u)
    sin_u = np.sin(u)
    cos_i = math.cos(inc)
    sin_i = math.sin(inc)

    x_eci = radius_km * (cos_raan * cos_u - sin_raan * sin_u * cos_i)
    y_eci = radius_km * (sin_raan * cos_u + cos_raan * sin_u * cos_i)
    z_eci = radius_km * (sin_u * sin_i)

    theta = gmst_rad(EPOCH_UTC) + 7.2921150e-5 * times_s
    cos_theta = np.cos(theta)[np.newaxis, :]
    sin_theta = np.sin(theta)[np.newaxis, :]

    x_ecef = cos_theta * x_eci + sin_theta * y_eci
    y_ecef = -sin_theta * x_eci + cos_theta * y_eci
    z_ecef = z_eci
    return np.stack((x_ecef, y_ecef, z_ecef), axis=2)
