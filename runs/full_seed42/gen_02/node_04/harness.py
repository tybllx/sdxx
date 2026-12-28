import re

HARNESS_VERSION = "gen_3_audit_edge"

SYS_CODER = (
    "You are an expert Python programmer. Before writing code, internally enumerate edge cases: "
    "empty/degenerate inputs, single-element cases, ties/equal keys in sorting/ranking, boundary "
    "numbers, order/tie-break rules exactly as worded by the spec, parameter variations "
    "(zero/negative/max), state isolation across repeated calls, strict-mode exceptions, "
    "non-ASCII strings, and large-input time complexity. Define the required top-level "
    "function(s)/class(es) exactly as named in the spec. Return ONLY valid, self-contained, "
    "standard-library-only Python code in a ```python``` block."
)

SYS_REVIEW = (
    "You review a Python implementation against its spec to predict hidden-test failures. "
    "Output EXACTLY two labelled sections and nothing else:\n"
    "EDGE_TESTS:\n<4-6 single-line plain `assert` statements calling `{entry}` directly with "
    "diverse edge inputs covering tie-breaking, zero/negative/boundary params, empty inputs, "
    "repeated-call state isolation, and strict modes. No imports, defs, or prints.>\n"
    "SUSPECTED_BUGS:\n<a numbered list of concrete semantic discrepancies versus the spec, or "
    "the single word NONE.>"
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


def _parse_review(text: str, entry: str):
    edge, bugs = "", ""
    if not text:
        return edge, bugs
    if "EDGE_TESTS:" in text:
        tail = text.split("EDGE_TESTS:", 1)[1]
        if "SUSPECTED_BUGS:" in tail:
            edge_raw, bugs = tail.split("SUSPECTED_BUGS:", 1)
        else:
            edge_raw = tail
        edge = _clean_tests(edge_raw, entry)
        bugs = bugs.strip()
    else:
        edge = _clean_tests(text, entry)
    return edge, bugs


def solve(task: dict, llm, sandbox) -> str:
    prompt = task.get("prompt", "")
    entry = task.get("entry_point", "solution")
    starter = task.get("starter_code", "") or ""
    public_tests = task.get("public_tests", "") or ""

    # ---- Phase 1: initial generation ----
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

    if entry not in code and llm.remaining_calls > 0 and llm.remaining_tokens > 900:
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

    # ---- Phase 2: public-test verification + repairs ----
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

    # ---- Phase 3: adversarial spec-audit (edges + suspected bugs) ----
    if llm.remaining_calls <= 0 or llm.remaining_tokens < 900 or sandbox.remaining_execs <= 0:
        return code

    review_user = (
        prompt + "\n\nImplementation:\n```python\n" + code + "\n```\n\n"
        "Audit the implementation against the spec. Produce EDGE_TESTS (4-6 asserts) and "
        "SUSPECTED_BUGS (semantic discrepancies vs. spec, focused on tie-break rules and "
        "state isolation)."
    )
    review_raw = _call(
        llm,
        [{"role": "system", "content": SYS_REVIEW.format(entry=entry)},
         {"role": "user", "content": review_user}],
        max_tokens=700, temperature=0.35,
    )
    edge_tests, bugs = _parse_review(review_raw, entry)

    edge_res = {"passed": True}
    if edge_tests:
        edge_res = _run(sandbox, code, edge_tests)

    flagged = (not edge_res.get("passed")) or (
        bugs and bugs.strip().upper() != "NONE" and len(bugs.strip()) > 3
    )
    if not flagged:
        return code

    # ---- Phase 4: gated repair using edge failures + suspected bugs ----
    if llm.remaining_calls <= 0 or llm.remaining_tokens < 900 or sandbox.remaining_execs <= 0:
        return code

    tb = (edge_res.get("stderr") or "")[-1200:]
    fix_user = (
        prompt + "\n\nCode:\n```python\n" + code + "\n```\n\n"
        + ("Edge-case tests that failed:\n" + edge_tests + "\n\nTraceback:\n" + tb + "\n\n"
           if edge_tests and not edge_res.get("passed") else "")
        + ("Suspected spec discrepancies to fix:\n" + bugs + "\n\n" if bugs else "")
        + "Fix these issues without breaking existing behavior. Return complete corrected "
          "code in a ```python``` block, defining top-level `def " + entry + "(...)`."
    )
    fixed = _extract_code(_call(
        llm,
        [{"role": "system", "content": SYS_CODER}, {"role": "user", "content": fix_user}],
        max_tokens=3200, temperature=0.15,
    ))
    if not fixed or fixed == code or fixed == starter:
        return code

    if sandbox.remaining_execs <= 0:
        return code

    combined = (public_tests + "\n" + edge_tests).strip()
    check = _run(sandbox, fixed, combined)
    if check.get("passed"):
        return fixed

    if sandbox.remaining_execs > 0:
        pub_check = _run(sandbox, fixed, public_tests)
        if pub_check.get("passed"):
            return fixed
    return code