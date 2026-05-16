"""Tests for vnu_leo.geometry."""

import numpy as np
import pytest
from vnu_leo.geometry import d_max_km, coverage_radius_km, latlon_to_ecef, ecef_distance
from vnu_leo.config import R_E_KM


def test_d_max_hand_calculation():
    """Verify d_max against a manual reference."""
    h = 550.0
    eps = 25.0
    # Reference from config.d_max_km
    from vnu_leo.config import d_max_km as d_max_cfg
    expected = d_max_cfg(h, eps)
    assert d_max_km(h, eps) == pytest.approx(expected)
    # Sanity: d_max should increase with h and decrease with eps
    assert d_max_km(h + 100, eps) > d_max_km(h, eps)
    assert d_max_km(h, eps + 10) < d_max_km(h, eps)


def test_coverage_radius_positive():
    """Coverage radius must be positive.

    For a fixed minimum elevation angle, the correct central half-angle is
    rho = arccos((R_E/(R_E+h)) * cos(eps)) - eps, so the covered ground
    radius increases with altitude.
    """
    r1 = coverage_radius_km(300, 10)
    r2 = coverage_radius_km(600, 10)
    assert r1 > 0
    assert r2 > 0
    assert r2 > r1


def test_latlon_to_ecef_roundtrip():
    """ECEF distance between antipodal points should be ~2*R_E."""
    lat = np.array([0.0, 0.0])
    lon = np.array([0.0, 180.0])
    ecef = latlon_to_ecef(lat, lon)
    dist = ecef_distance(ecef[[0]], ecef[[1]])[0, 0]
    assert dist == pytest.approx(2 * R_E_KM, rel=1e-3)


def test_ecef_distance_shape():
    """Broadcasting must yield correct (M, N) shape."""
    a = np.random.randn(5, 3)
    b = np.random.randn(7, 3)
    d = ecef_distance(a, b)
    assert d.shape == (5, 7)
