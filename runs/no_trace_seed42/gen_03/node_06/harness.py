import re

HARNESS_VERSION = "gen_4_differential_oracle"

_SYS = (
    "You are an expert Python programmer. Write clean, self-contained, deterministic Python "
    "code satisfying the specification exactly. Handle ALL corner cases: empty/degenerate "
    "inputs, single elements, negatives/zeros, duplicates, tie-breaking, boundary sizes, "
    "large-input time complexity, and strict error behavior. Do NOT mutate input arguments. "
    "Use only the Python standard library and include all required imports. "
    "Return ONLY a single ```python ... ``` block containing the complete solution."
)

_TEST_SYS = (
    "You are a meticulous Python test engineer. Output ONLY one ```python ... ``` block "
    "of top-level Python code that runs without pytest/unittest and exits with a non-zero "
    "status on the FIRST failing assertion (use bare `assert` statements). "
    "The block is concatenated AFTER the solution, so the entry function is already in "
    "scope - do NOT redefine it. Keep total runtime comfortably under 2 seconds."
)

_DIFF_GUIDE = (
    "Prefer a DIFFERENTIAL-ORACLE strategy when the task is algorithmic: write a naive "
    "brute-force reference implementation and verify the given solution against it on "
    "many small randomized inputs. Structure:\n"
    "  1. Define a slow but obviously-correct `ref` function (same signature as the "
    "solution).\n"
    "  2. Use a seeded RNG (e.g., random.Random(12345)) to generate 50-200 small random "
    "inputs, staying within limits that keep the whole script under 2 seconds.\n"
    "  3. For each input, assert solution(*inp) == ref(*inp) with an assertion message "
    "   containing the failing input, got, and expected.\n"
    "  4. Add explicit edge-case asserts: empty/degenerate input, single element, "
    "   duplicates and ties, negatives and zeros, boundary sizes.\n"
    "  5. Add an input-immutability assert (deepcopy inputs before/after the call).\n"
    "  6. End with print('ALL_OK').\n"
    "If the task is NOT amenable to brute-force (parsing, formatting, I/O, exotic APIs), "
    "instead synthesize 15-40 targeted asserts covering the same edge-case categories. "
    "Do NOT define the solution function; assume it is already defined."
)


def _extract_blocks(text):
    if not text:
        return []
    return re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, re.DOTALL | re.IGNORECASE)


def _extract_code(text, entry=None):
    blocks = _extract_blocks(text)
    if not blocks:
        return (text or "").strip()
    if entry:
        for b in blocks:
            if ("def " + entry) in b or ("class " + entry) in b:
                return b.strip()
    return max(blocks, key=len).strip()


def _extract_tests(text):
    blocks = _extract_blocks(text)
    if not blocks:
        return (text or "").strip()
    return max(blocks, key=lambda b: (b.count("assert"), len(b))).strip()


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
        f"STDERR:\n{(res.get('stderr') or '')[-1000:]}"
    )


def _base_user(prompt, starter, tests):
    u = prompt
    if starter:
        u += "\n\nBuggy existing code to fix:\n```python\n" + starter + "\n```"
    if tests:
        u += "\n\nPublic tests that must pass:\n```python\n" + tests + "\n```"
    return u


def _diff_test_user(prompt, code, entry):
    return (
        _DIFF_GUIDE +
        "\n\nThe entry function is `" + (entry or "the solution") + "` (already in "
        "scope). Do NOT redefine it. Import stdlib modules at the top.\n\n"
        "TASK SPEC:\n" + prompt +
        "\n\nCURRENT SOLUTION:\n```python\n" + code + "\n```"
    )


def _gen_differential_tests(llm, prompt, code, entry):
    resp = _call(
        llm,
        [{"role": "system", "content": _TEST_SYS},
         {"role": "user", "content": _diff_test_user(prompt, code, entry)}],
        1200, temp=0.3,
    )
    return _extract_tests(resp) if resp else ""


def _repair_against_extra(llm, prompt, best, tests, extra, res, entry):
    fix_user = (
        "This solution passes the public tests but FAILS the additional verification "
        "tests below. Diagnose the root cause and return the FULL corrected solution in "
        "a single ```python ... ``` block. Keep the same entry function. "
        "IMPORTANT: first decide whether the ADDITIONAL TEST itself is buggy (e.g. a "
        "wrong reference oracle). If so, preserve a solution that satisfies the spec and "
        "passes the public tests.\n\nTASK SPEC:\n" + prompt +
        "\n\nCURRENT SOLUTION:\n```python\n" + best + "\n```"
    )
    if tests:
        fix_user += "\n\nPUBLIC TESTS:\n```python\n" + tests + "\n```"
    fix_user += (
        "\n\nADDITIONAL VERIFICATION TESTS:\n```python\n" + extra + "\n```"
        "\n\nFAILURE:\n" + _fmt_failure(res)
    )
    resp = _call(
        llm,
        [{"role": "system", "content": _SYS}, {"role": "user", "content": fix_user}],
        2400, temp=0.2,
    )
    return _extract_code(resp or "", entry) if resp else ""


def solve(task: dict, llm, sandbox) -> str:
    entry = task.get("entry_point") or ""
    prompt = task.get("prompt") or ""
    tests = task.get("public_tests") or ""
    starter = task.get("starter_code") or ""
    base_user = _base_user(prompt, starter, tests)

    best = ""
    verified = False
    last_res = None

    # Phase A: generate / repair against public tests (up to 2 attempts).
    for attempt in range(2):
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

    # Phase B: differential-oracle / edge-case verification -> repair.
    if (
        verified and best
        and _rem_calls(llm) >= 1
        and _rem_tokens(llm) >= 1200
        and _rem_execs(sandbox) >= 1
    ):
        extra = _gen_differential_tests(llm, prompt, best, entry)
        if extra:
            xres = _run(sandbox, best, extra)
            if xres and not xres.get("passed"):
                cand = _repair_against_extra(llm, prompt, best, tests, extra, xres, entry)
                if cand and cand != best:
                    pr = _run(sandbox, cand, tests) if tests else {"passed": True}
                    if pr and pr.get("passed"):
                        xr = _run(sandbox, cand, extra)
                        if xr and xr.get("passed"):
                            best = cand

    if not best:
        best = starter
    return best