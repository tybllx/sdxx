import re

HARNESS_VERSION = "gen_4_multi_adversarial"

_SYS = (
    "You are an expert Python programmer. Write clean, self-contained, deterministic Python "
    "code that satisfies the specification exactly. Handle ALL corner cases: empty/degenerate "
    "inputs, single-element inputs, negative/zero values, duplicates, tie-breaking, boundary "
    "sizes, large-input time complexity, and strict error handling. Do NOT mutate input "
    "arguments. Keep the required entry function/class name and signature EXACTLY unchanged. "
    "Use only the Python standard library and include every required import. "
    "Return ONLY a single ```python ... ``` block containing the complete solution."
)

_TEST_SYS = (
    "You are a meticulous Python test engineer. Output ONLY one ```python ... ``` block "
    "of top-level assert statements (no pytest, no redefinition of the solution function). "
    "The script is concatenated AFTER the solution, so the solution entry function is "
    "already in scope - do NOT redefine it."
)

_CHECKLIST_A = (
    "FOCUS CATEGORIES (use 10-30 lines of top-level assert statements): "
    "(1) empty/degenerate input, (2) single element, (3) duplicates and ties, "
    "(4) negative and zero values, (5) boundary sizes / sparse inputs."
)

_CHECKLIST_B = (
    "FOCUS CATEGORIES (use 10-30 lines of top-level assert statements): "
    "(1) large input (time complexity - avoid O(n^2) blowups), "
    "(2) input immutability (deep-compare inputs before/after the call), "
    "(3) strict exception type/behavior if the spec requires errors, "
    "(4) tie-breaking / deterministic output ordering, "
    "(5) state isolation across repeated calls."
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


def _extract_tests(text):
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, re.DOTALL | re.IGNORECASE)
    cand = max(blocks, key=len) if blocks else text
    return cand.strip()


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


def _base_user(prompt, starter, tests, entry):
    u = prompt
    if entry:
        u += f"\n\nRequired entry function/class name: {entry}"
    if starter:
        u += "\n\nBuggy existing code to fix:\n```python\n" + starter + "\n```"
    if tests:
        u += "\n\nPublic tests that must pass:\n```python\n" + tests + "\n```"
    return u


def _adv_user(prompt, code, checklist):
    return (
        "Write a short Python test script with top-level assert statements "
        "(no pytest, no unittest). Import only from the standard library. The script is "
        "concatenated AFTER the solution, so the entry function is already in scope - do "
        "NOT redefine it.\n\n"
        + checklist +
        "\n\nTASK SPEC:\n" + prompt +
        "\n\nCURRENT SOLUTION:\n```python\n" + code + "\n```"
    )


def _synthesize_tests(llm, prompt, code, checklist):
    resp = _call(
        llm,
        [{"role": "system", "content": _TEST_SYS},
         {"role": "user", "content": _adv_user(prompt, code, checklist)}],
        900, temp=0.3,
    )
    return _extract_tests(resp) if resp else ""


def _repair_with_extra(llm, prompt, best, tests, adv, ares, entry):
    fix_user = (
        "This solution passes the public tests but FAILS additional edge-case tests. "
        "Fix the solution so ALL tests (public + edge-case) pass. Keep the entry function "
        "name and signature unchanged, and return ONLY the full corrected code in a single "
        "```python ... ``` block.\n\nTASK SPEC:\n" + prompt
    )
    if entry:
        fix_user += f"\n\nRequired entry function/class name: {entry}"
    fix_user += "\n\nCURRENT SOLUTION:\n```python\n" + best + "\n```"
    if tests:
        fix_user += "\n\nPUBLIC TESTS:\n```python\n" + tests + "\n```"
    fix_user += (
        "\n\nEDGE-CASE TESTS:\n```python\n" + adv + "\n```"
        "\n\nFAILURE:\n" + _fmt_failure(ares)
    )
    resp = _call(
        llm,
        [{"role": "system", "content": _SYS}, {"role": "user", "content": fix_user}],
        2200, temp=0.2,
    )
    return _extract_code(resp, entry) if resp else ""


def solve(task: dict, llm, sandbox) -> str:
    entry = task.get("entry_point") or ""
    prompt = task.get("prompt") or ""
    tests = task.get("public_tests") or ""
    starter = task.get("starter_code") or ""
    base_user = _base_user(prompt, starter, tests, entry)

    best = ""
    verified = False
    last_res = None

    # Phase A: generate/repair loop against public tests (up to 3 attempts).
    for attempt in range(3):
        if attempt == 0 or not best:
            user = base_user
        else:
            user = (
                base_user + "\n\nYour previous attempt:\n```python\n" + best +
                "\n```\n\nIt FAILED the public tests:\n" + _fmt_failure(last_res) +
                "\n\nDiagnose the root cause and return the FULL corrected code in a "
                "single ```python ... ``` block. Do not include test code."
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

    # Phase B: multi-round adversarial test synthesis -> verify -> repair.
    if verified and best:
        for checklist in (_CHECKLIST_A, _CHECKLIST_B):
            if _rem_calls(llm) < 1 or _rem_tokens(llm) < 1200 or _rem_execs(sandbox) < 1:
                break
            adv = _synthesize_tests(llm, prompt, best, checklist)
            if not adv or "assert" not in adv:
                continue
            ares = _run(sandbox, best, adv)
            if ares is None or ares.get("passed"):
                continue
            # Need: 1 call for repair, 2 execs (public + adv) for verification.
            if _rem_calls(llm) < 1 or _rem_execs(sandbox) < 2:
                break
            cand = _repair_with_extra(llm, prompt, best, tests, adv, ares, entry)
            if not cand or cand == best:
                continue
            pr = _run(sandbox, cand, tests) if tests else {"passed": True}
            if not (pr and pr.get("passed")):
                continue
            ar = _run(sandbox, cand, adv)
            if ar and ar.get("passed"):
                best = cand

    if not best:
        best = starter
    return best