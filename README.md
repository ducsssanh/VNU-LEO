# VNU-LEO Trajectory Optimisation

Python computing programme for minimising the number of satellites in a
Walker-Delta LEO constellation while guaranteeing QoS-aware communication
coverage over Vietnam and exporting data that can be fed into SNS-3/ns-3 style
validation workflows.

## Quick start

```bash
source .venv/bin/activate

# Run the optimisation
python -m vnu_leo run --output-dir outputs

# Quick smoke-test
python -m vnu_leo run --quick --skip-ephemeris
```

Each run writes into a numbered folder under the output root, for example
`outputs/run_001`, `outputs/run_002`, and so on. Use `--flat-output` only when
you deliberately want to write directly into `--output-dir`.

## Problem formulation

- **Decision vector**: `X = [T, P, F, h, i]`
  - `T` — total satellites
  - `P` — orbital planes
  - `F` — relative spacing factor
  - `h` — altitude [km]
  - `i` — inclination [°]
- **Objective**: minimise `T`
- **Constraints**:
  1. Walker integrity (`T mod P = 0`, `0 ≤ F < P`)
  2. Continuous service coverage over Vietnam
  3. Elevation ≥ 10 deg, antenna gain ≥ 48 dB, SINR ≥ 10 dB
  4. Forward/return capacity thresholds from the SNS-3 evaluator constants
  5. Optional UT-SAT-GW service path and outage/handover checks
    
## Architecture

| Module | Responsibility |
|---|---|
| `config.py` | All fixed engineering constants |
| `geometry.py` | `d_max`, coverage radius, ECEF conversions |
| `link_budget.py` | SNS-3-style FSPL, received power, SINR and capacity |
| `walker.py` | Walker-Delta TLE generator |
| `grid.py` | Vietnam 0.25 degree ground grid |
| `propagator.py` | Fast NumPy Walker propagator plus Skyfield/SGP4 wrapper |
| `coverage.py` | Vectorised elevation, QoS, gateway and outage evaluator |
| `prescreen.py` | Cheap algebraic constraints |
| `fitness.py` | Full fitness function |
| `optimizer.py` | PyGMO GA driver |
| `outputs.py` | JSON/CSV/TLE/ephemeris/SNS-3 helper exports |

## Tests

```bash
pytest tests/ -q
pytest tests/ -q --runslow        # include slow integration tests
```

## Notes on PyGMO

PyGMO often requires a C++ toolchain and is easiest installed via conda:

```bash
conda install -c conda-forge pygmo
```

If conda is unavailable, the programme will still import but the optimiser
will raise a clear error at runtime.

## Outputs

After a successful run the latest numbered directory contains:

- `parameters.json` — best decision vector, validation metrics, fitness history, runtime
- `constellation_config.json` — Walker constellation config
- `orbital_elements.json` — RAAN/mean anomaly per satellite
- `sns3_config_values.json` — fixed thresholds, frequencies and bandwidths
- `qos_pass_fail.json` — analytical coverage/QoS validation summary
- `tle.txt` — two/three-line TLE records for each satellite
- `ephemeris_vnu_leo.csv` — lat/lon/alt/velocity for every satellite at every epoch
- sampled `coverage_matrix.csv`, `link_budget_matrix.csv`, `gateway_visibility.csv`
