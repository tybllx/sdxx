"""Calibrate ONLY Zero-Shot (H0) on AlgoDebug-Hard (test_hard.jsonl) to verify non-saturation (~35-55%)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(r"e:\sdxx")
sys.path.insert(0, str(ROOT / "src"))

from evoharness.benchmark import evaluate_harness_source, load_split
from evoharness.config import EvolutionConfig
from evoharness.llm_client import RawLLMClient
from evoharness.sandbox import SubprocessSandbox


def main() -> None:
    cfg = EvolutionConfig(max_workers=6)
    raw_client = RawLLMClient(
        base_url=cfg.base_url,
        api_key_env=cfg.api_key_env,
        model_env=cfg.model_env,
        fallback_model=cfg.fallback_model,
    )
    sandbox = SubprocessSandbox(tmp_root=cfg.sandbox_tmp_dir)
    tasks = load_split(cfg.benchmark_dir, "test_hard")
    h0_src = Path(cfg.initial_harness_path).read_text(encoding="utf-8")

    print(f"=== Calibrating H0_Naive_ZeroShot on test_hard ({len(tasks)} tasks) ===", flush=True)
    res = evaluate_harness_source(
        h0_src,
        tasks,
        raw_client,
        sandbox,
        cfg,
        module_name="cal_h0_hard",
        allow_thinking_override=False,
    )

    synth = [r for r in res["per_task"] if r["category"] == "hard_synth"]
    debug = [r for r in res["per_task"] if r["category"] == "hard_debug"]
    s_pass = sum(r["passed_hidden"] for r in synth)
    d_pass = sum(r["passed_hidden"] for r in debug)
    s_pub = sum(r["passed_public"] for r in synth)
    d_pub = sum(r["passed_public"] for r in debug)

    print(f"\nOverall H0: hidden={res['passed_hidden']}/{res['n_tasks']} ({res['hidden_pass_rate']:.1%}) | "
          f"public={res['passed_public']}/{res['n_tasks']} ({res['public_pass_rate']:.1%}) | "
          f"total_tokens={res['total_tokens']:,} | avg_tok={res['avg_tokens']:.0f}")
    print(f"  hard_synth: hidden={s_pass}/{len(synth)} ({s_pass/len(synth):.1%}), public={s_pub}/{len(synth)}")
    print(f"  hard_debug: hidden={d_pass}/{len(debug)} ({d_pass/len(debug):.1%}), public={d_pub}/{len(debug)}")
    print(f"  error_breakdown: {res['error_breakdown']}")
    print("\nPer-task breakdown:")
    for r in res["per_task"]:
        st = "PASS" if r["passed_hidden"] else f"FAIL({r['hidden_error_type']}, pub={'OK' if r['passed_public'] else r['public_error_type']})"
        print(f"  {r['task_id']} [{r['category']:10s}]: {st} | tok={r['total_tokens']}")

    out_path = ROOT / "runs" / "hard_h0_calibration.json"
    out_path.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved calibration to {out_path}")


if __name__ == "__main__":
    main()
