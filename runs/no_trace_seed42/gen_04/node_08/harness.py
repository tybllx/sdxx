import ast
import re

HARNESS_VERSION = "gen_4_ast_guard_adversarial"

_SYS = (
    "You are an expert Python programmer. Write clean, self-contained, deterministic Python "
    "code that satisfies the specification exactly. Handle ALL corner cases: empty/degenerate "
    "inputs, single-element inputs, negative/zero values, duplicates, tie-breaking, boundary "
    "sizes, large-input time complexity, and strict error handling. Do NOT mutate input "
    "arguments. Use only the Python standard library and include every required import. "
    "Return ONLY a single ```python ... ``` block containing the complete solution."
)

_TEST_SYS = (
    "You are a meticulous Python test engineer. Output ONLY one ```python ... ``` block "
    "of top-level assert statements (no pytest, no redefinition of the solution function)."
)

_CHECKLIST = (
    "Cover as many of these categories as apply, using 12-35 lines total: "
    "(1) empty/degenerate input, (2) single element, (3) duplicates and ties, "
    "(4) negative and zero values, (5) boundary sizes, (6) large input (time complexity), "
    "(7) input immutability, (8) strict exception type if the spec requires errors."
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


def _valid_syntax(code, entry=None):
    if not code or not code.strip():
        return False, "empty code"
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return False, "SyntaxError: " + str(e)
    if entry:
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.add(node.name)
        if entry not in names:
            return False, "entry point '" + entry + "' is not defined"
    return True, ""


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
        "returncode=" + str(res.get("returncode")) +
        " timed_out=" + str(res.get("timed_out")) +
        " error_type=" + str(res.get("error_type")) +
        "\nSTDOUT:\n" + (res.get("stdout") or "")[-400:] +
        "\nSTDERR:\n" + (res.get("stderr") or "")[-800:]
    )


def _base_user(prompt, starter, tests):
    u = prompt
    if starter:
        u += "\n\nBuggy existing code to fix:\n```python\n" + starter + "\n```"
    if tests:
        u += "\n\nPublic tests that must pass:\n```python\n" + tests + "\n```"
    return u


def _adv_user(prompt, code):
    return (
        "Write a short Python test script (12-35 lines) with top-level assert statements "
        "(no pytest, no unittest). The script is concatenated AFTER the solution, so the "
        "entry function is already in scope - do NOT redefine it. " + _CHECKLIST +
        "\n\nTASK SPEC:\n" + prompt +
        "\n\nCURRENT SOLUTION:\n```python\n" + code + "\n```"
    )


def _synthesize_tests(llm, prompt, code, entry):
    resp = _call(
        llm,
        [{"role": "system", "content": _TEST_SYS},
         {"role": "user", "content": _adv_user(prompt, code)}],
        900, temp=0.3,
    )
    return _extract_code(resp or "", entry) if resp else ""


def _repair_with_extra(llm, prompt, best, tests, adv, ares, entry):
    fix_user = (
        "This solution passes the public tests but FAILS the additional edge-case tests "
        "below. Fix the solution so ALL tests (public + edge-case) pass. Keep the same "
        "entry function and return ONLY the full corrected code in a single ```python ... ``` "
        "block.\n\nTASK SPEC:\n" + prompt +
        "\n\nCURRENT SOLUTION:\n```python\n" + best + "\n```"
    )
    if tests:
        fix_user += "\n\nPUBLIC TESTS:\n```python\n" + tests + "\n```"
    fix_user += (
        "\n\nEDGE-CASE TESTS:\n```python\n" + adv + "\n```"
        "\n\nFAILURE:\n" + _fmt_failure(ares)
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
    last_fail = None

    # Phase A: generate / repair loop against public tests (up to 3 attempts).
    for attempt in range(3):
        if attempt == 0 or not best:
            user = base_user
        else:
            user = (
                base_user + "\n\nYour previous attempt:\n```python\n" + best +
                "\n```\n\nIt FAILED:\n" + (last_fail or "") +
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
            last_fail = "empty extraction"
            continue
        ok, err = _valid_syntax(code, entry)
        best = code
        if not ok:
            last_fail = err
            continue
        if not tests:
            verified = True
            break
        res = _run(sandbox, code, tests)
        if res is None:
            break
        if res.get("passed"):
            verified = True
            break
        last_fail = _fmt_failure(res)

    # Phase B: checklist-driven adversarial test synthesis -> verify -> repair.
    if (
        verified and best
        and _rem_calls(llm) >= 1
        and _rem_tokens(llm) >= 1200
        and _rem_execs(sandbox) >= 1
    ):
        adv = _synthesize_tests(llm, prompt, best, entry)
        if adv:
            ares = _run(sandbox, best, adv)
            if ares and not ares.get("passed"):
                cand = _repair_with_extra(llm, prompt, best, tests, adv, ares, entry)
                if cand and cand != best:
                    cok, _ = _valid_syntax(cand, entry)
                    if cok:
                        pr = _run(sandbox, cand, tests) if tests else {"passed": True}
                        if pr and pr.get("passed"):
                            ar = _run(sandbox, cand, adv)
                            if ar and ar.get("passed"):
                                best = cand

    if not best:
        best = starter
    return best