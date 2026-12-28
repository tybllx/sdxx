"""Gen 4 Harness: plan -> code -> syntax-validate -> repair -> edge-case review."""

import ast
import re
import textwrap

HARNESS_VERSION = "gen_4_validate_repair"

SYSTEM_CODE = (
    "You are an expert Python programmer. Return ONLY valid, self-contained "
    "Python code inside a ```python ... ``` block that satisfies the spec "
    "and handles every edge case correctly. No prose, no explanations."
)
SYSTEM_PLAN = "You are a meticulous software architect. Produce concise plans only."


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
                in_block = False
            else:
                buf.append(ln)
    if in_block and buf:
        blocks.append("\n".join(buf).strip())
    return max(blocks, key=len).strip() if blocks else text.strip()


def _sanitize(code):
    code = textwrap.dedent(code).strip()
    lines = code.splitlines()
    future, rest = [], []
    for ln in lines:
        if ln.strip().startswith("from __future__"):
            future.append(ln)
        else:
            rest.append(ln)
    if future:
        insert_at = 0
        if rest:
            stripped = rest[0].strip()
            if stripped.startswith('"""') or stripped.startswith("'''"):
                q = '"""' if '"""' in stripped else "'''"
                for i, ln in enumerate(rest):
                    if i == 0 and ln.count(q) >= 2:
                        insert_at = 1
                        break
                    if i > 0 and ln.strip().endswith(q):
                        insert_at = i + 1
                        break
        rest = rest[:insert_at] + future + rest[insert_at:]
    return "\n".join(rest)


def _syntax_error(code):
    try:
        ast.parse(code)
        return None
    except SyntaxError as e:
        return f"Line {e.lineno}: {e.msg}" if e.lineno else (e.msg or "SyntaxError")
    except Exception as e:
        return str(e)


def solve(task: dict, llm, sandbox) -> str:
    prompt = task["prompt"]
    starter = task.get("starter_code") or ""
    base = prompt
    if starter:
        base += "\n\nExisting/buggy code to fix:\n```python\n" + starter + "\n```"

    # Phase 1: concise plan + exhaustive edge-case checklist.
    plan_text = ""
    if llm.remaining_calls > 1 and llm.remaining_tokens > 3000:
        plan_prompt = base + (
            "\n\nProduce a CONCISE plan (<= 12 lines):\n"
            "  1) Algorithm sketch (2-3 bullets).\n"
            "  2) EDGE-CASE checklist: empty/degenerate inputs, single-element "
            "inputs, ties and tie-breaking, off-by-one, min/max limits, "
            "strict/invalid inputs, large-input performance, state isolation.\n"
            "  3) One sentence per edge case: how you will handle it.\n"
            "Do NOT write code yet."
        )
        plan_text = llm.generate(
            [{"role": "system", "content": SYSTEM_PLAN},
             {"role": "user", "content": plan_prompt}],
            temperature=0.2, max_tokens=450,
        )

    # Phase 2: code generation anchored on plan.
    code_prompt = base
    if plan_text:
        code_prompt += "\n\nPlan to follow:\n" + plan_text.strip()
    code_prompt += (
        "\n\nWrite the complete solution. Explicitly handle each edge case in "
        "the plan. Return ONLY a ```python ... ``` block."
    )
    response = llm.generate(
        [{"role": "system", "content": SYSTEM_CODE},
         {"role": "user", "content": code_prompt}],
        temperature=0.2, max_tokens=2200,
    )
    code = _sanitize(_extract_code(response))

    # Phase 3: syntax-validate + repair loop (up to 2 attempts).
    for _ in range(2):
        err = _syntax_error(code)
        if err is None:
            break
        if llm.remaining_calls < 1 or llm.remaining_tokens < 1500:
            break
        repair_prompt = (
            base
            + "\n\nHere is a previous attempt that fails to parse:\n```python\n"
            + code
            + "\n```\n\n"
            + "Syntax error reported by parser: " + err + "\n\n"
            + "Fix the syntax error(s) while preserving behavior. Return ONLY "
              "the corrected, complete ```python ... ``` block."
        )
        r = llm.generate(
            [{"role": "system", "content": SYSTEM_CODE},
             {"role": "user", "content": repair_prompt}],
            temperature=0.1, max_tokens=2200,
        )
        code = _sanitize(_extract_code(r))

    # Phase 4: focused edge-case self-review to close public->hidden gap.
    if _syntax_error(code) is None and llm.remaining_calls >= 1 \
            and llm.remaining_tokens >= 2000:
        review_prompt = (
            base
            + "\n\nBelow is a candidate solution:\n```python\n" + code + "\n```\n\n"
            + "Perform a strict hidden-test audit. Mentally probe: empty/degenerate "
              "inputs, single-element inputs, ties & tie-breaking, off-by-one "
              "boundaries, min/max/sentinel values, strict/None/invalid inputs, "
              "large-input performance and recursion depth, and state isolation "
              "across repeated calls (no shared mutable defaults). Fix any bugs "
              "you find. Return ONLY the final corrected ```python ... ``` block."
        )
        r = llm.generate(
            [{"role": "system", "content": SYSTEM_CODE},
             {"role": "user", "content": review_prompt}],
            temperature=0.1, max_tokens=2200,
        )
        cand = _sanitize(_extract_code(r))
        if cand and _syntax_error(cand) is None:
            code = cand

    return code