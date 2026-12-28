"""Generation 2: edge-case-aware initial generation + targeted audit/repair with regression protection."""

import re

HARNESS_VERSION = "gen_2_edge_audit"
HARNESS_NOTES = (
    "Two-call pipeline: (1) generate with silent edge-case checklist; (2) run public tests in "
    "sandbox, then either repair (public failed) or edge-case audit (public passed) with "
    "regression protection when the sandbox can re-verify."
)

SYSTEM_MAIN = (
    "You are an expert Python programmer. Return ONLY valid, concise, self-contained Python code "
    "inside a ```python ... ``` block that satisfies the specification. No prose outside the block.\n"
    "Before finalizing, silently verify your implementation handles: empty/None/single-element "
    "inputs; boundary and negative values; tie-breaking and stable ordering; strict vs lenient "
    "flag handling (raise the required exception type when mandated); quoted arguments, escape "
    "sequences, and special characters in string/DSL parsing; state isolation between calls (no "
    "mutable default args or leaked module-level state); and O(n^2) pitfalls on large inputs. "
    "Do NOT add these checks as code; just make the implementation handle them."
)

SYSTEM_AUDIT = (
    "You are a meticulous Python code reviewer. Given a specification and a candidate "
    "implementation, silently audit for hidden bugs that smoke tests miss. Focus on: empty/None/"
    "single-element inputs; boundary and negative values; tie-breaking and stable ordering; "
    "strict vs lenient flags and exact exception types; quoted arguments, escapes, and special "
    "characters in parsing/DSL tasks; state isolation between calls; and O(n^2) on large inputs. "
    "Then return ONLY a corrected, complete, self-contained implementation inside a "
    "```python ... ``` block. If nothing needs changing, return the same code unchanged."
)


def _extract_code(text: str) -> str:
    if not text:
        return ""
    blocks, buf, in_block = [], [], False
    for ln in text.splitlines():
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
    return max(blocks, key=len).strip() if blocks else text.strip()


def _build_spec(task: dict) -> str:
    s = task.get("prompt", "") or ""
    if task.get("entry_point"):
        s = "Entry point: " + task["entry_point"] + "\n\n" + s
    starter = task.get("starter_code") or ""
    if starter:
        s += "\n\nExisting (possibly buggy) code:\n```python\n" + starter + "\n```"
    return s


def _try_run(sandbox, code: str, tests: str):
    if not tests or sandbox.remaining_execs <= 0:
        return None
    try:
        return sandbox.run_code(code, tests, timeout=3.0)
    except Exception:
        return None


def _passed(res) -> bool:
    return bool(res and res.get("passed"))


def _tail(s: str, n: int = 800) -> str:
    return s if len(s) <= n else s[-n:]


def solve(task: dict, llm, sandbox) -> str:
    spec = _build_spec(task)
    tests = task.get("public_tests") or ""
    starter = task.get("starter_code") or ""

    if llm.remaining_calls <= 0 or llm.remaining_tokens < 300:
        return starter

    resp1 = llm.generate(
        [{"role": "system", "content": SYSTEM_MAIN},
         {"role": "user", "content": spec}],
        temperature=0.2, max_tokens=2000,
    )
    code = _extract_code(resp1) or starter
    best = code

    res1 = _try_run(sandbox, code, tests)
    if res1 is None:
        # No sandbox feedback available: preserve baseline behavior.
        return best

    pub_ok = _passed(res1)

    if llm.remaining_calls <= 0 or llm.remaining_tokens < 400:
        return best

    if not pub_ok:
        err = _tail((res1.get("stderr") or "") + "\n" + (res1.get("stdout") or ""))
        user2 = (
            spec
            + "\n\nCandidate implementation:\n```python\n" + code + "\n```"
            + "\n\nVisible tests FAILED with output:\n```\n" + err + "\n```"
            + "\nFix the failure and return the full corrected implementation in a ```python``` block."
        )
        sys2 = SYSTEM_MAIN
    else:
        user2 = (
            spec
            + "\n\nCandidate implementation:\n```python\n" + code + "\n```"
            + "\n\nAudit the implementation against the specification for the edge cases listed "
            + "in the system prompt, then return the improved full implementation in a "
            + "```python``` block."
        )
        sys2 = SYSTEM_AUDIT

    resp2 = llm.generate(
        [{"role": "system", "content": sys2},
         {"role": "user", "content": user2}],
        temperature=0.25, max_tokens=2000,
    )
    code2 = _extract_code(resp2)
    if not code2.strip() or code2 == code:
        return best

    res2 = _try_run(sandbox, code2, tests)
    if res2 is None:
        # Could not re-verify: keep original if it public-passed, else trust the repair/audit.
        return code if pub_ok else code2
    if _passed(res2):
        return code2
    # Revision regressed public tests: fall back to original if it had passed; else use revision.
    return code if pub_ok else code2