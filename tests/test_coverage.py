"""Tests for vnu_leo.coverage."""

import numpy as np
import pytest
from vnu_leo.walker import build_walker_tles
from vnu_leo.coverage import is_continuous_coverage
from vnu_leo.geometry import latlon_to_ecef


def test_single_satellite_cannot_cover_all():
    """A single LEO satellite cannot cover all of Vietnam continuously."""
    sats = build_walker_tles(T=1, P=1, F=0, h_km=550.0, i_deg=30.0)
    # Build a tiny 3-point grid inside Vietnam for speed
    lats = np.array([10.0, 15.0, 20.0])
    lons = np.array([105.0, 106.0, 107.0])
    grid = latlon_to_ecef(lats, lons)
    covered = is_continuous_coverage(sats, 550.0, 25.0, grid)
    assert covered is False


def test_dense_constellation_covers_tiny_grid():
    """A dense constellation should cover a tiny test grid."""
    # Use many satellites so coverage is almost certain
    sats = build_walker_tles(T=72, P=6, F=1, h_km=1200.0, i_deg=53.0)
    lats = np.array([15.0])
    lons = np.array([105.0])
    grid = latlon_to_ecef(lats, lons)
    covered = is_continuous_coverage(sats, 1200.0, 10.0, grid)
    assert covered is True
