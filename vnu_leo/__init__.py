"""VNU-LEO Satellite Constellation Trajectory Optimisation."""

__version__ = "0.1.0"

from vnu_leo.geometry import d_max_km, coverage_radius_km, latlon_to_ecef
from vnu_leo.grid import build_vietnam_grid
from vnu_leo.walker import build_walker_tles
from vnu_leo.optimizer import Optimizer
from vnu_leo.cli import main

__all__ = [
    "d_max_km",
    "coverage_radius_km",
    "latlon_to_ecef",
    "build_vietnam_grid",
    "build_walker_tles",
    "Optimizer",
    "main",
]
