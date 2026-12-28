"""Harness gen1: sandbox-verified iterative generate/repair with edge-case hardening."""

import re

HARNESS_VERSION = "gen_1_verify_repair"

SYSTEM_PROMPT = (
    "You are an expert Python programmer. Solve the task precisely. "
    "Pay attention to edge cases: empty/degenerate inputs, zero/negative values, "
    "tie-breaking, ordering stability, duplicate keys, large inputs (avoid O(n^2) "
    "if an O(n log n) or O(n) approach exists), strict error handling, and state "
    "isolation across calls. "
    "Return ONLY valid, self-contained Python code inside a single ```python ... ``` block."
)


def _extract_code(text: str) -> str:
    if not text:
        return ""
    blocks = []
    for m in re.finditer(
        r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.DOTALL | re.IGNORECASE
    ):
        blocks.append(m.group(1).strip())
    if blocks:
        return max(blocks, key=len).strip()
    return text.strip()


def _call_llm(llm, messages, temperature=0.2, max_tokens=2600):
    if llm.remaining_calls <= 0 or llm.remaining_tokens <= 64:
        return None
    mt = min(max_tokens, max(64, llm.remaining_tokens - 64))
    try:
        return llm.generate(messages, temperature=temperature, max_tokens=mt)
    except Exception:
        return None


def solve(task: dict, llm, sandbox) -> str:
    prompt = task.get("prompt") or ""
    starter = task.get("starter_code") or ""
    tests = task.get("public_tests") or ""

    base_user = prompt
    if starter:
        base_user += (
            "\n\nExisting/buggy code to fix:\n```python\n" + starter + "\n```"
        )

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": base_user},
    ]

    code = ""
    last_err = ""

    for attempt in range(4):
        if attempt > 0:
            if llm.remaining_calls <= 0 or llm.remaining_tokens <= 128:
                break
            repair_user = (
                "Your previous solution failed the provided public tests. "
                "Fix the bug(s) while satisfying every stated requirement.\n\n"
                "### Problem\n" + prompt + "\n"
                + (
                    "\n### Existing code\n```python\n" + starter + "\n```\n"
                    if starter
                    else ""
                )
                + "\n### Previous solution\n```python\n" + code + "\n```\n"
                + "\n### Failure output\n" + last_err[:1200] + "\n"
                + (
                    "\n### Public tests\n```python\n" + tests[:1500] + "\n```\n"
                    if tests.strip()
                    else ""
                )
                + "\nReturn ONLY the corrected complete code in a ```python ... ``` block."
            )
            messages.append({"role": "user", "content": repair_user})

        resp = _call_llm(llm, messages)
        if not resp:
            break
        messages.append({"role": "assistant", "content": resp})
        new_code = _extract_code(resp)
        if not new_code:
            break
        code = new_code

        if not tests.strip() or sandbox.remaining_execs <= 0:
            break

        try:
            res = sandbox.run_code(code, tests, timeout=3.0)
        except Exception as exc:
            last_err = "sandbox error: " + repr(exc)
            break

        if res.get("passed"):
            # One focused edge-case hardening pass if plenty of budget remains.
            if (
                llm.remaining_calls > 0
                and llm.remaining_tokens > 4000
                and sandbox.remaining_execs > 0
            ):
                harden_user = (
                    "Your solution passes the public tests. Before finalizing, "
                    "silently re-check hidden-test edge cases: empty/degenerate "
                    "inputs, tie-breaking, ordering, large-input complexity, "
                    "negative/zero values, duplicate keys, strict error handling, "
                    "and state isolation. If any fix is needed, return the "
                    "corrected full code in a ```python ... ``` block; otherwise "
                    "return the same code unchanged.\n\n"
                    "### Problem\n" + prompt + "\n"
                    "### Current solution\n```python\n" + code + "\n```"
                )
                messages.append({"role": "user", "content": harden_user})
                resp2 = _call_llm(llm, messages, temperature=0.1)
                if resp2:
                    messages.append({"role": "assistant", "content": resp2})
                    hardened = _extract_code(resp2)
                    if (
                        hardened
                        and hardened != code
                        and sandbox.remaining_execs > 0
                    ):
                        try:
                            res2 = sandbox.run_code(hardened, tests, timeout=3.0)
                            if res2.get("passed"):
                                code = hardened
                        except Exception:
                            pass
            return code

        stderr = res.get("stderr") or ""
        stdout = res.get("stdout") or ""
        last_err = (stderr + "\n" + stdout).strip()
        if not last_err:
            last_err = (
                "error_type=" + str(res.get("error_type"))
                + " returncode=" + str(res.get("returncode"))
            )

    return code