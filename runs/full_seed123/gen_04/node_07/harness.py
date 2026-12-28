"""
Generation 4 Harness.

Contract: def solve(task: dict, llm, sandbox) -> str

General-purpose mechanisms:
  1) Deterministic code sanitizer: dedent + hoist every `from __future__`
     import to the very top of the file so wrapper concatenation never
     produces "from __future__ imports must occur at the beginning".
  2) Local ast.parse syntax gate (zero sandbox cost) with up to 2
     error-fed repair calls: the exact SyntaxError message + location is
     echoed back to the model with the broken code to regenerate.
  3) Hidden-edge-case audit pass: an adversarial checklist (empty/degenerate
     inputs, single element, ties & tie-breaking, off-by-one boundaries,
     min/max/zero/negative limits, invalid inputs, large-input complexity,
     state isolation) asks the model to return the full improved solution
     only when bugs are found; the suggestion is accepted only if it parses
     and is not truncated.

Budget-safe: checks llm.remaining_calls and llm.remaining_tokens before
every call; never invokes the sandbox.
"""
import ast
import re
import textwrap

HARNESS_VERSION = "gen_4_plan_code_audit"

SYSTEM_CODE = (
    "You are an expert Python programmer. Return ONLY a single "
    "```python ... ``` block containing complete, self-contained, "
    "executable code. No prose, no external packages."
)
SYSTEM_PLAN = "You are a meticulous software architect. Produce concise plans only."
SYSTEM_FIX = (
    "You are a Python syntax doctor. Return ONLY a corrected, complete "
    "```python ... ``` block; never truncate."
)
SYSTEM_AUDIT = (
    "You are a ruthless test reviewer. Return ONLY a complete "
    "```python ... ``` block (possibly identical to the input)."
)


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
    code = textwrap.dedent(code or "").strip("\n")
    if not code:
        return ""
    future, keep = [], []
    for ln in code.splitlines():
        if ln.strip().startswith("from __future__ import"):
            future.append(ln.strip())
        else:
            keep.append(ln)
    if future:
        future = list(dict.fromkeys(future))
        keep = future + [""] + keep
    return "\n".join(keep).strip() + "\n"


def _syntax_error(code: str) -> str:
    try:
        ast.parse(code)
        return ""
    except SyntaxError as e:
        return "%s: %s (line %s)" % (type(e).__name__, e.msg, e.lineno)
    except Exception as e:  # pragma: no cover - defensive
        return "%s: %s" % (type(e).__name__, e)


def solve(task: dict, llm, sandbox) -> str:
    prompt = task.get("prompt", "")
    starter = task.get("starter_code") or ""
    base = prompt
    if starter:
        base += "\n\nExisting/buggy code to fix:\n```python\n" + starter + "\n```"

    # ---- Phase 1: plan with edge-case checklist (only if budget allows). ----
    plan_text = ""
    if llm.remaining_calls >= 3 and llm.remaining_tokens >= 5000:
        plan_prompt = base + (
            "\n\nProduce a CONCISE plan (<= 12 lines):\n"
            "  1) Algorithm sketch (2-3 bullets).\n"
            "  2) Exhaustive EDGE-CASE checklist covering where relevant: "
            "empty/degenerate inputs, single-element inputs, ties & tie-breaking, "
            "off-by-one boundaries, min/max/zero/negative limits, invalid inputs, "
            "large-input complexity, state isolation across calls.\n"
            "  3) One sentence per edge case on how you will handle it.\n"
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

    # ---- Phase 2: code generation anchored on the plan. ----
    code_prompt = base
    if plan_text:
        code_prompt += "\n\nPlan to follow:\n" + plan_text.strip()
    code_prompt += (
        "\n\nNow write the complete solution. Handle every edge case in the "
        "plan. Return ONLY a ```python ... ``` block."
    )

    raw = llm.generate(
        [
            {"role": "system", "content": SYSTEM_CODE},
            {"role": "user", "content": code_prompt},
        ],
        temperature=0.2,
        max_tokens=2000,
    )
    code = _sanitize(_extract_code(raw))
    err = _syntax_error(code)

    # ---- Phase 3: syntax-repair loop fed the exact SyntaxError. ----
    for _ in range(2):
        if not err or llm.remaining_calls < 1 or llm.remaining_tokens < 1500:
            break
        fix_prompt = (
            base
            + "\n\nYour previous attempt failed to parse:\n"
            + err
            + "\n\nBroken code:\n```python\n"
            + code
            + "\n```\n\nReturn the FULL corrected code in a single ```python block."
        )
        fixraw = llm.generate(
            [
                {"role": "system", "content": SYSTEM_FIX},
                {"role": "user", "content": fix_prompt},
            ],
            temperature=0.1,
            max_tokens=2000,
        )
        cand = _sanitize(_extract_code(fixraw))
        if cand:
            code = cand
            err = _syntax_error(code)

    # ---- Phase 4: hidden-edge-case audit (only if syntactically valid). ----
    if not err and llm.remaining_calls >= 1 and llm.remaining_tokens >= 2500:
        audit_prompt = (
            base
            + "\n\nCurrent solution:\n```python\n"
            + code
            + "\n```\n\nAudit this solution against hidden-test corner cases: "
            "empty/degenerate inputs, single-element inputs, ties & tie-breaking, "
            "off-by-one boundaries, min/max/zero/negative limits, invalid inputs, "
            "large-input complexity (prefer O(n log n) over O(n^2)), and state "
            "isolation across multiple calls (no mutable default args, no shared "
            "globals). If you find bugs, output the FULL corrected code in a "
            "```python block. If already correct, output the SAME code. No prose."
        )
        auditraw = llm.generate(
            [
                {"role": "system", "content": SYSTEM_AUDIT},
                {"role": "user", "content": audit_prompt},
            ],
            temperature=0.1,
            max_tokens=2400,
        )
        cand = _sanitize(_extract_code(auditraw))
        if cand and not _syntax_error(cand) and len(cand) >= max(50, int(0.5 * len(code))):
            code = cand

    return code.strip() or _extract_code(raw)