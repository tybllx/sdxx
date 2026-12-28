import re

HARNESS_VERSION = "gen_1_self_repair_review"
HARNESS_NOTES = (
    "Sandbox-verified iterative repair + adversarial edge-case review pass; "
    "total LLM calls capped at 4 (initial, up to 2 repairs, 1 review)."
)

EDGE_CASES = (
    "Before finalizing, mentally verify these categories of edge cases (public tests rarely cover all of them): "
    "empty/degenerate inputs (empty string, empty list/dict, zero); whitespace preservation vs. stripping "
    "(leading whitespace before comments, trailing spaces inside quoted fields); delimiters and quotes "
    "(escaped quotes, a delimiter or comment char INSIDE a quoted region, mixed quoting); "
    "tie-breaking and deterministic ordering when several keys are equal; boundary values (0, 1, negative, "
    "max_jobs/limit=0 or >=len); off-by-one indices in slicing/joins/splits; recursion depth on nested input; "
    "strict-mode vs. lenient behavior and exact exception types; preserving the required return type "
    "(list vs tuple vs dict and its key ordering); state isolation across repeated calls if any helper "
    "uses mutable defaults, module-level state, or memoization caches."
)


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


def _summarize_error(result):
    if not result:
        return "No result returned from sandbox."
    err = result.get("stderr") or ""
    if not err:
        err = result.get("error_type") or "Assertion failed (no stderr)."
    lines = err.strip().splitlines()
    if len(lines) > 26:
        lines = lines[-26:]
    out = "\n".join(lines)
    if len(out) > 1600:
        out = out[-1600:]
    return out or "Assertion failed."


def _build_initial_messages(task):
    prompt = task.get("prompt", "")
    starter = task.get("starter_code", "") or ""
    sys_msg = (
        "You are an expert Python programmer. Return ONLY valid, self-contained Python code in a single "
        "```python ... ``` block that fully satisfies the specification. " + EDGE_CASES
    )
    user = prompt
    if starter.strip():
        user += "\n\nExisting (possibly buggy) code that must be fixed:\n```python\n" + starter + "\n```"
    return [
        {"role": "system", "content": sys_msg},
        {"role": "user", "content": user},
    ]


def _build_repair_messages(prev_code, result, task):
    summary = _summarize_error(result)
    user = (
        "Your previous solution failed the public tests.\n\n"
        "Previous code:\n```python\n" + prev_code + "\n```\n\n"
        "Failure output (last lines):\n```\n" + summary + "\n```\n\n"
        + EDGE_CASES + "\n\n"
        "Return the complete corrected Python code in a single ```python ... ``` block. "
        "Fix the exact failure first, then check the other edge-case categories."
    )
    return [
        {"role": "system", "content": "You are an expert Python programmer performing a focused bug-fix iteration."},
        {"role": "user", "content": user},
    ]


def _build_review_messages(code, task):
    prompt = task.get("prompt", "")
    user = (
        "Here is your current solution:\n```python\n" + code + "\n```\n\n"
        "Re-read the original specification carefully:\n" + prompt + "\n\n"
        + EDGE_CASES + "\n\n"
        "Audit the code line-by-line against the spec and the checklist above. "
        "If you find any bug or missing edge-case handling, return the complete corrected code in a "
        "```python ... ``` block. If the code is already correct, echo it unchanged."
    )
    return [
        {"role": "system", "content": "You are a meticulous code reviewer specializing in edge cases and bug hunting."},
        {"role": "user", "content": user},
    ]


def _run_tests(code, tests, sandbox):
    if not tests or sandbox.remaining_execs <= 0:
        return None
    try:
        return sandbox.run_code(code, test_code=tests, timeout=3.0)
    except Exception:
        return None


def solve(task: dict, llm, sandbox) -> str:
    tests = task.get("public_tests", "") or ""
    can_run = bool(tests) and sandbox.remaining_execs > 0

    if llm.remaining_calls <= 0 or llm.remaining_tokens < 2000:
        return ""

    def _gen(msgs, max_tokens):
        if llm.remaining_calls <= 0 or llm.remaining_tokens < max_tokens + 250:
            return None
        try:
            return llm.generate(msgs, temperature=0.2, max_tokens=max_tokens)
        except Exception:
            return None

    # --- Initial generation ---
    resp = _gen(_build_initial_messages(task), 1800)
    if not resp:
        return ""
    code = _extract_code(resp)
    if not code:
        return ""

    # --- Verify against public tests ---
    result = None
    passed = not can_run  # if we cannot run tests, arm the review pass
    if can_run:
        result = _run_tests(code, tests, sandbox)
        passed = bool(result and result.get("passed"))

    # --- Repair loop (up to 2 rounds) ---
    for _ in range(2):
        if passed or not can_run:
            break
        if llm.remaining_calls <= 0 or sandbox.remaining_execs <= 0:
            break
        resp = _gen(_build_repair_messages(code, result, task), 1500)
        if not resp:
            break
        new_code = _extract_code(resp)
        if not new_code:
            break
        code = new_code
        result = _run_tests(code, tests, sandbox)
        passed = bool(result and result.get("passed"))

    # --- Adversarial edge-case review pass ---
    if passed and llm.remaining_calls > 0 and llm.remaining_tokens >= 2600:
        resp = _gen(_build_review_messages(code, task), 1700)
        if resp:
            reviewed = _extract_code(resp)
            if reviewed and reviewed != code:
                if can_run and sandbox.remaining_execs > 0:
                    r2 = _run_tests(reviewed, tests, sandbox)
                    if r2 and r2.get("passed"):
                        code = reviewed
                else:
                    code = reviewed

    return code