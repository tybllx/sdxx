"""
Recursive Self-Improvement Harness (gen_4_candidate_1).

Contract:
    def solve(task: dict, llm, sandbox) -> str

Design:
  1) Single-shot generation with an edge-case-aware system prompt.
  2) Sandbox-free AST syntax guard + one syntax-repair call when the code
     does not parse (avoids wasting a sandbox execution on invalid code).
  3) Budget-gated public-test verification via the sandbox; on failure, feed
     the real error trace back into a bounded repair loop (<=4 attempts).
  4) Every llm/sandbox call is preceded by an explicit remaining-budget check
     so the harness can never raise BudgetExceededError.
"""

import ast
import re

HARNESS_VERSION = "gen_4_candidate_1"
HARNESS_NOTES = (
    "Two-phase generation: AST syntax guard + budget-gated public-test repair "
    "loop with real error traces and edge-case-focused prompting."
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


def _is_valid_python(code: str) -> bool:
    if not code or not code.strip():
        return False
    try:
        ast.parse(code)
        return True
    except SyntaxError:
        return False
    except Exception:
        return False


def _build_system_prompt(task: dict) -> str:
    parts = [
        "You are an expert Python programmer.",
        "Return ONLY valid, self-contained Python code inside a ```python ... ``` block.",
        "Match the exact required function/class signature and return-type contracts.",
        "Pay special attention to edge cases: empty or degenerate inputs, boundary values,",
        "tie-breaking rules, state isolation across repeated calls, and strict error handling",
        "(return False / expected sentinel values rather than raising unless specified).",
        "Prefer simple, correct algorithms; keep the implementation concise but complete.",
    ]
    if (task.get("starter_code") or "").strip():
        parts.append(
            "A buggy starter_code is provided; locate the bug(s) and return a fully "
            "corrected solution, not a diff."
        )
    return " ".join(parts)


def solve(task: dict, llm, sandbox) -> str:
    prompt = task.get("prompt", "")
    starter = (task.get("starter_code") or "").strip()
    public_tests = (task.get("public_tests") or "").strip()
    system = _build_system_prompt(task)

    user_content = prompt
    if starter:
        user_content += "\n\nExisting buggy code to fix:\n```python\n" + starter + "\n```"

    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user_content},
    ]

    def _max_tokens(preferred: int, floor: int = 600) -> int:
        remaining = llm.remaining_tokens
        if remaining >= preferred + 200:
            return preferred
        if remaining <= floor + 100:
            return floor
        return max(floor, remaining - 200)

    def _can_call(min_tokens: int = 800) -> bool:
        return llm.remaining_calls > 0 and llm.remaining_tokens >= min_tokens

    def _can_exec() -> bool:
        return sandbox.remaining_execs > 0

    def _run_public(code: str):
        if not public_tests or not _can_exec():
            return None
        try:
            return sandbox.run_code(code, public_tests, timeout=4.0)
        except Exception:
            return None

    # --- Phase 1: initial generation ---
    if llm.remaining_calls <= 0:
        return ""
    try:
        response = llm.generate(messages, temperature=0.2, max_tokens=_max_tokens(2400, 800))
    except Exception:
        return ""
    code = _extract_code(response)
    best_code = code

    # --- Phase 2: sandbox-free syntax guard ---
    if code and not _is_valid_python(code) and _can_call(900):
        repair_msgs = messages + [
            {"role": "assistant", "content": response},
            {
                "role": "user",
                "content": (
                    "The code above has a Python SyntaxError. Return ONLY the corrected "
                    "complete Python program inside a ```python ... ``` block, no explanation."
                ),
            },
        ]
        try:
            response2 = llm.generate(
                repair_msgs, temperature=0.1, max_tokens=_max_tokens(2000, 600)
            )
            code2 = _extract_code(response2)
            if code2:
                code = code2
                best_code = code2
                response = response2
        except Exception:
            pass

    if not code:
        return best_code or ""

    # --- Phase 3: if we cannot verify, return immediately ---
    if not public_tests or not _can_exec():
        return code

    result = _run_public(code)
    if result is not None and result.get("passed"):
        return code

    # --- Phase 4: bounded repair loop with test feedback ---
    repair_attempts = 0
    while (
        repair_attempts < 4
        and _can_call(1000)
        and _can_exec()
    ):
        repair_attempts += 1
        err = ""
        if result is not None:
            err = ((result.get("stderr") or "") + "\n" + (result.get("stdout") or "")).strip()
            if result.get("error_type"):
                err = f"[{result.get('error_type')}]\n" + err
            err = err[:1200]

        fb = ["Your previous solution failed the public tests."]
        if err:
            fb.append("Failure output:\n" + err)
        fb.append(
            "Re-read the specification and target the exact failing edge case: "
            "empty/degenerate inputs, boundary values, tie-breaking, state isolation "
            "across calls, and return-type contracts. Return ONLY the corrected full "
            "Python code inside a ```python ... ``` block."
        )
        feedback = "\n\n".join(fb)

        repair_msgs = messages + [
            {"role": "assistant", "content": response},
            {"role": "user", "content": feedback},
        ]
        try:
            response = llm.generate(
                repair_msgs, temperature=0.25, max_tokens=_max_tokens(2000, 600)
            )
        except Exception:
            break

        new_code = _extract_code(response)
        if not new_code:
            break
        code = new_code
        best_code = code

        # Inline syntax guard before spending a sandbox execution.
        if not _is_valid_python(code) and _can_call(900):
            try:
                response = llm.generate(
                    repair_msgs + [
                        {"role": "assistant", "content": response},
                        {
                            "role": "user",
                            "content": (
                                "Your latest code has a Python SyntaxError. Return the "
                                "corrected full Python code inside a ```python ... ``` block."
                            ),
                        },
                    ],
                    temperature=0.1,
                    max_tokens=_max_tokens(1800, 600),
                )
                fixed = _extract_code(response)
                if fixed:
                    code = fixed
                    best_code = fixed
            except Exception:
                pass

        result = _run_public(code)
        if result is not None and result.get("passed"):
            return code

    return code or best_code