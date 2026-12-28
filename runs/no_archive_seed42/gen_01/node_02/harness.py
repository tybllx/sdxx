"""
Generation 1 Candidate 2 Harness.

Architecture:
  Phase A: Structured edge-case / invariant analysis of the specification.
  Phase B: Code generation conditioned on the Phase-A analysis.
  Phase C: Public-test verification via sandbox (at most once, only if budget allows).
  Phase D: Single bounded repair round iff public tests fail and budget remains.

Design rationale: the base model reliably implements the happy path but misses
corner semantics (empty inputs, whitespace, tie-breaking, strict/lenient modes).
Enumerating edge cases BEFORE coding is a generalizable mechanism that transfers
across parser/DSL, stateful, algorithmic, and transformation tasks.
"""

import re

HARNESS_VERSION = "gen_1_cand_2"
HARNESS_NOTES = (
    "Plan-then-code decomposition (edge-case enumeration before generation) + "
    "single bounded repair round triggered only by public-test failure."
)

_SYS = (
    "You are an expert Python engineer. Follow the specification literally, "
    "especially edge-case semantics (empty/degenerate inputs, ties, whitespace, "
    "ordering, strict/lenient modes, error handling). Prefer clarity and "
    "correctness over cleverness. Only return complete, self-contained code."
)


def _extract_code(text: str) -> str:
    if not text:
        return ""
    blocks = re.findall(
        r"```(?:python|py)?\s*\n(.*?)```",
        text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if blocks:
        return max(blocks, key=len).strip() + "\n"
    # Fallback: if no fence, still try to keep the whole text.
    return text.strip() + "\n"


def _short_err(res: dict) -> str:
    if not res or res.get("skipped"):
        return ""
    if res.get("timed_out"):
        return "Execution timed out: possible infinite loop or missing termination."
    stderr = res.get("stderr") or ""
    lines = [l for l in stderr.splitlines() if l.strip()]
    if lines:
        return "\n".join(lines[-8:])
    out = res.get("stdout") or ""
    return out[-400:]


def _analysis_prompt(task: dict) -> str:
    starter = task.get("starter_code") or ""
    parts = [
        "Analyze the SPECIFICATION below and produce a COMPACT structured analysis. "
        "Do NOT write full solution code yet. Output EXACTLY these sections:",
        "",
        "1) SIGNATURE: exact function/class name and parameter list.",
        "2) CORE_RULES: the 3-6 most important behavioral rules.",
        "3) EDGE_CASES: exhaustive list of corner cases the specification implies "
        "(empty/degenerate inputs, None, ties, ordering, negative numbers, "
        "whitespace/indentation, comments, escaping, recursion, strict/lenient "
        "modes, error handling, state isolation). Be specific, not generic.",
        "4) TRAPS: pitfalls a naive implementation would miss (off-by-one, "
        "rounding, ordering stability, mutation of shared state, etc.).",
    ]
    if starter:
        parts.append("5) BUG_SUSPECTS: specific lines/patterns in STARTER_CODE that "
                     "likely violate the spec.")
    parts.append("\n=== SPECIFICATION ===\n" + task["prompt"])
    if starter:
        parts.append("\n=== STARTER_CODE (buggy, to fix) ===\n```python\n" + starter + "\n```")
    return "\n".join(parts)


def _code_prompt(task: dict, analysis: str) -> str:
    starter = task.get("starter_code") or ""
    parts = [task["prompt"]]
    if analysis:
        parts.append(
            "\n=== PRIOR ANALYSIS (your code MUST satisfy every EDGE_CASE and TRAP "
            "listed, and reproduce every CORE_RULE) ===\n" + analysis
        )
    if starter:
        parts.append("\n=== BUGGY STARTER CODE TO FIX ===\n```python\n" + starter + "\n```")
    parts.append(
        "\nReturn ONLY the complete Python module in a single ```python block. "
        "No explanation, no test code."
    )
    return "\n".join(parts)


def _repair_prompt(task: dict, code: str, analysis: str, failure: str) -> str:
    parts = [
        "The following Python code failed contract tests. Diagnose the ROOT CAUSE "
        "against the specification (not just the single failing test), then return "
        "a complete FIXED module.",
        "\n=== SPECIFICATION ===\n" + task["prompt"],
    ]
    if analysis:
        parts.append("\n=== ORIGINAL EDGE-CASE ANALYSIS ===\n" + analysis)
    parts.append("\n=== CURRENT CODE ===\n```python\n" + code + "\n```")
    parts.append("\n=== FAILURE TRACEBACK ===\n" + failure)
    parts.append(
        "\nReturn ONLY the complete fixed module in a single ```python block. "
        "Preserve all currently-passing behavior."
    )
    return "\n".join(parts)


def _run_public(code: str, task: dict, sandbox) -> dict:
    tests = task.get("public_tests") or ""
    if not tests or sandbox.remaining_execs <= 0:
        return {"skipped": True}
    try:
        return sandbox.run_code(code, test_code=tests) or {"skipped": True}
    except Exception as exc:  # never crash the harness
        return {"passed": False, "stderr": "HarnessExecError: " + str(exc)}


def _call(llm, user_text: str, max_tokens: int, temperature: float) -> str:
    if llm.remaining_calls < 1 or llm.remaining_tokens < 300:
        return ""
    try:
        return llm.generate(
            [{"role": "system", "content": _SYS}, {"role": "user", "content": user_text}],
            temperature=temperature,
            max_tokens=max_tokens,
        ) or ""
    except Exception:
        return ""


def solve(task: dict, llm, sandbox) -> str:
    # ---- Phase A: structured edge-case analysis (plan before code) ----
    analysis = ""
    if llm.remaining_calls >= 2 and llm.remaining_tokens >= 900:
        analysis = _call(llm, _analysis_prompt(task), max_tokens=700, temperature=0.1)

    # ---- Phase B: code generation conditioned on analysis ----
    response = _call(llm, _code_prompt(task, analysis), max_tokens=2400, temperature=0.15)
    code = _extract_code(response)
    if not code.strip():
        # Last-resort: try to salvage from analysis if the model happened to emit code
        code = _extract_code(analysis)

    # ---- Phase C: verify against public tests (single run) ----
    if not code.strip() or sandbox.remaining_execs <= 0:
        return code

    res = _run_public(code, task, sandbox)
    if res.get("skipped") or res.get("passed"):
        return code

    # ---- Phase D: single bounded repair round ----
    failure = _short_err(res)
    if not failure:
        return code
    if llm.remaining_calls < 1 or llm.remaining_tokens < 600:
        return code
    if sandbox.remaining_execs < 1:
        return code

    repair_response = _call(
        llm, _repair_prompt(task, code, analysis, failure),
        max_tokens=2400, temperature=0.1,
    )
    repaired = _extract_code(repair_response)
    if not repaired.strip() or repaired == code:
        return code

    # Accept repair if it fixes public tests, else keep whichever is more likely correct.
    res2 = _run_public(repaired, task, sandbox)
    if res2.get("skipped") or res2.get("passed"):
        return repaired
    # Both failed public: prefer the repair only if it seems materially different
    # (it targets a different failure mode and may fix hidden tests).
    if repaired.strip() != code.strip():
        return repaired
    return code