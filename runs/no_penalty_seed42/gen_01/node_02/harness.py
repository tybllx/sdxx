import ast
import re

HARNESS_VERSION = "gen_1_verify_repair_edge"
HARNESS_NOTES = (
    "AST pre-check + public-test-gated verify/repair loop + adversarial "
    "edge-case test synthesis with targeted repair. Fully budget-aware."
)

SYSTEM_PROMPT = (
    "You are an expert Python programmer. Return ONLY valid, self-contained Python code "
    "inside a ```python ... ``` block that fully satisfies the specification, including "
    "edge cases: empty inputs, single-element inputs, ties in ordering, negative/zero "
    "values, large inputs (stay reasonably efficient), and strict error handling."
)


def _extract_code(text: str) -> str:
    if not text:
        return ""
    lines = text.splitlines()
    blocks = []
    in_block = False
    buf = []
    for ln in lines:
        st = ln.strip()
        if not in_block:
            if re.match(r"^```(?:python|py)?\s*$", st, flags=re.IGNORECASE):
                in_block = True
                buf = []
        elif st == "```":
            blocks.append("\n".join(buf).strip())
            in_block = False
            buf = []
        else:
            buf.append(ln)
    if in_block and buf:
        blocks.append("\n".join(buf).strip())
    if blocks:
        return max(blocks, key=len).strip()
    return text.strip()


def _ast_ok(code: str):
    try:
        ast.parse(code)
        return True, ""
    except SyntaxError as e:
        return False, "SyntaxError: %s (line %s)" % (e.msg, e.lineno)


def _budget_can_call(llm) -> bool:
    return (
        getattr(llm, "remaining_calls", 0) > 0
        and getattr(llm, "remaining_tokens", 0) > 400
    )


def _budget_can_exec(sandbox) -> bool:
    return getattr(sandbox, "remaining_execs", 0) > 0


def _run_sandbox(sandbox, code: str, tests: str):
    """Returns dict or None if budget/sandbox prevented execution."""
    if not _budget_can_exec(sandbox):
        return None
    try:
        return sandbox.run_code(code, tests, timeout=3.0)
    except Exception as e:
        return {
            "passed": False,
            "returncode": -1,
            "stdout": "",
            "stderr": "%s: %s" % (type(e).__name__, e),
            "timed_out": False,
            "error_type": type(e).__name__,
        }


def _diagnose(result: dict) -> str:
    if not result:
        return "no sandbox result"
    if result.get("timed_out"):
        return "TIMED OUT (likely infinite loop or too-slow algorithm)"
    et = result.get("error_type") or ""
    err = (result.get("stderr") or "").strip()
    if not err:
        err = (result.get("stdout") or "").strip()
    if len(err) > 1200:
        err = err[-1200:]
    return ("error_type=%s\n%s" % (et, err)) if et else err


def _llm_generate(llm, messages, max_tokens=2200):
    if not _budget_can_call(llm):
        return None
    try:
        return llm.generate(messages, temperature=0.2, max_tokens=max_tokens)
    except Exception:
        return None


def _public_test_gate(task, code, sandbox):
    """
    Run code against public tests. Return (passed, result).
    If no public tests exist, synthetically check importability via AST already done.
    """
    tests = task.get("public_tests") or ""
    if not tests.strip():
        return True, None
    r = _run_sandbox(sandbox, code, tests)
    if r is None:
        return True, None
    return bool(r.get("passed")), r


def _synthesize_edge_tests(task, code, llm):
    """
    Ask the LLM (once) to produce adversarial edge-case tests derived from the
    SPEC (not the implementation). Return test code string or "".
    """
    if not _budget_can_call(llm):
        return ""
    prompt = (
        "You are writing adversarial unit tests to catch bugs in a Python solution. "
        "Focus on corner cases that hidden tests may probe: empty/degenerate inputs, "
        "single elements, ties/equal keys, zero/negative values, boundary lengths, "
        "and strict error behavior. Do NOT restate the visible public tests.\n\n"
        "Specification:\n" + task["prompt"] + "\n\n"
        "Entry point: " + task.get("entry_point", "(see spec)") + "\n\n"
        "Public tests (for reference only):\n" + (task.get("public_tests") or "(none)") + "\n\n"
        "Return ONLY a ```python ... ``` block of assert-based tests that import/define the "
        "entry point from the submitted module. Keep it self-contained and short (<60 lines)."
    )
    resp = _llm_generate(llm, [
        {"role": "system", "content": "You write concise adversarial assertion tests in Python."},
        {"role": "user", "content": prompt},
    ], max_tokens=1200)
    if not resp:
        return ""
    return _extract_code(resp)


def _repair(task, code, failure_info, llm, *, stage_hint):
    """
    Ask LLM for a targeted repair given the failing traceback. Returns new code
    or None if we can't call.
    """
    if not _budget_can_call(llm):
        return None
    msg = (
        "The submitted solution failed at '%s' with the following diagnostic:\n\n"
        "%s\n\n"
        "Fix the ROOT CAUSE, not just this one assertion. Preserve the required signature "
        "and behavior from the specification, and handle general edge cases.\n\n"
        "Specification:\n%s\n\n"
        "Current code:\n```python\n%s\n```\n\n"
        "Return ONLY the full corrected code in a ```python ... ``` block."
        % (stage_hint, failure_info, task["prompt"], code)
    )
    resp = _llm_generate(llm, [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": msg},
    ], max_tokens=2400)
    if not resp:
        return None
    new_code = _extract_code(resp)
    return new_code or None


def solve(task: dict, llm, sandbox) -> str:
    # ---- Phase 1: initial generation ----
    user_content = task["prompt"]
    if task.get("starter_code"):
        user_content += (
            "\n\nExisting code to fix (has bugs; fix root causes):\n```python\n"
            + task["starter_code"]
            + "\n```"
        )
    resp = _llm_generate(
        llm,
        [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
        max_tokens=2600,
    )
    code = _extract_code(resp) if resp else ""

    # ---- Phase 2: AST + public-test verification / repair loop ----
    # 1) AST pre-check (no sandbox cost)
    ok, err = _ast_ok(code) if code else (False, "empty code")
    if not ok and _budget_can_call(llm):
        repaired = _repair(task, code, "AST/Syntax error: " + err, llm,
                           stage_hint="syntax/parse stage")
        if repaired:
            code = repaired
            ok, err = _ast_ok(code)
            if not ok:
                # Try one more targeted syntax repair if budget remains
                if _budget_can_call(llm):
                    repaired2 = _repair(task, code, "Still failing AST: " + err, llm,
                                        stage_hint="syntax retry")
                    if repaired2:
                        code = repaired2

    # 2) Public-test gate with targeted repairs (max 2 repairs)
    for attempt in range(2):
        passed, result = _public_test_gate(task, code, sandbox)
        if passed:
            break
        if not _budget_can_call(llm):
            break
        diag = _diagnose(result)
        repaired = _repair(
            task, code, diag, llm,
            stage_hint="public tests (attempt %d)" % (attempt + 1),
        )
        if not repaired:
            break
        # Ensure repaired code AST-parses before spending a sandbox exec
        if _ast_ok(repaired)[0]:
            code = repaired
        else:
            # Still try to surface a syntax-only repair
            ast_err = _ast_ok(repaired)[1]
            fixed = _repair(task, repaired, "AST error after repair: " + ast_err, llm,
                            stage_hint="post-repair syntax fix")
            if fixed and _ast_ok(fixed)[0]:
                code = fixed
            else:
                break

    # ---- Phase 3: adversarial edge-case synthesis + targeted repair ----
    # Only run edge-case probing if we have sandbox and LLM budget,
    # and the public gate passed (otherwise we already used repairs).
    pub_passed, _ = _public_test_gate(task, code, sandbox) if _budget_can_exec(sandbox) else (True, None)
    if pub_passed and _budget_can_call(llm) and _budget_can_exec(sandbox):
        edge_tests = _synthesize_edge_tests(task, code, llm)
        if edge_tests and edge_tests.strip():
            er = _run_sandbox(sandbox, code, edge_tests)
            if er and not er.get("passed"):
                diag = _diagnose(er)
                # One targeted repair based on the edge-case failure
                if _budget_can_call(llm):
                    repaired = _repair(
                        task, code,
                        "Edge-case tests failed. This likely indicates a hidden-test bug:\n" + diag,
                        llm, stage_hint="adversarial edge cases",
                    )
                    if repaired and _ast_ok(repaired)[0]:
                        # Re-validate against public tests before accepting
                        ok_pub, _ = _public_test_gate(task, repaired, sandbox)
                        if ok_pub:
                            code = repaired
                        else:
                            # Prefer keeping the version that passed public tests
                            pass

    return code.strip()