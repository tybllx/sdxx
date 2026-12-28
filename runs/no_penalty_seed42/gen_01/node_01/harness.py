"""Generation 1 Harness (h1_verify_fix.py).

Contract:
    def solve(task: dict, llm, sandbox) -> str

General-purpose agentic control flow:
  * Initial generation (temperature 0.2).
  * Sandbox verification against public_tests.
  * On failure: iterative diagnose-and-fix loop using the failing traceback
    (escalating temperature, bounded by LLM/sandbox budgets).
  * If public tests pass: up to two "hardening" passes that ask the model to
    systematically review & rewrite for corner cases, adopted ONLY when the
    hardened version still passes public tests (no-regression gate).

All required stdlib imports only; no task-specific heuristics.
"""

import re

HARNESS_VERSION = "gen_1_verify_fix"
HARNESS_NOTES = (
    "Verify-and-fix loop against public tests plus a no-regression-gated "
    "edge-case hardening pass."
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


def _compact_error(res) -> str:
    if not isinstance(res, dict):
        return str(res)
    parts = []
    et = res.get("error_type")
    if et:
        parts.append("error_type=" + str(et))
    if res.get("timed_out"):
        parts.append("timed_out=True")
    rc = res.get("returncode")
    if rc is not None:
        parts.append("returncode=" + str(rc))
    out = (res.get("stdout") or "").strip()
    if out:
        parts.append("STDOUT:\n" + out[-800:])
    err = (res.get("stderr") or "").strip()
    if err:
        parts.append("STDERR:\n" + err[-2000:])
    return "\n".join(parts) or "(no diagnostic output)"


def _can_call(llm, min_tokens=500) -> bool:
    try:
        return llm.remaining_calls >= 1 and llm.remaining_tokens >= min_tokens
    except Exception:
        return False


def _can_exec(sandbox) -> bool:
    try:
        return sandbox.remaining_execs >= 1
    except Exception:
        return False


def _safe_generate(llm, messages, temperature=0.2, max_tokens=2200) -> str:
    if not _can_call(llm):
        return ""
    try:
        budget = min(max_tokens, max(300, llm.remaining_tokens - 200))
        resp = llm.generate(
            messages, temperature=temperature, max_tokens=budget
        )
        return resp or ""
    except Exception:
        return ""


def _safe_run(sandbox, code: str, tests: str) -> dict:
    if not _can_exec(sandbox):
        return {
            "passed": False,
            "returncode": None,
            "stdout": "",
            "stderr": "sandbox budget exhausted",
            "timed_out": False,
            "error_type": "BudgetExhausted",
        }
    try:
        res = sandbox.run_code(code, tests, timeout=3.0)
        if not isinstance(res, dict):
            return {
                "passed": False,
                "returncode": None,
                "stdout": "",
                "stderr": str(res),
                "timed_out": False,
                "error_type": "SandboxError",
            }
        return res
    except Exception as e:
        return {
            "passed": False,
            "returncode": None,
            "stdout": "",
            "stderr": repr(e),
            "timed_out": False,
            "error_type": "SandboxException",
        }


SYSTEM_GEN = (
    "You are an expert Python programmer. Solve the task exactly as specified. "
    "Return ONLY valid, self-contained Python code inside a ```python ... ``` block. "
    "Do not include explanatory prose or extra files. Ensure the required "
    "signature/entry point exists, handle degenerate inputs (empty, single, "
    "duplicates, ties, negatives, zero, large inputs) and respect any stated "
    "complexity or error-signaling requirements."
)

SYSTEM_FIX = (
    "You are an expert Python debugger. You will be shown a task specification, "
    "the current implementation, and the failing sandbox traceback from the "
    "public tests. Diagnose the root cause precisely and return a corrected, "
    "complete, self-contained Python program inside a ```python ... ``` block. "
    "Do not change public behavior that already works. Return ONLY code."
)

SYSTEM_HARDEN = (
    "You are a meticulous Python reviewer. You will be shown a task "
    "specification and a passing implementation. Re-read the spec carefully and "
    "produce a hardened version that additionally satisfies subtle requirements: "
    "empty/degenerate inputs, exact tie-breaking, ordering guarantees, mutation "
    "safety (do not mutate caller inputs unless required), strict error handling, "
    "and asymptotically efficient behavior for large inputs. Return ONLY the full "
    "self-contained program inside a ```python ... ``` block."
)


def solve(task: dict, llm, sandbox) -> str:
    prompt = task.get("prompt", "")
    starter = task.get("starter_code") or ""
    tests = task.get("public_tests") or ""

    # ---- 1. Initial generation -------------------------------------------------
    user_content = prompt
    if starter.strip():
        user_content += (
            "\n\nExisting code to fix (may be buggy or incomplete):\n"
            "```python\n" + starter + "\n```"
        )

    messages = [
        {"role": "system", "content": SYSTEM_GEN},
        {"role": "user", "content": user_content},
    ]
    response = _safe_generate(llm, messages, temperature=0.2, max_tokens=2400)
    code = _extract_code(response)

    if not code and llm.remaining_calls < 1:
        return code

    # ---- 2. Verify + repair loop ----------------------------------------------
    last_result = None
    if code and tests and _can_exec(sandbox):
        last_result = _safe_run(sandbox, code, tests)
        # Up to 3 repair attempts while we have budget and tests still fail.
        for attempt in range(3):
            if last_result.get("passed"):
                break
            if not _can_call(llm) or not _can_exec(sandbox):
                break
            diag = _compact_error(last_result)
            fix_user = (
                prompt
                + "\n\nCurrent implementation:\n```python\n" + code + "\n```"
                + "\n\nFailing public-test diagnostics:\n" + diag
                + "\n\nReturn the corrected full Python program in a single "
                  "```python``` block."
            )
            temp = 0.2 + 0.15 * attempt  # 0.2, 0.35, 0.5
            fix_resp = _safe_generate(
                llm,
                [
                    {"role": "system", "content": SYSTEM_FIX},
                    {"role": "user", "content": fix_user},
                ],
                temperature=min(temp, 0.7),
                max_tokens=2400,
            )
            candidate = _extract_code(fix_resp)
            if not candidate or candidate == code:
                continue
            cand_result = _safe_run(sandbox, candidate, tests)
            if cand_result.get("passed") or not last_result.get("passed"):
                code = candidate
                last_result = cand_result
        # (If repairs exhausted budget, we keep the best candidate we have.)

    # ---- 3. Edge-case hardening pass (no-regression gate) ---------------------
    if tests and code and last_result is not None and last_result.get("passed"):
        for _ in range(2):
            if not (_can_call(llm) and _can_exec(sandbox)):
                break
            h_user = (
                prompt
                + "\n\nPassing implementation to harden:\n```python\n"
                + code
                + "\n```"
                + "\n\nProduce an improved full version that preserves public "
                  "behavior and additionally handles corner cases and constraints "
                  "described in the specification. Return only the full program "
                  "in a single ```python``` block."
            )
            h_resp = _safe_generate(
                llm,
                [
                    {"role": "system", "content": SYSTEM_HARDEN},
                    {"role": "user", "content": h_user},
                ],
                temperature=0.3,
                max_tokens=2400,
            )
            hardened = _extract_code(h_resp)
            if not hardened or hardened == code:
                break
            h_result = _safe_run(sandbox, hardened, tests)
            if h_result.get("passed"):
                code = hardened
                last_result = h_result
                break  # adopt once; stop to save budget

    return code