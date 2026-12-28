import re

HARNESS_VERSION = "gen_3_edge_checklist_audit"
HARNESS_NOTES = "Edge-case checklist prompt + sandbox verify + repair loop + conservative audit pass."

EDGE_CHECKLIST = """Before finalizing, verify correctness against the spec on ALL of the following (the visible tests may not cover these):
- Empty / degenerate inputs: empty list/dict/str, single element, zero-length, n=0 or n=1
- Boundary values: 0, negative numbers, min/max caps, exactly-equal limits
- Tie-breaking: if multiple optimal answers exist, apply the EXACT rule the spec requires (lexicographic, first-encountered, insertion order, minimum cost then lexicographic key, fewest items, etc.)
- Strict mode / error handling: which exception type or sentinel value is required for invalid input
- State isolation: never mutate caller-provided dicts, lists, or sets; return fresh objects
- Path / normalization edge cases: '.', '..', trailing slashes, root, and resolution through mount/alias maps
- Determinism: iteration order over dicts/sets must match what the spec demands
- Large-input complexity: prefer O(n log n) / O(n); avoid O(n^2) unless spec forces it
- Public API: exactly the required function/class name, signature, and return type; no top-level I/O or side effects
"""

SYSTEM_MSG = (
    "You are an expert Python programmer. Return ONLY valid, self-contained Python code "
    "inside a single ```python ... ``` block. Do not add prose outside the block."
)

AUDIT_SYSTEM_MSG = (
    "You are a meticulous code reviewer. Return ONLY a ```python ... ``` block. "
    "If you find NO genuine bug, return the ORIGINAL code unchanged."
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


def _call_llm(llm, messages, temperature, max_tokens):
    if llm.remaining_calls < 1:
        return ""
    if llm.remaining_tokens < 400:
        return ""
    mt = min(max_tokens, max(400, llm.remaining_tokens - 150))
    try:
        return llm.generate(messages, temperature=temperature, max_tokens=mt) or ""
    except Exception:
        return ""


def _initial_messages(task):
    user = task["prompt"]
    starter = task.get("starter_code")
    if starter:
        user += (
            "\n\nExisting buggy code (fix the bug, preserve the public API):\n"
            "```python\n" + starter + "\n```"
        )
    user += "\n\n" + EDGE_CHECKLIST
    return [
        {"role": "system", "content": SYSTEM_MSG},
        {"role": "user", "content": user},
    ]


def _repair_messages(task, prev_code, error_text):
    user = task["prompt"]
    if task.get("starter_code"):
        user += "\n\nOriginal starter:\n```python\n" + task["starter_code"] + "\n```"
    user += "\n\nPrevious attempt:\n```python\n" + prev_code + "\n```"
    user += "\n\nThis code failed the tests with:\n```\n" + error_text + "\n```"
    user += (
        "\n\nDiagnose the root cause (a corner case, tie-break rule, strict-mode branch, "
        "mutation, or normalization rule), fix it minimally, and return the FULL corrected "
        "code in a ```python``` block. Do not regress already-passing behavior."
    )
    return [
        {"role": "system", "content": SYSTEM_MSG},
        {"role": "user", "content": user},
    ]


def _audit_messages(task, code):
    user = task["prompt"]
    user += "\n\nCode to audit:\n```python\n" + code + "\n```"
    user += (
        "\n\nAudit this code for hidden-test defects ONLY: empty/degenerate inputs, "
        "tie-breaking rules, strict-mode error paths, state isolation (input mutation), "
        "determinism of dict/set iteration, off-by-one and boundary conditions, "
        "normalization rules, and large-input complexity. "
        "Only modify code if you identify a concrete defect vs the spec. "
        "If none is found, return the ORIGINAL code unchanged."
    )
    return [
        {"role": "system", "content": AUDIT_SYSTEM_MSG},
        {"role": "user", "content": user},
    ]


def solve(task: dict, llm, sandbox) -> str:
    public = task.get("public_tests") or ""
    fallback = (task.get("starter_code") or "").strip()

    # 1. Initial generation
    resp = _call_llm(llm, _initial_messages(task), temperature=0.2, max_tokens=2500)
    code = _extract_code(resp) if resp else ""
    if not code:
        return fallback

    # No verifier available -> return as-is
    if not public or sandbox.remaining_execs < 1:
        return code

    # 2. Sandbox verify
    try:
        res = sandbox.run_code(code, public, timeout=3.0)
    except Exception:
        return code

    # 3. Repair loop on failure (max 2 rounds)
    if not res.get("passed"):
        for _ in range(2):
            if llm.remaining_calls < 1 or llm.remaining_tokens < 600 or sandbox.remaining_execs < 1:
                break
            err = ((res.get("stderr") or "") + "\n" + (res.get("stdout") or "")).strip()
            err = err[-1500:] if len(err) > 1500 else err
            resp = _call_llm(llm, _repair_messages(task, code, err), temperature=0.2, max_tokens=2400)
            new_code = _extract_code(resp)
            if not new_code or new_code.strip() == code.strip():
                break
            code = new_code
            try:
                res = sandbox.run_code(code, public, timeout=3.0)
            except Exception:
                return code
            if res.get("passed"):
                break

    # 4. Conservative audit pass on happy path
    if res.get("passed"):
        if llm.remaining_calls >= 1 and llm.remaining_tokens >= 900 and sandbox.remaining_execs >= 1:
            resp = _call_llm(llm, _audit_messages(task, code), temperature=0.15, max_tokens=2400)
            audit_code = _extract_code(resp)
            if audit_code and audit_code.strip() != code.strip():
                ratio = len(audit_code) / max(1, len(code))
                if 0.3 <= ratio <= 3.0:
                    try:
                        res2 = sandbox.run_code(audit_code, public, timeout=3.0)
                        if res2.get("passed"):
                            code = audit_code
                    except Exception:
                        pass
        return code

    return code