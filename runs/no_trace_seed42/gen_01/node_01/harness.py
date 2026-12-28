"""
Generation 1 Harness: sandbox-verified iterative repair + self-review hardening.

Contract:
    def solve(task: dict, llm, sandbox) -> str

Strategy:
  1. First-shot generation with a specification-complete prompt that embeds
     the public tests and any buggy starter code.
  2. Run public_tests in sandbox. On failure, feed stderr/stdout back to the
     LLM and iterate (bounded by remaining calls/tokens/execs).
  3. After public tests pass, run one "adversarial self-review" LLM pass
     targeting corner cases (empty/degenerate input, ties, off-by-one,
     large-input efficiency, error handling). Accept the reviewed code only if
     it still passes public tests (or cannot be re-tested).
  4. Hard fallbacks: never crash on BudgetExceeded; if no code produced,
     return starter_code.
"""

import re

HARNESS_VERSION = "gen_1_verify_repair"


def _extract_code(text, entry=None):
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if not blocks:
        return text.strip()
    if entry:
        for b in blocks:
            if ("def " + entry) in b or ("class " + entry) in b:
                return b.strip()
    return max(blocks, key=len).strip()


def _call(llm, messages, max_tokens, temp=0.2):
    try:
        if llm.remaining_calls <= 0:
            return None
        rt = llm.remaining_tokens
        if rt <= 300:
            return None
        mt = min(max_tokens, max(300, rt - 150))
        return llm.generate(messages, temperature=temp, max_tokens=mt)
    except Exception:
        return None


def _run(sandbox, code, tests):
    try:
        if sandbox.remaining_execs <= 0:
            return None
        return sandbox.run_code(code, tests, timeout=3.0)
    except Exception:
        return None


def _fmt_failure(res):
    return (
        f"returncode={res.get('returncode')} timed_out={res.get('timed_out')} "
        f"error_type={res.get('error_type')}\n"
        f"STDOUT:\n{(res.get('stdout') or '')[-500:]}\n"
        f"STDERR:\n{(res.get('stderr') or '')[-1000:]}"
    )


def solve(task: dict, llm, sandbox) -> str:
    entry = task.get("entry_point") or ""
    prompt = task.get("prompt") or ""
    tests = task.get("public_tests") or ""
    starter = task.get("starter_code") or ""

    sys_msg = (
        "You are an expert Python programmer. Write clean, self-contained Python code that "
        "satisfies the specification. Handle all corner cases: empty/degenerate inputs, "
        "single-element inputs, negative/zero values, duplicates, ties, boundary sizes, "
        "large-input efficiency, mutable defaults, and strict error handling. Use only the "
        "Python standard library. Return ONLY a single ```python ... ``` block containing "
        "the complete solution."
    )

    user_msg = prompt
    if starter:
        user_msg += "\n\nBuggy existing code to fix:\n```python\n" + starter + "\n```"
    if tests:
        user_msg += "\n\nPublic tests that must pass:\n```python\n" + tests + "\n```"

    messages = [
        {"role": "system", "content": sys_msg},
        {"role": "user", "content": user_msg},
    ]

    best_code = ""
    verified = False
    max_attempts = 4

    for _ in range(max_attempts):
        resp = _call(llm, messages, 2400)
        if resp is None:
            break
        code = _extract_code(resp, entry)
        if not code:
            continue
        best_code = code

        if not tests:
            verified = True
            break
        res = _run(sandbox, code, tests)
        if res is None:
            break
        if res.get("passed"):
            verified = True
            break

        messages.append({"role": "assistant", "content": "```python\n" + code + "\n```"})
        messages.append({
            "role": "user",
            "content": (
                "This code failed the public tests. Diagnose the bug and return the FULL "
                "corrected code in a single ```python ... ``` block. Do not include test code.\n\n"
                "Failure details:\n" + _fmt_failure(res)
            ),
        })

    # Self-review hardening pass — only after public tests passed.
    if verified and tests and llm.remaining_calls >= 1 and llm.remaining_tokens >= 1800:
        review_msg = (
            "Critically review the solution below for the task. Check: empty/degenerate input, "
            "single element, negative/zero, duplicates, tie-breaking, boundary sizes, large-input "
            "efficiency, mutable defaults, off-by-one errors, state isolation, strict error "
            "handling. If you find issues, fix them while preserving all working behavior. "
            "Return ONLY a single ```python ... ``` block with the final solution "
            "(unchanged if no issues found).\n\n"
            "TASK:\n" + prompt + "\n\nSOLUTION:\n```python\n" + best_code + "\n```"
        )
        m3 = [
            {"role": "system", "content": (
                "You are a rigorous code reviewer. Return ONLY a single ```python ... ``` block."
            )},
            {"role": "user", "content": review_msg},
        ]
        resp3 = _call(llm, m3, 2000, temp=0.1)
        code3 = _extract_code(resp3 or "", entry)
        if code3 and code3 != best_code:
            res3 = _run(sandbox, code3, tests)
            if res3 is None:
                # cannot verify -> conservatively keep original passing code
                pass
            elif res3.get("passed"):
                best_code = code3
            elif llm.remaining_calls >= 1 and llm.remaining_tokens >= 1200:
                m4 = m3 + [
                    {"role": "assistant", "content": "```python\n" + code3 + "\n```"},
                    {"role": "user", "content": (
                        "Your reviewed code broke the public tests. Fix it and return the "
                        "corrected full code in a single ```python ... ``` block.\n\n"
                        + _fmt_failure(res3)
                    )},
                ]
                resp4 = _call(llm, m4, 1800)
                code4 = _extract_code(resp4 or "", entry)
                if code4:
                    # Only accept if it passes; else keep the original verified code.
                    res4 = _run(sandbox, code4, tests)
                    if res4 is None or res4.get("passed"):
                        best_code = code4

    if not best_code:
        best_code = starter
    return best_code