"""CLI runner for EvoHarness main RSI evolution and ablation variants."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(r"e:\sdxx")
sys.path.insert(0, str(ROOT / "src"))

from evoharness.config import EvolutionConfig
from evoharness.loop import run_evolution_loop


def main() -> None:
    parser = argparse.ArgumentParser(description="Run EvoHarness RSI evolution.")
    parser.add_argument(
        "--variant",
        choices=["full", "no_archive", "no_trace", "no_penalty"],
        default="full",
        help="Experiment variant to run.",
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--generations", type=int, default=6)
    parser.add_argument("--candidates", type=int, default=2)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--lambda-tokens", type=float, default=0.05)
    parser.add_argument("--run-name", type=str, default="")
    args = parser.parse_args()

    run_name = args.run_name or f"{args.variant}_seed{args.seed}"
    cfg = EvolutionConfig(
        run_name=run_name,
        seed=args.seed,
        generations=args.generations,
        candidates_per_gen=args.candidates,
        max_workers=args.workers,
        lambda_tokens=args.lambda_tokens,
        use_archive=(args.variant != "no_archive"),
        use_trace_diagnosis=(args.variant != "no_trace"),
        use_cost_penalty=(args.variant != "no_penalty"),
    )
    run_evolution_loop(cfg)


if __name__ == "__main__":
    main()
