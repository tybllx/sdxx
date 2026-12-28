"""
Generation 1 Harness: iterative sandbox-verified generation with adversarial self-audit.

Contract: solve(task, llm, sandbox) -> str
"""

import re

HARNESS_VERSION = "gen_1_verified"
HARNESS_NOTES = "Public-test fixup loop + adversarial edge-case self-audit before final return."


def _extract_blocks(text):
    if not text:
        return []
    blocks, buf, inb = [], [], False
    for ln in (text or "").splitlines():
        st = ln.strip()
        if not inb:
            if re.match(r"^```(?:python|py)?\s*$", st, flags=re.IGNORECASE):
                inb, buf = True, []
        else:
            if st == "```":
                blocks.append("\n".join(buf).strip())
                inb = False
            else:
                buf.append(ln)
    if inb and buf:
        blocks.append("\n".join(buf).strip())
    return blocks


def _extract_code(text):
    blocks = _extract_blocks(text)
    if blocks:
        return max(blocks, key=len).strip()
    return (text or "").strip()


def _run(sandbox, code, tests):
    if sandbox.remaining_execs <= 0:
        return None
    try:
        return sandbox.run_code(code, test_code=tests or "", timeout=3.0)
    except Exception:
        return None


def _err(res, limit=1200):
    if not res:
        return ""
    txt = ((res.get("stderr") or "") + "\n" + (res.get("stdout") or "")).strip()
    return txt[-limit:]


def _looks_like_solution(s):
    if not s or not s.strip():
        return False
    if re.search(r"^\s*def\s+\w+", s, flags=re.M) or re.search(r"^\s*class\s+\w+", s, flags=re.M):
        return True
    if s.count("assert ") > s.count("def ") + s.count("class "):
        return False
    return True


def solve(task: dict, llm, sandbox) -> str:
    prompt = task.get("prompt", "") or ""
    starter = task.get("starter_code") or ""
    public_tests = task.get("public_tests") or ""
    entry = task.get("entry_point", "")

    user_parts = [prompt]
    if starter:
        user_parts.append("Existing buggy code to fix:\n```python\n" + starter + "\n```")
    user_parts.append(
        "Requirements: implement `" + entry + "` exactly as specified. Pay explicit attention "
        "to hidden-test failure modes: empty/degenerate inputs, boundary and off-by-one values, "
        "tie-breaking rules, state isolation across repeated calls, determinism, large/additive "
        "input sizes (avoid quadratic blowups), and strict error handling per the spec. "
        "Return the complete, self-contained Python code in a single ```python``` block."
    )
    user = "\n\n".join(user_parts)

    sys_msg = (
        "You are an expert algorithm and debugging engineer. Return ONLY correct, self-contained "
        "Python code inside a ```python``` block. Before finalizing, mentally run at least one "
        "concrete spec example and check it matches byte-for-byte."
    )

    messages = [
        {"role": "system", "content": sys_msg},
        {"role": "user", "content": user},
    ]

    code = ""
    public_pass = False

    # Phase 1: generate + public-test fixup (up to 3 calls)
    for _ in range(3):
        if llm.remaining_calls <= 0 or llm.remaining_tokens < 400:
            break
        resp = llm.generate(messages, temperature=0.2, max_tokens=1800)
        new_code = _extract_code(resp)
        if new_code:
            code = new_code
        if not public_tests or sandbox.remaining_execs <= 0:
            public_pass = True
            break
        res = _run(sandbox, code, public_tests)
        if res and res.get("passed"):
            public_pass = True
            break
        err = _err(res)
        if not err:
            break
        messages.append({"role": "assistant", "content": resp or code})
        messages.append({
            "role": "user",
            "content": (
                "Provided smoke tests failed with:\n```\n" + err + "\n```\n"
                "Diagnose the root cause, then return the complete corrected code in a ```python``` block."
            ),
        })

    if not code:
        return ""

    # Phase 2: adversarial self-audit (only if public passed & enough budget)
    if (
        public_pass
        and llm.remaining_calls >= 2
        and llm.remaining_tokens >= 1200
        and sandbox.remaining_execs >= 1
    ):
        audit_user = (
            "Your solution passes the provided smoke tests. Hidden tests will probe: empty/degenerate "
            "inputs, boundary and off-by-one values, tie-breaking, state isolation across calls, "
            "determinism, large/additive sizes, and strict errors.\n\n"
            "Produce EXACTLY TWO Python code blocks in this order:\n"
            "Block 1: 6-10 adversarial `assert` statements exercising these corners. "
            "Expected literal values must come from the written specification — do NOT treat the "
            "current code as oracle.\n"
            "Block 2: the complete solution, revised only if the audit reveals a genuine spec violation "
            "(otherwise repeat the current code exactly).\n"
            "Answer ONLY with those two blocks.\n\nCurrent code:\n```python\n" + code + "\n```"
        )
        audit_msgs = [
            {"role": "system", "content": sys_msg},
            {"role": "user", "content": audit_user},
        ]
        aresp = llm.generate(audit_msgs, temperature=0.25, max_tokens=1800)
        ab = _extract_blocks(aresp)
        adv_tests, revised = "", ""
        if len(ab) >= 2:
            adv_tests, revised = ab[0], ab[-1]
        elif len(ab) == 1:
            b = ab[0]
            if b.count("assert ") >= 2 and "def " not in b:
                adv_tests = b
            else:
                revised = b

        if revised and _looks_like_solution(revised):
            code = revised

        if adv_tests and sandbox.remaining_execs >= 1:
            res = _run(sandbox, code, adv_tests)
            if res and not res.get("passed"):
                err = _err(res)
                if (
                    llm.remaining_calls >= 1
                    and llm.remaining_tokens >= 500
                    and sandbox.remaining_execs >= 1
                ):
                    fix_msgs = [
                        {"role": "system", "content": sys_msg},
                        {"role": "user", "content": (
                            "Adversarial edge-case tests revealed failures:\n```\n" + err + "\n```\n"
                            "Some assertions may be flawed — judge each against the written spec. "
                            "Return the complete final corrected code in a ```python``` block."
                        )},
                    ]
                    fresp = llm.generate(fix_msgs, temperature=0.2, max_tokens=1800)
                    fcode = _extract_code(fresp)
                    if fcode and _looks_like_solution(fcode):
                        accepted = True
                        if public_tests and sandbox.remaining_execs >= 1:
                            res2 = _run(sandbox, fcode, public_tests)
                            accepted = bool(res2 and res2.get("passed"))
                        if accepted:
                            code = fcode

    # Final safety verification
    if (
        public_tests
        and not public_pass
        and sandbox.remaining_execs >= 1
    ):
        res = _run(sandbox, code, public_tests)
        if res and res.get("passed"):
            public_pass = True

    return code