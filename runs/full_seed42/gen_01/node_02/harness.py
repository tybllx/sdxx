import re

HARNESS_VERSION = "gen_1_adv_verify"
HARNESS_NOTES = (
    "Single-shot gen with embedded edge-case checklist + adversarial edge-case test synthesis "
    "+ targeted traceback repair, with strict budget guards and best-code preservation."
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
        return {"passed": False, "stderr": "no execs left",
                "error_type": "Skipped", "returncode": 1}
    try:
        r = sandbox.run_code(code, tests, timeout=3.0)
        return r if isinstance(r, dict) else {
            "passed": False, "stderr": "bad result", "error_type": "BadResult"}
    except Exception as e:
        return {"passed": False, "stderr": str(e), "error_type": type(e).__name__}


def _call(llm, messages, max_tokens: int = 1400, temperature: float = 0.2) -> str:
    if llm.remaining_calls <= 0 or llm.remaining_tokens < 600:
        return ""
    budget = min(max_tokens, max(300, llm.remaining_tokens - 300))
    try:
        return llm.generate(messages, temperature=temperature, max_tokens=budget) or ""
    except Exception:
        return ""


SYS_CODER = (
    "You are an expert Python programmer. Before writing code, internally enumerate edge cases: "
    "empty/degenerate inputs, single-element cases, ties in sorting or ranking, boundary numbers, "
    "order/tie-break rules, state isolation across calls, strict-mode exceptions, non-ASCII strings. "
    "Cover all of them in your implementation. "
    "Return ONLY valid, self-contained, standard-library-only Python code in a ```python``` block."
)

EDGE_SYS_TPL = (
    "You write adversarial edge-case assertions for a Python object named `{entry}`. "
    "Output ONLY plain assert statements, one per line. No imports, no defs, no prints. "
    "Probe: empty inputs, single element, ties/equal keys, boundary numbers, order/tie-break rules, "
    "idempotence, state isolation between calls, strict-mode exceptions, non-ASCII strings. "
    "Each assert must reference `{entry}` directly and be self-contained."
)


def _clean_edge_tests(text: str, entry: str) -> str:
    if not text:
        return ""
    lines = []
    for raw in text.splitlines():
        ln = raw.strip()
        if not ln:
            continue
        if ln.startswith("```"):
            continue
        if not ln.startswith("assert "):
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

    # ---- Phase 1: initial generation ----
    user = prompt
    if starter:
        user += "\n\nExisting (possibly buggy) code:\n```python\n" + starter + "\n```"
    code = _extract_code(_call(
        llm,
        [{"role": "system", "content": SYS_CODER}, {"role": "user", "content": user}],
        max_tokens=2200,
    ))
    if not code:
        code = starter
    if not code:
        return ""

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
            "\n\nFix the bug. Return complete corrected code in a ```python``` block."
        )
        fixed = _extract_code(_call(
            llm,
            [{"role": "system", "content": SYS_CODER}, {"role": "user", "content": fix_user}],
            max_tokens=2200, temperature=0.15,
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

    # ---- Phase 3: adversarial edge-case test synthesis ----
    if llm.remaining_calls <= 0 or llm.remaining_tokens < 900 or sandbox.remaining_execs <= 0:
        return code

    edge_user = (
        prompt + "\n\nImplementation:\n```python\n" + code + "\n```\n\n"
        "Write 4-6 concise edge-case assert statements (one per line)."
    )
    edge_raw = _call(
        llm,
        [{"role": "system", "content": EDGE_SYS_TPL.format(entry=entry)},
         {"role": "user", "content": edge_user}],
        max_tokens=500, temperature=0.4,
    )
    edge_tests = _clean_edge_tests(edge_raw, entry)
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
        max_tokens=2200, temperature=0.15,
    ))
    if not fixed or fixed == code:
        return code

    # Verify fixed passes both public and edge tests before committing.
    if sandbox.remaining_execs <= 0:
        return code
    check = _run(sandbox, fixed, public_tests + "\n" + edge_tests)
    if check.get("passed"):
        return fixed

    # Fallback: if fixed passes public only, prefer it over crashing code;
    # otherwise stick with the original public-passing code.
    if sandbox.remaining_execs > 0:
        pub_check = _run(sandbox, fixed, public_tests)
        if pub_check.get("passed"):
            return fixed
    return code