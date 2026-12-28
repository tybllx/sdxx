import re

HARNESS_VERSION = "gen_6_exec_efficient_edge_loop"

SYS_CODER = (
    "You are an expert Python programmer. Before writing code, internally enumerate the "
    "behavioral contract from the spec: (1) exact signature/name of the required top-level "
    "function, (2) return type & shape, (3) ordering and TIE-BREAK rules, (4) boundary/zero/"
    "negative/degenerate inputs, (5) strict-mode exceptions and error types, (6) state "
    "isolation across repeated calls, (7) complexity constraints. Implement the contract "
    "precisely. Return ONLY valid, self-contained, standard-library-only Python in one "
    "```python``` block."
)

SYS_CHECK = (
    "You write adversarial assertions for a Python function named `{entry}`. "
    "Output ONLY plain `assert` statements, one per line, each ending with a short "
    "`# rule: <spec rule tested>` comment. No imports/defs/prints. Each assert must call "
    "`{entry}` directly. Target: empty/degenerate inputs, single element, ties/equal sort keys, "
    "boundary numbers, zero/negative params, explicit tie-break order, idempotence, "
    "state isolation between calls, strict-mode exceptions, non-ASCII."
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
    return "\n".join(out[:8])


def solve(task: dict, llm, sandbox) -> str:
    prompt = task.get("prompt", "")
    entry = task.get("entry_point", "solution")
    starter = task.get("starter_code", "") or ""
    public_tests = task.get("public_tests", "") or ""

    # ---- Phase 1: contract-enriched initial generation ----
    user = prompt
    if starter:
        user += ("\n\nExisting (possibly buggy) code:\n```python\n"
                 + starter + "\n```")
    user += (
        "\n\nBefore coding, briefly list (in leading comments) the rules you will honor: "
        "signature, return shape, ordering/tie-break, boundaries (zero/negative/empty), "
        "strict-mode exceptions, state isolation. Then implement EVERY rule. Ensure a "
        "top-level `def " + entry + "(...)` exists at module scope."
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
        "Write 6 concise edge-case assert statements most likely to catch hidden-test "
        "failures. Prioritize: tie-breaking order, empty/single/degenerate inputs, zero/"
        "negative parameter variations, state isolation across calls, strict-mode exception "
        "types. End each assert with `# rule: <spec rule>`."
    )
    edge_raw = _call(
        llm,
        [{"role": "system", "content": SYS_CHECK.format(entry=entry)},
         {"role": "user", "content": edge_user}],
        max_tokens=550, temperature=0.4,
    )
    edge_tests = _clean_tests(edge_raw, entry)
    if not edge_tests:
        return code

    edge_res = _run(sandbox, code, edge_tests)
    if edge_res.get("passed"):
        return code

    # ---- Phase 4: verification-guarded edge-case repair (up to 2 rounds) ----
    # Invariant: we enter with `code` public-passing and `edge_tests` known-failing.
    cur_edge_err = (edge_res.get("stderr") or "")
    for _round in range(2):
        if llm.remaining_calls <= 0 or llm.remaining_tokens < 900 or sandbox.remaining_execs <= 0:
            return code
        tb = cur_edge_err[-1500:]
        fix_user = (
            prompt + "\n\nCode:\n```python\n" + code + "\n```\n\n"
            "The following edge-case tests failed:\n" + edge_tests + "\n\n"
            "Traceback:\n" + tb +
            "\n\nFix the bug without breaking existing behavior. Re-check tie-breaking, "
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

        # Combined public+edge verification in a single exec
        check = _run(sandbox, fixed, (public_tests + "\n" + edge_tests).strip())
        if check.get("passed"):
            return fixed

        # Determine whether the new code preserves public behavior. One exec suffices:
        # if public-only passes but combined fails, the residual failure is guaranteed
        # to be in the edge set (no redundant re-run needed).
        if sandbox.remaining_execs <= 0:
            return code
        pub_check = _run(sandbox, fixed, public_tests)
        if not pub_check.get("passed"):
            return code  # new code broke public -> revert to prior passing code
        code = fixed
        # Edge must still be failing; capture its error for the next round from a fresh
        # edge-only run only if we still want an accurate traceback (bounded by execs).
        if sandbox.remaining_execs <= 0:
            return code
        edge_res = _run(sandbox, code, edge_tests)
        if edge_res.get("passed"):
            return code
        cur_edge_err = (edge_res.get("stderr") or "")
    return code