import re

HARNESS_VERSION = "gen_3_differential_audit"

SYS_CODER = (
    "You are an expert Python programmer. Before writing code, internally enumerate edge cases: "
    "empty/degenerate inputs, single-element cases, ties in sorting/ranking, boundary numbers, "
    "order/tie-break rules, parameter variations (zero/negative/max values), state isolation across "
    "calls, strict-mode exceptions, non-ASCII strings, and large-input time complexity. "
    "Define the required top-level function(s) exactly as named in the spec. "
    "Return ONLY valid, self-contained, standard-library-only Python code in a ```python``` block."
)

SYS_AUDIT = (
    "You are a ruthless code reviewer. Assume the implementation below contains AT LEAST ONE "
    "subtle bug that passes public tests but fails hidden tests. Re-read the spec carefully. "
    "Focus especially on: (a) ordering of elements in returned sequences, (b) tie-breaking rules "
    "when keys are equal, (c) exact boundary values (<=, <, ==, 'at most', 'at least'), "
    "(d) state carryover between calls, (e) exception type/condition mismatches. "
    "For each suspicious behavior, output ONE concrete assert statement per line, each directly "
    "calling `{entry}` with SPECIFIC literal input values (reuse examples from the spec). "
    "Output ONLY assert statements. No imports, no defs, no prints, no markdown."
)

SYS_AUDIT_ORDER = (
    "You are a code reviewer. The basic implementation already passes public tests. "
    "Now focus ONLY on: (a) the ordering of elements in returned lists/tuples/dicts, "
    "(b) tie-breaking when multiple candidates have equal priority/score, "
    "(c) the exact set of elements that should be included vs. excluded at boundaries. "
    "Output ONE concrete assert statement per line, each directly calling `{entry}` with "
    "SPECIFIC literal input values that would expose any ordering/tie-break/boundary mistake. "
    "Output ONLY assert statements. No markdown."
)


def _extract_code(text: str) -> str:
    if not text:
        return ""
    blocks, in_b, buf = [], False, []
    for ln in text.splitlines():
        st = ln.strip()
        if not in_b:
            if re.match(r"^```(?:python|py)?\s*$", st, flags=re.IGNORECASE):
                in_b, buf = True, []
        else:
            if st == "```":
                blocks.append("\n".join(buf).strip())
                in_b, buf = False, []
            else:
                buf.append(ln)
    if in_b and buf:
        blocks.append("\n".join(buf).strip())
    return max(blocks, key=len).strip() if blocks else text.strip()


def _run(sandbox, code: str, tests: str = "") -> dict:
    if sandbox.remaining_execs <= 0:
        return {"passed": False, "stderr": "no execs left", "error_type": "Skipped"}
    try:
        r = sandbox.run_code(code, tests, timeout=5.0)
        return r if isinstance(r, dict) else {"passed": False, "stderr": "bad result"}
    except Exception as e:
        return {"passed": False, "stderr": str(e), "error_type": type(e).__name__}


def _call(llm, messages, max_tokens: int = 2500, temperature: float = 0.2) -> str:
    if llm.remaining_calls <= 0 or llm.remaining_tokens < 600:
        return ""
    budget = min(max_tokens, max(300, llm.remaining_tokens - 300))
    try:
        return llm.generate(messages, temperature=temperature, max_tokens=budget) or ""
    except Exception:
        return ""


def _clean_tests(text: str, entry: str) -> str:
    if not text:
        return ""
    lines, seen = [], set()
    for raw in text.splitlines():
        ln = raw.strip()
        if not ln or ln.startswith("```") or not ln.startswith("assert "):
            continue
        if entry not in ln or ln in seen:
            continue
        seen.add(ln)
        lines.append(ln)
    return "\n".join(lines[:6])


def solve(task: dict, llm, sandbox) -> str:
    prompt = task.get("prompt", "")
    entry = task.get("entry_point", "solution")
    starter = task.get("starter_code", "") or ""
    public_tests = task.get("public_tests", "") or ""

    # ---- Phase 1: initial generation (bug-fix framing when starter present) ----
    user = prompt
    if starter:
        user += ("\n\nExisting (possibly buggy) code:\n```python\n" + starter + "\n```\n\n"
                 "Fix any bug(s) while preserving correct behavior. "
                 "Define top-level `def " + entry + "(...)`.")
    else:
        user += "\n\nEnsure a top-level `def " + entry + "(...)` exists at module scope."
    code = _extract_code(_call(
        llm,
        [{"role": "system", "content": SYS_CODER}, {"role": "user", "content": user}],
        max_tokens=3200,
    ))
    if not code:
        code = starter
    if not code:
        return ""

    # Guard against truncation / rename bugs
    if (entry not in code and llm.remaining_calls > 3
            and llm.remaining_tokens > 4000):
        retry_user = (
            prompt + "\n\nYour previous code did NOT define top-level `def " + entry + "`. "
            "Rewrite the full solution and define `def " + entry + "(...)` at module level."
        )
        newcode = _extract_code(_call(
            llm,
            [{"role": "system", "content": SYS_CODER}, {"role": "user", "content": retry_user}],
            max_tokens=3200, temperature=0.15,
        ))
        if newcode and entry in newcode:
            code = newcode

    # ---- Phase 2: public-test verification + up to 2 repairs ----
    pub = {"passed": True} if not public_tests else _run(sandbox, code, public_tests)
    repairs = 2
    while not pub.get("passed") and repairs > 0:
        if llm.remaining_calls <= 0 or llm.remaining_tokens < 900:
            break
        if sandbox.remaining_execs <= 0:
            break
        repairs -= 1
        tb = (pub.get("stderr") or "")[-1500:]
        fix_user = (
            prompt + "\n\nCode:\n```python\n" + code + "\n```\n\n"
            "Public tests failed:\n" + tb +
            "\n\nFix the bug. Define top-level `def " + entry + "(...)`. "
            "Return complete corrected code in a ```python``` block."
        )
        fixed = _extract_code(_call(
            llm,
            [{"role": "system", "content": SYS_CODER}, {"role": "user", "content": fix_user}],
            max_tokens=3200, temperature=0.15,
        ))
        if not fixed or fixed == code:
            break
        if sandbox.remaining_execs <= 0:
            return fixed
        pub = _run(sandbox, fixed, public_tests)
        if pub.get("passed"):
            code = fixed
    if not pub.get("passed"):
        return code

    # ---- Phase 3: multi-framing adversarial audit ----
    # Accumulate all assertions that a correct implementation must satisfy;
    # any repair must not regress previously-passing checks.
    passing_checks = public_tests.strip()

    for sys_tmpl, temp in ((SYS_AUDIT, 0.35), (SYS_AUDIT_ORDER, 0.3)):
        if (llm.remaining_calls <= 0 or llm.remaining_tokens < 900
                or sandbox.remaining_execs <= 0):
            break
        audit_user = (
            prompt + "\n\nImplementation:\n```python\n" + code + "\n```\n\n"
            "Write 4-6 concise assert statements, one per line, using SPECIFIC literal inputs "
            "drawn from the spec, that would expose any hidden-test failure."
        )
        audit_raw = _call(
            llm,
            [{"role": "system", "content": sys_tmpl.format(entry=entry)},
             {"role": "user", "content": audit_user}],
            max_tokens=500, temperature=temp,
        )
        audit_tests = _clean_tests(audit_raw, entry)
        if not audit_tests:
            continue

        audit_res = _run(sandbox, code, audit_tests)
        if audit_res.get("passed"):
            # These assertions are valid; keep them as a regression guard.
            passing_checks = (passing_checks + "\n" + audit_tests).strip()
            continue

        # ---- Phase 4: verification-guarded repair for this audit ----
        if (llm.remaining_calls <= 0 or llm.remaining_tokens < 900
                or sandbox.remaining_execs <= 0):
            break
        tb = (audit_res.get("stderr") or "")[-1500:]
        fix_user = (
            prompt + "\n\nCode:\n```python\n" + code + "\n```\n\n"
            "The following edge-case assertions failed:\n" + audit_tests + "\n\n"
            "Traceback:\n" + tb +
            "\n\nFix the bug WITHOUT breaking any existing correct behavior. "
            "Pay particular attention to ordering, tie-breaking, and boundary semantics. "
            "Return complete corrected code in a ```python``` block."
        )
        fixed = _extract_code(_call(
            llm,
            [{"role": "system", "content": SYS_CODER}, {"role": "user", "content": fix_user}],
            max_tokens=3200, temperature=0.15,
        ))
        if not fixed or fixed == code:
            continue
        if sandbox.remaining_execs <= 0:
            break

        # Guard: fixed code must still pass public + accumulated checks
        regression_suite = (passing_checks + "\n" + audit_tests).strip() or public_tests
        check = _run(sandbox, fixed, regression_suite)
        if check.get("passed"):
            code = fixed
            passing_checks = regression_suite
            break
        # Try one more pass: only public + previously passing checks
        if sandbox.remaining_execs > 0 and public_tests:
            pub_check = _run(sandbox, fixed, passing_checks or public_tests)
            if pub_check.get("passed"):
                code = fixed
        break

    return code