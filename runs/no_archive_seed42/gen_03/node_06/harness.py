"""
Gen-3 Harness: baseline generation + sandbox-gated edge-case hardening / repair.

Contract:
    def solve(task: dict, llm, sandbox) -> str
"""

import re

HARNESS_VERSION = "gen_3_harden_safe"
HARNESS_NOTES = (
    "Two-pass generation: baseline + sandbox-gated edge-case hardening/repair. "
    "Hardened version replaces base ONLY if it re-passes public tests. Budget-safe."
)


def _extract_code(text: str) -> str:
    if not text:
        return ""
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
        return max(blocks, key=len).strip()
    return text.strip()


def _sys_prompt() -> str:
    return (
        "You are an expert Python programmer. Return ONLY valid, concise, self-contained "
        "Python code inside a ```python ... ``` block that satisfies the specification. "
        "Do not include explanation or extra prose."
    )


def _safe_gen(llm, messages, max_tokens: int = 2200):
    """Budget-safe LLM call. Returns text or None (never raises)."""
    try:
        rem_calls = llm.remaining_calls
        rem_toks = llm.remaining_tokens
    except Exception:
        return None
    if rem_calls is None or rem_calls < 1:
        return None
    if rem_toks is None or rem_toks < 400:
        return None
    mt = max(400, min(max_tokens, int(rem_toks) - 200))
    try:
        return llm.generate(messages, temperature=0.2, max_tokens=mt)
    except Exception:
        return None


def _safe_run(sandbox, code: str, tests: str, timeout: float = 3.0):
    """Budget-safe sandbox exec. Returns result dict or None."""
    if not code:
        return None
    try:
        if sandbox.remaining_execs is not None and sandbox.remaining_execs < 1:
            return None
    except Exception:
        pass
    try:
        return sandbox.run_code(code, tests, timeout=timeout)
    except Exception:
        return None


def solve(task: dict, llm, sandbox) -> str:
    prompt = task.get("prompt", "") or ""
    starter = task.get("starter_code") or ""
    public_tests = task.get("public_tests") or ""

    # --- Build initial prompt ---
    base_user = prompt
    if public_tests:
        base_user += (
            "\n\nThe following visible tests will be used to check your solution. "
            "Your code MUST pass them:\n```python\n" + public_tests + "\n```"
        )
    if starter:
        base_user += (
            "\n\nExisting code to fix (do NOT ignore this; it may contain the "
            "hidden structure or bug):\n```python\n" + starter + "\n```"
        )

    # --- Pass 1: baseline generation ---
    resp = _safe_gen(
        llm,
        [
            {"role": "system", "content": _sys_prompt()},
            {"role": "user", "content": base_user},
        ],
        max_tokens=2400,
    )
    code = _extract_code(resp) if resp else ""

    # If no tests or no sandbox budget, return baseline
    if not code or not public_tests:
        return code

    res = _safe_run(sandbox, code, public_tests)
    base_passed = bool(res.get("passed")) if res else None

    # --- Pass 2a: edge-case hardening (only on pass) ---
    if base_passed is True:
        harden_user = (
            prompt
            + "\n\nYour current solution (already passes ALL visible tests):\n"
            + "```python\n" + code + "\n```"
            + "\n\nTask: Re-derive the specification carefully and harden your solution "
            "against EDGE CASES that hidden tests are likely to probe:\n"
            "  - empty / degenerate inputs (empty strings, empty lists, single-element)\n"
            "  - boundary values (zero, negative, max ints)\n"
            "  - tie-breaking and deterministic ordering rules\n"
            "  - whitespace and quote preservation in parsers\n"
            "  - normalization of paths, keys, or identifiers (especially special dict syntax)\n"
            "  - state isolation between repeated calls (no leaking mutable defaults)\n"
            "  - strict vs lenient error handling as specified\n"
            "  - large-input time complexity (avoid O(n^2) where avoidable)\n"
            "  - exact return types, tuple/list order, and rounding\n"
            "Return an improved COMPLETE solution that handles these while still passing "
            "all visible tests. Return ONLY the code in a ```python``` block."
        )
        resp2 = _safe_gen(
            llm,
            [
                {"role": "system", "content": _sys_prompt()},
                {"role": "user", "content": harden_user},
            ],
            max_tokens=2400,
        )
        code2 = _extract_code(resp2) if resp2 else ""
        if code2 and code2 != code:
            res2 = _safe_run(sandbox, code2, public_tests)
            if res2 and res2.get("passed"):
                # No-regression rule: adopt harden only if it still passes visible tests.
                code = code2

    # --- Pass 2b: repair (only on confirmed failure) ---
    elif base_passed is False:
        err = ""
        if res:
            err = (res.get("stderr") or res.get("stdout") or "")[-1200:]
        repair_user = (
            prompt
            + "\n\nThe visible tests were:\n```python\n" + public_tests + "\n```"
            + "\n\nYour previous solution FAILED the visible tests. Error output:\n"
            + "```\n" + err + "\n```\n\n"
            + "Previous code:\n```python\n" + code + "\n```\n\n"
            + "Fix the bug(s) and also guard against related edge cases "
            "(empty inputs, ties, whitespace, boundary values). "
            + "Return a COMPLETE corrected solution in a ```python``` block."
        )
        resp3 = _safe_gen(
            llm,
            [
                {"role": "system", "content": _sys_prompt()},
                {"role": "user", "content": repair_user},
            ],
            max_tokens=2400,
        )
        code3 = _extract_code(resp3) if resp3 else ""
        if code3:
            # Accept repaired code either way; it is at least as good as the failing base.
            code = code3

    return code