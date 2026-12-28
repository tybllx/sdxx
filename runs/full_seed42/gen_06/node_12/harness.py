import re

HARNESS_VERSION = "gen_6_multiline_stateful_edges"

SYS_CODER = (
    "You are an expert Python programmer. Before writing code, internally enumerate "
    "the behavioral contract from the spec: (1) exact signature/name of the required top-level "
    "function OR class, (2) return type & shape, (3) ordering and TIE-BREAK rules, (4) boundary/"
    "zero/negative/degenerate inputs, (5) strict-mode exceptions and error types, (6) STATE "
    "ISOLATION across repeated calls and across independent instances (mutable defaults/caches "
    "must NOT persist or be mutated; read-only ops like get(k, default) must NOT insert keys), "
    "(7) complexity constraints. Implement the contract precisely. Return ONLY valid, "
    "self-contained, standard-library-only Python in one ```python``` block."
)

SYS_CHECK = (
    "You write adversarial tests for Python code defining `{entry}`. "
    "Output ONLY executable Python test cases: any setup lines (construct stateful objects, "
    "call `{entry}` multiple times) followed by one or more `assert` lines. Separate test "
    "cases with a blank line. No imports, no `def`, no `print`. Each test case must exercise "
    "`{entry}` directly or via an instance. Target: empty/degenerate inputs, single element, "
    "ties/equal sort keys, boundary numbers, zero/negative params, explicit tie-break order, "
    "idempotence, STATE ISOLATION (repeated calls and multiple independent instances must not "
    "leak state; default return values must not be mutated or persisted; a missing key to a "
    ".get(k, default) must return the default without inserting the key), strict-mode "
    "exception types, non-ASCII. Comment each assert with `# rule: <spec rule>`."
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
    """Keep executable test stanzas (setup + assert), separated by blank lines."""
    if not text:
        return ""
    # Split into candidate test blocks on blank lines; allow indented continuation.
    stanzas, cur = [], []
    for raw in text.splitlines():
        s = raw.rstrip()
        if not s.strip():
            if cur:
                stanzas.append(cur)
                cur = []
            continue
        # Skip fences, imports, defs, prints, and comment-only noise.
        st = s.strip()
        if st.startswith("```") or st.startswith("#"):
            continue
        if re.match(r"^(import|from)\s", st) or re.match(r"^(def|class)\s", st):
            continue
        if st.startswith("print("):
            continue
        cur.append(s)
    if cur:
        stanzas.append(cur)
    kept, blocks = [], 0
    for st in stanzas:
        body = "\n".join(st).strip()
        if not body:
            continue
        has_assert = any(l.strip().startswith("assert ") for l in st)
        if not has_assert:
            continue
        if entry not in body:
            continue
        kept.append(body)
        blocks += 1
        if blocks >= 8:
            break
    return "\n\n".join(kept)


def _edge_round(llm, sandbox, prompt, entry, code, public_tests, focus, max_tokens=700):
    """One adversarial synthesis + verification + repair round. Returns new code or None."""
    if (llm.remaining_calls <= 0 or llm.remaining_tokens < 900
            or sandbox.remaining_execs <= 0):
        return None
    edge_user = (
        prompt + "\n\nImplementation:\n```python\n" + code + "\n```\n\n"
        "Write 6-8 concise test cases (setup lines + asserts, blank-line separated) that would "
        "most likely catch hidden-test failures. " + focus +
        " End each assert with `# rule: <spec rule>`."
    )
    edge_raw = _call(
        llm,
        [{"role": "system", "content": SYS_CHECK.format(entry=entry)},
         {"role": "user", "content": edge_user}],
        max_tokens=max_tokens, temperature=0.4,
    )
    edge_tests = _clean_tests(edge_raw, entry)
    if not edge_tests:
        return None

    edge_res = _run(sandbox, code, edge_tests)
    if edge_res.get("passed"):
        return None

    cur = code
    for _round in range(2):
        if (llm.remaining_calls <= 0 or llm.remaining_tokens < 900
                or sandbox.remaining_execs <= 0):
            return cur
        tb = (edge_res.get("stderr") or "")[-1500:]
        fix_user = (
            prompt + "\n\nCode:\n```python\n" + cur + "\n```\n\n"
            "The following edge-case tests failed:\n" + edge_tests + "\n\n"
            "Traceback:\n" + tb +
            "\n\nFix the bug without breaking existing behavior. Re-check state isolation, "
            "tie-breaking, boundary, and strict-mode behaviors. Return complete corrected "
            "code in a ```python``` block."
        )
        fixed = _extract_code(_call(
            llm,
            [{"role": "system", "content": SYS_CODER},
             {"role": "user", "content": fix_user}],
            max_tokens=3200, temperature=0.15,
        ))
        if not fixed or fixed == cur:
            return cur

        # Verify fix against public + edge together.
        if sandbox.remaining_execs > 0:
            check = _run(sandbox, fixed, (public_tests + "\n" + edge_tests).strip())
        else:
            return cur
        if check.get("passed"):
            return fixed

        # If public still passes but edges still fail, adopt and iterate.
        if sandbox.remaining_execs > 0:
            pub_check = _run(sandbox, fixed, public_tests)
            if pub_check.get("passed"):
                cur = fixed
                edge_res = (_run(sandbox, cur, edge_tests)
                            if sandbox.remaining_execs > 0 else check)
                if edge_res.get("passed"):
                    return cur
                continue
            else:
                return cur  # new code broke public -> revert
    return cur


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
        "\n\nBefore coding, list (briefly, in comments at top of the code) every rule from the "
        "spec you will honor: signature, return shape, ordering/tie-break, boundaries (zero/"
        "negative/empty), strict-mode exceptions, state isolation. Then implement to satisfy "
        "EVERY rule. Ensure a top-level `def " + entry + "(...)` (or class) exists at module scope."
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

    # Targeted retry if entry point missing (truncation/rename guards).
    if entry not in code and llm.remaining_calls > 0 and llm.remaining_tokens > 900:
        retry_user = (
            prompt + "\n\nYour previous code did NOT define top-level `def " + entry + "`. "
            "Rewrite the full solution and define `def " + entry + "(...)` at module level."
        )
        newcode = _extract_code(_call(
            llm,
            [{"role": "system", "content": SYS_CODER},
             {"role": "user", "content": retry_user}],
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
            [{"role": "system", "content": SYS_CODER},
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

    # ---- Phase 3: adversarial edge-case synthesis (round 1) ----
    focus1 = ("Prioritize: state isolation between calls and across independent instances, "
              "tie-breaking order, empty/single/degenerate inputs, zero/negative parameter "
              "variations, strict-mode exception types, and read-only ops not mutating state.")
    new_code = _edge_round(llm, sandbox, prompt, entry, code, public_tests, focus1)
    if new_code is None:
        return code
    code = new_code

    # ---- Phase 4: stateful-focused second adversarial round (budget-gated) ----
    if (llm.remaining_calls > 2 and llm.remaining_tokens > 2500
            and sandbox.remaining_execs > 2):
        focus2 = ("Focus specifically on STATEFUL semantics: construct two independent instances "
                  "and interleave operations; verify a missing-key read returns the default "
                  "WITHOUT inserting the key; verify mutable default/return values cannot leak "
                  "state across calls; verify repeated identical calls yield identical results.")
        new_code2 = _edge_round(llm, sandbox, prompt, entry, code, public_tests, focus2)
        if new_code2 is not None:
            code = new_code2

    return code