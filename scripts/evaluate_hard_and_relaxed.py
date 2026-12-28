"""Route 2B Final Evaluation:
1. Evaluate all methods on non-saturated AlgoDebug-Hard (30 tasks: 15 hard_synth + 15 hard_debug)
   with incremental checkpoint saving + exact McNemar & paired bootstrap statistical tests.
2. Evaluate Evolved_full_relaxed_seed123 on D_test_id (24) & D_test_ood (16) and merge into
   e:\\sdxx\\runs\\final_test_evaluation.json.
"""

from __future__ import annotations

import json
import math
import random
import sys
import time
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
    b_only = sum(1 for a, b in zip(a_pass, b_pass) if (not a) and b)
    a_only = sum(1 for a, b in zip(a_pass, b_pass) if a and (not b))
    n = b_only + a_only
    if n == 0:
        return {"b_only": 0, "a_only": 0, "p_value": 1.0}
    k = min(b_only, a_only)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / (2 ** n)
    p = min(1.0, 2.0 * tail)
    return {"b_only": b_only, "a_only": a_only, "p_value": round(p, 5)}


def paired_bootstrap_ci(
    a_pass: List[bool], b_pass: List[bool], n_boot: int = 5000, seed: int = 42
) -> Tuple[float, float, float]:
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


def load_best_harness_from_run(
    run_dir: Path, select_by: str = "evo", evolved_only: bool = True
) -> Tuple[str, str, int]:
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


def summarize_hard_result(res: Dict[str, Any], loc: int, meta: str) -> Dict[str, Any]:
    synth = [r for r in res["per_task"] if r["category"] == "hard_synth"]
    debug = [r for r in res["per_task"] if r["category"] == "hard_debug"]
    s_pass = sum(r["passed_hidden"] for r in synth)
    d_pass = sum(r["passed_hidden"] for r in debug)
    s_pub = sum(r["passed_public"] for r in synth)
    d_pub = sum(r["passed_public"] for r in debug)
    return {
        "meta": meta,
        "loc": loc,
        "n_tasks": res["n_tasks"],
        "overall_hidden_pass": res["hidden_pass_rate"],
        "overall_public_pass": res["public_pass_rate"],
        "overall_passed_count": res["passed_hidden"],
        "hard_synth_pass": round(s_pass / max(1, len(synth)), 4),
        "hard_synth_pub_pass": round(s_pub / max(1, len(synth)), 4),
        "hard_synth_passed_count": s_pass,
        "hard_debug_pass": round(d_pass / max(1, len(debug)), 4),
        "hard_debug_pub_pass": round(d_pub / max(1, len(debug)), 4),
        "hard_debug_passed_count": d_pass,
        "avg_tokens": res["avg_tokens"],
        "avg_calls": res["avg_calls"],
        "avg_execs": res["avg_execs"],
        "total_tokens": res["total_tokens"],
        "eval_wall_s": res["eval_wall_s"],
        "error_breakdown": res["error_breakdown"],
        "raw": res,
    }


def main() -> None:
    t_start = time.perf_counter()
    cfg = EvolutionConfig(max_workers=6)
    raw_client = RawLLMClient(
        base_url=cfg.base_url,
        api_key_env=cfg.api_key_env,
        model_env=cfg.model_env,
        fallback_model=cfg.fallback_model,
    )
    sandbox = SubprocessSandbox(tmp_root=cfg.sandbox_tmp_dir)
    test_hard = load_split(cfg.benchmark_dir, "test_hard")
    h0_src = Path(cfg.initial_harness_path).read_text(encoding="utf-8")
    h0_loc = count_effective_loc(h0_src)

    out_hard_path = ROOT / "runs" / "hard_test_evaluation.json"
    report: Dict[str, Any] = {"methods": {}, "comparisons_vs_h0": {}, "comparisons_evoharness_vs_all": {}}
    if out_hard_path.exists():
        try:
            report = json.loads(out_hard_path.read_text(encoding="utf-8"))
        except Exception:
            pass

    methods: List[Dict[str, Any]] = [
        {"name": "H0_Naive_ZeroShot", "source": h0_src, "loc": h0_loc, "thinking": False, "solve_fn": None, "meta": "Gen-0 Baseline"},
        {"name": "Baseline_BestOfN_6", "source": "", "loc": 38, "thinking": False, "solve_fn": solve_best_of_n, "meta": "Equal-Budget Best-of-N (N=6)"},
        {"name": "Baseline_Fixed_Reflexion", "source": "", "loc": 55, "thinking": False, "solve_fn": solve_fixed_reflexion, "meta": "Human-Crafted ReAct/Reflexion"},
        {"name": "Ref_Thinking_ZeroShot", "source": "", "loc": h0_loc, "thinking": True, "solve_fn": solve_thinking_zeroshot, "meta": "Built-in CoT Upper Reference (thinking=enabled, effort=low, max_tokens=8192)"},
    ]

    for rname in [
        "full_seed42",
        "full_seed123",
        "full_relaxed_seed123",
        "no_archive_seed42",
        "no_trace_seed42",
        "no_penalty_seed42",
    ]:
        rdir = Path(cfg.runs_dir) / rname
        if not (rdir / "archive.json").exists():
            continue
        nid, src, loc = load_best_harness_from_run(rdir, select_by="evo", evolved_only=True)
        methods.append({
            "name": f"Evolved_{rname}",
            "source": src,
            "loc": loc,
            "thinking": False,
            "solve_fn": None,
            "meta": f"{rname} best_evolved_by_evo={nid}",
        })

    grand_tokens = 0
    for m in methods:
        mname = m["name"]
        if mname in report["methods"]:
            print(f"[SKIP cached] {mname}", flush=True)
            continue
        print(f"\n=== [AlgoDebug-Hard 30] Evaluating {mname} ({m['meta']}) ===", flush=True)
        res = evaluate_harness_source(
            m["source"],
            test_hard,
            raw_client,
            sandbox,
            cfg,
            module_name=f"hard_{mname}",
            allow_thinking_override=m["thinking"],
            reasoning_effort_override="low" if m["thinking"] else None,
            solve_fn_override=m["solve_fn"],
        )
        entry = summarize_hard_result(res, m["loc"], m["meta"])
        report["methods"][mname] = entry
        grand_tokens += res["total_tokens"]
        print(
            f"  -> {mname}: Overall={entry['overall_hidden_pass']:.1%} ({entry['overall_passed_count']}/30) | "
            f"Synth={entry['hard_synth_pass']:.1%} ({entry['hard_synth_passed_count']}/15) | "
            f"Debug={entry['hard_debug_pass']:.1%} ({entry['hard_debug_passed_count']}/15) | "
            f"Pub={entry['overall_public_pass']:.1%} | avg_tok={entry['avg_tokens']:.0f} | "
            f"calls={entry['avg_calls']:.2f} | tot_tok={res['total_tokens']:,}",
            flush=True,
        )
        out_hard_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    # Statistical comparisons vs H0_Naive_ZeroShot
    h0_flags = [r["passed_hidden"] for r in report["methods"]["H0_Naive_ZeroShot"]["raw"]["per_task"]]
    report["comparisons_vs_h0"] = {}
    for mname, entry in report["methods"].items():
        if mname == "H0_Naive_ZeroShot":
            continue
        m_flags = [r["passed_hidden"] for r in entry["raw"]["per_task"]]
        obs, lo, hi = paired_bootstrap_ci(h0_flags, m_flags)
        mc = exact_mcnemar_p(h0_flags, m_flags)
        report["comparisons_vs_h0"][mname] = {
            "delta_pass": obs,
            "ci95": [lo, hi],
            "mcnemar": mc,
        }

    # Statistical comparisons: Evolved_full_seed42 vs every other method
    if "Evolved_full_seed42" in report["methods"]:
        evo_flags = [r["passed_hidden"] for r in report["methods"]["Evolved_full_seed42"]["raw"]["per_task"]]
        report["comparisons_evoharness_vs_all"] = {}
        for mname, entry in report["methods"].items():
            if mname == "Evolved_full_seed42":
                continue
            other_flags = [r["passed_hidden"] for r in entry["raw"]["per_task"]]
            obs, lo, hi = paired_bootstrap_ci(other_flags, evo_flags)
            mc = exact_mcnemar_p(other_flags, evo_flags)
            report["comparisons_evoharness_vs_all"][mname] = {
                "delta_evo_minus_other": obs,
                "ci95": [lo, hi],
                "mcnemar": mc,
            }

    out_hard_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    # Also evaluate Evolved_full_relaxed_seed123 on D_test_id + D_test_ood and merge into final_test_evaluation.json
    std_path = ROOT / "runs" / "final_test_evaluation.json"
    if std_path.exists():
        std_rep = json.loads(std_path.read_text(encoding="utf-8"))
        rdir = Path(cfg.runs_dir) / "full_relaxed_seed123"
        if rdir.exists() and "Evolved_full_relaxed_seed123" not in std_rep["methods"]:
            print("\n=== [Standard ID+OOD 40] Evaluating Evolved_full_relaxed_seed123 ===", flush=True)
            nid, src, loc = load_best_harness_from_run(rdir, select_by="evo", evolved_only=True)
            test_id = load_split(cfg.benchmark_dir, "test_id")
            test_ood = load_split(cfg.benchmark_dir, "test_ood")
            res_id = evaluate_harness_source(src, test_id, raw_client, sandbox, cfg, module_name="std_relaxed_id", allow_thinking_override=False)
            res_ood = evaluate_harness_source(src, test_ood, raw_client, sandbox, cfg, module_name="std_relaxed_ood", allow_thinking_override=False)
            n_tot = res_id["n_tasks"] + res_ood["n_tasks"]
            pass_tot = res_id["passed_hidden"] + res_ood["passed_hidden"]
            tok_tot = res_id["total_tokens"] + res_ood["total_tokens"]
            calls_tot = sum(r["calls_used"] for r in res_id["per_task"] + res_ood["per_task"])
            grand_tokens += tok_tot
            std_rep["methods"]["Evolved_full_relaxed_seed123"] = {
                "meta": f"full_relaxed_seed123 best_evolved_by_evo={nid}",
                "loc": loc,
                "test_id_pass": res_id["hidden_pass_rate"],
                "test_id_pub_pass": res_id["public_pass_rate"],
                "test_ood_pass": res_ood["hidden_pass_rate"],
                "test_ood_pub_pass": res_ood["public_pass_rate"],
                "overall_pass": round(pass_tot / max(1, n_tot), 4),
                "avg_tokens": round(tok_tot / max(1, n_tot), 1),
                "avg_calls": round(calls_tot / max(1, n_tot), 3),
                "total_tokens": tok_tot,
                "test_id": res_id,
                "test_ood": res_ood,
            }
            h0_std = [r["passed_hidden"] for r in std_rep["methods"]["H0_Naive_ZeroShot"]["test_id"]["per_task"]] + \
                     [r["passed_hidden"] for r in std_rep["methods"]["H0_Naive_ZeroShot"]["test_ood"]["per_task"]]
            rel_std = [r["passed_hidden"] for r in res_id["per_task"]] + [r["passed_hidden"] for r in res_ood["per_task"]]
            obs, lo, hi = paired_bootstrap_ci(h0_std, rel_std)
            std_rep["comparisons"]["Evolved_full_relaxed_seed123"] = {
                "delta_overall": obs,
                "ci95": [lo, hi],
                "mcnemar": exact_mcnemar_p(h0_std, rel_std),
            }
            std_path.write_text(json.dumps(std_rep, indent=2, ensure_ascii=False), encoding="utf-8")
            print(
                f"  -> Standard Evolved_full_relaxed_seed123: ID={res_id['hidden_pass_rate']:.1%}, "
                f"OOD={res_ood['hidden_pass_rate']:.1%}, Overall={pass_tot/n_tot:.1%}, tok={tok_tot:,}",
                flush=True,
            )

    print(f"\n=== ALL DONE in {time.perf_counter() - t_start:.1f}s | New tokens used: {grand_tokens:,} ===", flush=True)
    print("\nSummary Table (AlgoDebug-Hard, N=30):")
    for mname, e in report["methods"].items():
        cmp = report["comparisons_vs_h0"].get(mname)
        cmp_str = f"delta={cmp['delta_pass']:+.1%} (p={cmp['mcnemar']['p_value']:.4f}, b_only={cmp['mcnemar']['b_only']}, a_only={cmp['mcnemar']['a_only']})" if cmp else "baseline"
        print(
            f"  {mname:30s} | All={e['overall_hidden_pass']:5.1%} ({e['overall_passed_count']:2d}/30) | "
            f"Synth={e['hard_synth_pass']:5.1%} ({e['hard_synth_passed_count']:2d}/15) | "
            f"Debug={e['hard_debug_pass']:5.1%} ({e['hard_debug_passed_count']:2d}/15) | "
            f"Tok={e['avg_tokens']:6.0f} | {cmp_str}"
        )


if __name__ == "__main__":
    main()
