"""
Generation 4 Harness: syntax-safe plan-then-code pipeline.

Contract:
    def solve(task: dict, llm, sandbox) -> str

Pipeline:
  1. Concise plan + edge-case checklist (skipped under tight budget).
  2. Complete code generation (larger token cap to avoid truncation).
  3. Deterministic `from __future__` import hoist + `ast.parse` syntax gate.
  4. Up to two targeted syntax-repair LLM calls (budget-guarded) if parse fails.

Budget-safe: never invokes llm/sandbox without checking remaining resources.
"""

import ast
import re

HARNESS_VERSION = "gen_4_syntax_safe"

SYSTEM_CODE = (
    "You are an expert Python programmer. Return ONLY valid, complete, "
    "self-contained Python code inside one ```python ... ``` block. "
    "The code must satisfy the specification and handle all edge cases."
)

SYSTEM_PLAN = "You are a meticulous software architect. Produce concise plans only."


def _extract_code(text: str) -> str:
    if not text:
        return ""
    lines = text.splitlines()
    blocks, in_block, buf = [], False, []
    for ln in lines:
        st = ln.strip()
        if not in_block:
            if re.match(r"^```(?:python|py)?\s*$", st, flags=re.IGNORECASE):
                in_block, buf = True, []
        else:
            if st == "```":
                blocks.append("\n".join(buf).strip())
                in_block = False
            else:
                buf.append(ln)
    if in_block and buf:
        blocks.append("\n".join(buf).strip())
    if blocks:
        return max(blocks, key=len).strip()
    return text.strip()


def _sanitize_future_imports(code: str) -> str:
    """Hoist any `from __future__ import ...` lines to the top of the module."""
    if not code:
        return code
    futures, rest = [], []
    for l in code.splitlines():
        if re.match(r"^\s*from\s+__future__\s+import\b", l):
            futures.append(l.strip())
        else:
            rest.append(l)
    if not futures:
        return code
    return "\n".join(futures + rest)


def _syntax_error(code: str) -> str:
    if not code.strip():
        return "empty output — no code was produced"
    try:
        ast.parse(code)
        return ""
    except SyntaxError as e:
        ln = e.lineno if e.lineno else 0
        return f"line {ln}: {e.msg}"
    except Exception as e:
        return f"parse error: {e.__class__.__name__}"


def solve(task: dict, llm, sandbox) -> str:
    prompt = task["prompt"]
    starter = task.get("starter_code") or ""
    base = prompt
    if starter:
        base += "\n\nExisting/buggy code to fix:\n```python\n" + starter + "\n```"

    # Phase 1: concise plan + edge-case checklist.
    plan_text = ""
    if llm.remaining_calls > 2 and llm.remaining_tokens > 3000:
        plan_prompt = base + (
            "\n\nProduce a CONCISE plan (<= 12 lines):\n"
            "  1) Algorithm sketch (2-3 bullets).\n"
            "  2) EDGE-CASE checklist: empty/degenerate inputs, single-element, "
            "ties and tie-breaking, off-by-one boundaries, min/max limits, "
            "strict/invalid inputs, large-input complexity, state isolation "
            "across repeated calls.\n"
            "  3) For each edge case, one short sentence on how you will handle it.\n"
            "Do NOT write code yet."
        )
        if llm.remaining_calls > 1 and llm.remaining_tokens > 2000:
            plan_text = llm.generate(
                [
                    {"role": "system", "content": SYSTEM_PLAN},
                    {"role": "user", "content": plan_prompt},
                ],
                temperature=0.2,
                max_tokens=400,
            ) or ""

    # Phase 2: complete code generation.
    code_prompt = base
    if plan_text:
        code_prompt += "\n\nPlan to follow:\n" + plan_text.strip()
    code_prompt += (
        "\n\nWrite the COMPLETE solution now. Explicitly handle every edge case "
        "listed above (including ties/tie-breaking, empty/degenerate inputs, "
        "boundaries, invalid input handling, and state isolation). Ensure all "
        "blocks are properly closed and complete. Return ONLY one ```python``` block."
    )

    if llm.remaining_calls <= 0 or llm.remaining_tokens < 500:
        return ""

    response = llm.generate(
        [
            {"role": "system", "content": SYSTEM_CODE},
            {"role": "user", "content": code_prompt},
        ],
        temperature=0.2,
        max_tokens=3000,
    )

    code = _sanitize_future_imports(_extract_code(response))

    # Phase 3: ast.parse syntax gate + targeted repair loop.
    err = _syntax_error(code)
    attempts = 0
    while err and attempts < 2 and llm.remaining_calls > 0 and llm.remaining_tokens > 1500:
        attempts += 1
        fix_prompt = (
            f"The Python code below has a syntax error: {err}.\n"
            "Fix ONLY the syntax error(s) while keeping all logic intact. "
            "Check for truncated blocks, missing colons, unbalanced brackets, "
            "and misplaced imports. Return the COMPLETE corrected code in a "
            "single ```python``` block.\n\n"
            "Broken code:\n```python\n" + code + "\n```\n\n"
            "Original specification:\n" + prompt
        )
        try:
            new_resp = llm.generate(
                [
                    {"role": "system", "content": SYSTEM_CODE},
                    {"role": "user", "content": fix_prompt},
                ],
                temperature=0.1,
                max_tokens=3000,
            )
        except Exception:
            break
        new_code = _sanitize_future_imports(_extract_code(new_resp or ""))
        if new_code and new_code != code:
            code = new_code
        err = _syntax_error(code)

    return code