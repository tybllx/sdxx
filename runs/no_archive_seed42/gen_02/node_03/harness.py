"""
Generation 2 Harness: single-shot + sandbox verify + edge-case hardening + repair.
"""

import re

HARNESS_VERSION = "gen_2_verify_harden"
HARNESS_NOTES = "Verify in sandbox; on pass do edge-case hardening pass; on fail do focused repair."


def _extract_code(text: str, entry_point: str = "") -> str:
    if not text:
        return ""
    blocks = []
    in_block = False
    buf = []
    for ln in text.splitlines():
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
        if entry_point:
            for b in blocks:
                if entry_point in b:
                    return b
        return max(blocks, key=len).strip()
    return text.strip()


def _compact_err(stderr: str, max_len: int = 700) -> str:
    if not stderr:
        return ""
    lines = [l for l in stderr.splitlines() if l.strip()]
    return "\n".join(lines[-18:])[:max_len]


def _run(sandbox, code, tests, entry_point=""):
    if not code or not code.strip():
        return None
    if entry_point and entry_point not in code:
        return {"passed": False, "stderr": "missing entry_point %r in generated code" % entry_point}
    if sandbox.remaining_execs <= 0:
        return None
    try:
        return sandbox.run_code(code, test_code=tests, timeout=3.0)
    except Exception:
        return None


def _gen_initial(task, llm):
    user_content = task["prompt"]
    if task.get("starter_code"):
        user_content += (
            "\n\nExisting code to fix (may contain bugs):\n```python\n"
            + task["starter_code"]
            + "\n```"
        )
    user_content += (
        "\n\nHandle ALL edge cases: empty inputs, boundary values, None/missing values, "
        "whitespace and special characters, tie-breaking rules, error handling, "
        "state isolation across calls, and large inputs (efficient algorithms). "
        "Return ONLY the final self-contained Python code in a ```python``` block."
    )
    sys_p = (
        "You are an expert Python programmer. Return only complete, concise, "
        "self-contained Python code inside a single ```python``` block."
    )
    r = llm.generate(
        [
            {"role": "system", "content": sys_p},
            {"role": "user", "content": user_content},
        ],
        temperature=0.2,
        max_tokens=2400,
    )
    return _extract_code(r, task.get("entry_point", ""))


def _harden(task, llm, code, tests):
    ep = task.get("entry_point", "")
    prompt = (
        "The following code passes the provided visible smoke tests. "
        "Your job: audit it for HIDDEN corner cases that visible tests do NOT cover, "
        "then return a corrected version that fixes any discovered issues WITHOUT "
        "breaking correct behavior.\n\n"
        "Check specifically:\n"
        "1. Empty / degenerate inputs (empty string, empty list, single element, 0, None).\n"
        "2. Boundary values and off-by-one errors in loops/ranges/counts.\n"
        "3. Whitespace, trailing whitespace, indented guards, comment markers, escapes, quoting.\n"
        "4. Special characters in parser/tokenizing code.\n"
        "5. Tie-breaking and stable ordering.\n"
        "6. Path/string normalization edge cases (e.g. '..', '.', trailing slashes).\n"
        "7. Error handling for malformed input as required by the spec.\n"
        "8. State isolation across repeated calls.\n"
        "9. Efficiency for large inputs.\n\n"
        "Specification:\n" + task["prompt"] + "\n\n"
        "Visible tests:\n```python\n" + tests + "\n```\n\n"
        "Current code:\n```python\n" + code + "\n```\n\n"
        "Return the FULL corrected code inside a single ```python``` block. "
        "If no changes are needed, still return the original code."
    )
    try:
        r = llm.generate(
            [
                {
                    "role": "system",
                    "content": "You are a meticulous code reviewer. Return the full corrected Python code.",
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
            max_tokens=2600,
        )
    except Exception:
        return code
    new_code = _extract_code(r, ep)
    return new_code if new_code else code


def _repair(task, llm, code, tests, err):
    ep = task.get("entry_point", "")
    prompt = (
        "Your code failed the visible tests. Fix the bug and return the FULL corrected code.\n\n"
        "Specification:\n" + task["prompt"] + "\n\n"
        "Visible tests:\n```python\n" + tests + "\n```\n\n"
        "Broken code:\n```python\n" + code + "\n```\n\n"
        "Error:\n```\n" + (err or "no stderr captured") + "\n```\n\n"
        "Return the complete corrected Python code in a single ```python``` block."
    )
    try:
        r = llm.generate(
            [
                {
                    "role": "system",
                    "content": "You are an expert Python debugger. Return the full corrected code.",
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
            max_tokens=2600,
        )
    except Exception:
        return ""
    return _extract_code(r, ep)


def solve(task: dict, llm, sandbox) -> str:
    tests = task.get("public_tests", "")
    ep = task.get("entry_point", "")

    if llm.remaining_calls <= 0:
        return ""

    # Phase 1: initial generation
    code = _gen_initial(task, llm)
    if not code:
        return code

    # Phase 2: sandbox verification of visible tests
    if not tests or sandbox.remaining_execs <= 0:
        return code

    res = _run(sandbox, code, tests, ep)
    passed = bool(res and res.get("passed"))
    err = _compact_err(res.get("stderr", "")) if res else "sandbox execution failed"

    # Phase 3a: focused repair loop (max 2 attempts) if visible tests fail
    attempts = 0
    while not passed and attempts < 2:
        if llm.remaining_calls <= 0 or llm.remaining_tokens < 1200:
            break
        if sandbox.remaining_execs <= 0:
            break
        attempts += 1
        new_code = _repair(task, llm, code, tests, err)
        if not new_code:
            break
        res2 = _run(sandbox, new_code, tests, ep)
        if res2 and res2.get("passed"):
            code = new_code
            passed = True
            err = ""
            break
        if new_code:
            code = new_code
        if res2:
            err = _compact_err(res2.get("stderr", ""))

    # Phase 3b: conservative edge-case hardening when currently passing
    if (
        passed
        and llm.remaining_calls >= 1
        and llm.remaining_tokens >= 3000
        and sandbox.remaining_execs >= 1
    ):
        hardened = _harden(task, llm, code, tests)
        if hardened and hardened != code:
            res3 = _run(sandbox, hardened, tests, ep)
            if res3 and res3.get("passed"):
                code = hardened

    return code