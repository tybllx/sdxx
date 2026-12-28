import re
import ast

HARNESS_VERSION = "gen_2_edge_verified"

SYSTEM_PROMPT = (
    "You are an expert Python programmer. Return ONLY valid, complete, self-contained "
    "Python code inside a ```python ... ``` block. Implement exactly the requested "
    "signature and semantics. Pay careful attention to edge cases: empty inputs, "
    "single-element inputs, ties and tie-breaking rules, duplicates, zero/negative "
    "numbers, boundary conditions, and large values. Do not add extraneous I/O, prints, "
    "or top-level side effects."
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


def _valid_python(code: str) -> bool:
    if not code or not code.strip():
        return False
    try:
        ast.parse(code)
        return True
    except SyntaxError:
        return False
    except Exception:
        return False


def _can_call(llm) -> bool:
    try:
        return getattr(llm, "remaining_calls", 0) > 0 and getattr(llm, "remaining_tokens", 0) > 128
    except Exception:
        return False


def _can_exec(sandbox) -> bool:
    try:
        return getattr(sandbox, "remaining_execs", 0) > 0
    except Exception:
        return False


def _safe_max_tokens(llm, cap=2600) -> int:
    try:
        rem = getattr(llm, "remaining_tokens", cap)
        return max(256, min(cap, rem - 64))
    except Exception:
        return cap


def _generate(llm, messages):
    if not _can_call(llm):
        return ""
    try:
        resp = llm.generate(messages, temperature=0.2, max_tokens=_safe_max_tokens(llm))
    except Exception:
        return ""
    return _extract_code(resp)


def _run(sandbox, code, test):
    if not _can_exec(sandbox):
        return None
    if not code or not code.strip():
        return None
    try:
        return sandbox.run_code(code, test, timeout=3.0)
    except Exception:
        return None


def _make_repair_messages(prompt: str, code: str, error: str, extra: str = ""):
    content = (
        "The following Python solution failed verification.\n\n"
        "PROBLEM:\n" + prompt + "\n\n"
        "CURRENT CODE:\n```python\n" + code + "\n```\n\n"
        "TRACEBACK / FAILURE:\n```\n" + (error or "")[-1800:] + "\n```\n\n"
        + extra +
        "Return the corrected, complete, self-contained Python code inside a "
        "```python ... ``` block."
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": content},
    ]


def solve(task: dict, llm, sandbox) -> str:
    best_code = ""
    try:
        prompt = task.get("prompt", "") or ""
        starter = task.get("starter_code") or ""
        public_tests = task.get("public_tests") or ""

        # ---- Stage 1: initial generation (or starter as seed) ----
        user = prompt
        if starter.strip():
            user += "\n\nExisting code to fix:\n```python\n" + starter + "\n```"
        initial_messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user},
        ]
        code = _generate(llm, initial_messages)
        if not code.strip():
            code = starter.strip()
        best_code = code

        # ---- Stage 2: verify against public tests + traceback-driven repair ----
        public_passed = False
        max_repairs = 3
        repairs = 0

        while True:
            # Static syntax gate
            if not _valid_python(code):
                if not _can_call(llm) or repairs >= max_repairs:
                    break
                new_code = _generate(llm, _make_repair_messages(
                    prompt, code,
                    "SyntaxError: the code is not valid Python.",
                    "Ensure the entire code is syntactically valid and complete, "
                    "with no truncated or unclosed blocks."
                ))
                repairs += 1
                if not new_code.strip() or new_code == code:
                    break
                code = new_code
                continue

            # Nothing to execute against -> accept as-is
            if not public_tests.strip():
                best_code = code
                public_passed = True
                break

            if not _can_exec(sandbox):
                best_code = code
                break

            result = _run(sandbox, code, public_tests)
            if result is None:
                best_code = code
                break
            if result.get("passed"):
                best_code = code
                public_passed = True
                break

            # Failed -> repair with traceback
            if not _can_call(llm) or repairs >= max_repairs:
                break
            err = (result.get("stderr") or "") + "\n" + (result.get("stdout") or "")
            new_code = _generate(llm, _make_repair_messages(
                prompt, code, err,
                "Do not weaken the specification. Fix the root cause and re-verify "
                "against all corner cases mentioned in the problem."
            ))
            repairs += 1
            if not new_code.strip() or new_code == code:
                break
            code = new_code

        code = best_code

        # ---- Stage 3: adversarial self-verification on corner cases ----
        if public_passed and _can_call(llm) and _can_exec(sandbox) and public_tests.strip():
            adv_messages = [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": (
                    "The following Python code passes the provided public tests.\n\n"
                    "PROBLEM:\n" + prompt + "\n\n"
                    "CODE:\n```python\n" + code + "\n```\n\n"
                    "Write a Python test script (using `assert` statements and ending with "
                    "`print('ADV_OK')`) that exercises tricky corner cases of the required "
                    "API: empty input, single-element input, duplicate/equal values, "
                    "tie-breaking rules, zero and negative values, boundary sizes, and any "
                    "specification-specific edge case (e.g., strict vs non-strict flags, "
                    "maximum/minimum constraints). The script runs in the same module as "
                    "the code above, so call the function/class directly. "
                    "Return ONLY the test script inside a ```python ... ``` block."
                )},
            ]
            adv_tests = _generate(llm, adv_messages)
            if adv_tests.strip():
                combined = code + "\n\n" + adv_tests
                adv_result = _run(sandbox, combined, "")
                if adv_result is not None and not adv_result.get("passed"):
                    err = (adv_result.get("stderr") or "") + "\n" + (adv_result.get("stdout") or "")
                    if _can_call(llm):
                        fixed = _generate(llm, _make_repair_messages(
                            prompt, code, err,
                            "This failure came from your own adversarial corner-case tests. "
                            "Fix the underlying bug (do NOT weaken the tests). "
                            "Return the corrected solution code."
                        ))
                        if fixed.strip() and fixed != code and _valid_python(fixed):
                            # Only adopt the fix if it still passes public tests
                            if _can_exec(sandbox):
                                recheck = _run(sandbox, fixed, public_tests)
                                if recheck is not None and recheck.get("passed"):
                                    code = fixed
                                    best_code = fixed
                            else:
                                code = fixed
                                best_code = fixed

    except Exception:
        pass

    return best_code if isinstance(best_code, str) else ""