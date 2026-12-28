"""
Generation 3 Harness — Conditional Repair.

Contract:
    def solve(task: dict, llm, sandbox) -> str

Core strategy:
  1. Single-shot generation with an edge-case-aware system prompt, including
     starter_code (if any) and public_tests (to clarify I/O formats).
  2. ONLY IF public_tests exist and the initial code fails them, one gated
     repair round is performed with compact failure feedback.
  3. Repair is accepted only if the candidate also passes public tests.
     Otherwise the original code is retained.

This keeps the baseline's hidden pass rate on the ~94% of tasks that already
pass public tests, while giving the small subset that fail a single
verifier-gated chance to recover.
"""

import re

HARNESS_VERSION = "gen_3_conditional_repair"
HARNESS_NOTES = (
    "Single-shot generation with edge-case-aware prompt + public_tests in context; "
    "conditional single-round repair ONLY when public tests fail."
)

_BLOCK_RE = re.compile(r"^```(?:python|py)?\s*$", flags=re.IGNORECASE)


def _extract_code(text: str) -> str:
    """Extract the largest fenced Python block from an LLM reply."""
    if not text:
        return ""
    blocks = []
    in_block = False
    buf = []
    for ln in text.splitlines():
        st = ln.strip()
        if not in_block:
            if _BLOCK_RE.match(st):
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
    return max(blocks, key=len).strip() if blocks else text.strip()


def _compact_feedback(res) -> str:
    """Return a short, informative failure excerpt from a sandbox result."""
    if not res:
        return ""
    err = (res.get("stderr") or "") + "\n" + (res.get("stdout") or "")
    lines = [ln.strip() for ln in err.splitlines() if ln.strip()]
    tail = lines[-4:] if lines else []
    return "\n".join(tail)[:700]


def _system_prompt() -> str:
    return (
        "You are an expert Python algorithm engineer. "
        "Write precise, self-contained, correct code that satisfies EVERY requirement in the specification. "
        "Before writing, explicitly reason about hidden corner cases that example tests may not cover: "
        "empty/degenerate inputs, None, negative/zero values, tie-breaking, ordering, unicode and "
        "special characters, quoting/escaping inside parsed formats, path/symlink resolution, "
        "numerical precision, and time/space complexity on large inputs. "
        "Do NOT simplify away requirements; implement them faithfully. "
        "Match the required function/class signature and exact return types/formats. "
        "Return ONLY valid Python inside a single ```python ... ``` block."
    )


def _build_user_message(task: dict) -> str:
    parts = [task["prompt"]]
    if task.get("starter_code"):
        parts.append(
            "Existing code to fix or reuse:\n```python\n"
            + task["starter_code"]
            + "\n```"
        )
    if task.get("public_tests"):
        parts.append(
            "Example tests (they may only cover basic cases; hidden tests will probe "
            "corner cases like empty inputs, boundaries, ties, unicode, etc.):\n"
            "```python\n"
            + task["public_tests"]
            + "\n```"
        )
    return "\n\n".join(parts)


def _run_tests(sandbox, code: str, tests: str):
    """Best-effort sandbox execution; returns the sandbox result dict or None."""
    try:
        return sandbox.run_code(code, tests, timeout=3.0)
    except Exception:
        return None


def solve(task: dict, llm, sandbox) -> str:
    system = _system_prompt()
    user_msg = _build_user_message(task)

    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user_msg},
    ]
    code = _extract_code(llm.generate(messages, temperature=0.2, max_tokens=2600))
    if not code:
        return code

    public_tests = task.get("public_tests") or ""
    if not public_tests:
        return code

    # Gating: only attempt repair if we have budget for a real verification
    # and a single repair call. This protects already-passing tasks from
    # accidental regressions caused by ungated multi-round repair.
    if (
        sandbox.remaining_execs < 1
        or llm.remaining_calls < 1
        or llm.remaining_tokens < 1500
    ):
        return code

    initial_res = _run_tests(sandbox, code, public_tests)
    if initial_res is None:
        return code
    if initial_res.get("passed"):
        # Public tests pass -> keep initial code untouched.
        return code

    # Conditional repair round with compact failure info.
    fb = _compact_feedback(initial_res)
    repair_user = (
        "Your previous code failed the example tests. Diagnose the bug(s), fix them so "
        "all examples pass, AND make sure hidden corner cases are handled faithfully. "
        "Return ONLY the full corrected Python module inside a ```python ... ``` block.\n\n"
        "Problem:\n"
        + task["prompt"]
        + "\n\n"
        + ("Existing code context:\n```python\n" + task["starter_code"] + "\n```\n\n"
           if task.get("starter_code") else "")
        + "Previous code:\n```python\n"
        + code
        + "\n```\n\n"
        + "Failure excerpt:\n```\n"
        + fb
        + "\n```"
    )
    repair_msgs = [
        {"role": "system", "content": system},
        {"role": "user", "content": repair_user},
    ]
    candidate = _extract_code(
        llm.generate(repair_msgs, temperature=0.2, max_tokens=2600)
    )
    if not candidate or len(candidate) < 15:
        return code

    # Verify candidate does not regress on public tests before adopting it.
    if sandbox.remaining_execs < 1:
        return code
    cand_res = _run_tests(sandbox, candidate, public_tests)
    if cand_res and cand_res.get("passed"):
        return candidate
    return code