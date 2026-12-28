"""
Gen 2 Candidate 1 harness.

Contract:
    def solve(task, llm, sandbox) -> str

Strategy:
    1. Single high-quality generation with an edge-case-oriented system prompt
       (matches the parent's strength; no schema bloat).
    2. Run visible tests in the sandbox only when public tests exist.
    3. If visible tests fail AND budgets permit, do ONE repair turn with the
       failure traceback so the model can fix genuine logic bugs.
    4. Never exceed budgets; read remaining_* before any invocation.
"""

import re

HARNESS_VERSION = "gen_2_c1"


def _extract_code(text: str) -> str:
    if not text:
        return ""
    lines = text.splitlines()
    blocks, in_block, buf = [], False, []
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


_SYSTEM = (
    "You are an expert Python engineer. Return ONLY valid, self-contained Python "
    "code in a ```python ... ``` block, defining the exact required signature. "
    "Handle corner cases rigorously: empty and degenerate inputs, single-element "
    "inputs, tie-breaking and ordering rules, duplicate handling, state isolation "
    "between calls, mutation of caller-provided structures, and error conditions "
    "exactly as specified. No prose, no comments outside the code block."
)


def _user_prompt(task: dict, extra: str = "") -> str:
    parts = [task["prompt"]]
    if task.get("starter_code"):
        parts.append(
            "Existing code to fix:\n```python\n" + task["starter_code"] + "\n```"
        )
    if extra:
        parts.append(extra)
    return "\n\n".join(parts)


def solve(task: dict, llm, sandbox) -> str:
    messages = [
        {"role": "system", "content": _SYSTEM},
        {"role": "user", "content": _user_prompt(task)},
    ]
    response = llm.generate(messages, temperature=0.2, max_tokens=2200)
    code = _extract_code(response)

    public_tests = (task.get("public_tests") or "").strip()
    if not public_tests:
        return code

    # Need room for at least one verify exec AND a possible repair call.
    if sandbox.remaining_execs < 2 or llm.remaining_calls < 1 or llm.remaining_tokens < 2500:
        return code

    result = sandbox.run_code(code, public_tests, timeout=3.0)
    if result.get("passed"):
        return code

    stderr = (result.get("stderr") or "")[-1200:]
    diag = (
        "Your previous code failed the visible tests. Fix the logic bug "
        "(pay special attention to edge cases: empty/degenerate inputs, "
        "tie-breaking, state isolation, mutation of inputs) and return the "
        "full corrected Python file only.\n\n"
        "Failure traceback:\n" + stderr
    )
    messages.append({"role": "assistant", "content": code})
    messages.append({"role": "user", "content": diag})

    response2 = llm.generate(messages, temperature=0.2, max_tokens=2200)
    code2 = _extract_code(response2)
    return code2 if code2 else code