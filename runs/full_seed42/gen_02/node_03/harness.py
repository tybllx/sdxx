import re

HARNESS_VERSION = "gen_2_spec_check"

SYS_CODER = (
    "You are an expert Python programmer. Before writing code, internally enumerate edge cases: "
    "empty/degenerate inputs, single-element cases, ties in sorting/ranking, boundary numbers, "
    "order/tie-break rules, parameter variations (zero/negative/max values), state isolation across "
    "calls, strict-mode exceptions, non-ASCII strings, and large-input time complexity. "
    "Define the required top-level function(s) exactly as named in the spec. "
    "Return ONLY valid, self-contained, standard-library-only Python code in a ```python``` block."
)

SYS_CHECK = (
    "You write adversarial edge-case assertions for a Python function named `{entry}`. "
    "Output ONLY plain assert statements, one per line. No imports, no defs, no prints. "
    "Each assert must call `{entry}` directly with distinct edge inputs. "
    "Probe: empty inputs, single element, ties/equal keys, boundary numbers, zero/negative params, "
    "order/tie-break rules, idempotence, state isolation between calls, strict-mode exceptions, non-ASCII."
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
    lines = []
    for raw in text.splitlines():
        ln = raw.strip()
        if not ln or ln.startswith("```") or not ln.startswith("assert "):
            continue
        if entry not in ln:
            continue
        lines.append(ln)
    return "\n".join(lines[:6])


def solve(task: dict, llm, sandbox) -> str:
    prompt = task.get("prompt", "")
    entry = task.get("entry_point", "solution")
    starter = task.get("starter_code", "") or ""
    public_tests = task.get("public_tests", "") or ""

    # ---- Phase 1: initial generation with entry-point reinforcement ----
    user = prompt
    if starter:
        user += "\n\nExisting (possibly buggy) code:\n```python\n" + starter + "\n```"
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

    # Targeted retry if entry point missing (guards against truncation/rename bugs)
    if entry not in code and llm.remaining_calls > 0 and llm.remaining_tokens > 900:
        retry_user = (
            prompt + "\n\nYour previous code did NOT define top-level `def " + entry + "`. "
            "Rewrite the full solution and define `def " + entry + "(...)` at module level, "
            "keeping the implementation complete and concise."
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
        if sandbox.remaining_execs > 0:
            pub = _run(sandbox, fixed, public_tests)
            code = fixed
        else:
            return fixed
    if not pub.get("passed"):
        return code

    # ---- Phase 3: adversarial edge-case synthesis ----
    if llm.remaining_calls <= 0 or llm.remaining_tokens < 900 or sandbox.remaining_execs <= 0:
        return code

    edge_user = (
        prompt + "\n\nImplementation:\n```python\n" + code + "\n```\n\n"
        "Write 4-6 concise edge-case assert statements (one per line) that would most likely "
        "catch hidden-test failures, covering parameter variations and tie-breaking."
    )
    edge_raw = _call(
        llm,
        [{"role": "system", "content": SYS_CHECK.format(entry=entry)},
         {"role": "user", "content": edge_user}],
        max_tokens=500, temperature=0.4,
    )
    edge_tests = _clean_tests(edge_raw, entry)
    if not edge_tests:
        return code

    edge_res = _run(sandbox, code, edge_tests)
    if edge_res.get("passed"):
        return code

    # ---- Phase 4: verification-guarded edge-case repair ----
    if llm.remaining_calls <= 0 or llm.remaining_tokens < 900 or sandbox.remaining_execs <= 0:
        return code

    tb = (edge_res.get("stderr") or "")[-1500:]
    fix_user = (
        prompt + "\n\nCode:\n```python\n" + code + "\n```\n\n"
        "The following edge-case tests failed:\n" + edge_tests + "\n\n"
        "Traceback:\n" + tb +
        "\n\nFix the bug without breaking existing behavior. "
        "Return complete corrected code in a ```python``` block."
    )
    fixed = _extract_code(_call(
        llm,
        [{"role": "system", "content": SYS_CODER}, {"role": "user", "content": fix_user}],
        max_tokens=3200, temperature=0.15,
    ))
    if not fixed or fixed == code:
        return code

    if sandbox.remaining_execs <= 0:
        return code

    check = _run(sandbox, fixed, public_tests + "\n" + edge_tests)
    if check.get("passed"):
        return fixed

    if sandbox.remaining_execs > 0:
        pub_check = _run(sandbox, fixed, public_tests)
        if pub_check.get("passed"):
            return fixed
    return code