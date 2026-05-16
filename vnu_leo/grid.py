"""VNU-LEO — Vietnam ground-grid builder."""

import numpy as np
from vnu_leo.config import (
    VN_LAT_MIN_DEG,
    VN_LAT_MAX_DEG,
    VN_LON_MIN_DEG,
    VN_LON_MAX_DEG,
    GRID_RESOLUTION_DEG,
)
from vnu_leo.geometry import latlon_to_ecef


def build_vietnam_grid() -> tuple:
    """Build the Vietnam evaluation grid.

    Returns
    -------
    latlon : np.ndarray, shape (N, 2)
        (lat, lon) in degrees.
    ecef : np.ndarray, shape (N, 3)
        ECEF coordinates in km.
    """
    lats = np.arange(
        VN_LAT_MIN_DEG,
        VN_LAT_MAX_DEG + GRID_RESOLUTION_DEG / 2.0,
        GRID_RESOLUTION_DEG,
    )
    lons = np.arange(
        VN_LON_MIN_DEG,
        VN_LON_MAX_DEG + GRID_RESOLUTION_DEG / 2.0,
        GRID_RESOLUTION_DEG,
    )
    lon_grid, lat_grid = np.meshgrid(lons, lats)
    latlon = np.column_stack([lat_grid.ravel(), lon_grid.ravel()])

    ecef = latlon_to_ecef(latlon[:, 0], latlon[:, 1], alt_km=0.0)
    return latlon, ecef
