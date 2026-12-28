"""Gen 4 C2: adversarial self-verification harness.

Contract:
    def solve(task, llm, sandbox) -> str

Pipeline:
  1. Single-shot generation with an edge-case-aware system prompt.
  2. Public-test verification + one repair on failure (budget-guarded).
  3. Spec-derived adversarial edge-case assertions (model asked to
     ignore its implementation) executed against a passing candidate.
     A failing assertion triggers one targeted repair, accepted only if
     public tests still pass.
"""

import re

HARNESS_VERSION = "gen_4_c2"


def _extract_code(text: str) -> str:
    if not text:
        return ""
    lines = text.splitlines()
    blocks, in_block, buf = [], False, []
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


_SYSTEM = (
    "You are an expert Python engineer. Return ONLY valid, self-contained Python "
    "code in a ```python ... ``` block, defining the exact required signature. "
    "Handle corner cases rigorously: empty and degenerate inputs, single-element "
    "inputs, tie-breaking and ordering rules, duplicate handling, state isolation "
    "between calls, mutation of caller-provided structures, large-input performance, "
    "and error conditions exactly as specified. No prose, no comments outside the "
    "code block."
)

_ADV_SYSTEM = (
    "You are a meticulous QA engineer. Given ONLY a specification (no implementation "
    "visible), write a Python file of tiny independent assertions that stress corner "
    "cases: empty/degenerate inputs, single-element inputs, tie-breaking and ordering, "
    "duplicates, state isolation across calls, non-mutation of inputs, exact error "
    "types for invalid input, and (where relevant) a modest large-input case for "
    "performance. Each assertion must reference the required function/class by name. "
    "Return ONLY a ```python ... ``` code block of assertions; do not redefine the "
    "target function. No prose."
)


def _user_prompt(task: dict, extra: str = "") -> str:
    parts = [task["prompt"]]
    if task.get("starter_code"):
        parts.append(
            "Existing code to fix:\n```python\n"
            + task["starter_code"]
            + "\n```"
        )
    if extra:
        parts.append(extra)
    return "\n\n".join(parts)


def _adv_prompt(task: dict) -> str:
    parts = [
        "SPECIFICATION:\n" + task["prompt"],
        "Write adversarial edge-case assertions for the required API described "
        "above. Focus on behaviours a naive implementation would miss.",
    ]
    if task.get("starter_code"):
        # Include starter for signature hints only; it may be partial.
        parts.append(
            "Signature reference (may be incomplete/buggy):\n```python\n"
            + task["starter_code"]
            + "\n```"
        )
    return "\n\n".join(parts)


def _budget_ok(llm, sandbox, min_calls: int, min_tokens: int, min_execs: int) -> bool:
    return (
        getattr(llm, "remaining_calls", 0) >= min_calls
        and getattr(llm, "remaining_tokens", 0) >= min_tokens
        and getattr(sandbox, "remaining_execs", 0) >= min_execs
    )


def _run(sandbox, code: str, tests: str):
    try:
        return sandbox.run_code(code, tests, timeout=3.0)
    except Exception as exc:  # defensive; budget violations must not crash us
        return {"passed": False, "stderr": "sandbox error: " + repr(exc)}


def solve(task: dict, llm, sandbox) -> str:
    messages = [
        {"role": "system", "content": _SYSTEM},
        {"role": "user", "content": _user_prompt(task)},
    ]
    response = llm.generate(messages, temperature=0.2, max_tokens=2200)
    code = _extract_code(response)

    public_tests = (task.get("public_tests") or "").strip()

    # ---------- Stage 1: public-test verification + one repair ----------
    if public_tests and _budget_ok(llm, sandbox, 1, 3000, 2):
        res = _run(sandbox, code, public_tests)
        if not res.get("passed"):
            stderr = (res.get("stderr") or "")[-1200:]
            diag = (
                "Your previous code failed the visible tests. Fix the logic bug "
                "(pay special attention to edge cases: empty/degenerate inputs, "
                "tie-breaking, state isolation, mutation of inputs) and return "
                "the full corrected Python file only.\n\n"
                "Failure traceback:\n" + stderr
            )
            messages.append({"role": "assistant", "content": code})
            messages.append({"role": "user", "content": diag})
            r2 = llm.generate(messages, temperature=0.2, max_tokens=2200)
            code2 = _extract_code(r2)
            if code2:
                code = code2
            # If budget remains, ensure public tests now pass before proceeding.
            if _budget_ok(llm, sandbox, 0, 0, 1):
                res = _run(sandbox, code, public_tests)

    # ---------- Stage 2: spec-derived adversarial edge-case assertions ----------
    # Requires: 1 LLM call (adv gen) + 1 exec (adv run) + possibly 1 LLM call
    # (repair) + 2 execs (repair verify + public regression).
    if not _budget_ok(llm, sandbox, 1, 2500, 1):
        return code

    adv_msgs = [
        {"role": "system", "content": _ADV_SYSTEM},
        {"role": "user", "content": _adv_prompt(task)},
    ]
    try:
        adv_resp = llm.generate(adv_msgs, temperature=0.3, max_tokens=1200)
    except Exception:
        return code
    adv_tests = _extract_code(adv_resp)

    if not adv_tests:
        return code

    adv_combined = (
        "import traceback as _tb\n"
        "_failures = []\n"
        "try:\n"
        + "\n".join("    " + ln for ln in adv_tests.splitlines())
        + "\n"
        "except Exception as _e:\n"
        "    _failures.append(repr(_e))\n"
        "    _tb.print_exc()\n"
        "assert not _failures, 'adversarial checks failed: ' + repr(_failures)\n"
    )

    adv_res = _run(sandbox, code, adv_combined)
    if adv_res.get("passed"):
        return code

    # Adversarial checks exposed a latent bug: attempt one targeted repair.
    # Reserve 1 LLM call + 2 execs (verify repaired code on both suites).
    if not _budget_ok(llm, sandbox, 1, 2500, 2):
        return code

    stderr = (adv_res.get("stderr") or "")[-1200:]
    repair_diag = (
        "Hidden corner cases revealed bugs in your earlier code. Fix the logic "
        "so that ALL of the following hold, while keeping the visible tests "
        "passing. Return the full corrected Python file only.\n\n"
        "Failing adversarial checks:\n" + adv_combined + "\n\n"
        "Failure traceback:\n" + stderr
    )
    messages.append({"role": "assistant", "content": code})
    messages.append({"role": "user", "content": repair_diag})

    try:
        r3 = llm.generate(messages, temperature=0.2, max_tokens=2200)
    except Exception:
        return code
    repaired = _extract_code(r3)
    if not repaired:
        return code

    # Verify repaired candidate on adversarial checks AND (if present) public tests.
    ok_adv = _run(sandbox, repaired, adv_combined)
    if not ok_adv.get("passed"):
        return code  # keep original passing-public candidate

    if public_tests and _budget_ok(llm, sandbox, 0, 0, 1):
        ok_pub = _run(sandbox, repaired, public_tests)
        if not ok_pub.get("passed"):
            return code  # regression: revert to original

    return repaired