"""Benchmark loader, strict split isolation, and deterministic parallel evaluator."""

from __future__ import annotations

import concurrent.futures
import json
import time
from collections import Counter
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .config import EvolutionConfig
from .llm_client import BudgetedLLMClient, BudgetExceededError, RawLLMClient
from .sandbox import BudgetedSandbox, SubprocessSandbox, load_harness_module


@dataclass
class TaskItem:
    task_id: str
    split: str
    category: str
    difficulty: str
    prompt: str
    entry_point: str
    public_tests: str
    hidden_tests: str
    starter_code: str = ""
    gold_solution: str = ""

    def to_solver_dict(self) -> Dict[str, Any]:
        """Return ONLY solver-visible fields. Never expose hidden_tests or gold_solution."""
        return {
            "task_id": self.task_id,
            "category": self.category,
            "prompt": self.prompt,
            "entry_point": self.entry_point,
            "public_tests": self.public_tests,
            "starter_code": self.starter_code,
        }


def load_split(benchmark_dir: str | Path, split: str) -> List[TaskItem]:
    path = Path(benchmark_dir) / f"{split}.jsonl"
    if not path.exists():
        raise FileNotFoundError(f"Benchmark split not found: {path}")
    items: List[TaskItem] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        data = json.loads(line)
        items.append(TaskItem(**data))
    return items


def compute_fitness(
    pass_rate: float,
    avg_tokens: float,
    loc: int,
    cfg: EvolutionConfig,
) -> float:
    """Multi-objective fitness combining accuracy, token efficiency, and anti-bloat LOC penalty."""
    if not cfg.use_cost_penalty:
        return round(float(pass_rate), 6)
    tok_pen = cfg.lambda_tokens * (float(avg_tokens) / max(1.0, float(cfg.solver_max_tokens)))
    loc_excess = max(0.0, float(loc - cfg.loc_threshold) / 300.0)
    loc_pen = cfg.lambda_loc * loc_excess
    return round(float(pass_rate) - tok_pen - loc_pen, 6)


def _evaluate_single_task(
    task: TaskItem,
    solve_fn: Callable[[Dict[str, Any], Any, Any], str],
    raw_client: RawLLMClient,
    sandbox_backend: SubprocessSandbox,
    max_calls: int,
    max_tokens: int,
    max_execs: int,
    timeout_s: float,
    allow_thinking: bool,
    reasoning_effort: Optional[str] = None,
) -> Dict[str, Any]:
    llm = BudgetedLLMClient(
        raw_client=raw_client,
        max_calls=max_calls,
        max_tokens=max_tokens,
        allow_thinking=allow_thinking,
        reasoning_effort=reasoning_effort,
    )
    solver_sandbox = BudgetedSandbox(
        backend=sandbox_backend,
        max_execs=max_execs,
        default_timeout=timeout_s,
    )

    t0 = time.perf_counter()
    harness_error = ""
    candidate_code = ""
    try:
        out = solve_fn(task.to_solver_dict(), llm, solver_sandbox)
        candidate_code = out if isinstance(out, str) else str(out or "")
    except BudgetExceededError as exc:
        harness_error = f"BudgetExceededError: {exc}"
    except Exception as exc:
        harness_error = f"HarnessRuntimeError ({type(exc).__name__}): {exc}"
    wall_s = time.perf_counter() - t0

    # External deterministic evaluation on public_tests AND hidden_tests
    if candidate_code.strip():
        pub_res = sandbox_backend.execute(candidate_code, task.public_tests, timeout=timeout_s + 1.0)
        full_tests = (task.public_tests or "") + "\n\n# --- HIDDEN TESTS ---\n" + (task.hidden_tests or "")
        hid_res = sandbox_backend.execute(candidate_code, full_tests, timeout=timeout_s + 2.0)
    else:
        pub_res = sandbox_backend.execute("", task.public_tests, timeout=timeout_s)
        hid_res = sandbox_backend.execute("", task.hidden_tests, timeout=timeout_s)

    passed_public = bool(pub_res.passed)
    passed_hidden = bool(hid_res.passed)
    error_type = "PASS" if passed_hidden else (
        "HarnessCrash" if harness_error and not candidate_code.strip() else hid_res.error_type
    )

    return {
        "task_id": task.task_id,
        "category": task.category,
        "difficulty": task.difficulty,
        "passed_public": passed_public,
        "passed_hidden": passed_hidden,
        "public_error_type": pub_res.error_type,
        "hidden_error_type": error_type,
        "public_stderr": pub_res.stderr[:700] if not passed_public else "",
        "hidden_stderr": hid_res.stderr[:900] if not passed_hidden else "",
        "harness_error": harness_error[:400],
        "code_len": len(candidate_code),
        "calls_used": llm.calls_used,
        "prompt_tokens": llm.prompt_tokens,
        "completion_tokens": llm.completion_tokens,
        "total_tokens": llm.total_tokens,
        "execs_used": solver_sandbox.execs_used,
        "wall_s": round(wall_s, 3),
        "llm_latency_s": round(llm.total_latency_s, 3),
    }


def evaluate_harness_source(
    harness_source: str,
    tasks: List[TaskItem],
    raw_client: RawLLMClient,
    sandbox_backend: SubprocessSandbox,
    cfg: EvolutionConfig,
    module_name: str = "candidate_harness",
    allow_thinking_override: Optional[bool] = None,
    reasoning_effort_override: Optional[str] = None,
    solve_fn_override: Optional[Callable] = None,
) -> Dict[str, Any]:
    """Evaluate a Harness source or callable over a benchmark split in parallel."""
    t0 = time.perf_counter()
    if solve_fn_override is not None:
        solve_fn = solve_fn_override
    else:
        ns = load_harness_module(harness_source, module_name=module_name)
        solve_fn = ns["solve"]

    allow_thinking = cfg.solver_thinking if allow_thinking_override is None else allow_thinking_override
    results: List[Dict[str, Any]] = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, cfg.max_workers)) as pool:
        future_map = {
            pool.submit(
                _evaluate_single_task,
                task,
                solve_fn,
                raw_client,
                sandbox_backend,
                cfg.solver_max_calls,
                cfg.solver_max_tokens,
                cfg.solver_max_execs,
                cfg.solver_timeout_s,
                allow_thinking,
                reasoning_effort_override,
            ): task.task_id
            for task in tasks
        }
        for fut in concurrent.futures.as_completed(future_map):
            results.append(fut.result())

    # Deterministic order by task_id
    order = {t.task_id: idx for idx, t in enumerate(tasks)}
    results.sort(key=lambda r: order.get(r["task_id"], 9999))

    n = max(1, len(results))
    n_pass_pub = sum(1 for r in results if r["passed_public"])
    n_pass_hid = sum(1 for r in results if r["passed_hidden"])
    n_overfit = sum(1 for r in results if r["passed_public"] and not r["passed_hidden"])
    n_crashes = sum(1 for r in results if r["harness_error"])

    err_counts = Counter(r["hidden_error_type"] for r in results if not r["passed_hidden"])
    cat_stats: Dict[str, Dict[str, Any]] = {}
    for r in results:
        c = r["category"]
        if c not in cat_stats:
            cat_stats[c] = {"total": 0, "passed": 0}
        cat_stats[c]["total"] += 1
        if r["passed_hidden"]:
            cat_stats[c]["passed"] += 1
    for c, st in cat_stats.items():
        st["pass_rate"] = round(st["passed"] / max(1, st["total"]), 4)

    avg_calls = sum(r["calls_used"] for r in results) / n
    avg_tokens = sum(r["total_tokens"] for r in results) / n
    avg_execs = sum(r["execs_used"] for r in results) / n
    avg_wall = sum(r["wall_s"] for r in results) / n
    total_tokens = sum(r["total_tokens"] for r in results)

    return {
        "n_tasks": len(results),
        "passed_public": n_pass_pub,
        "passed_hidden": n_pass_hid,
        "public_pass_rate": round(n_pass_pub / n, 4),
        "hidden_pass_rate": round(n_pass_hid / n, 4),
        "public_to_hidden_gap": round((n_pass_pub - n_pass_hid) / n, 4),
        "public_only_overfit_count": n_overfit,
        "harness_crash_count": n_crashes,
        "avg_calls": round(avg_calls, 3),
        "avg_tokens": round(avg_tokens, 1),
        "avg_execs": round(avg_execs, 3),
        "avg_wall_s": round(avg_wall, 3),
        "total_tokens": total_tokens,
        "eval_wall_s": round(time.perf_counter() - t0, 2),
        "error_breakdown": dict(err_counts),
        "category_breakdown": cat_stats,
        "per_task": results,
    }
