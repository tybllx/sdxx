"""
Generation 1 Harness (h1_verify).

General agentic loop over a frozen non-thinking LLM:
  1. Generate candidate code; verify against public_tests in the sandbox.
     On failure, feed the traceback back and re-generate (budget-bounded).
  2. After public tests pass, ask the model to author strict adversarial
     edge-case assertions (empty/singleton inputs, ties, boundaries,
     stateful repeats) and run them against the code.
  3. If edge assertions fail, request a corrected implementation; adopt it
     only if it still passes public_tests (safe rollback otherwise).
"""
import re

HARNESS_VERSION = "gen_1_verify"
HARNESS_NOTES = "Sandbox-verified loop with adversarial edge-case audit and safe-fix rollback."


def _extract_code(text: str) -> str:
    if not text:
        return ""
    lines = text.splitlines()
    blocks, in_block, buf = [], False, []
    for ln in lines:
        st = ln.strip()
        if not in_block:
            if re.match(r"^```(?:python|py)?\s*$", st, flags=re.IGNORECASE):
                in_block, buf = True, []
        else:
            if st == "```":
                blocks.append("\n".join(buf).strip())
                in_block, buf = False, []
            else:
                buf.append(ln)
    if in_block and buf:
        blocks.append("\n".join(buf).strip())
    if blocks:
        return max(blocks, key=len).strip()
    return text.strip()


def _can_call(llm, min_tokens: int = 300) -> bool:
    try:
        return llm.remaining_calls > 0 and llm.remaining_tokens >= min_tokens
    except Exception:
        return False


def _gen(llm, messages, max_tokens: int = 1600, temp: float = 0.2):
    if not _can_call(llm, min_tokens=200):
        return None
    try:
        avail = max(64, int(llm.remaining_tokens) - 256)
        mt = min(max_tokens, avail)
        if mt < 64:
            return None
        return llm.generate(messages, temperature=temp, max_tokens=mt)
    except Exception:
        return None


def _run(sandbox, code: str, tests: str):
    if sandbox.remaining_execs <= 0:
        return None
    try:
        return sandbox.run_code(code, tests)
    except Exception:
        return None


def _err_snippet(res, limit: int = 600) -> str:
    if not res:
        return "(no result)"
    stderr = (res.get("stderr") or "")
    if not stderr:
        stderr = (res.get("stdout") or "") or res.get("error_type") or "(no output)"
    stderr = stderr.strip()
    if len(stderr) > limit:
        stderr = stderr[-limit:]
    return stderr


def solve(task: dict, llm, sandbox) -> str:
    prompt = task.get("prompt") or ""
    starter = task.get("starter_code") or ""
    public_tests = task.get("public_tests") or ""

    base_user = prompt
    if starter:
        base_user += "\n\nExisting/buggy code to fix:\n```python\n" + starter + "\n```"

    sys_msg = (
        "You are an expert Python programmer. Return ONLY valid, concise, self-contained Python code "
        "inside a ```python ... ``` block that satisfies the specification. Handle all edge cases: "
        "empty/degenerate inputs, singleton inputs, ties/tie-breaking order, boundary values (0, negative, "
        "exact thresholds), stateful repeats (e.g. double delete / delete after clear), and invalid inputs."
    )

    # Phase 1: initial generation
    resp = _gen(llm, [
        {"role": "system", "content": sys_msg},
        {"role": "user", "content": base_user},
    ], max_tokens=1800)
    code = _extract_code(resp or "")
    if not code:
        return ""

    # Phase 2: verify against public tests with traceback feedback
    public_pass = False
    for _ in range(3):
        res = _run(sandbox, code, public_tests)
        if res is None:
            break
        if res.get("passed"):
            public_pass = True
            break
        if not _can_call(llm, min_tokens=250):
            break
        err = _err_snippet(res)
        fix_msgs = [
            {"role": "system", "content": sys_msg},
            {"role": "user", "content": base_user +
             "\n\nCurrent implementation:\n```python\n" + code + "\n```\n\n"
             "Running the public tests raised:\n" + err +
             "\n\nIdentify the root cause and return the corrected full Python implementation in a ```python ... ``` block."},
        ]
        fix_resp = _gen(llm, fix_msgs, max_tokens=1800)
        new_code = _extract_code(fix_resp or "")
        if not new_code or new_code == code:
            break
        code = new_code

    # Phase 3: adversarial edge-case audit & safe fix
    if public_pass and sandbox.remaining_execs > 0 and _can_call(llm, min_tokens=350):
        edge_msg = (
            "An implementation that passes the visible public tests is shown below.\n"
            "```python\n" + code + "\n```\n\n"
            "Hidden tests will probe corner cases. Write a standalone Python test script (in a ```python ... ``` block) "
            "consisting of top-level `assert` statements that try to BREAK this implementation. "
            "Do NOT redefine the implementation; call the required function/class/entry point directly. "
            "Cover: empty/degenerate inputs, singleton inputs, tie-breaking order, boundary values "
            "(0, negative, exactly at threshold), repeated stateful operations, and a moderate-size input. "
            "Return ONLY the assert statements inside the code block."
        )
        edge_resp = _gen(llm, [
            {"role": "system", "content": "You write strict adversarial Python assert tests targeting corner cases."},
            {"role": "user", "content": edge_msg},
        ], max_tokens=900, temp=0.3)
        edge_tests = _extract_code(edge_resp or "")
        if edge_tests and sandbox.remaining_execs > 0:
            eres = _run(sandbox, code, edge_tests)
            if eres is not None and not eres.get("passed"):
                if _can_call(llm, min_tokens=350):
                    err = _err_snippet(eres)
                    fix_resp = _gen(llm, [
                        {"role": "system", "content": sys_msg},
                        {"role": "user", "content": base_user +
                         "\n\nCurrent implementation:\n```python\n" + code + "\n```\n\n"
                         "It passes the public tests but FAILS these edge-case assertions:\n" + err +
                         "\n\nReturn the corrected full Python implementation in a ```python ... ``` block that must still pass all public tests."},
                    ], max_tokens=1800)
                    fixed = _extract_code(fix_resp or "")
                    if fixed and fixed != code and sandbox.remaining_execs > 0:
                        pres = _run(sandbox, fixed, public_tests)
                        if pres is not None and pres.get("passed"):
                            code = fixed

    return code