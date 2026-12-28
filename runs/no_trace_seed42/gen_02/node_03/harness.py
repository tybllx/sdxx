import re

HARNESS_VERSION = "gen_2_dual_adversarial"

_SYS = (
    "You are an expert Python programmer. Write clean, self-contained Python code that "
    "satisfies the specification EXACTLY. Hidden tests probe: empty/degenerate inputs, "
    "single-element inputs, duplicates, ties, negative/zero values, boundary sizes, "
    "large-input time complexity, mutable-default arguments, state leakage across "
    "repeated calls, and strict error handling. Use only the Python standard library. "
    "Return ONLY a single ```python ... ``` block containing the complete solution."
)
_ADV_SYS = (
    "You are a Python test engineer. Return ONLY one ```python ... ``` block of "
    "top-level assertions (no pytest, no redefinition of the solution)."
)


def _extract_code(text, entry=None):
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if not blocks:
        return text.strip()
    if entry:
        for b in blocks:
            if ("def " + entry) in b or ("class " + entry) in b:
                return b.strip()
    return max(blocks, key=len).strip()


def _rem_calls(llm):
    try:
        return llm.remaining_calls
    except Exception:
        return 10 ** 9


def _rem_tokens(llm):
    try:
        return llm.remaining_tokens
    except Exception:
        return 10 ** 9


def _rem_execs(sandbox):
    try:
        return sandbox.remaining_execs
    except Exception:
        return 10 ** 9


def _call(llm, messages, max_tokens, temp=0.2):
    try:
        if _rem_calls(llm) <= 0:
            return None
        rt = _rem_tokens(llm)
        if rt <= 400:
            return None
        mt = max_tokens if rt >= 10 ** 8 else min(max_tokens, max(400, rt - 200))
        return llm.generate(messages, temperature=temp, max_tokens=mt)
    except Exception:
        return None


def _run(sandbox, code, tests):
    try:
        if _rem_execs(sandbox) <= 0:
            return None
        return sandbox.run_code(code, tests, timeout=3.0)
    except Exception:
        return None


def _fmt_failure(res):
    if not res:
        return "no result"
    return (
        f"returncode={res.get('returncode')} timed_out={res.get('timed_out')} "
        f"error_type={res.get('error_type')}\n"
        f"STDOUT:\n{(res.get('stdout') or '')[-300:]}\n"
        f"STDERR:\n{(res.get('stderr') or '')[-600:]}"
    )


def _base_user(prompt, starter, tests):
    u = prompt
    if starter:
        u += "\n\nBuggy existing code to fix:\n```python\n" + starter + "\n```"
    if tests:
        u += "\n\nPublic tests that must pass:\n```python\n" + tests + "\n```"
    return u


def solve(task, llm, sandbox):
    task = task or {}
    entry = task.get("entry_point") or ""
    prompt = task.get("prompt") or ""
    tests = task.get("public_tests") or ""
    starter = task.get("starter_code") or ""
    base_user = _base_user(prompt, starter, tests)

    best = ""
    verified = not bool(tests)
    last_res = None

    # Phase A: generate + repair against public tests (up to 4 attempts)
    for attempt in range(4):
        if attempt == 0:
            user = base_user
        else:
            user = (
                base_user
                + "\n\nYour previous attempt:\n```python\n" + best
                + "\n```\n\nIt FAILED the public tests:\n" + _fmt_failure(last_res)
                + "\n\nCommon bug classes to check: wrong base case for empty/single-element "
                "input, off-by-one in loops, missing deduplication, wrong tie-breaking, "
                "mutable default arguments, missing error handling. Diagnose the bug and "
                "return the FULL corrected code in a single ```python ... ``` block."
            )
        resp = _call(
            llm,
            [{"role": "system", "content": _SYS}, {"role": "user", "content": user}],
            2200,
        )
        if resp is None:
            break
        code = _extract_code(resp, entry)
        if not code:
            continue
        best = code
        if not tests:
            verified = True
            break
        res = _run(sandbox, code, tests)
        if res is None:
            break
        if res.get("passed"):
            verified = True
            break
        last_res = res

    # Phase B: adversarial test synthesis + verification + repair (up to 2 rounds)
    adv_round = 0
    while (
        verified and best
        and adv_round < 2
        and _rem_calls(llm) >= 1
        and _rem_tokens(llm) >= 1200
        and _rem_execs(sandbox) >= 2
    ):
        adv_round += 1
        if adv_round == 1:
            focus = (
                "Focus on EDGE CASES: empty/degenerate input, single element, duplicates, "
                "ties, negative/zero values, boundary sizes, and strict error handling if "
                "the spec requires it."
            )
        else:
            focus = (
                "Focus on HARDER CORNERS: large inputs (check time complexity - avoid "
                "O(n^2) when O(n log n) is required), state isolation across repeated "
                "calls, mutable-default-argument pitfalls, deep recursion, and precise "
                "tie-breaking when multiple outputs are valid."
            )
        adv_user = (
            "Write a SHORT Python test script (10-30 lines). Execute the assertions at "
            "module top level (no pytest). Import only from the standard library. The "
            "script runs AFTER the solution, so the entry function is already in scope -- "
            "do NOT redefine it. " + focus + " Return ONLY one ```python ... ``` block.\n\n"
            "TASK SPEC:\n" + prompt
            + "\n\nCANDIDATE SOLUTION:\n```python\n" + best + "\n```"
        )
        resp_adv = _call(
            llm,
            [{"role": "system", "content": _ADV_SYS},
             {"role": "user", "content": adv_user}],
            700, temp=0.3,
        )
        adv_tests = _extract_code(resp_adv or "", entry)
        if not adv_tests or len(adv_tests.strip()) < 12:
            break
        ares = _run(sandbox, best, adv_tests)
        if ares is None:
            break
        if ares.get("passed"):
            # Current solution already survives this adversarial round; try next.
            continue

        # Try to repair: up to 2 fix attempts, accept only if BOTH public & adversarial pass
        fixed = False
        for fix_try in range(2):
            if not (_rem_calls(llm) >= 1 and _rem_tokens(llm) >= 1400 and _rem_execs(sandbox) >= 1):
                break
            fix_user = (
                "This solution passes the public tests but FAILS the additional tests "
                "below. Fix the solution so ALL tests (public + additional) pass. Keep "
                "the same entry function. Return ONLY the full corrected code in a "
                "single ```python ... ``` block.\n\n"
                "TASK SPEC:\n" + prompt
                + "\n\nCURRENT SOLUTION:\n```python\n" + best + "\n```"
                + "\n\nPUBLIC TESTS:\n```python\n" + tests + "\n```"
                + "\n\nADDITIONAL TESTS:\n```python\n" + adv_tests + "\n```"
                + "\n\nFAILURE:\n" + _fmt_failure(ares)
            )
            resp_fix = _call(
                llm,
                [{"role": "system", "content": _SYS},
                 {"role": "user", "content": fix_user}],
                2200, temp=0.2,
            )
            cand = _extract_code(resp_fix or "", entry)
            if not cand or cand == best:
                break
            pr = _run(sandbox, cand, tests)
            if not pr or not pr.get("passed"):
                last_res = pr
                continue
            ar = _run(sandbox, cand, adv_tests)
            if ar is None:
                break
            if ar.get("passed"):
                best = cand
                fixed = True
                break
            ares = ar
        if fixed:
            # Continue to the second adversarial round to find any remaining gaps.
            continue
        # Could not fix; stop adversarial loop to conserve budget.
        break

    if not best:
        best = starter
    return best