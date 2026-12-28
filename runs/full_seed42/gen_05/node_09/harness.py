import re

HARNESS_VERSION = "gen_5_state_isolation_edge_loop"

SYS_CODER = (
    "You are an expert Python programmer. Before writing code, internally enumerate "
    "the behavioral contract: (1) exact signature/name of the required top-level "
    "function or class, (2) return type & shape including DEFAULT VALUES returned for "
    "missing/degenerate inputs, (3) ordering / TIE-BREAK rules, (4) boundary values "
    "(zero, negative, empty, single element, very large), (5) strict-mode exceptions "
    "& error types, (6) STATE ISOLATION — never use mutable class attributes as "
    "instance state; separate instances must not share mutable containers; repeated "
    "calls must not leak state; class-level defaults must be immutable or copied per "
    "instance, (7) complexity constraints. Implement to satisfy EVERY rule precisely. "
    "Return ONLY valid, self-contained, standard-library-only Python in one "
    "```python``` block."
)

SYS_CHECK = (
    "You write adversarial assertions for a Python symbol named `{entry}`. "
    "Output ONLY plain `assert` statements, one per line, each ending with a short "
    "`# rule: <spec rule tested>` comment. No imports/defs/prints. Each assert must "
    "call `{entry}` directly (or, if `{entry}` is a class, instantiate it). Focus on "
    "behaviors NOT already covered by the public tests: empty/degenerate inputs, single "
    "element, ties, boundary numbers, zero/negative params, explicit tie-break order, "
    "idempotence, MISSING-KEY default returns, strict-mode exception types, non-ASCII. "
    "For stateful objects especially: instantiate TWO independent instances and assert "
    "their state is isolated; assert method calls mutate ONLY that instance; assert "
    "class-level fixtures are not shared; assert read/get on a fresh instance returns "
    "the documented default."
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
    out = []
    for raw in text.splitlines():
        ln = raw.strip()
        if not ln.startswith("assert ") or entry not in ln:
            continue
        out.append(ln)
    return "\n".join(out[:10])


def solve(task: dict, llm, sandbox) -> str:
    prompt = task.get("prompt", "")
    entry = task.get("entry_point", "solution")
    starter = task.get("starter_code", "") or ""
    public_tests = task.get("public_tests", "") or ""

    # ---- Phase 1: contract-enriched initial generation ----
    user = prompt
    if starter:
        user += ("\n\nExisting (possibly buggy) code:\n```python\n" + starter + "\n```")
    user += (
        "\n\nBefore coding, list (briefly, in comments at top of the code) every rule from the "
        "spec you will honor: signature, return shape & defaults, ordering/tie-break, boundaries "
        "(zero/negative/empty), strict-mode exceptions, STATE ISOLATION (no mutable class "
        "attributes as instance state; no state leaking between instances or calls). Then "
        "implement to satisfy EVERY rule. Ensure a top-level "
        "`def " + entry + "(...)` (or class) exists at module scope."
    )
    code = _extract_code(_call(
        llm,
        [{"role": "system", "content": SYS_CODER}, {"role": "user", "content": user}],
        max_tokens=3200,
    ))
    if not code:
        code = starter
    if not code:
        return ""

    # Targeted retry if entry point missing (truncation/rename guards)
    if entry not in code and llm.remaining_calls > 0 and llm.remaining_tokens > 900:
        retry_user = (
            prompt + "\n\nYour previous code did NOT define top-level `" + entry + "`. "
            "Rewrite the full solution and define `def " + entry + "(...)` at module level."
        )
        newcode = _extract_code(_call(
            llm,
            [{"role": "system", "content": SYS_CODER}, {"role": "user", "content": retry_user}],
            max_tokens=3200, temperature=0.15,
        ))
        if newcode and entry in newcode:
            code = newcode

    # ---- Phase 2: public-test verification + repair ----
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

    # ---- Phase 3: adversarial edge-case synthesis (spec-rule labeled) ----
    if llm.remaining_calls <= 0 or llm.remaining_tokens < 900 or sandbox.remaining_execs <= 0:
        return code

    edge_user = (
        prompt + "\n\nImplementation:\n```python\n" + code + "\n```\n\n"
        "Public tests (do NOT duplicate these — target behaviors they miss):\n"
        "```python\n" + (public_tests[-1200:] if public_tests else "(none)") + "\n```\n\n"
        "Write 8-10 concise edge-case assert statements most likely to catch hidden-test "
        "failures. Prioritize: instance-state isolation & shared-mutable-default bugs, "
        "missing-key default returns, tie-breaking order, empty/single/degenerate inputs, "
        "zero/negative parameter variations, strict-mode exception types. "
        "End each assert with `# rule: <spec rule>`."
    )
    edge_raw = _call(
        llm,
        [{"role": "system", "content": SYS_CHECK.format(entry=entry)},
         {"role": "user", "content": edge_user}],
        max_tokens=700, temperature=0.4,
    )
    edge_tests = _clean_tests(edge_raw, entry)
    if edge_tests.count("\n") + 1 < 2:
        return code

    edge_res = _run(sandbox, code, edge_tests)
    if edge_res.get("passed"):
        return code
    if "SyntaxError" in (edge_res.get("stderr") or ""):
        return code  # malformed generated test, not a code bug

    # ---- Phase 4: verification-guarded edge-case repair (up to 2 rounds) ----
    for _round in range(2):
        if llm.remaining_calls <= 0 or llm.remaining_tokens < 900 or sandbox.remaining_execs <= 0:
            return code
        tb = (edge_res.get("stderr") or "")[-1500:]
        fix_user = (
            prompt + "\n\nCode:\n```python\n" + code + "\n```\n\n"
            "These edge-case tests failed:\n" + edge_tests + "\n\n"
            "Traceback:\n" + tb +
            "\n\nFix the bug without breaking existing behavior. Re-check state isolation "
            "(no shared mutable class attributes), missing-key defaults, tie-breaking, "
            "boundary, and strict-mode behaviors. Return complete corrected code in a "
            "```python``` block."
        )
        fixed = _extract_code(_call(
            llm,
            [{"role": "system", "content": SYS_CODER}, {"role": "user", "content": fix_user}],
            max_tokens=3200, temperature=0.15,
        ))
        if not fixed or fixed == code:
            return code

        if sandbox.remaining_execs > 0:
            check = _run(sandbox, fixed, (public_tests + "\n" + edge_tests).strip())
        else:
            return code
        if check.get("passed"):
            return fixed

        if sandbox.remaining_execs > 0:
            pub_check = _run(sandbox, fixed, public_tests) if public_tests else {"passed": True}
            if pub_check.get("passed"):
                code = fixed
                edge_res = _run(sandbox, code, edge_tests) if sandbox.remaining_execs > 0 else check
                if edge_res.get("passed"):
                    return code
                continue
            else:
                return code  # new code broke public -> revert
    return code