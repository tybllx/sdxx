"""Gen 3 Candidate 1 harness.

Contract:
    def solve(task, llm, sandbox) -> str

Strategy (budget-safe, all invocations guarded):
    1. High-quality single generation with an edge-case-oriented system prompt.
    2. AST syntax guard: if code doesn't parse, do a cheap syntax-only repair
       (up to 2 tries) BEFORE spending a sandbox exec.
    3. Visible-test verify + repair loop (up to 2 rounds): pass the traceback
       back for a targeted logic fix.
    4. If visible tests pass, adversarial self-test phase: ask the model to
       write extra assertions probing hidden-test corner cases, run them, and
       repair only if they fail (verified against both edge- and public-tests
       before accepting the fix).
"""

import ast
import re

HARNESS_VERSION = "gen_3_c1"

_SYSTEM = (
    "You are an expert Python engineer. Return ONLY valid, self-contained Python "
    "code in a single ```python ... ``` block, defining the exact required signature. "
    "Handle corner cases rigorously: empty/degenerate inputs, single-element inputs, "
    "duplicates, tie-breaking and ordering, state isolation between calls, input "
    "immutability, exact error types/messages, and time complexity for large inputs. "
    "No prose outside the code block."
)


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


def _is_valid(code: str):
    try:
        ast.parse(code)
        return True, ""
    except SyntaxError as e:
        return False, f"SyntaxError at line {e.lineno}: {e.msg}"


def _user_prompt(task: dict) -> str:
    parts = [task["prompt"]]
    if task.get("starter_code"):
        parts.append(
            "Existing code to fix (buggy starter):\n```python\n"
            + task["starter_code"] + "\n```"
        )
    return "\n\n".join(parts)


def _gen(llm, msgs, temp=0.2, max_tokens=1900):
    if llm.remaining_calls < 1:
        return ""
    mt = min(max_tokens, llm.remaining_tokens - 200)
    if mt < 400:
        return ""
    return llm.generate(msgs, temperature=temp, max_tokens=mt)


def _repair(llm, messages, code, err_msg, temp=0.2, max_tokens=1900):
    """Append a repair turn; return only syntactically valid replacement code."""
    if llm.remaining_calls < 1 or llm.remaining_tokens < 800:
        return None
    messages.append({"role": "assistant", "content": code})
    messages.append({"role": "user", "content": err_msg})
    r = _gen(llm, messages, temp=temp, max_tokens=max_tokens)
    nc = _extract_code(r)
    if nc and _is_valid(nc)[0]:
        return nc
    return None


def solve(task: dict, llm, sandbox) -> str:
    if llm.remaining_calls < 1 or llm.remaining_tokens < 800:
        return ""

    messages = [
        {"role": "system", "content": _SYSTEM},
        {"role": "user", "content": _user_prompt(task)},
    ]
    code = _extract_code(_gen(llm, messages, temp=0.2, max_tokens=1900))

    # --- 1. Syntax-guard repair (no execs spent) ---
    for _ in range(2):
        ok, err = _is_valid(code)
        if ok:
            break
        nc = _repair(
            llm, messages, code,
            f"Your code has a syntax error ({err}). Return the full corrected "
            f"Python file only, in a ```python``` block.",
            temp=0.1,
        )
        if nc:
            code = nc
        else:
            break

    if not _is_valid(code)[0]:
        return code

    public_tests = (task.get("public_tests") or "").strip()
    if not public_tests:
        return code

    # --- 2. Visible-test verify + repair loop ---
    passed = False
    for _ in range(2):
        if sandbox.remaining_execs < 1:
            break
        result = sandbox.run_code(code, public_tests, timeout=3.0)
        if result.get("passed"):
            passed = True
            break
        stderr = (result.get("stderr") or "")[-1000:]
        nc = _repair(
            llm, messages, code,
            "Your code failed the visible tests. Diagnose the root cause -- "
            "check edge cases: empty/degenerate inputs, single-element inputs, "
            "duplicates, tie-breaking, state isolation across calls, input "
            "mutation, off-by-one, and exact error handling -- then return the "
            "full corrected Python file only.\n\nFailure:\n" + stderr,
            temp=0.2,
        )
        if nc:
            code = nc
        else:
            break

    if not passed:
        return code

    # --- 3. Adversarial edge-case self-test phase (closes public->hidden gap) ---
    if (sandbox.remaining_execs >= 1 and llm.remaining_calls >= 1
            and llm.remaining_tokens >= 2500):
        test_ask = (
            "The code passed the visible tests. Write a short Python snippet "
            "with additional assertions probing edge cases hidden tests likely "
            "check: empty/degenerate inputs, single-element inputs, duplicates, "
            "tie-breaking/ordering, large-input behavior, state isolation across "
            "calls, input immutability, and exact error conditions. Assume the "
            "solution function(s) are already defined -- do NOT redefine them. "
            "Output ONLY a ```python``` block of assertions."
        )
        tmsgs = [
            {"role": "system", "content": "You write rigorous Python test assertions."},
            {"role": "user", "content":
                task["prompt"]
                + "\n\nSolution:\n```python\n" + code + "\n```\n\n"
                + test_ask},
        ]
        tcode = _extract_code(_gen(llm, tmsgs, temp=0.3, max_tokens=1000))
        if tcode:
            tres = sandbox.run_code(code, tcode, timeout=3.0)
            if not tres.get("passed"):
                terr = (tres.get("stderr") or "")[-900:]
                nc = _repair(
                    llm, messages, code,
                    "Your code passed visible tests but failed additional "
                    "edge-case assertions. Fix the genuine logic bug (do not "
                    "weaken or special-case semantics) and return the full "
                    "corrected Python file only.\n\nEdge-case failure:\n" + terr,
                    temp=0.2,
                )
                if nc:
                    ok_edge = True
                    if sandbox.remaining_execs >= 1:
                        ok_edge = sandbox.run_code(
                            nc, tcode, timeout=3.0).get("passed", False)
                    ok_pub = True
                    if ok_edge and sandbox.remaining_execs >= 1:
                        ok_pub = sandbox.run_code(
                            nc, public_tests, timeout=3.0).get("passed", False)
                    if ok_edge and ok_pub:
                        code = nc

    return code