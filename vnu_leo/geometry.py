"""VNU-LEO — geometric utilities.

All functions are vectorised over NumPy arrays where possible.
"""

import numpy as np
from vnu_leo.config import R_E_KM


def latlon_to_ecef(lat_deg: np.ndarray, lon_deg: np.ndarray, alt_km: float = 0.0) -> np.ndarray:
    """Convert geodetic lat/lon (degrees) to ECEF Cartesian (km).

    Parameters
    ----------
    lat_deg, lon_deg : np.ndarray, shape (N,)
    alt_km : float, optional
        Altitude above ellipsoid (km).  Default 0 (surface).

    Returns
    -------
    np.ndarray, shape (N, 3)
        ECEF [x, y, z] in km.
    """
    lat = np.deg2rad(lat_deg)
    lon = np.deg2rad(lon_deg)
    r = R_E_KM + alt_km
    x = r * np.cos(lat) * np.cos(lon)
    y = r * np.cos(lat) * np.sin(lon)
    z = r * np.sin(lat)
    return np.column_stack([x, y, z])


def ecef_distance(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Pairwise Euclidean distance between two sets of ECEF points.

    Parameters
    ----------
    a : np.ndarray, shape (M, 3)
    b : np.ndarray, shape (N, 3)

    Returns
    -------
    np.ndarray, shape (M, N)
    """
    diff = a[:, np.newaxis, :] - b[np.newaxis, :, :]   # (M, N, 3)
    return np.linalg.norm(diff, axis=2)


def d_max_km(h_km: float, eps_min_deg: float) -> float:
    """Maximum slant range for a satellite at altitude h_km with min elevation eps_min_deg.

    Uses the exact formula from the specification:
        d_max = R_E * [ sqrt( ((R_E+h)/R_E)^2 - cos²(eps_min) ) - sin(eps_min) ]
    """
    r = (R_E_KM + h_km) / R_E_KM
    eps = np.deg2rad(eps_min_deg)
    return R_E_KM * (np.sqrt(r * r - np.cos(eps) ** 2) - np.sin(eps))


def earth_central_half_angle_rad(h_km: float, eps_min_deg: float) -> float:
    """Earth-central half-angle (radians) of the coverage cap.

    For satellite radius r = R_E + h and minimum elevation eps:
        rho = arccos((R_E / r) * cos(eps)) - eps
    """
    eps = np.deg2rad(eps_min_deg)
    return np.arccos((R_E_KM / (R_E_KM + h_km)) * np.cos(eps)) - eps


def coverage_radius_km(h_km: float, eps_min_deg: float) -> float:
    """Geodesic radius (km) on Earth's surface of the coverage circle.

    This is simply  R_E * rho  where rho is the central half-angle.
    """
    return R_E_KM * earth_central_half_angle_rad(h_km, eps_min_deg)
