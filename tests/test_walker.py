"""Tests for vnu_leo.walker."""

import pytest
import math
from vnu_leo.walker import build_walker_tles


def test_walker_66_6_1_iridium_like():
    """Build a 66:6:1 constellation and verify counts & spacing."""
    sats = build_walker_tles(T=66, P=6, F=1, h_km=780.0, i_deg=86.4)
    assert len(sats) == 66
    # Verify RAANs are spaced by 60°
    raans = []
    for sat in sats:
        # SGP4 mean elements: Ω stored in model.nodeo (radians)
        raans.append(math.degrees(sat.model.nodeo))
    # First 11 satellites should share the first RAAN, next 11 the next, etc.
    for p in range(6):
        plane_raans = raans[p * 11:(p + 1) * 11]
        expected = (p * 60.0) % 360.0
        for r in plane_raans:
            assert r == pytest.approx(expected, abs=0.1)


def test_walker_invalid_t_mod_p():
    """T not divisible by P must raise."""
    with pytest.raises(ValueError, match="not divisible"):
        build_walker_tles(T=7, P=3, F=1, h_km=550.0, i_deg=30.0)


def test_walker_invalid_f_bounds():
    """F outside [0, P-1] must raise."""
    with pytest.raises(ValueError, match="F="):
        build_walker_tles(T=6, P=3, F=3, h_km=550.0, i_deg=30.0)


def test_walker_propagates():
    """Built TLEs must be accepted by Skyfield and propagate without error."""
    sats = build_walker_tles(T=4, P=2, F=1, h_km=550.0, i_deg=30.0)
    from skyfield.api import load
    ts = load.timescale()
    t = ts.utc(2026, 1, 1, 0, 0, 0)
    for sat in sats:
        geo = sat.at(t)
        assert geo.position.km is not None
