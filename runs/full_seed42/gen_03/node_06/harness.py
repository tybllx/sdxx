import re

HARNESS_VERSION = "gen_3_contract_edge"

SYS_CONTRACT = (
    "Extract the EXACT behavioral contract of this task as 6-10 short numbered rules. "
    "Focus on: function signature and entry-point name, input types/constraints, output format, "
    "sort/tie-break rules, boundary and degenerate cases (empty, single-element, zero/negative/max params), "
    "multi-parameter interaction rules, stateful/mutation semantics and state isolation across calls, "
    "and strict-mode/error conditions. Plain numbered text only, one rule per line, no code."
)

SYS_CODER = (
    "You are an expert Python programmer. Follow the stated contract rules precisely. "
    "Before writing code, internally enumerate edge cases: empty/degenerate inputs, single-element cases, "
    "ties in sorting/ranking, boundary numbers, all parameter variations (zero/negative/max values), "
    "parameter combinations, order/tie-break rules, state isolation across calls, strict-mode exceptions, "
    "non-ASCII strings, and large-input time complexity. "
    "Define the required top-level function(s) exactly as named in the spec. "
    "Return ONLY valid, self-contained, standard-library-only Python code in one ```python``` block."
)

SYS_TESTS = (
    "You write adversarial assert statements for a Python function named `{entry}`. "
    "Output ONLY plain assert statements, one per line. No imports, no defs, no prints, no comments. "
    "For EACH numbered contract rule, craft a distinct assert that would FAIL if the implementation violates "
    "that specific rule. Prioritize: multi-parameter combinations (e.g. two boundary params together), "
    "tie-breaks, empty/degenerate inputs, boundary numbers, zero/negative params, strict exceptions, and "
    "state isolation (call the function twice with related inputs and assert independence). "
    "Each assert must call `{entry}` directly."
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
    return "\n".join(lines[:8])


def solve(task: dict, llm, sandbox) -> str:
    prompt = task.get("prompt", "")
    entry = task.get("entry_point", "solution")
    starter = task.get("starter_code", "") or ""
    public_tests = task.get("public_tests", "") or ""

    # ---- Phase 0: extract explicit behavioral contract ----
    contract = ""
    if llm.remaining_calls > 0 and llm.remaining_tokens > 1500:
        cuser = prompt
        if starter:
            cuser += "\n\nExisting (possibly buggy) code:\n```python\n" + starter + "\n```"
        contract = _call(
            llm,
            [{"role": "system", "content": SYS_CONTRACT},
             {"role": "user", "content": cuser}],
            max_tokens=400, temperature=0.1,
        ).strip()
        if len(contract) > 900:
            contract = contract[:900]

    # ---- Phase 1: initial generation ----
    user = prompt
    if contract:
        user += "\n\nContract (must be honored exactly):\n" + contract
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

    # Targeted retry if entry point missing (guards against truncation/rename)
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

    # ---- Phase 2: public-test verification + up to 1 repair ----
    pub = {"passed": True} if not public_tests else _run(sandbox, code, public_tests)
    repairs = 1
    while not pub.get("passed") and repairs > 0:
        if llm.remaining_calls <= 0 or llm.remaining_tokens < 900:
            break
        repairs -= 1
        tb = (pub.get("stderr") or "")[-1500:]
        fix_user = (
            prompt + "\n\nContract:\n" + contract + "\n\nCode:\n```python\n" + code + "\n```\n\n"
            "Public tests failed:\n" + tb +
            "\n\nFix the bug strictly according to the contract. Define top-level `def " + entry + "(...)`. "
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

    # ---- Phase 3: contract-driven adversarial edge tests ----
    if llm.remaining_calls <= 0 or llm.remaining_tokens < 900 or sandbox.remaining_execs <= 0:
        return code

    edge_user = (
        prompt + "\n\nContract:\n" + (contract if contract else "(derive from spec)") +
        "\n\nImplementation:\n```python\n" + code + "\n```\n\n"
        "Write 6-8 concise assert statements (one per line) targeting the trickiest contract rules: "
        "multi-parameter combinations, tie-breaks, boundary values, degenerate inputs, "
        "state isolation across calls (call twice), and strict-mode exceptions."
    )
    edge_raw = _call(
        llm,
        [{"role": "system", "content": SYS_TESTS.format(entry=entry)},
         {"role": "user", "content": edge_user}],
        max_tokens=600, temperature=0.35,
    )
    edge_tests = _clean_tests(edge_raw, entry)
    if not edge_tests:
        return code

    edge_res = _run(sandbox, code, edge_tests)
    if edge_res.get("passed"):
        return code

    # ---- Phase 4: contract-anchored edge-case repair ----
    if llm.remaining_calls <= 0 or llm.remaining_tokens < 900:
        return code

    tb = (edge_res.get("stderr") or "")[-1500:]
    fix_user = (
        prompt + "\n\nContract:\n" + contract + "\n\nCode:\n```python\n" + code + "\n```\n\n"
        "Edge-case tests derived from the contract failed:\n" + edge_tests +
        "\n\nTraceback:\n" + tb +
        "\n\nRe-read the contract: identify which specific rule(s) the failing test exposes and fix ONLY "
        "that behavior. Preserve everything that already passes. "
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