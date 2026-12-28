import re

HARNESS_VERSION = "gen_3_edge_verify_v2"

_SYS = (
    "You are an expert Python programmer. Write clean, self-contained Python code that "
    "satisfies the specification exactly. Handle all corner cases: empty/degenerate inputs, "
    "single-element inputs, negative/zero values, duplicates, ties, boundary sizes, "
    "large-input efficiency, mutable defaults, and strict error handling. Use only the "
    "Python standard library. Return ONLY a single ```python ... ``` block containing "
    "the complete solution."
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
        if rt <= 300:
            return None
        mt = max_tokens if rt >= 10 ** 8 else min(max_tokens, max(300, rt - 150))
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
        f"STDOUT:\n{(res.get('stdout') or '')[-400:]}\n"
        f"STDERR:\n{(res.get('stderr') or '')[-800:]}"
    )


def _base_user(prompt, starter, tests):
    u = prompt
    if starter:
        u += "\n\nBuggy existing code to fix:\n```python\n" + starter + "\n```"
    if tests:
        u += "\n\nPublic tests that must pass:\n```python\n" + tests + "\n```"
    return u


def solve(task: dict, llm, sandbox) -> str:
    entry = task.get("entry_point") or ""
    prompt = task.get("prompt") or ""
    tests = task.get("public_tests") or ""
    starter = task.get("starter_code") or ""
    base_user = _base_user(prompt, starter, tests)

    best = ""
    verified = not bool(tests)
    last_res = None

    # Phase A: generate + repair loop against public tests (fresh context per attempt)
    for attempt in range(3):
        if attempt == 0:
            user = base_user
        else:
            user = (
                base_user + "\n\nYour previous attempt:\n```python\n" + best +
                "\n```\n\nIt FAILED the public tests:\n" + _fmt_failure(last_res) +
                "\n\nDiagnose the bug and return the FULL corrected code in a single "
                "```python ... ``` block. Do not include test code."
            )
        resp = _call(
            llm,
            [{"role": "system", "content": _SYS}, {"role": "user", "content": user}],
            2400,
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

    # Phase B: adversarial edge-case synthesis rounds (up to 2, rotated focus)
    for round_idx in range(2):
        if not best:
            break
        if _rem_calls(llm) < 2 or _rem_tokens(llm) < 1500 or _rem_execs(sandbox) < 2:
            break
        if round_idx == 0:
            focus = (
                "empty/degenerate input, single element, duplicates/ties, negative/zero "
                "values, boundary sizes, and error handling if the spec requires it"
            )
        else:
            focus = (
                "large-input complexity sanity, state isolation across repeated calls, "
                "exact return types, and deterministic tie-breaking"
            )
        adv_user = (
            "Write a SHORT Python test script (10-30 lines). Execute the assertions at "
            "module top level (no pytest). Import only from the standard library. The "
            "script is concatenated AFTER the solution, so the entry function is already "
            "in scope — do NOT redefine it. Focus on ADVERSARIAL CASES: " + focus +
            ". Return ONLY a single ```python ... ``` block containing the assertions."
            "\n\nTASK SPEC:\n" + prompt +
            "\n\nCANDIDATE SOLUTION:\n```python\n" + best + "\n```"
        )
        resp_adv = _call(
            llm,
            [
                {"role": "system", "content": "You are a Python test engineer. Return ONLY one ```python ... ``` block of assertions."},
                {"role": "user", "content": adv_user},
            ],
            800, temp=0.3,
        )
        adv_tests = _extract_code(resp_adv or "", entry)
        if not adv_tests:
            continue
        ares = _run(sandbox, best, adv_tests)
        if ares is None:
            break
        if ares.get("passed"):
            continue
        if _rem_calls(llm) < 1 or _rem_tokens(llm) < 1500:
            break
        fix_user = (
            "This solution passes the public tests but FAILS the additional "
            "edge-case tests below. Fix the solution so ALL tests (public + "
            "edge-case) pass. Keep the same entry function. Return ONLY the full "
            "corrected code in a single ```python ... ``` block.\n\n"
            "TASK SPEC:\n" + prompt +
            "\n\nCURRENT SOLUTION:\n```python\n" + best + "\n```" +
            ("\n\nPUBLIC TESTS:\n```python\n" + tests + "\n```" if tests else "") +
            "\n\nEDGE-CASE TESTS:\n```python\n" + adv_tests + "\n```" +
            "\n\nFAILURE:\n" + _fmt_failure(ares)
        )
        resp_fix = _call(
            llm,
            [{"role": "system", "content": _SYS},
             {"role": "user", "content": fix_user}],
            2400, temp=0.2,
        )
        cand = _extract_code(resp_fix or "", entry)
        if cand and cand != best:
            if tests:
                pr = _run(sandbox, cand, tests)
                if not (pr and pr.get("passed")):
                    continue
            ar = _run(sandbox, cand, adv_tests)
            if ar and ar.get("passed"):
                best = cand

    if not best:
        best = starter
    return best