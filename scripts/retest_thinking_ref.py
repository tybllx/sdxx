"""Re-evaluate ONLY Ref_Thinking_ZeroShot fairly with max_tokens=8192 and update final_test_evaluation.json."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(r"e:\sdxx")
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from evoharness.baselines import solve_thinking_zeroshot
from evoharness.benchmark import evaluate_harness_source, load_split
from evoharness.config import EvolutionConfig
from evoharness.llm_client import RawLLMClient
from evoharness.sandbox import SubprocessSandbox
from evaluate_final import exact_mcnemar_p, paired_bootstrap_ci


def main() -> None:
    report_path = ROOT / "runs" / "final_test_evaluation.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))

    cfg = EvolutionConfig(max_workers=6)
    raw_client = RawLLMClient(
        base_url=cfg.base_url,
        api_key_env=cfg.api_key_env,
        model_env=cfg.model_env,
        fallback_model=cfg.fallback_model,
    )
    sandbox = SubprocessSandbox(tmp_root=cfg.sandbox_tmp_dir)
    test_id = load_split(cfg.benchmark_dir, "test_id")
    test_ood = load_split(cfg.benchmark_dir, "test_ood")

    print("=== Re-evaluating Ref_Thinking_ZeroShot (thinking=enabled, effort=low, max_tokens=8192) ===", flush=True)
    res_id = evaluate_harness_source(
        "",
        test_id,
        raw_client,
        sandbox,
        cfg,
        module_name="Ref_Thinking_ZeroShot",
        allow_thinking_override=True,
        reasoning_effort_override="low",
        solve_fn_override=solve_thinking_zeroshot,
    )
    res_ood = evaluate_harness_source(
        "",
        test_ood,
        raw_client,
        sandbox,
        cfg,
        module_name="Ref_Thinking_ZeroShot",
        allow_thinking_override=True,
        reasoning_effort_override="low",
        solve_fn_override=solve_thinking_zeroshot,
    )

    all_tasks = res_id["per_task"] + res_ood["per_task"]
    overall_pass = sum(1 for r in all_tasks if r["passed_hidden"]) / max(1, len(all_tasks))
    overall_tok = sum(r["total_tokens"] for r in all_tasks) / max(1, len(all_tasks))
    overall_calls = sum(r["calls_used"] for r in all_tasks) / max(1, len(all_tasks))

    report["methods"]["Ref_Thinking_ZeroShot"] = {
        "meta": "Built-in CoT Upper Reference (thinking=enabled, effort=low, max_tokens=8192)",
        "loc": 62,
        "test_id": res_id,
        "test_ood": res_ood,
        "overall_pass_rate": round(overall_pass, 4),
        "overall_avg_tokens": round(overall_tok, 1),
        "overall_avg_calls": round(overall_calls, 3),
    }

    # Recompute comparisons involving Ref_Thinking_ZeroShot
    for base_name in ("H0_Naive_ZeroShot", "Baseline_BestOfN_6", "Baseline_Fixed_Reflexion"):
        if base_name not in report["methods"]:
            continue
        base_id = [r["passed_hidden"] for r in report["methods"][base_name]["test_id"]["per_task"]]
        base_ood = [r["passed_hidden"] for r in report["methods"][base_name]["test_ood"]["per_task"]]
        base_all = base_id + base_ood
        cur_id = [r["passed_hidden"] for r in res_id["per_task"]]
        cur_ood = [r["passed_hidden"] for r in res_ood["per_task"]]
        cur_all = cur_id + cur_ood
        report["comparisons"][base_name]["Ref_Thinking_ZeroShot"] = {
            "overall_mcnemar": exact_mcnemar_p(base_all, cur_all),
            "overall_bootstrap_diff_ci95": paired_bootstrap_ci(base_all, cur_all),
            "id_mcnemar": exact_mcnemar_p(base_id, cur_id),
            "ood_mcnemar": exact_mcnemar_p(base_ood, cur_ood),
        }

    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        f"  -> Ref_Thinking_ZeroShot (fair 8192): D_test_id={res_id['hidden_pass_rate']:.3f} (pub={res_id['public_pass_rate']:.3f}) "
        f"| D_test_ood={res_ood['hidden_pass_rate']:.3f} (pub={res_ood['public_pass_rate']:.3f}) "
        f"| Overall={overall_pass:.3f} | avg_tok={overall_tok:.0f} | avg_calls={overall_calls:.2f}",
        flush=True,
    )


if __name__ == "__main__":
    main()
