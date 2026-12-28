"""
Generation 6 Harness (verify-then-repair).

Contract:
    def solve(task: dict, llm, sandbox) -> str

Loop:
  1) Generate code with an edge-case-hardened system prompt.
  2) If `public_tests` is provided and sandbox budget allows, run them once.
  3) If they fail, make at most ONE targeted repair call feeding back
     (error_type, stderr, stdout) and return the repaired code.
All LLM/sandbox invocations are gated against remaining budgets.
"""

import re

HARNESS_VERSION = "gen_6_verify"

SYSTEM_PROMPT = (
    "You are an exacting Python engineer. Return ONLY a single self-contained "
    "```python``` code block implementing the required signature; no prose, no debug "
    "prints. Prioritise correctness on edge cases: empty / zero / negative inputs, "
    "boundary values, tie-breaking order, exact return types, strict error handling "
    "(raise only when the spec says to), and never assume inputs are non-empty or "
    "well-formed. Use only the Python standard library. Keep code clean and general - "
    "do not special-case test values."
)


def _extract_code(text: str) -> str:
    if not text:
        return ""
    blocks = []
    in_block = False
    buf = []
    for ln in text.splitlines():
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
    return (max(blocks, key=len) if blocks else text).strip()


def solve(task: dict, llm, sandbox) -> str:
    prompt = task.get("prompt", "") or ""
    starter = task.get("starter_code", "") or ""
    tests = task.get("public_tests", "") or ""
    entry = task.get("entry_point", "") or ""

    base_user = "Problem specification:\n" + prompt
    if starter:
        base_user += (
            "\n\nExisting buggy code (fix the bug while keeping the public API):\n"
            "```python\n" + starter + "\n```"
        )
    if entry:
        base_user += "\n\nRequired entry point (must be defined): " + entry

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": base_user},
    ]

    code = ""
    err_log = ""

    for attempt in range(2):
        if llm.remaining_calls <= 0 or llm.remaining_tokens < 500:
            break

        if attempt == 1:
            repair_user = (
                "Your previous attempt failed the public tests. Repair it.\n\n"
                "Previous code:\n```python\n" + code + "\n```\n\n"
                "Failure output:\n" + (err_log[:1000] or "(unknown)") + "\n\n"
                "Return the full corrected ```python``` module only (no prose). "
                "Before answering, re-check: empty/zero/negative inputs, boundary "
                "values, tie-breaking order, exact return types, strict error "
                "handling, non-empty-input assumptions, time complexity."
            )
            messages = [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": repair_user},
            ]
            temp = 0.1
        else:
            temp = 0.2

        cap = min(2200, max(600, llm.remaining_tokens // 3))
        try:
            resp = llm.generate(messages, temperature=temp, max_tokens=cap)
        except Exception as exc:
            err_log = "LLM error: " + str(exc)
            break

        code = _extract_code(resp)
        if not code:
            err_log = "Empty code returned by model."
            continue

        if not tests or sandbox.remaining_execs <= 0:
            return code

        try:
            res = sandbox.run_code(code, test_code=tests, timeout=4.0)
        except Exception as exc:
            err_log = "Sandbox error: " + str(exc)
            continue

        if res.get("passed"):
            return code

        err_log = "\n".join(
            p for p in [
                res.get("error_type") or "",
                res.get("stderr") or "",
                res.get("stdout") or "",
            ] if p
        ).strip()
        if res.get("timed_out"):
            err_log = "TIMED OUT. " + err_log

    return code