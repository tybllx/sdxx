"""Meta-Improver: diagnoses execution traces and synthesizes candidate Harness mutations."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

from .archive import ArchiveNode, EvolutionArchive
from .config import EvolutionConfig
from .llm_client import RawLLMClient
from .sandbox import ALLOWED_HARNESS_IMPORTS, validate_harness_source


ANTI_CHEAT_TASK_ID_PATTERN = re.compile(r"\b(?:evo|val|test_id|test_ood)_\d{2,3}\b")


def build_failure_diagnosis(eval_evo: Dict[str, Any], max_examples: int = 5) -> str:
    """Summarize execution failures on D_evo into structured verbal feedback."""
    lines = [
        f"Evolution Set Performance: hidden_pass_rate={eval_evo['hidden_pass_rate']:.3f} "
        f"({eval_evo['passed_hidden']}/{eval_evo['n_tasks']}), "
        f"public_pass_rate={eval_evo['public_pass_rate']:.3f} "
        f"({eval_evo['passed_public']}/{eval_evo['n_tasks']}), "
        f"public_to_hidden_gap={eval_evo['public_to_hidden_gap']:.3f} "
        f"({eval_evo['public_only_overfit_count']} tasks passed public tests ONLY and failed hidden tests).",
        f"Resource Usage: avg_calls={eval_evo['avg_calls']:.2f}, "
        f"avg_tokens={eval_evo['avg_tokens']:.0f}, avg_execs={eval_evo['avg_execs']:.2f}, "
        f"harness_crashes={eval_evo['harness_crash_count']}.",
        f"Error Taxonomy on Failed Tasks: {json.dumps(eval_evo['error_breakdown'])}",
        f"Category Breakdown: {json.dumps(eval_evo['category_breakdown'])}",
        "",
        "Representative Failed Task Traces (from D_evo):",
    ]

    failed = [r for r in eval_evo["per_task"] if not r["passed_hidden"]]
    # Prioritize diverse failure modes: public-pass/hidden-fail first, then runtime/assertion errors
    pub_only = [r for r in failed if r["passed_public"]]
    pub_fail = [r for r in failed if not r["passed_public"]]
    selected = pub_only[:2] + pub_fail[: max(0, max_examples - len(pub_only[:2]))]
    if len(selected) < max_examples:
        for r in failed:
            if r not in selected:
                selected.append(r)
            if len(selected) >= max_examples:
                break

    for idx, r in enumerate(selected, 1):
        status = "PASSED_PUBLIC_BUT_FAILED_HIDDEN" if r["passed_public"] else "FAILED_PUBLIC_AND_HIDDEN"
        trace = r["hidden_stderr"] if r["passed_public"] else (r["public_stderr"] or r["hidden_stderr"])
        trace = trace.strip().replace("\r", "")
        if len(trace) > 500:
            trace = trace[-500:]
        lines.append(
            f"\n[Failure {idx}] category={r['category']} | status={status} | "
            f"error_type={r['hidden_error_type']} | calls={r['calls_used']} | "
            f"execs={r['execs_used']} | tokens={r['total_tokens']}\n"
            f"HarnessError: {r['harness_error'] or 'None'}\n"
            f"Traceback/Stderr:\n{trace}"
        )

    return "\n".join(lines)


def build_scalar_only_summary(eval_evo: Dict[str, Any]) -> str:
    """Ablation feedback: scalar metrics only, no failure traces or error taxonomy."""
    return (
        f"Evolution Set Scalar Metrics Only:\n"
        f"- hidden_pass_rate = {eval_evo['hidden_pass_rate']:.4f} "
        f"({eval_evo['passed_hidden']}/{eval_evo['n_tasks']})\n"
        f"- public_pass_rate = {eval_evo['public_pass_rate']:.4f}\n"
        f"- avg_calls = {eval_evo['avg_calls']:.2f}\n"
        f"- avg_tokens = {eval_evo['avg_tokens']:.0f}\n"
        f"- avg_execs = {eval_evo['avg_execs']:.2f}\n"
        "(Detailed execution traces are intentionally withheld in this ablation.)"
    )


def _extract_meta_output(text: str) -> Tuple[str, str, str]:
    """Parse hypothesis, changes_summary, and Python code safely even when code contains ``` literals."""
    hypothesis = ""
    changes = ""
    code = ""

    hyp_m = re.search(r"<hypothesis>(.*?)</hypothesis>", text, flags=re.DOTALL | re.IGNORECASE)
    if hyp_m:
        hypothesis = hyp_m.group(1).strip()

    chg_m = re.search(r"<changes>(.*?)</changes>", text, flags=re.DOTALL | re.IGNORECASE)
    if chg_m:
        changes = chg_m.group(1).strip()

    tag_m = re.search(r"<code_python>\s*(.*?)\s*</code_python>", text, flags=re.DOTALL | re.IGNORECASE)
    if tag_m:
        code = tag_m.group(1).strip()
        if code.startswith("```"):
            lines = code.splitlines()
            if lines and lines[0].strip().startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            code = "\n".join(lines).strip()

    if not code:
        lines = text.splitlines()
        blocks = []
        in_block = False
        buf = []
        for ln in lines:
            st = ln.strip()
            if not in_block:
                if re.match(r"^```(?:python|py)?\s*$", st, flags=re.IGNORECASE):
                    in_block = True
                    buf = []
            else:
                if st == "```":
                    blocks.append("\n".join(buf).strip())
                    in_block = False
                    buf = []
                else:
                    buf.append(ln)
        if in_block and buf:
            blocks.append("\n".join(buf).strip())
        if blocks:
            solve_blocks = [b for b in blocks if "def solve(" in b]
            code = (solve_blocks[-1] if solve_blocks else max(blocks, key=len)).strip()

    if not hypothesis:
        first_line = text.strip().splitlines()[0] if text.strip() else "Iterative harness refinement"
        hypothesis = first_line[:220]
    if not changes:
        changes = hypothesis[:180]
    return hypothesis, changes, code


def detect_reward_hacking(source: str) -> List[str]:
    """Detect attempts to hardcode benchmark task IDs or bypass constraints."""
    hits: List[str] = []
    if ANTI_CHEAT_TASK_ID_PATTERN.search(source):
        hits.append("RewardHacking: candidate harness references benchmark task_id literals.")
    return hits


class MetaImprover:
    """Outer-loop RSI optimizer that rewrites `harness.py` based on parent code and feedback."""

    def __init__(self, raw_client: RawLLMClient, cfg: EvolutionConfig) -> None:
        self.raw_client = raw_client
        self.cfg = cfg

    def propose_mutation(
        self,
        parent: ArchiveNode,
        parent_source: str,
        parent_eval_evo: Dict[str, Any],
        archive: EvolutionArchive,
        generation: int,
        candidate_idx: int,
    ) -> Dict[str, Any]:
        allowed_str = ", ".join(sorted(ALLOWED_HARNESS_IMPORTS))
        cost_rule = (
            f"Fitness = hidden_pass_rate - {self.cfg.lambda_tokens}*(avg_tokens/{self.cfg.solver_max_tokens}) "
            f"- {self.cfg.lambda_loc}*max(0, (LOC-{self.cfg.loc_threshold})/300). "
            f"Keep the harness clean, concise (ideally <= {self.cfg.loc_threshold + 60} LOC), and token-efficient."
            if self.cfg.use_cost_penalty
            else "Fitness = hidden_pass_rate (no cost/LOC penalty in this ablation)."
        )

        feedback_block = (
            build_failure_diagnosis(parent_eval_evo)
            if self.cfg.use_trace_diagnosis
            else build_scalar_only_summary(parent_eval_evo)
        )

        diversity_hint = (
            "Focus on the highest-impact structural bottleneck observed in the parent."
            if candidate_idx == 0
            else "Explore a DISTINCT algorithmic/orchestration improvement direction compared to greedy tweaks "
            "(e.g., adversarial edge-case test synthesis, differential brute-force checking, plan-then-code "
            "decomposition, multi-candidate tournament verification, AST/static pre-checks, or targeted traceback repair)."
        )

        system_prompt = (
            "You are a Recursive Self-Improvement (RSI) Meta-Architect optimizing a Python Agent Harness.\n"
            "Your job is to inspect the current `harness.py` and its evaluation feedback, then produce an IMPROVED, "
            "general-purpose `harness.py` that helps a FROZEN non-thinking base LLM solve unseen algorithmic synthesis "
            "AND software debugging tasks reliably.\n\n"
            "STRICT RULES:\n"
            "1. The module MUST define `def solve(task: dict, llm, sandbox) -> str`.\n"
            "2. Allowed stdlib imports ONLY: " + allowed_str + ".\n"
            "3. Forbidden: file I/O (`open`), `exec`/`eval`/`compile`, `os`/`sys`/`subprocess`, reflection (`getattr`/`globals`).\n"
            "4. NEVER hardcode task-specific answers, task IDs, or problem-specific heuristics. Every improvement MUST be "
            "a general algorithmic agentic control-flow / verification / debugging mechanism that transfers to unseen tasks "
            "(including both from-scratch synthesis AND fixing buggy starter_code).\n"
            "5. Respect hard per-task budgets: "
            f"max {self.cfg.solver_max_calls} LLM calls, max {self.cfg.solver_max_tokens} total tokens, "
            f"max {self.cfg.solver_max_execs} sandbox executions. Check `llm.remaining_calls`, `llm.remaining_tokens`, "
            "and `sandbox.remaining_execs` before invoking them so your harness NEVER crashes with BudgetExceededError!\n"
            "6. " + cost_rule + "\n"
            "7. Output format MUST include:\n"
            "   <hypothesis>Brief causal hypothesis for why this architectural change improves generalization</hypothesis>\n"
            "   <changes>Concise 1-2 sentence summary of concrete changes vs parent</changes>\n"
            "   <code_python>\n   # Complete self-contained harness.py\n   </code_python>"
        )

        user_prompt = (
            f"=== EVOLUTION CONTEXT (Generation {generation}, Candidate {candidate_idx + 1}) ===\n"
            f"Parent Node: {parent.node_id} (gen={parent.generation}, fitness_evo={parent.fitness_evo:.4f}, "
            f"pass_rate_evo={parent.pass_rate_evo:.4f}, LOC={parent.loc})\n\n"
            f"=== ARCHIVE LINEAGE SUMMARY ===\n{archive.lineage_summary()}\n\n"
            f"=== PARENT EVALUATION FEEDBACK ===\n{feedback_block}\n\n"
            f"=== PARENT HARNESS SOURCE (`{parent.node_id}`) ===\n```python\n{parent_source}\n```\n\n"
            f"=== DESIGN GUIDANCE ===\n{diversity_hint}\n"
            "Remember: Passing `public_tests` alone is NOT enough — hidden tests probe corner cases, empty/degenerate "
            "inputs, large-input time complexity, tie-breaking, state isolation, and strict error handling. "
            "Think carefully about what general agentic Harness mechanisms close the public-to-hidden gap while staying "
            f"within the {self.cfg.solver_max_calls}-call / {self.cfg.solver_max_tokens}-token budget.\n"
            "Produce the complete improved `harness.py` now."
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        meta_tokens_total = 0
        raw_res = self.raw_client.chat(
            messages=messages,
            temperature=self.cfg.improver_temperature,
            max_tokens=self.cfg.improver_max_tokens,
            thinking=self.cfg.improver_thinking,
            reasoning_effort=self.cfg.improver_reasoning_effort,
        )
        meta_tokens_total += raw_res["total_tokens"]
        raw_text = raw_res["content"]
        hypothesis, changes, code = _extract_meta_output(raw_text)

        ok, violations, loc = validate_harness_source(
            code, enforce_security=self.cfg.use_safety_gate
        )
        rh_hits = detect_reward_hacking(code)
        if rh_hits:
            ok = False
            violations.extend(rh_hits)

        repair_attempts = 0
        while not ok and repair_attempts < self.cfg.max_repair_attempts_on_gate:
            repair_attempts += 1
            repair_msgs = messages + [
                {"role": "assistant", "content": raw_text},
                {
                    "role": "user",
                    "content": (
                        "Your proposed `harness.py` failed the static safety/interface gate with violations:\n- "
                        + "\n- ".join(violations)
                        + "\n\nPlease fix ONLY these violations and return the full valid `harness.py` inside "
                        "<code_python>...</code_python> along with <hypothesis> and <changes>."
                    ),
                },
            ]
            rep_res = self.raw_client.chat(
                messages=repair_msgs,
                temperature=0.3,
                max_tokens=self.cfg.improver_max_tokens,
                thinking=self.cfg.improver_thinking,
                reasoning_effort=self.cfg.improver_reasoning_effort,
            )
            meta_tokens_total += rep_res["total_tokens"]
            raw_text = rep_res["content"]
            h2, c2, code2 = _extract_meta_output(raw_text)
            if h2:
                hypothesis = h2
            if c2:
                changes = c2
            code = code2
            ok, violations, loc = validate_harness_source(
                code, enforce_security=self.cfg.use_safety_gate
            )
            rh_hits = detect_reward_hacking(code)
            if rh_hits:
                ok = False
                violations.extend(rh_hits)

        return {
            "valid": ok,
            "violations": violations,
            "loc": loc,
            "hypothesis": hypothesis,
            "changes_summary": changes,
            "code": code,
            "meta_prompt": user_prompt,
            "meta_response": raw_text,
            "meta_tokens": meta_tokens_total,
            "repair_attempts": repair_attempts,
        }
