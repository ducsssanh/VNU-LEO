"""VNU-LEO — command-line interface.

Usage:
    python -m vnu_leo run [--output-dir DIR] [--cpus N]
"""

import argparse
import re
import sys
import time
from pathlib import Path

import numpy as np

from vnu_leo.grid import build_vietnam_grid
from vnu_leo.optimizer import Optimizer
from vnu_leo.walker import build_walker_tles
from vnu_leo.config import (
    OUTPUT_MATRIX_GRID_STRIDE,
    OUTPUT_MATRIX_TIME_STRIDE,
    VALIDATION_GRID_STRIDE,
    VALIDATION_TIME_STRIDE,
)
from vnu_leo.coverage import evaluate_walker_service
from vnu_leo.outputs import (
    write_constellation_config,
    write_coverage_matrix_sample,
    write_ephemeris,
    write_evaluation_summary,
    write_gateway_locations,
    write_gateway_visibility_sample,
    write_link_budget_matrix_sample,
    write_orbital_elements,
    write_parameters,
    write_sns3_config_values,
    write_tles,
)
from vnu_leo.fitness import FitnessEvaluator


def _next_numbered_run_dir(base_dir: Path, prefix: str = "run") -> Path:
    """Create and return the next numbered run directory under ``base_dir``."""
    base_dir.mkdir(parents=True, exist_ok=True)
    pattern = re.compile(rf"^{re.escape(prefix)}_(\d+)$")
    highest = 0
    for child in base_dir.iterdir():
        if not child.is_dir():
            continue
        match = pattern.match(child.name)
        if match:
            highest = max(highest, int(match.group(1)))

    number = highest + 1
    while True:
        run_dir = base_dir / f"{prefix}_{number:03d}"
        try:
            run_dir.mkdir()
            return run_dir
        except FileExistsError:
            number += 1


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="vnu_leo",
        description="VNU-LEO Satellite Constellation Trajectory Optimisation",
    )
    sub = parser.add_subparsers(dest="command")

    run_parser = sub.add_parser("run", help="Run the GA optimisation")
    run_parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("outputs"),
        help="Root directory for numbered run artefacts (default: outputs/)",
    )
    run_parser.add_argument(
        "--flat-output",
        action="store_true",
        help="Write directly into --output-dir instead of outputs/run_XXX",
    )
    run_parser.add_argument(
        "--cpus",
        type=int,
        default=None,
        help="Number of CPU cores for Ray parallelism (default: auto)",
    )
    run_parser.add_argument(
        "--max-gen",
        type=int,
        default=None,
        help="Override GA_MAX_GEN from config",
    )
    run_parser.add_argument(
        "--pop-size",
        type=int,
        default=None,
        help="Override GA_POP_SIZE from config",
    )
    run_parser.add_argument(
        "--quick",
        action="store_true",
        help="Quick smoke-test: tiny population & generations",
    )
    run_parser.add_argument(
        "--no-gateway",
        action="store_true",
        help="Disable UT-SAT-GW service-path constraint",
    )
    run_parser.add_argument(
        "--validation-time-stride",
        type=int,
        default=VALIDATION_TIME_STRIDE,
        help="Final validation time stride in units of TIME_STEP_S",
    )
    run_parser.add_argument(
        "--validation-grid-stride",
        type=int,
        default=VALIDATION_GRID_STRIDE,
        help="Final validation grid stride",
    )
    run_parser.add_argument(
        "--full-validation",
        action="store_true",
        help="Validate final candidate at every configured 10 s epoch",
    )
    run_parser.add_argument(
        "--skip-ephemeris",
        action="store_true",
        help="Skip full Skyfield ephemeris CSV export",
    )
    run_parser.add_argument(
        "--skip-matrices",
        action="store_true",
        help="Skip sampled coverage/link-budget/gateway matrix CSV exports",
    )

    return parser


def cmd_run(args: argparse.Namespace) -> int:
    """Execute the optimisation pipeline."""
    print("[VNU-LEO] Building Vietnam ground grid …")
    latlon, grid_ecef = build_vietnam_grid()
    print(f"  Grid points: {len(grid_ecef):,}")

    use_gateway_constraint = not args.no_gateway
    evaluator = FitnessEvaluator(
        grid_ecef,
        use_gateway_constraint=use_gateway_constraint,
    )

    if args.quick:
        # Quick smoke-test: evaluate a single feasible vector and write
        # artefacts.  This avoids the GA overhead while still exercising
        # the full propagation → coverage → output pipeline.
        print("[VNU-LEO] Quick mode: evaluating a single reference vector …")
        x = np.array([72.0, 6.0, 1.0, 1200.0, 53.0])
        t0 = time.time()
        f = evaluator(x)
        dt = time.time() - t0
        print(f"  Fitness = {f} (evaluated in {dt:.1f} s)")
        result = {
            "best_x": x.tolist(),
            "best_f": f,
            "history": [f],
            "n_generations": 0,
            "runtime_s": dt,
            "converged": False,
        }
    else:
        pop_size = args.pop_size or None
        max_gen = args.max_gen or None

        from vnu_leo.config import GA_POP_SIZE, GA_MAX_GEN

        if pop_size is None:
            pop_size = GA_POP_SIZE
        if max_gen is None:
            max_gen = GA_MAX_GEN

        print(f"[VNU-LEO] Initialising GA (pop={pop_size}, max_gen={max_gen}) …")
        opt = Optimizer(
            fitness_evaluator=evaluator,
            pop_size=pop_size,
            max_gen=max_gen,
        )
        result = opt.run()

        print(f"[VNU-LEO] Optimisation finished in {result['runtime_s']:.1f} s")
        print(f"  Generations: {result['n_generations']}")
        print(f"  Best fitness (min T): {result['best_f']}")
        x = result["best_x"]
        print(
            f"  Best vector: T={int(round(x[0]))}, P={int(round(x[1]))}, "
            f"F={int(round(x[2]))}, h={x[3]:.1f} km, i={x[4]:.1f}°"
        )

        from vnu_leo.config import LARGE_PENALTY

        if result["best_f"] >= LARGE_PENALTY:
            print(
                "\n[VNU-LEO] WARNING: Optimisation could not find any mathematically feasible constellation."
            )
            print(
                "          Evaluated candidates violated Walker, coverage, gateway, delay, SINR, capacity, or outage constraints."
            )
            print("          Please increase `--pop-size` and `--max-gen`.")
            return 1

    # Normalise/rewrite the raw optimiser vector into the repaired V3 vector.
    T, P, F, h_km, i_deg = evaluator.normalize_candidate(np.asarray(x, dtype=float))
    result["best_x"] = [T, P, F, h_km, i_deg]

    validation_time_stride = 1 if args.full_validation else args.validation_time_stride
    validation_grid_stride = 1 if args.full_validation else args.validation_grid_stride
    print(
        "[VNU-LEO] Validating final candidate "
        f"(time_stride={validation_time_stride}, grid_stride={validation_grid_stride}) …"
    )
    t0 = time.time()
    validation = evaluate_walker_service(
        T,
        P,
        F,
        h_km,
        i_deg,
        grid_ecef,
        time_stride=validation_time_stride,
        grid_stride=validation_grid_stride,
        chunk_epochs=1,
        use_gateway_constraint=use_gateway_constraint,
    )
    validation_dt = time.time() - t0
    result["validation_metrics"] = validation.to_dict()
    print(
        "  Validation: "
        f"pass={validation.pass_constraints}, "
        f"availability={validation.availability_fraction:.6f}, "
        f"max_outage={validation.max_outage_seconds:.1f}s, "
        f"max_delay={validation.max_delay_ms:.2f}ms "
        f"({validation_dt:.1f}s)"
    )

    print("[VNU-LEO] Building final TLEs …")
    satellites = build_walker_tles(T, P, F, h_km, i_deg)

    if args.flat_output:
        out_dir = args.output_dir
        out_dir.mkdir(parents=True, exist_ok=True)
    else:
        out_dir = _next_numbered_run_dir(args.output_dir)
    print(f"[VNU-LEO] Run output directory: {out_dir.resolve()}")

    write_parameters(result, out_dir)
    write_constellation_config(T, P, F, h_km, i_deg, out_dir)
    write_orbital_elements(T, P, F, h_km, i_deg, out_dir)
    write_sns3_config_values(out_dir)
    write_evaluation_summary(validation, out_dir)
    write_gateway_locations(out_dir)
    write_tles(satellites, out_dir)
    if not args.skip_ephemeris:
        write_ephemeris(satellites, out_dir)
    if not args.skip_matrices:
        write_coverage_matrix_sample(
            T,
            P,
            F,
            h_km,
            i_deg,
            latlon,
            grid_ecef,
            out_dir,
            time_stride=OUTPUT_MATRIX_TIME_STRIDE,
            grid_stride=OUTPUT_MATRIX_GRID_STRIDE,
        )
        write_link_budget_matrix_sample(
            T,
            P,
            F,
            h_km,
            i_deg,
            latlon,
            grid_ecef,
            out_dir,
            time_stride=OUTPUT_MATRIX_TIME_STRIDE,
            grid_stride=OUTPUT_MATRIX_GRID_STRIDE,
        )
        write_gateway_visibility_sample(
            T,
            P,
            F,
            h_km,
            i_deg,
            out_dir,
            time_stride=OUTPUT_MATRIX_TIME_STRIDE,
        )

    print(f"[VNU-LEO] Outputs written to {out_dir.resolve()}")
    return 0


def main(argv: list = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command == "run":
        return cmd_run(args)
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
