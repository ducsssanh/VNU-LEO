"""VNU-LEO — analytical SNS-3-style link-budget evaluation."""

import numpy as np
from dataclasses import dataclass
from vnu_leo.config import (
    DEFAULT_PHY_BY_LINK,
    MIN_ACCEPTABLE_ANTENNA_GAIN_DB,
    SINR_DETECTION_THRESHOLD_DB,
    F_CARRIER_GHZ,
    B_HZ,
    EIRP_DBW,
    G_R_DBI,
    T_SYS_K,
    L_MISC_DB,
    C_REQ_MBPS,
)


K_BOLTZMANN = 1.380649e-23


@dataclass(frozen=True)
class LinkBudgetResult:
    """Vectorised link-budget result."""

    fspl_db: np.ndarray
    rx_power_dbw: np.ndarray
    noise_dbw: np.ndarray
    sinr_db: np.ndarray
    capacity_bps: np.ndarray
    pass_fail: np.ndarray
    antenna_gain_db: float


def free_space_loss_db(d_km: np.ndarray, frequency_hz: float) -> np.ndarray:
    """Free-space path loss in dB.

    Formula:
        FSPL_dB = 20 log10(d_km) + 20 log10(f_MHz) + 32.44
    """
    distance = np.maximum(np.asarray(d_km, dtype=np.float64), 1e-9)
    frequency_mhz = frequency_hz / 1e6
    return 20.0 * np.log10(distance) + 20.0 * np.log10(frequency_mhz) + 32.44


def _free_space_loss_db(d_km: np.ndarray, f_ghz: float) -> np.ndarray:
    """Legacy free-space path loss helper at distance d_km and f_ghz."""
    return free_space_loss_db(np.asarray(d_km), f_ghz * 1e9)


def dbw_to_w(dbw: np.ndarray) -> np.ndarray:
    return 10.0 ** (np.asarray(dbw, dtype=np.float64) / 10.0)


def w_to_dbw(watts: np.ndarray) -> np.ndarray:
    return 10.0 * np.log10(np.maximum(np.asarray(watts, dtype=np.float64), 1e-300))


def noise_power_dbw(noise_temperature_k: float, bandwidth_hz: float) -> float:
    """Thermal noise power in dBW."""
    return float(10.0 * np.log10(K_BOLTZMANN * noise_temperature_k * bandwidth_hz))


def evaluate_link_budget(
    d_km: np.ndarray,
    link_type: str,
    min_capacity_mbps: float,
    phy_by_link: dict | None = None,
    sinr_threshold_db: float = SINR_DETECTION_THRESHOLD_DB,
    min_antenna_gain_db: float = MIN_ACCEPTABLE_ANTENNA_GAIN_DB,
) -> LinkBudgetResult:
    """Evaluate one vectorised link type.

    ``link_type`` must be one of ``GW_TO_SAT``, ``SAT_TO_UT``,
    ``UT_TO_SAT`` or ``SAT_TO_GW``.
    """
    phy = (phy_by_link or DEFAULT_PHY_BY_LINK)[link_type]
    fspl = free_space_loss_db(d_km, phy["frequency_hz"])
    eirp_dbw = (
        phy["tx_power_dbw"]
        + phy["tx_gain_db"]
        - phy.get("tx_losses_db", 0.0)
    )
    rx_power_dbw = (
        eirp_dbw
        - fspl
        + phy["rx_gain_db"]
        - phy.get("rx_losses_db", 0.0)
        - phy.get("misc_losses_db", 0.0)
    )
    noise_dbw = noise_power_dbw(phy["noise_temperature_k"], phy["bandwidth_hz"])
    interference_dbw = phy.get("interference_dbw", -300.0)
    sinr_linear = dbw_to_w(rx_power_dbw) / (
        dbw_to_w(noise_dbw) + dbw_to_w(interference_dbw)
    )
    sinr_db = w_to_dbw(sinr_linear)
    capacity_bps = phy["bandwidth_hz"] * np.log2(1.0 + sinr_linear)
    capacity_ok = capacity_bps >= min_capacity_mbps * 1e6
    sinr_ok = sinr_db >= sinr_threshold_db
    antenna_gain_db = float(phy.get("antenna_gain_db", min_antenna_gain_db))
    gain_ok = antenna_gain_db >= min_antenna_gain_db
    pass_fail = sinr_ok & capacity_ok & gain_ok
    return LinkBudgetResult(
        fspl_db=fspl,
        rx_power_dbw=rx_power_dbw,
        noise_dbw=np.full_like(fspl, noise_dbw, dtype=np.float64),
        sinr_db=sinr_db,
        capacity_bps=capacity_bps,
        pass_fail=pass_fail,
        antenna_gain_db=antenna_gain_db,
    )


def link_budget_pass_vec(
    d_km: np.ndarray,
    link_type: str,
    min_capacity_mbps: float,
    phy_by_link: dict | None = None,
) -> np.ndarray:
    """Return only pass/fail for a vectorised link-budget calculation."""
    return evaluate_link_budget(
        d_km,
        link_type=link_type,
        min_capacity_mbps=min_capacity_mbps,
        phy_by_link=phy_by_link,
    ).pass_fail


def shannon_capacity_mbps(d_km: float) -> float:
    """Shannon capacity (Mbps) at slant range d_km.

    Parameters
    ----------
    d_km : float
        Slant range in kilometres.

    Returns
    -------
    float
        Capacity in Mbps.
    """
    fspl = _free_space_loss_db(d_km, F_CARRIER_GHZ)
    snr_db = EIRP_DBW + G_R_DBI - fspl - L_MISC_DB - noise_power_dbw(T_SYS_K, B_HZ)
    snr_lin = 10.0 ** (snr_db / 10.0)
    capacity_bps = B_HZ * np.log2(1.0 + snr_lin)
    return capacity_bps / 1e6


def link_budget_satisfied(d_km: float) -> bool:
    """Return True if Shannon capacity at d_km meets C_REQ_MBPS."""
    return bool(shannon_capacity_mbps(d_km) >= C_REQ_MBPS)


def link_budget_satisfied_vec(d_km: np.ndarray) -> np.ndarray:
    """Vectorised version of link_budget_satisfied."""
    fspl = _free_space_loss_db(d_km, F_CARRIER_GHZ)
    snr_db = EIRP_DBW + G_R_DBI - fspl - L_MISC_DB - noise_power_dbw(T_SYS_K, B_HZ)
    snr_lin = 10.0 ** (snr_db / 10.0)
    capacity_mbps = (B_HZ * np.log2(1.0 + snr_lin)) / 1e6
    return capacity_mbps >= C_REQ_MBPS
