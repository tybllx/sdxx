"""
Generation 5 Harness: plan-then-code with deterministic sanitizer and
syntax-gated repair.

Contract:
    def solve(task: dict, llm, sandbox) -> str

Pipeline:
  1. Optional concise plan (algorithm sketch + edge-case checklist).
  2. Code generation anchored on the plan.
  3. Deterministic sanitizer (dedent, hoist `from __future__`, dedupe).
  4. `ast.parse` syntax gate; single targeted repair call on SyntaxError.

Budget-safe: respects llm.remaining_calls / llm.remaining_tokens.
"""

import ast
import re
import textwrap

HARNESS_VERSION = "gen_5_plan_sanitize_syntaxgate"

SYSTEM_CODE = (
    "You are an expert Python programmer. Return ONLY valid, concise, "
    "self-contained Python code inside a ```python ... ``` block that "
    "satisfies the specification and handles every edge case."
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


def _sanitize(code: str) -> str:
    """Dedent, hoist `from __future__` imports to the top, dedupe them."""
    if not code:
        return code
    code = textwrap.dedent(code).strip()
    lines = code.splitlines()
    future_lines, rest = [], []
    for ln in lines:
        s = ln.strip()
        if s.startswith("from __future__"):
            if s not in future_lines:
                future_lines.append(s)
        else:
            rest.append(ln)
    while rest and not rest[0].strip():
        rest.pop(0)
    body = "\n".join(rest)
    if future_lines:
        return "\n".join(future_lines) + "\n\n" + body
    return body if body else code


def _valid_python(code: str) -> bool:
    try:
        ast.parse(code)
        return True
    except SyntaxError:
        return False


def solve(task: dict, llm, sandbox) -> str:
    prompt = task["prompt"]
    starter = task.get("starter_code") or ""
    base = prompt
    if starter:
        base += "\n\nExisting/buggy code to fix:\n```python\n" + starter + "\n```"

    # Phase 1 - concise plan + edge-case checklist (skipped under tight budget).
    plan_text = ""
    if llm.remaining_calls > 2 and llm.remaining_tokens > 3200:
        plan_prompt = base + (
            "\n\nProduce a CONCISE plan (<= 12 lines total):\n"
            "  1) Algorithm sketch (2-3 bullets).\n"
            "  2) Exhaustive EDGE-CASE checklist covering, where relevant: "
            "empty/degenerate inputs, single-element inputs, ties and "
            "tie-breaking, off-by-one boundaries, min/max limits, "
            "strict/invalid inputs, large-input performance, and state "
            "isolation across calls.\n"
            "  3) One short sentence per edge case stating how you will handle it.\n"
            "Do NOT write code yet."
        )
        try:
            plan_text = llm.generate(
                [
                    {"role": "system", "content": SYSTEM_PLAN},
                    {"role": "user", "content": plan_prompt},
                ],
                temperature=0.2,
                max_tokens=450,
            )
        except Exception:
            plan_text = ""

    # Phase 2 - code generation, anchored on the plan.
    code_prompt = base
    if plan_text:
        code_prompt += "\n\nPlan to follow:\n" + plan_text.strip()
    code_prompt += (
        "\n\nNow write the complete solution. Explicitly handle every edge case "
        "in the plan above. Return ONLY a ```python ... ``` block. "
        "If you include `from __future__ import ...`, place it as the very "
        "first line of the file."
    )

    response = llm.generate(
        [
            {"role": "system", "content": SYSTEM_CODE},
            {"role": "user", "content": code_prompt},
        ],
        temperature=0.2,
        max_tokens=2400,
    )
    code = _sanitize(_extract_code(response))

    # Phase 3 - syntax gate: one targeted repair if invalid.
    if not _valid_python(code):
        if llm.remaining_calls > 0 and llm.remaining_tokens > 900:
            try:
                fix = llm.generate(
                    [
                        {"role": "system", "content": SYSTEM_CODE},
                        {"role": "user", "content": (
                            "The Python code below has a SyntaxError. "
                            "Rewrite it as a complete, valid Python module. "
                            "Keep the same behavior and edge-case handling. "
                            "Return ONLY the full code in a ```python``` block.\n\n"
                            "```python\n" + code[:4000] + "\n```"
                        )},
                    ],
                    temperature=0.1,
                    max_tokens=2400,
                )
                candidate = _sanitize(_extract_code(fix))
                if _valid_python(candidate):
                    code = candidate
            except Exception:
                pass

    return code