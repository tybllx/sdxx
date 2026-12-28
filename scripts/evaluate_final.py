"""Final held-out evaluation on D_test_id (24) and D_test_ood (16) across all methods & ablations."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT = Path(r"e:\sdxx")
sys.path.insert(0, str(ROOT / "src"))

from evoharness.baselines import solve_best_of_n, solve_fixed_reflexion, solve_thinking_zeroshot
from evoharness.benchmark import evaluate_harness_source, load_split
from evoharness.config import EvolutionConfig
from evoharness.llm_client import RawLLMClient
from evoharness.sandbox import SubprocessSandbox, count_effective_loc


def exact_mcnemar_p(a_pass: List[bool], b_pass: List[bool]) -> Dict[str, Any]:
    """Exact two-sided McNemar test comparing method B against baseline A."""
    b_only = sum(1 for a, b in zip(a_pass, b_pass) if (not a) and b)
    a_only = sum(1 for a, b in zip(a_pass, b_pass) if a and (not b))
    n = b_only + a_only
    if n == 0:
        return {"b_only": 0, "a_only": 0, "p_value": 1.0}
    k = min(b_only, a_only)
    # Two-sided exact binomial test p = 0.5
    tail = sum(math.comb(n, i) for i in range(k + 1)) / (2 ** n)
    p = min(1.0, 2.0 * tail)
    return {"b_only": b_only, "a_only": a_only, "p_value": round(p, 5)}


def paired_bootstrap_ci(a_pass: List[bool], b_pass: List[bool], n_boot: int = 5000, seed: int = 42) -> Tuple[float, float, float]:
    rng = random.Random(seed)
    n = len(a_pass)
    diffs = []
    for _ in range(n_boot):
        idxs = [rng.randrange(n) for _ in range(n)]
        da = sum(a_pass[i] for i in idxs) / n
        db = sum(b_pass[i] for i in idxs) / n
        diffs.append(db - da)
    diffs.sort()
    obs = (sum(b_pass) - sum(a_pass)) / n
    lo = diffs[int(0.025 * n_boot)]
    hi = diffs[int(0.975 * n_boot)]
    return round(obs, 4), round(lo, 4), round(hi, 4)


def load_best_harness_from_run(run_dir: Path, select_by: str = "evo", evolved_only: bool = True) -> Tuple[str, str, int]:
    arch = json.loads((run_dir / "archive.json").read_text(encoding="utf-8"))
    nodes = [
        n for n in arch["nodes"].values()
        if n["status"] in ("accepted", "evaluated_suboptimal")
        and (not evolved_only or n["generation"] >= 1)
    ]
    if not nodes:
        nodes = [n for n in arch["nodes"].values() if n["status"] in ("accepted", "evaluated_suboptimal")]
    if select_by == "val":
        best = max(nodes, key=lambda n: (float(n.get("pass_rate_val") or 0.0), n["fitness_evo"], -n["avg_tokens_evo"]))
    else:
        best = max(nodes, key=lambda n: (n["fitness_evo"], n["pass_rate_evo"], -n["avg_tokens_evo"]))
    src = Path(best["source_path"]).read_text(encoding="utf-8")
    return best["node_id"], src, count_effective_loc(src)


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate baselines and evolved Harnesses on D_test_id & D_test_ood.")
    parser.add_argument("--runs", nargs="+", required=True, help="Run directory names under e:\\sdxx\\runs\\")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--out", type=str, default=r"e:\sdxx\runs\final_test_evaluation.json")
    args = parser.parse_args()

    cfg = EvolutionConfig(max_workers=args.workers)
    raw_client = RawLLMClient(
        base_url=cfg.base_url,
        api_key_env=cfg.api_key_env,
        model_env=cfg.model_env,
        fallback_model=cfg.fallback_model,
    )
    sandbox = SubprocessSandbox(tmp_root=cfg.sandbox_tmp_dir)
    test_id = load_split(cfg.benchmark_dir, "test_id")
    test_ood = load_split(cfg.benchmark_dir, "test_ood")

    h0_src = Path(cfg.initial_harness_path).read_text(encoding="utf-8")
    h0_loc = count_effective_loc(h0_src)

    methods: List[Dict[str, Any]] = [
        {"name": "H0_Naive_ZeroShot", "source": h0_src, "loc": h0_loc, "thinking": False, "solve_fn": None, "meta": "Gen-0 Baseline"},
        {"name": "Baseline_BestOfN_6", "source": "", "loc": 38, "thinking": False, "solve_fn": solve_best_of_n, "meta": "Equal-Budget Best-of-N (N=6)"},
        {"name": "Baseline_Fixed_Reflexion", "source": "", "loc": 55, "thinking": False, "solve_fn": solve_fixed_reflexion, "meta": "Human-Crafted ReAct/Reflexion"},
        {"name": "Ref_Thinking_ZeroShot", "source": "", "loc": h0_loc, "thinking": True, "solve_fn": solve_thinking_zeroshot, "meta": "Built-in CoT Upper Reference (thinking=enabled, effort=low, max_tokens=8192)"},
    ]

    for rname in args.runs:
        rdir = Path(cfg.runs_dir) / rname
        if not (rdir / "archive.json").exists():
            print(f"[WARN] Skipping missing run: {rdir}")
            continue
        nid_evo, src_evo, loc_evo = load_best_harness_from_run(rdir, select_by="evo")
        methods.append({
            "name": f"Evolved_{rname}",
            "source": src_evo,
            "loc": loc_evo,
            "thinking": False,
            "solve_fn": None,
            "meta": f"{rname} best_by_evo={nid_evo}",
        })

    report: Dict[str, Any] = {"methods": {}, "comparisons": {}}

    for m in methods:
        mname = m["name"]
        print(f"\n=== Evaluating {mname} ({m['meta']}) ===", flush=True)
        res_id = evaluate_harness_source(
            m["source"],
            test_id,
            raw_client,
            sandbox,
            cfg,
            module_name=mname,
            allow_thinking_override=m["thinking"],
            reasoning_effort_override="low" if m["thinking"] else None,
            solve_fn_override=m["solve_fn"],
        )
        res_ood = evaluate_harness_source(
            m["source"],
            test_ood,
            raw_client,
            sandbox,
            cfg,
            module_name=mname,
            allow_thinking_override=m["thinking"],
            reasoning_effort_override="low" if m["thinking"] else None,
            solve_fn_override=m["solve_fn"],
        )
        all_tasks = res_id["per_task"] + res_ood["per_task"]
        overall_pass = sum(1 for r in all_tasks if r["passed_hidden"]) / max(1, len(all_tasks))
        overall_tok = sum(r["total_tokens"] for r in all_tasks) / max(1, len(all_tasks))
        overall_calls = sum(r["calls_used"] for r in all_tasks) / max(1, len(all_tasks))

        report["methods"][mname] = {
            "meta": m["meta"],
            "loc": m["loc"],
            "test_id": res_id,
            "test_ood": res_ood,
            "overall_pass_rate": round(overall_pass, 4),
            "overall_avg_tokens": round(overall_tok, 1),
            "overall_avg_calls": round(overall_calls, 3),
        }
        print(
            f"  -> {mname}: D_test_id={res_id['hidden_pass_rate']:.3f} (pub={res_id['public_pass_rate']:.3f}) "
            f"| D_test_ood={res_ood['hidden_pass_rate']:.3f} (pub={res_ood['public_pass_rate']:.3f}) "
            f"| Overall={overall_pass:.3f} | avg_tok={overall_tok:.0f} | avg_calls={overall_calls:.2f}",
            flush=True,
        )

    # Statistical comparisons vs H0_Naive_ZeroShot and Baseline_BestOfN_6
    for base_name in ("H0_Naive_ZeroShot", "Baseline_BestOfN_6", "Baseline_Fixed_Reflexion"):
        if base_name not in report["methods"]:
            continue
        base_id = [r["passed_hidden"] for r in report["methods"][base_name]["test_id"]["per_task"]]
        base_ood = [r["passed_hidden"] for r in report["methods"][base_name]["test_ood"]["per_task"]]
        base_all = base_id + base_ood
        report["comparisons"][base_name] = {}
        for mname, mdata in report["methods"].items():
            if mname == base_name:
                continue
            cur_id = [r["passed_hidden"] for r in mdata["test_id"]["per_task"]]
            cur_ood = [r["passed_hidden"] for r in mdata["test_ood"]["per_task"]]
            cur_all = cur_id + cur_ood
            report["comparisons"][base_name][mname] = {
                "overall_mcnemar": exact_mcnemar_p(base_all, cur_all),
                "overall_bootstrap_diff_ci95": paired_bootstrap_ci(base_all, cur_all),
                "id_mcnemar": exact_mcnemar_p(base_id, cur_id),
                "ood_mcnemar": exact_mcnemar_p(base_ood, cur_ood),
            }

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved complete final evaluation report to: {out_path}", flush=True)


if __name__ == "__main__":
    main()
