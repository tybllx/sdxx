"""
Gen 1 Harness: verify-repair loop with adversarial edge-case test synthesis.
Contract: def solve(task: dict, llm, sandbox) -> str
"""
import re

HARNESS_VERSION = "gen_1_verify_repair"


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


def _run(sandbox, code, tests):
    if sandbox.remaining_execs <= 0 or not code:
        return None
    try:
        return sandbox.run_code(code, tests or "", timeout=3.0)
    except Exception:
        return None


def _fmt(res):
    if not res:
        return "no result"
    parts = []
    if res.get("error_type"):
        parts.append("error_type=" + str(res["error_type"]))
    if res.get("timed_out"):
        parts.append("timed_out=True")
    stderr = (res.get("stderr") or "").strip()
    if stderr:
        parts.append(stderr[-600:])
    return "\n".join(parts) if parts else "unknown failure"


SYS = (
    "You are an expert Python engineer. Produce concise, self-contained, "
    "correct Python code inside a ```python ... ``` block that satisfies the "
    "specification and handles edge cases: empty/degenerate inputs, zero or "
    "boundary values, large inputs (efficient algorithms), tie-breaking, "
    "strict error handling, and state isolation across calls."
)


def _gen_code(llm, prompt, starter):
    user = prompt
    if starter:
        user += "\n\nExisting code to fix:\n```python\n" + starter + "\n```"
    msgs = [{"role": "system", "content": SYS},
            {"role": "user", "content": user}]
    return _extract_code(llm.generate(msgs, temperature=0.2, max_tokens=1600))


def _repair(llm, prompt, code, tests, failure):
    user = (prompt
            + "\n\nCurrent code:\n```python\n" + code + "\n```"
            + "\n\nTests that failed:\n```python\n" + (tests or "") + "\n```"
            + "\n\nFailure output:\n" + failure
            + "\n\nReturn the full corrected Python implementation in one "
            + "```python ... ``` block.")
    msgs = [{"role": "system", "content": SYS},
            {"role": "user", "content": user}]
    return _extract_code(llm.generate(msgs, temperature=0.15, max_tokens=1800))


def _gen_edge_tests(llm, prompt, code, entry):
    user = (prompt
            + "\n\nSolution code:\n```python\n" + code + "\n```"
            + "\n\nWrite 6-10 adversarial edge-case assert statements for "
            + "`" + (entry or "the entry point") + "`. Focus ONLY on corner "
            + "cases: empty inputs, degenerate/zero cases, boundary values, "
            + "large/deep inputs (perf), tie-breaking, state isolation across "
            + "multiple calls, and invalid-input error handling. Return ONLY "
            + "a ```python``` block of assert statements that can be executed "
            + "after the solution definition. No pytest, no __main__, no prints.")
    msgs = [{"role": "system", "content": "You write adversarial unit tests."},
            {"role": "user", "content": user}]
    return _extract_code(llm.generate(msgs, temperature=0.3, max_tokens=1000))


def solve(task: dict, llm, sandbox) -> str:
    prompt = task["prompt"]
    starter = task.get("starter_code") or ""
    entry = task.get("entry_point", "")
    public = task.get("public_tests") or ""

    best_code = None
    best_score = -1

    # Stage 1: initial generation + public-test verify/repair
    code = _gen_code(llm, prompt, starter)
    if not code:
        return ""

    res = _run(sandbox, code, public)
    if res and res.get("passed"):
        best_code, best_score = code, 100
    elif res is not None:
        for _ in range(2):
            if llm.remaining_calls <= 0 or llm.remaining_tokens <= 600:
                break
            if sandbox.remaining_execs <= 0:
                break
            new_code = _repair(llm, prompt, code, public, _fmt(res))
            if new_code:
                code = new_code
            res = _run(sandbox, code, public)
            if res is None:
                break
            if res.get("passed"):
                best_code, best_score = code, 100
                break
        if best_code is None and code:
            best_code, best_score = code, 40
    else:
        best_code, best_score = code, 0

    # Stage 2: adversarial edge-case testing when public tests pass
    if (best_score == 100
            and llm.remaining_calls > 0
            and llm.remaining_tokens > 1200
            and sandbox.remaining_execs > 0):
        edge = _gen_edge_tests(llm, prompt, best_code, entry)
        if edge:
            combined = (public + "\n\n" + edge) if public else edge
            r2 = _run(sandbox, best_code, combined)
            if r2 is not None and not r2.get("passed"):
                # one targeted repair using the adversarial failure trace
                if (llm.remaining_calls > 0
                        and llm.remaining_tokens > 800
                        and sandbox.remaining_execs > 0):
                    fixed = _repair(llm, prompt, best_code, combined, _fmt(r2))
                    if fixed:
                        r3 = _run(sandbox, fixed, combined)
                        if r3 is not None and r3.get("passed"):
                            best_code = fixed

    return best_code or ""