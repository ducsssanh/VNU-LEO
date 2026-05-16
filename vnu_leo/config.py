"""VNU-LEO Trajectory Optimisation — fixed engineering constants.

All parameters are defined here as a single source of truth.  Changing a
value in this file affects the entire optimisation pipeline.
"""

import numpy as np
from datetime import datetime, timezone

# ---------------------------------------------------------------------------
# Earth & physics
# ---------------------------------------------------------------------------
R_E_KM: float = 6371.0                 # mean Earth radius  [km]
C_KMS: float = 299_792.458           # speed of light     [km/s]
MU_E_KM3S2: float = 398600.4418      # Earth grav. param. [km^3 / s^2]

# ---------------------------------------------------------------------------
# Orbit / Walker-Delta fixed parameters
# ---------------------------------------------------------------------------
EPOCH_UTC: datetime = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
ECCENTRICITY: float = 0.0
ARGUMENT_OF_PERIGEE_DEG: float = 0.0
RAAN_REF_DEG: float = 0.0
MEAN_ANOMALY_REF_DEG: float = 0.0

# ---------------------------------------------------------------------------
# Simulation & coverage
# ---------------------------------------------------------------------------
SIM_DURATION_S: int = 86_400         # 24 h
TIME_STEP_S: int = 10                # dt = 10 s
NUM_EPOCHS: int = SIM_DURATION_S // TIME_STEP_S + 1   # 8641

# ---------------------------------------------------------------------------
# Vietnam bounding box and V3 0.25 degree grid (lat/lon)
# ---------------------------------------------------------------------------
VN_LAT_MIN_DEG: float = 8.4
VN_LAT_MAX_DEG: float = 23.4
VN_LON_MIN_DEG: float = 102.1
VN_LON_MAX_DEG: float = 109.5
GRID_RESOLUTION_KM: float = 10.0
GRID_RESOLUTION_DEG: float = 0.25

# ---------------------------------------------------------------------------
# QoS / SNS-3 evaluator parameters (fixed, not decision variables)
# ---------------------------------------------------------------------------
MIN_ELEVATION_DEG_FOR_UT: float = 10.0
MIN_ELEVATION_DEG_FOR_GW: float = 10.0
MIN_ACCEPTABLE_ANTENNA_GAIN_DB: float = 48.0
SINR_DETECTION_THRESHOLD_DB: float = 10.0
NUMBER_CLOSEST_SATS: int = 2

DELAY_MAX_MS_ONE_WAY: float = 50.0
PROCESSING_MARGIN_MS: float = 2.0
QUEUEING_MARGIN_MS: float = 3.0
R_FWD_MIN_MBPS: float = 50.0
R_RTN_MIN_MBPS: float = 10.0
MAX_OUTAGE_SECONDS: int = 10
USE_GATEWAY_CONSTRAINT: bool = True
USE_HANDOVER_CONSTRAINT: bool = True

# Backwards-compatible names used by older tests/helpers.
TAU_REQ_MS: float = DELAY_MAX_MS_ONE_WAY
C_REQ_MBPS: float = R_FWD_MIN_MBPS
EPS_MIN_DEG_LOW: float = MIN_ELEVATION_DEG_FOR_UT
EPS_MIN_DEG_HIGH: float = MIN_ELEVATION_DEG_FOR_UT

# ---------------------------------------------------------------------------
# SNS-3-like PHY defaults used by the analytical link-budget evaluator.
# These are fixed evaluator parameters; the optimiser only changes
# (T, P, F, h, i).
# ---------------------------------------------------------------------------
FWD_FEEDER_HZ: float = 27.5e9
FWD_USER_HZ: float = 19.7e9
RTN_USER_HZ: float = 29.5e9
RTN_FEEDER_HZ: float = 17.7e9

B_FWD_FEEDER_HZ: float = 2.0e9
B_FWD_USER_HZ: float = 0.5e9
B_RTN_USER_HZ: float = 0.5e9
B_RTN_FEEDER_HZ: float = 2.0e9

DEFAULT_PHY_BY_LINK = {
    "GW_TO_SAT": {
        "frequency_hz": FWD_FEEDER_HZ,
        "bandwidth_hz": B_FWD_FEEDER_HZ,
        "tx_power_dbw": 16.0,
        "tx_gain_db": 56.0,
        "rx_gain_db": 52.0,
        "tx_losses_db": 2.0,
        "rx_losses_db": 2.0,
        "misc_losses_db": 2.0,
        "noise_temperature_k": 290.0,
        "interference_dbw": -150.0,
        "antenna_gain_db": 56.0,
    },
    "SAT_TO_UT": {
        "frequency_hz": FWD_USER_HZ,
        "bandwidth_hz": B_FWD_USER_HZ,
        "tx_power_dbw": 8.0,
        "tx_gain_db": 50.0,
        "rx_gain_db": 48.0,
        "tx_losses_db": 2.0,
        "rx_losses_db": 2.0,
        "misc_losses_db": 2.0,
        "noise_temperature_k": 290.0,
        "interference_dbw": -145.0,
        "antenna_gain_db": 50.0,
    },
    "UT_TO_SAT": {
        "frequency_hz": RTN_USER_HZ,
        "bandwidth_hz": B_RTN_USER_HZ,
        "tx_power_dbw": 6.0,
        "tx_gain_db": 48.0,
        "rx_gain_db": 50.0,
        "tx_losses_db": 2.0,
        "rx_losses_db": 2.0,
        "misc_losses_db": 2.0,
        "noise_temperature_k": 290.0,
        "interference_dbw": -145.0,
        "antenna_gain_db": 48.0,
    },
    "SAT_TO_GW": {
        "frequency_hz": RTN_FEEDER_HZ,
        "bandwidth_hz": B_RTN_FEEDER_HZ,
        "tx_power_dbw": 16.0,
        "tx_gain_db": 52.0,
        "rx_gain_db": 56.0,
        "tx_losses_db": 2.0,
        "rx_losses_db": 2.0,
        "misc_losses_db": 2.0,
        "noise_temperature_k": 290.0,
        "interference_dbw": -150.0,
        "antenna_gain_db": 56.0,
    },
}

# Legacy Ku-band defaults kept for public helper functions.
F_CARRIER_GHZ: float = 12.0
B_HZ: float = 250e6
EIRP_DBW: float = 40.0
G_R_DBI: float = 33.0
T_SYS_K: float = 290.0
L_MISC_DB: float = 3.0

# GatewaySet fixed for the phase-3 service-path check.
DEFAULT_GATEWAYS = (
    {"gateway_id": "GW-HN-001", "name": "Hanoi", "lat_deg": 21.0278, "lon_deg": 105.8342},
    {"gateway_id": "GW-DN-001", "name": "DaNang", "lat_deg": 16.0544, "lon_deg": 108.2022},
    {"gateway_id": "GW-HCM-001", "name": "HoChiMinh", "lat_deg": 10.8231, "lon_deg": 106.6297},
)

# ---------------------------------------------------------------------------
# Decision-vector bounds
# ---------------------------------------------------------------------------
H_KM_LOW: float = 400.0
H_KM_HIGH: float = 1200.0
I_DEG_LOW: float = 30.0
I_DEG_HIGH: float = 70.0
T_MIN: int = 12
T_MAX: int = 240
P_MIN: int = 1
P_MAX: int = 24

H_KM_SEARCH_STEP: float = 10.0
I_DEG_SEARCH_STEP: float = 1.0

# ---------------------------------------------------------------------------
# Genetic Algorithm settings
# ---------------------------------------------------------------------------
GA_POP_SIZE: int = 40
GA_MAX_GEN: int = 80
GA_STAGNATION_GENS: int = 20
GA_WALL_CLOCK_S: int = 1800          # 30 min default on a personal machine
GA_SEED: int = 42

# Search evaluator profile. The final candidate is validated at full
# resolution by the CLI before outputs are written.
SEARCH_TIME_STRIDE: int = 120        # 20 min during GA/search
SEARCH_GRID_STRIDE: int = 4
FULL_TIME_STRIDE: int = 1
FULL_GRID_STRIDE: int = 1
VALIDATION_TIME_STRIDE: int = 6      # 60 s high-resolution final check
VALIDATION_GRID_STRIDE: int = 1
OUTPUT_MATRIX_TIME_STRIDE: int = 60  # 10 min sampled CSVs by default
OUTPUT_MATRIX_GRID_STRIDE: int = 20

# ---------------------------------------------------------------------------
# Penalty coefficient for infeasible candidates
# ---------------------------------------------------------------------------
LARGE_PENALTY: float = 1e6


def d_max_km(h_km: float, eps_min_deg: float) -> float:
    """Max slant range for a satellite at altitude h_km with min elevation eps_min_deg.

    Equation (3) from the specification:
        d_max = R_E · [ sqrt( ((R_E+h)/R_E)^2 - cos²(eps_min) ) - sin(eps_min) ]
    """
    r = (R_E_KM + h_km) / R_E_KM
    eps = np.deg2rad(eps_min_deg)
    return R_E_KM * (np.sqrt(r * r - np.cos(eps) ** 2) - np.sin(eps))


def earth_central_half_angle_rad(h_km: float, eps_min_deg: float) -> float:
    """Return the Earth-central half-angle (radians) of the coverage cap.

    For satellite radius r = R_E + h and minimum elevation eps:
        rho = arccos((R_E / r) * cos(eps)) - eps
    """
    eps = np.deg2rad(eps_min_deg)
    return np.arccos((R_E_KM / (R_E_KM + h_km)) * np.cos(eps)) - eps
