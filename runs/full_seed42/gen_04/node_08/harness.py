import re

HARNESS_VERSION = "gen_5_contract_categorized"

SYS_PLAN = (
    "Extract the behavioral contract as 6-8 concise numbered rules. MUST cover: "
    "(a) exact signature & return shape, (b) default/fallback value for missing keys "
    "(e.g. `get(key, default)` semantics), (c) empty/zero/negative input behavior, "
    "(d) tie-breaking order if sorting/ordering is involved, (e) strict-mode exception "
    "types, (f) whether a fresh instance must not see prior mutations. Return ONLY the "
    "numbered list, one rule per line."
)

SYS_CODER = (
    "You are an expert Python programmer. Implement `{entry}` to satisfy every rule "
    "in the contract. Pay special attention to: default/fallback return values, "
    "empty-input handling, tie-breaking, exception types, and state isolation between "
    "calls. Return ONLY one ```python``` block with a top-level `def {entry}(...)` "
    "at module scope. Standard library only."
)

SYS_CHECK = (
    "Generate adversarial `assert` statements for a Python function named `{entry}`. "
    "Include AT LEAST ONE assert per category: "
    "missing-key fallback/default, empty/zero/negative input, boundary/tie-break, "
    "strict-mode exception type, fresh-instance state isolation. "
    "Output ONLY plain `assert` lines, one per line, each calling `{entry}`. "
    "Append ` # @category` at line end. No imports, no defs, no prints."
)


def _extract_code(text):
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


def _run(sandbox, code, tests=""):
    if sandbox.remaining_execs <= 0:
        return {"passed": False, "stderr": "no execs left", "error_type": "Skipped"}
    try:
        r = sandbox.run_code(code, tests, timeout=5.0)
        return r if isinstance(r, dict) else {"passed": False, "stderr": "bad result"}
    except Exception as e:
        return {"passed": False, "stderr": str(e), "error_type": type(e).__name__}


def _call(llm, messages, max_tokens=2500, temperature=0.2):
    if llm.remaining_calls <= 0 or llm.remaining_tokens < 600:
        return ""
    budget = min(max_tokens, max(300, llm.remaining_tokens - 300))
    try:
        return llm.generate(messages, temperature=temperature, max_tokens=budget) or ""
    except Exception:
        return ""


def _clean_tests(text, entry):
    if not text:
        return []
    out = []
    for raw in text.splitlines():
        ln = raw.strip()
        if ln.startswith("assert ") and entry in ln:
            out.append(ln)
    return out[:8]


def _wrap_asserts(asserts):
    lines = []
    for i, a in enumerate(asserts):
        lines.append("try:")
        lines.append("    " + a)
        lines.append("except AssertionError:")
        lines.append("    print('__EDGE_FAIL_%d__')" % i)
    return "\n".join(lines)


def solve(task: dict, llm, sandbox) -> str:
    prompt = task.get("prompt", "")
    entry = task.get("entry_point", "solution")
    starter = task.get("starter_code", "") or ""
    public_tests = task.get("public_tests", "") or ""

    # ---- Phase 0: extract explicit contract (budget-guarded) ----
    contract = ""
    if llm.remaining_calls > 3 and llm.remaining_tokens > 3000:
        contract = _call(
            llm,
            [{"role": "system", "content": SYS_PLAN},
             {"role": "user", "content": prompt}],
            max_tokens=400, temperature=0.1,
        ).strip()
    contract_block = ""
    if contract:
        contract_block = "\n\nContract (MUST all be satisfied):\n" + contract

    # ---- Phase 1: contract-conditioned initial generation ----
    user = prompt + contract_block
    if starter:
        user += "\n\nExisting (possibly buggy) code:\n```python\n" + starter + "\n```"
    user += ("\n\nImplement `def " + entry + "(...)` at module scope satisfying every rule "
             "in the contract above. Return ONLY one ```python``` block.")
    code = _extract_code(_call(
        llm,
        [{"role": "system", "content": SYS_CODER.format(entry=entry)},
         {"role": "user", "content": user}],
        max_tokens=3200,
    ))
    if not code:
        code = starter
    if not code:
        return ""

    if entry not in code and llm.remaining_calls > 0 and llm.remaining_tokens > 900:
        retry_user = (prompt + contract_block +
                      "\n\nYour previous code did NOT define `def " + entry +
                      "`. Rewrite the full solution with `def " + entry +
                      "(...)` at module level.")
        newcode = _extract_code(_call(
            llm,
            [{"role": "system", "content": SYS_CODER.format(entry=entry)},
             {"role": "user", "content": retry_user}],
            max_tokens=3200, temperature=0.15,
        ))
        if newcode and entry in newcode:
            code = newcode

    # ---- Phase 2: public-test repair ----
    pub = {"passed": True} if not public_tests else _run(sandbox, code, public_tests)
    repairs = 1 if contract else 2
    while not pub.get("passed") and repairs > 0:
        if llm.remaining_calls <= 0 or llm.remaining_tokens < 900:
            break
        repairs -= 1
        tb = (pub.get("stderr") or "")[-1500:]
        fix_user = (prompt + contract_block + "\n\nCode:\n```python\n" + code +
                    "\n```\n\nPublic tests failed:\n" + tb +
                    "\n\nFix the bug. Re-check the contract rules that may be violated. "
                    "Return complete corrected code in a ```python``` block with `def " +
                    entry + "(...)` at module scope.")
        fixed = _extract_code(_call(
            llm,
            [{"role": "system", "content": SYS_CODER.format(entry=entry)},
             {"role": "user", "content": fix_user}],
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

    # ---- Phase 3: category-complete edge-case synthesis ----
    if llm.remaining_calls <= 0 or llm.remaining_tokens < 900 or sandbox.remaining_execs <= 0:
        return code

    edge_user = (prompt + contract_block + "\n\nImplementation:\n```python\n" + code +
                 "\n```\n\nWrite 6-8 assert lines covering ALL of: "
                 "missing-key fallback/default (e.g. `f(k, 'MISS') == 'MISS'` on absent key), "
                 "empty/zero/negative input, boundary/tie-break, strict-mode exception type, "
                 "fresh-instance state isolation. End each line with ` # @category`.")
    edge_raw = _call(
        llm,
        [{"role": "system", "content": SYS_CHECK.format(entry=entry)},
         {"role": "user", "content": edge_user}],
        max_tokens=600, temperature=0.4,
    )
    asserts = _clean_tests(edge_raw, entry)
    if not asserts:
        return code

    wrapped = _wrap_asserts(asserts)
    edge_res = _run(sandbox, code, wrapped)
    if edge_res.get("passed"):
        return code

    combined = (str(edge_res.get("stdout") or "") + "\n" +
                str(edge_res.get("stderr") or ""))
    failing_ids = [int(m) for m in re.findall(r"__EDGE_FAIL_(\d+)__", combined)]
    failing_asserts = [asserts[i] for i in failing_ids if i < len(asserts)]
    failing_text = "\n".join(failing_asserts) if failing_asserts else "\n".join(asserts)

    # ---- Phase 4: verification-guarded repair ----
    for _round in range(2):
        if llm.remaining_calls <= 0 or llm.remaining_tokens < 900 or sandbox.remaining_execs <= 0:
            return code
        fix_user = (prompt + contract_block + "\n\nCode:\n```python\n" + code +
                    "\n```\n\nThe following edge-case assertions FAILED:\n" + failing_text +
                    "\n\nFix the code so these pass without breaking existing behavior. "
                    "Re-check missing-key defaults, tie-breaking, boundary, and state isolation. "
                    "Return complete code in a ```python``` block with `def " + entry + "(...)`.")
        fixed = _extract_code(_call(
            llm,
            [{"role": "system", "content": SYS_CODER.format(entry=entry)},
             {"role": "user", "content": fix_user}],
            max_tokens=3200, temperature=0.15,
        ))
        if not fixed or fixed == code:
            return code

        if sandbox.remaining_execs <= 0:
            return fixed
        edge_check = _run(sandbox, fixed, wrapped)
        if edge_check.get("passed"):
            if not public_tests or sandbox.remaining_execs <= 0:
                return fixed
            if _run(sandbox, fixed, public_tests).get("passed"):
                return fixed
            # Edge fixed but public broke: don't adopt, try another round
            continue

        # Edge still fails: adopt only if public still passes
        if not public_tests:
            code = fixed
            continue
        if sandbox.remaining_execs <= 0:
            return fixed
        if _run(sandbox, fixed, public_tests).get("passed"):
            code = fixed
            continue
        # New code broke public -> revert to prior passing code
        return code

    return code