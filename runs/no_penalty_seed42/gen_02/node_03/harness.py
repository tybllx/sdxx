"""
Generation 2 Harness: verify-then-repair with adversarial edge-case synthesis.

Contract:
    def solve(task: dict, llm, sandbox) -> str

Available task fields:
    - task["task_id"], task["category"], task["prompt"]
    - task["entry_point"], task["public_tests"], task["starter_code"]

Available interfaces:
    - llm.generate(messages, temperature=0.2, max_tokens=1800) -> str
      Properties: llm.remaining_calls, llm.remaining_tokens
    - sandbox.run_code(code, test_code="", timeout=3.0) -> dict
      Properties: sandbox.remaining_execs, sandbox.execs_used
"""

import re

HARNESS_VERSION = "gen_2_verify_repair"
HARNESS_NOTES = (
    "Generate -> verify against public tests -> synthesize adversarial edge tests -> "
    "bounded diagnosis-driven repair loop. Budget-aware (<=6 calls, <=16k tokens, <=12 execs)."
)


def _extract_code(text):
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
        else:
            if st == "```":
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


def _run_tests(sandbox, code, test_code):
    try:
        return sandbox.run_code(code, test_code=test_code, timeout=3.0)
    except Exception as e:
        return {
            "passed": False,
            "returncode": -1,
            "stdout": "",
            "stderr": str(e),
            "timed_out": False,
            "error_type": type(e).__name__,
        }


def _fmt_failure(label, result):
    err = result.get("error_type") or ""
    stderr = (result.get("stderr") or "")[:1200]
    stdout = (result.get("stdout") or "")[:400]
    parts = ["[" + label + "]"]
    if err:
        parts.append("error_type: " + err)
    if stderr:
        parts.append("stderr:\n" + stderr)
    if stdout:
        parts.append("stdout:\n" + stdout)
    return "\n".join(parts)


def solve(task, llm, sandbox) -> str:
    prompt = task.get("prompt", "") or ""
    starter = task.get("starter_code", "") or ""
    entry = task.get("entry_point", "") or ""
    public_tests = task.get("public_tests", "") or ""

    user_content = prompt
    if starter:
        user_content += (
            "\n\nExisting (possibly buggy) code to fix or use as reference:\n"
            "```python\n" + starter + "\n```"
        )

    system_msg = (
        "You are an expert Python programmer. Return ONLY valid, concise, self-contained "
        "Python code inside a ```python ... ``` block. No explanations, no demo code, no "
        "tests in the answer.\n"
        "Think carefully about hidden test cases: edge cases (empty/degenerate inputs), "
        "tie-breaking order, strict error handling, state isolation across calls, and "
        "large-input performance (avoid O(n^2) when O(n log n) or O(n) suffices)."
    )

    messages = [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": user_content},
    ]

    # ---------- Phase 1: initial generation ----------
    if llm.remaining_calls <= 0 or llm.remaining_tokens < 300:
        return ""
    try:
        response = llm.generate(messages, temperature=0.2, max_tokens=2400)
    except Exception:
        return ""
    best_code = _extract_code(response)
    if not best_code:
        return ""
    messages.append({"role": "assistant", "content": response})

    # helpers for running tests with graceful debug strings
    def run_public(code):
        if not public_tests or sandbox.remaining_execs <= 0:
            return True, ""
        r = _run_tests(sandbox, code, public_tests)
        if r.get("passed"):
            return True, ""
        return False, _fmt_failure("PUBLIC TESTS", r)

    def run_adv(code, tests):
        if not tests or sandbox.remaining_execs <= 0:
            return True, ""
        r = _run_tests(sandbox, code, tests)
        if r.get("passed"):
            return True, ""
        return False, _fmt_failure("ADVERSARIAL EDGE TESTS", r)

    # ---------- Phase 2: verify ----------
    diagnosis = ""
    edge_tests = ""

    ok, diag = run_public(best_code)
    if not ok:
        diagnosis = diag
    else:
        # Try to synthesize adversarial edge tests to close public->hidden gap
        if llm.remaining_calls > 0 and llm.remaining_tokens >= 800 and entry:
            edge_prompt = (
                "Write a small set of standalone Python `assert` statements that stress-test "
                "the following solution for entry point `" + entry + "` against the spec below. "
                "Focus on edge cases (empty inputs, boundary values), tie-breaking order, "
                "strict error handling, and cases likely to expose hidden bugs. "
                "Do NOT print anything. Return ONLY code inside a ```python ... ``` block, "
                "no top-level imports, no prints. Use the assert statements to compare "
                "actual vs expected output.\n\n"
                "Spec:\n" + prompt + "\n\n"
                "Solution:\n```python\n" + best_code + "\n```"
            )
            try:
                resp2 = llm.generate(
                    [
                        {"role": "system", "content": "You write adversarial unit tests."},
                        {"role": "user", "content": edge_prompt},
                    ],
                    temperature=0.3,
                    max_tokens=900,
                )
                edge_tests = _extract_code(resp2)
            except Exception:
                edge_tests = ""
        if edge_tests:
            ok, diag = run_adv(best_code, edge_tests)
            if not ok:
                diagnosis = diag

    # ---------- Phase 3: bounded repair loop ----------
    for _ in range(4):
        if not diagnosis:
            break
        if llm.remaining_calls <= 0 or llm.remaining_tokens < 500:
            break
        if sandbox.remaining_execs < 1:
            break

        repair_msg = (
            "The previous solution failed verification.\n\n"
            + diagnosis
            + "\n\nDiagnose the root cause carefully (off-by-one, tie-breaking order, "
            "wrong return format/type, missing edge handling, wrong complexity, "
            "shared-state mutation, or misread spec). Then produce a corrected FULL "
            "solution. Return ONLY valid Python in a ```python ... ``` block."
        )
        messages.append({"role": "user", "content": repair_msg})
        try:
            resp = llm.generate(messages, temperature=0.15, max_tokens=2400)
        except Exception:
            break
        messages.append({"role": "assistant", "content": resp})
        new_code = _extract_code(resp)
        if not new_code:
            break
        best_code = new_code
        diagnosis = ""

        ok, diag = run_public(best_code)
        if not ok:
            diagnosis = diag
            continue

        if edge_tests:
            ok, diag = run_adv(best_code, edge_tests)
            if not ok:
                diagnosis = diag
            else:
                break
        else:
            break

    return best_code