"""
Generation 3 Harness (plan-then-code).

Contract:
    def solve(task: dict, llm, sandbox) -> str

A two-phase prompt pipeline:
  1. A small LLM call asks the model to externalize a concise plan:
     algorithm sketch + exhaustive edge-case checklist (empty/degenerate inputs,
     ties, boundaries, strict/invalid inputs, large inputs, state isolation).
  2. A second LLM call generates the final code with the plan prepended to the
     user message, so every listed corner case must be addressed explicitly.

Budget-safe: respects llm.remaining_calls / llm.remaining_tokens; uses no
sandbox executions.
"""

import re

HARNESS_VERSION = "gen_3_plan_then_code"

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


def solve(task: dict, llm, sandbox) -> str:
    prompt = task["prompt"]
    starter = task.get("starter_code") or ""
    base = prompt
    if starter:
        base += "\n\nExisting/buggy code to fix:\n```python\n" + starter + "\n```"

    # Phase 1 - concise plan + edge-case checklist (skipped under tight budget).
    plan_text = ""
    if llm.remaining_calls > 1 and llm.remaining_tokens > 2500:
        plan_prompt = base + (
            "\n\nProduce a CONCISE plan (<= 12 lines total):\n"
            "  1) Algorithm sketch (2-3 bullets).\n"
            "  2) Exhaustive EDGE-CASE checklist covering, where relevant: "
            "empty/degenerate inputs, single-element inputs, ties and tie-breaking, "
            "off-by-one boundaries, min/max limits, strict/invalid inputs, "
            "large-input performance, and state isolation across calls.\n"
            "  3) One short sentence per edge case stating how you will handle it.\n"
            "Do NOT write code yet."
        )
        plan_text = llm.generate(
            [
                {"role": "system", "content": SYSTEM_PLAN},
                {"role": "user", "content": plan_prompt},
            ],
            temperature=0.2,
            max_tokens=450,
        )

    # Phase 2 - code generation, anchored on the plan.
    code_prompt = base
    if plan_text:
        code_prompt += "\n\nPlan to follow:\n" + plan_text.strip()
    code_prompt += (
        "\n\nNow write the complete solution. Explicitly handle every edge case "
        "in the plan above. Return ONLY a ```python ... ``` block."
    )

    response = llm.generate(
        [
            {"role": "system", "content": SYSTEM_CODE},
            {"role": "user", "content": code_prompt},
        ],
        temperature=0.2,
        max_tokens=2400,
    )
    return _extract_code(response)