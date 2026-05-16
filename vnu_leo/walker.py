"""VNU-LEO — Walker-Delta constellation TLE generator.

Builds synthetic TLEs for a given Walker-Delta (T:P:F) configuration.
All satellites share the same altitude h_km and inclination i_deg.
"""

import math
from typing import List
from skyfield.api import EarthSatellite
from skyfield.toposlib import ITRSPosition
from sgp4.api import Satrec, WGS84
from sgp4.exporter import export_tle

from vnu_leo.config import (
    R_E_KM,
    MU_E_KM3S2,
    EPOCH_UTC,
    ECCENTRICITY,
    ARGUMENT_OF_PERIGEE_DEG,
    RAAN_REF_DEG,
    MEAN_ANOMALY_REF_DEG,
)


def _mean_motion_from_altitude(h_km: float) -> float:
    """Mean motion in revolutions per day from circular altitude."""
    a_km = R_E_KM + h_km
    n_rad_s = math.sqrt(MU_E_KM3S2 / (a_km ** 3))
    return n_rad_s * 86400.0 / (2.0 * math.pi)


def build_walker_tles(
    T: int,
    P: int,
    F: int,
    h_km: float,
    i_deg: float,
) -> List[EarthSatellite]:
    """Generate T EarthSatellite objects for a Walker-Delta constellation.

    Parameters
    ----------
    T : int
        Total number of satellites.
    P : int
        Number of orbital planes.
    F : int
        Relative spacing between planes (0 … P-1).
    h_km : float
        Circular altitude (km).
    i_deg : float
        Inclination (degrees).

    Returns
    -------
    List[EarthSatellite]
        T satellites, ordered plane-by-plane.
    """
    if T % P != 0:
        raise ValueError(f"Walker integrity violated: T={T} not divisible by P={P}")
    if not (0 <= F < P):
        raise ValueError(f"Walker integrity violated: F={F} not in [0, P-1]")

    sats_per_plane = T // P
    n_rev_per_day = _mean_motion_from_altitude(h_km)
    epoch_str = EPOCH_UTC.strftime("%Y-%m-%d %H:%M:%S UTC")
    # Julian date for epoch — needed for Satrec
    from skyfield.api import load
    ts = load.timescale()
    t = ts.utc(EPOCH_UTC.year, EPOCH_UTC.month, EPOCH_UTC.day,
               EPOCH_UTC.hour, EPOCH_UTC.minute, EPOCH_UTC.second)
    # SGP4 expects days since 1949 Dec 31 00:00 UT
    # But easier: create Satrec with sgp4init

    satellites: List[EarthSatellite] = []
    sat_idx = 0
    for p in range(P):
        raan_deg = RAAN_REF_DEG + p * (360.0 / P)
        for s in range(sats_per_plane):
            mean_anomaly_deg = (
                MEAN_ANOMALY_REF_DEG
                + s * (360.0 * P / T)
                + p * F * (360.0 / T)
            )
            satrec = Satrec()
            # Compute epoch as days since 1949 Dec 31 00:00 UT
            # JD(2026-01-01) ≈ 2461041.5;  epoch = JD - 2433281.5 ≈ 27760.0
            epoch_days = 27760.000000857
            # Mean motion in radians per minute (SGP4 convention)
            no_kozai = n_rev_per_day * 2.0 * math.pi / 1440.0
            # Use sgp4init for a clean mean-element construction
            satrec.sgp4init(
                WGS84,           # whichconst
                "i",             # opsmode (improved)
                sat_idx + 1,     # satnum
                epoch_days,      # epoch
                0.0,             # bstar
                0.0,             # ndot
                0.0,             # nddot
                ECCENTRICITY,
                math.radians(ARGUMENT_OF_PERIGEE_DEG),
                math.radians(i_deg),
                math.radians(mean_anomaly_deg),
                no_kozai,
                math.radians(raan_deg),
            )
            # Build a minimal TLE string so Skyfield can parse it with
            # the correct epoch.  sgp4init alone leaves some TLE fields
            # unset (line1/line2), so we hand-craft the lines.
            line1, line2 = _make_tle_lines(
                sat_idx + 1,
                EPOCH_UTC,
                ECCENTRICITY,
                ARGUMENT_OF_PERIGEE_DEG,
                i_deg,
                raan_deg,
                mean_anomaly_deg,
                n_rev_per_day,
            )
            sat = EarthSatellite(line1, line2, name=f"VNUSAT-{sat_idx+1:03d}", ts=ts)
            # Preserve original TLE lines for output writers
            sat.tle_line1 = line1
            sat.tle_line2 = line2
            satellites.append(sat)
            sat_idx += 1
    return satellites


def _make_tle_lines(
    satnum: int,
    epoch: EPOCH_UTC.__class__,
    e: float,
    argp_deg: float,
    i_deg: float,
    raan_deg: float,
    ma_deg: float,
    n_rev_per_day: float,
) -> tuple:
    """Hand-craft two TLE lines matching the mean elements.

    This avoids depending on sgp4.exporter which can be brittle with
    synthetic orbits.  Line format follows the standard 69-char spec.
    """
    # Epoch: year (2-digit) + fractional day
    yr = epoch.year % 100
    # Days since Jan 1 00:00 of epoch year
    from datetime import datetime, timezone
    jan1 = datetime(epoch.year, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    fractional_day = (epoch - jan1).total_seconds() / 86400.0 + 1.0

    line1 = (
        f"1 {satnum:05d}U 26001A   {yr:02d}{fractional_day:012.8f}  .00000000  "
        f"00000-0  00000-0 0  0010"
    )

    # Line 2: Inclination, RAAN, eccentricity (no leading 0.),
    # Arg of perigee, Mean anomaly, Mean motion, rev number
    ecc_str = f"{int(e * 1e7):07d}"
    line2 = (
        f"2 {satnum:05d} {i_deg:8.4f} {raan_deg:8.4f} {ecc_str} "
        f"{argp_deg:8.4f} {ma_deg:8.4f} {n_rev_per_day:11.8f}00010"
    )

    # Pad/truncate to exactly 69 characters
    line1 = line1[:69].ljust(69)
    line2 = line2[:69].ljust(69)
    # Compute checksums
    line1 = _append_checksum(line1)
    line2 = _append_checksum(line2)
    return line1, line2


def _append_checksum(line: str) -> str:
    """Append modulo-10 checksum to a TLE line."""
    s = 0
    for ch in line[:68]:
        if ch.isdigit():
            s += int(ch)
        elif ch == "-":
            s += 1
    checksum = s % 10
    return line[:68] + str(checksum)
