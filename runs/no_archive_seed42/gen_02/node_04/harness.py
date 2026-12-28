"""
Generation 2 Harness (self-critique refinement).

Contract:
    def solve(task: dict, llm, sandbox) -> str

Strategy:
    1) Generate code in one shot with an edge-case-aware system prompt.
    2) If budget permits, ask the model to audit its own code as a QA engineer
       against a general checklist (empty inputs, None, whitespace/quoting in
       parsers, path normalization, boundaries, tie-breaking, strict modes,
       state isolation) and return a corrected full implementation.
    3) Accept the revision only when it parses via AST and preserves the
       required entry point.
"""

import ast
import re

HARNESS_VERSION = "gen_2_self_critique"
HARNESS_NOTES = "Single-shot generation followed by one budget-gated self-critique revision pass targeting hidden-test edge cases."

_EDGE_CHECKLIST = (
    "empty/degenerate inputs, None and missing keys, whitespace/quoting/escaping " \
    "in parsers, path normalization ('..', '.', absolute vs relative), boundary " \
    "numbers and negatives, stable priority/tie-breaking order, strict vs lenient " \
    "modes, repeated-call state isolation"
)


def _extract_code(text):
    if not text:
        return ""
    blocks, in_block, buf = [], False, []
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
    if blocks:
        return max(blocks, key=len).strip()
    return text.strip()


def _parses(code):
    try:
        ast.parse(code)
        return True
    except Exception:
        return False


def _has_entry(code, entry):
    if not entry:
        return False
    try:
        tree = ast.parse(code)
    except Exception:
        return False
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name == entry:
                return True
    return False


def solve(task, llm, sandbox):
    prompt = task.get("prompt", "") or ""
    starter = task.get("starter_code") or ""
    entry = task.get("entry_point") or ""

    sys_msg = (
        "You are an expert Python programmer. Write concise, self-contained, correct Python. "
        "Pay careful attention to hidden-test edge cases: " + _EDGE_CHECKLIST + ". "
        "Return ONLY code in a single ```python``` block."
    )

    user_content = prompt
    if starter:
        user_content += (
            "\n\nExisting buggy code to fix (keep the public API/signature intact):\n"
            "```python\n" + starter + "\n```"
        )

    base_msgs = [
        {"role": "system", "content": sys_msg},
        {"role": "user", "content": user_content},
    ]

    resp1 = llm.generate(base_msgs, temperature=0.2, max_tokens=1800)
    code = _extract_code(resp1)
    if not code:
        return ""

    # One self-critique / revision pass, budget-gated.
    if llm.remaining_calls >= 1 and llm.remaining_tokens >= 1500:
        review_user = (
            "Now audit your code above as a QA engineer hunting bugs a hidden test suite would catch. "
            "Check specifically: " + _EDGE_CHECKLIST + ". "
            "Return the corrected COMPLETE implementation in a single ```python``` block. "
            "If no change is needed, return the same code unchanged."
        )
        msgs2 = base_msgs + [
            {"role": "assistant", "content": resp1},
            {"role": "user", "content": review_user},
        ]
        resp2 = llm.generate(msgs2, temperature=0.2, max_tokens=1800)
        code2 = _extract_code(resp2)
        if code2 and _parses(code2):
            # Reject revision only if it drops the required entry point that code1 had.
            if entry and _has_entry(code, entry) and not _has_entry(code2, entry):
                pass
            else:
                code = code2

    return code