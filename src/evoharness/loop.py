"""Main RSI evolution loop orchestrating archive, Meta-Improver, evaluation, and full audit trails."""

from __future__ import annotations

import difflib
import json
import time
from pathlib import Path
from typing import Any, Dict, List

from .archive import ArchiveNode, EvolutionArchive
from .benchmark import compute_fitness, evaluate_harness_source, load_split
from .config import EvolutionConfig
from .improver import MetaImprover
from .llm_client import RawLLMClient
from .sandbox import SubprocessSandbox, count_effective_loc, validate_harness_source


def _make_diff(old_code: str, new_code: str, old_name: str, new_name: str) -> str:
    return "".join(
        difflib.unified_diff(
            old_code.splitlines(keepends=True),
            new_code.splitlines(keepends=True),
            fromfile=f"{old_name}.py",
            tofile=f"{new_name}.py",
            n=3,
        )
    )


def run_evolution_loop(cfg: EvolutionConfig) -> Dict[str, Any]:
    """Execute a complete, auditable Harness-level RSI evolution run."""
    run_dir = Path(cfg.runs_dir) / cfg.run_name
    run_dir.mkdir(parents=True, exist_ok=True)
    cfg.save(run_dir / "config.json")

    raw_client = RawLLMClient(
        base_url=cfg.base_url,
        api_key_env=cfg.api_key_env,
        model_env=cfg.model_env,
        fallback_model=cfg.fallback_model,
    )
    sandbox = SubprocessSandbox(tmp_root=cfg.sandbox_tmp_dir)
    evo_tasks = load_split(cfg.benchmark_dir, "evo")
    val_tasks = load_split(cfg.benchmark_dir, "val")

    archive = EvolutionArchive(
        use_archive=cfg.use_archive,
        exploration_alpha=cfg.exploration_alpha,
        seed=cfg.seed,
    )
    improver = MetaImprover(raw_client=raw_client, cfg=cfg)

    sources: Dict[str, str] = {}
    evo_evals: Dict[str, Dict[str, Any]] = {}
    gen_records: List[Dict[str, Any]] = []
    meta_tokens_cumulative = 0
    solver_tokens_cumulative = 0
    t_start = time.perf_counter()

    # --- Generation 0: Baseline Harness ---
    h0_source = Path(cfg.initial_harness_path).read_text(encoding="utf-8")
    ok0, viol0, loc0 = validate_harness_source(h0_source, enforce_security=cfg.use_safety_gate)
    if not ok0:
        raise RuntimeError(f"Initial harness failed safety gate: {viol0}")

    g0_dir = run_dir / "gen_00" / "node_00"
    g0_dir.mkdir(parents=True, exist_ok=True)
    (g0_dir / "harness.py").write_text(h0_source, encoding="utf-8")

    print(f"[{cfg.run_name}] Evaluating Gen 0 baseline (LOC={loc0}) on D_evo ({len(evo_tasks)}) & D_val ({len(val_tasks)})...", flush=True)
    eval_evo_0 = evaluate_harness_source(h0_source, evo_tasks, raw_client, sandbox, cfg, module_name="node_00")
    eval_val_0 = evaluate_harness_source(h0_source, val_tasks, raw_client, sandbox, cfg, module_name="node_00")
    solver_tokens_cumulative += eval_evo_0["total_tokens"] + eval_val_0["total_tokens"]

    (g0_dir / "eval_evo.json").write_text(json.dumps(eval_evo_0, indent=2, ensure_ascii=False), encoding="utf-8")
    (g0_dir / "eval_val.json").write_text(json.dumps(eval_val_0, indent=2, ensure_ascii=False), encoding="utf-8")

    fit0 = compute_fitness(eval_evo_0["hidden_pass_rate"], eval_evo_0["avg_tokens"], loc0, cfg)
    node0 = ArchiveNode(
        node_id="node_00",
        parent_id=None,
        generation=0,
        status="accepted",
        hypothesis="Initial Gen-0 naive single-shot baseline.",
        changes_summary="Single-shot code generation without sandbox feedback.",
        loc=loc0,
        pass_rate_evo=eval_evo_0["hidden_pass_rate"],
        public_pass_rate_evo=eval_evo_0["public_pass_rate"],
        fitness_evo=fit0,
        pass_rate_val=eval_val_0["hidden_pass_rate"],
        public_pass_rate_val=eval_val_0["public_pass_rate"],
        avg_tokens_evo=eval_evo_0["avg_tokens"],
        avg_calls_evo=eval_evo_0["avg_calls"],
        avg_execs_evo=eval_evo_0["avg_execs"],
        error_breakdown_evo=eval_evo_0["error_breakdown"],
        source_path=str(g0_dir / "harness.py"),
        eval_evo_path=str(g0_dir / "eval_evo.json"),
        eval_val_path=str(g0_dir / "eval_val.json"),
    )
    archive.add_node(node0)
    sources["node_00"] = h0_source
    evo_evals["node_00"] = eval_evo_0

    print(
        f"[{cfg.run_name}] Gen 0 | evo_pass={node0.pass_rate_evo:.3f} (pub={node0.public_pass_rate_evo:.3f}) "
        f"| val_pass={node0.pass_rate_val:.3f} | fit={fit0:.4f} | avg_tok={node0.avg_tokens_evo:.0f}",
        flush=True,
    )
    gen_records.append(
        {
            "generation": 0,
            "best_node_evo": "node_00",
            "best_evo_pass": node0.pass_rate_evo,
            "best_evo_fitness": fit0,
            "best_node_evo_val_pass": node0.pass_rate_val,
            "best_val_pass_overall": node0.pass_rate_val,
            "gen_gap_evo_minus_val": round(node0.pass_rate_evo - (node0.pass_rate_val or 0.0), 4),
            "best_avg_tokens": node0.avg_tokens_evo,
            "best_loc": node0.loc,
            "accepted_in_gen": 1,
            "rejected_gate_in_gen": 0,
        }
    )
    archive.save(run_dir / "archive.json")

    node_counter = 0

    # --- Generations 1..T ---
    for gen in range(1, cfg.generations + 1):
        accepted_in_gen = 0
        rejected_gate_in_gen = 0
        gen_dir = run_dir / f"gen_{gen:02d}"
        gen_dir.mkdir(parents=True, exist_ok=True)

        for cand_idx in range(cfg.candidates_per_gen):
            node_counter += 1
            nid = f"node_{node_counter:02d}"
            parent = archive.select_parent(candidate_index=cand_idx)
            parent_source = sources[parent.node_id]
            parent_eval_evo = evo_evals[parent.node_id]

            cand_dir = gen_dir / nid
            cand_dir.mkdir(parents=True, exist_ok=True)

            print(
                f"[{cfg.run_name}] Gen {gen} Cand {cand_idx + 1}/{cfg.candidates_per_gen} ({nid} <- {parent.node_id}): "
                "synthesizing mutation...",
                flush=True,
            )
            prop = improver.propose_mutation(
                parent=parent,
                parent_source=parent_source,
                parent_eval_evo=parent_eval_evo,
                archive=archive,
                generation=gen,
                candidate_idx=cand_idx,
            )
            meta_tokens_cumulative += prop["meta_tokens"]

            (cand_dir / "meta_prompt.txt").write_text(prop["meta_prompt"], encoding="utf-8")
            (cand_dir / "meta_response.txt").write_text(prop["meta_response"], encoding="utf-8")
            (cand_dir / "harness.py").write_text(prop["code"], encoding="utf-8")
            diff_text = _make_diff(parent_source, prop["code"], parent.node_id, nid)
            (cand_dir / "diff.patch").write_text(diff_text, encoding="utf-8")

            if not prop["valid"]:
                rejected_gate_in_gen += 1
                node = ArchiveNode(
                    node_id=nid,
                    parent_id=parent.node_id,
                    generation=gen,
                    status="rejected_gate",
                    hypothesis=prop["hypothesis"],
                    changes_summary=prop["changes_summary"],
                    loc=prop["loc"],
                    gate_violations=prop["violations"],
                    source_path=str(cand_dir / "harness.py"),
                    diff_path=str(cand_dir / "diff.patch"),
                )
                archive.add_node(node)
                print(f"  -> REJECTED by safety gate: {prop['violations']}", flush=True)
                continue

            # Evaluate candidate on D_evo
            eval_evo = evaluate_harness_source(
                prop["code"], evo_tasks, raw_client, sandbox, cfg, module_name=nid
            )
            solver_tokens_cumulative += eval_evo["total_tokens"]
            (cand_dir / "eval_evo.json").write_text(
                json.dumps(eval_evo, indent=2, ensure_ascii=False), encoding="utf-8"
            )

            fit_evo = compute_fitness(
                eval_evo["hidden_pass_rate"], eval_evo["avg_tokens"], prop["loc"], cfg
            )

            # Passive generalization monitoring on D_val (NEVER shown to Meta-Improver!)
            eval_val = evaluate_harness_source(
                prop["code"], val_tasks, raw_client, sandbox, cfg, module_name=nid
            )
            solver_tokens_cumulative += eval_val["total_tokens"]
            (cand_dir / "eval_val.json").write_text(
                json.dumps(eval_val, indent=2, ensure_ascii=False), encoding="utf-8"
            )

            # Acceptance / rollback rule:
            # - Full Archive mode: accept if fitness improves over parent OR within 0.04 of global best (keeps diverse stepping stones)
            # - Greedy mode (w/o archive): accept ONLY if strictly better than current best
            best_before = archive.best_node_by_evo()
            if cfg.use_archive:
                is_accepted = (
                    fit_evo >= parent.fitness_evo - 0.02
                    or fit_evo >= best_before.fitness_evo - 0.04
                ) and eval_evo["harness_crash_count"] <= max(2, len(evo_tasks) // 6)
            else:
                is_accepted = (
                    fit_evo > best_before.fitness_evo
                    and eval_evo["harness_crash_count"] <= max(2, len(evo_tasks) // 6)
                )

            status = "accepted" if is_accepted else "evaluated_suboptimal"
            if is_accepted:
                accepted_in_gen += 1

            node = ArchiveNode(
                node_id=nid,
                parent_id=parent.node_id,
                generation=gen,
                status=status,
                hypothesis=prop["hypothesis"],
                changes_summary=prop["changes_summary"],
                loc=prop["loc"],
                pass_rate_evo=eval_evo["hidden_pass_rate"],
                public_pass_rate_evo=eval_evo["public_pass_rate"],
                fitness_evo=fit_evo,
                pass_rate_val=eval_val["hidden_pass_rate"],
                public_pass_rate_val=eval_val["public_pass_rate"],
                avg_tokens_evo=eval_evo["avg_tokens"],
                avg_calls_evo=eval_evo["avg_calls"],
                avg_execs_evo=eval_evo["avg_execs"],
                error_breakdown_evo=eval_evo["error_breakdown"],
                source_path=str(cand_dir / "harness.py"),
                diff_path=str(cand_dir / "diff.patch"),
                eval_evo_path=str(cand_dir / "eval_evo.json"),
                eval_val_path=str(cand_dir / "eval_val.json"),
            )
            archive.add_node(node)
            sources[nid] = prop["code"]
            evo_evals[nid] = eval_evo

            print(
                f"  -> {nid} [{status}] | evo_pass={node.pass_rate_evo:.3f} (pub={node.public_pass_rate_evo:.3f}) "
                f"| val_pass={node.pass_rate_val:.3f} | fit={fit_evo:.4f} | calls={node.avg_calls_evo:.2f} "
                f"| tok={node.avg_tokens_evo:.0f} | LOC={node.loc}",
                flush=True,
            )

        best_evo = archive.best_node_by_evo()
        best_val = archive.best_node_by_val()
        gen_records.append(
            {
                "generation": gen,
                "best_node_evo": best_evo.node_id,
                "best_evo_pass": best_evo.pass_rate_evo,
                "best_evo_fitness": best_evo.fitness_evo,
                "best_node_evo_val_pass": best_evo.pass_rate_val,
                "best_node_val": best_val.node_id,
                "best_val_pass_overall": best_val.pass_rate_val,
                "gen_gap_evo_minus_val": round(
                    best_evo.pass_rate_evo - float(best_evo.pass_rate_val or 0.0), 4
                ),
                "best_avg_tokens": best_evo.avg_tokens_evo,
                "best_loc": best_evo.loc,
                "accepted_in_gen": accepted_in_gen,
                "rejected_gate_in_gen": rejected_gate_in_gen,
            }
        )
        archive.save(run_dir / "archive.json")
        (run_dir / "history.json").write_text(
            json.dumps(gen_records, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    best_evo = archive.best_node_by_evo()
    best_val = archive.best_node_by_val()
    summary = {
        "run_name": cfg.run_name,
        "seed": cfg.seed,
        "total_wall_s": round(time.perf_counter() - t_start, 2),
        "meta_tokens_total": meta_tokens_cumulative,
        "solver_tokens_total": solver_tokens_cumulative,
        "total_nodes": len(archive.order),
        "accepted_nodes": len(archive.accepted_nodes()),
        "best_node_evo": best_evo.node_id,
        "best_evo_pass": best_evo.pass_rate_evo,
        "best_evo_fitness": best_evo.fitness_evo,
        "best_node_evo_val_pass": best_evo.pass_rate_val,
        "best_node_val": best_val.node_id,
        "best_val_pass": best_val.pass_rate_val,
        "best_val_evo_pass": best_val.pass_rate_evo,
        "history": gen_records,
    }
    (run_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(
        f"[{cfg.run_name}] DONE in {summary['total_wall_s']}s | "
        f"best_evo={best_evo.node_id} (evo={best_evo.pass_rate_evo:.3f}, val={best_evo.pass_rate_val:.3f}) | "
        f"best_val={best_val.node_id} (val={best_val.pass_rate_val:.3f}, evo={best_val.pass_rate_evo:.3f})",
        flush=True,
    )
    return summary
