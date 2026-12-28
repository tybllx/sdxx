"""Gen 5 Harness: plan-then-code with deterministic sanitize + AST syntax gate + targeted repair.

Contract:
    def solve(task: dict, llm, sandbox) -> str

Pipeline:
  1. (Conditional) Concise plan call emphasizing return shape/type, tie-breaking
     semantics, and exhaustive edge cases.
  2. Code generation anchored on the plan.
  3. Deterministic sanitation: dedent, hoist `from __future__` imports to the
     top (after an optional module docstring), strip stray shebangs.
  4. `ast.parse` gate; on failure, one cheap syntax-repair call (still within
     the per-task budget).

Budget-safe: never invokes llm/sandbox beyond reported remaining budgets.
"""

import ast
import re
import textwrap

HARNESS_VERSION = "gen_5_plan_code_sanitize_ast"

SYSTEM_PLAN = "You are a meticulous software architect. Produce concise plans only."
SYSTEM_CODE = (
    "You are an expert Python programmer. Return ONLY valid, self-contained "
    "Python inside a ```python ... ``` block. No prose, no shebangs. Place "
    "any `from __future__` imports at the very top of the file, before any "
    "other imports."
)


def _extract_code(text: str) -> str:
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
    if blocks:
        return max(blocks, key=len).strip()
    return text.strip()


def _strip_shebang(lines):
    while lines and lines[0].lstrip().startswith("#!"):
        lines.pop(0)
    return lines


def _sanitize(code: str) -> str:
    if not code:
        return ""
    code = textwrap.dedent(code).strip("\n")
    lines = _strip_shebang(code.splitlines())

    fut, rest = [], []
    for ln in lines:
        if re.match(r"^\s*from\s+__future__\s+import\s+", ln):
            fut.append(ln.strip())
        else:
            rest.append(ln)

    if fut:
        # Find insertion point: after leading blank/comment lines, and after
        # an optional module docstring if present.
        i = 0
        n = len(rest)
        while i < n and (rest[i].strip() == "" or rest[i].lstrip().startswith("#")):
            i += 1
        try:
            tree = ast.parse("\n".join(rest))
            if tree.body:
                first = tree.body[0]
                if (isinstance(first, ast.Expr)
                        and isinstance(first.value, ast.Constant)
                        and isinstance(first.value.value, str)):
                    i = first.end_lineno
        except Exception:
            pass
        rest = rest[:i] + fut + rest[i:]

    return "\n".join(rest).strip() + "\n"


def _parses(code: str):
    try:
        ast.parse(code)
        return True, ""
    except SyntaxError as e:
        return False, f"{e.msg} (line {e.lineno})"
    except Exception as e:
        return False, str(e)


def solve(task: dict, llm, sandbox) -> str:
    prompt = task.get("prompt") or ""
    starter = task.get("starter_code") or ""
    base = prompt
    if starter:
        base += "\n\nExisting/buggy code to fix:\n```python\n" + starter + "\n```"

    # Phase 1: concise plan (only when budget is generous; keeps repair headroom).
    plan_text = ""
    if llm.remaining_calls >= 3 and llm.remaining_tokens >= 4000:
        plan_prompt = base + (
            "\n\nProduce a CONCISE plan (<= 14 lines):\n"
            "1) Algorithm sketch (2-3 bullets).\n"
            "2) EXACT return SHAPE and TYPE (tuple? list? field order?).\n"
            "3) Edge cases: empty/degenerate, single-element, ties & "
            "tie-breaking (state explicitly: lexicographic? insertion order? "
            "stable? smallest key? which wins?), off-by-one boundaries, "
            "min/max limits, strict/invalid inputs, large-input complexity, "
            "state isolation across calls.\n"
            "Do NOT write code yet."
        )
        plan_text = llm.generate(
            [
                {"role": "system", "content": SYSTEM_PLAN},
                {"role": "user", "content": plan_prompt},
            ],
            temperature=0.2,
            max_tokens=500,
        )

    if llm.remaining_calls < 1 or llm.remaining_tokens < 300:
        return ""

    # Phase 2: code generation anchored on the plan.
    code_prompt = base
    if plan_text:
        code_prompt += "\n\nPlan to follow:\n" + plan_text.strip()
    code_prompt += (
        "\n\nWrite the complete solution now. Handle EVERY edge case in the "
        "plan explicitly. Return ONLY a ```python``` block. No shebang. "
        "Place `from __future__` imports at the very top before any other "
        "imports."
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

    ok, err = _parses(code)
    if ok:
        return code

    # Phase 3: targeted, cheap syntax repair (only triggered on real SyntaxError).
    if llm.remaining_calls >= 1 and llm.remaining_tokens >= 1200:
        repair_prompt = (
            "The following Python code has a syntax error: "
            + err
            + "\n\n```python\n" + code + "\n```\n\n"
            "Fix ONLY the syntax error, minimally; keep logic identical. "
            "Return the complete fixed Python inside a ```python``` block. "
            "Ensure `from __future__` imports (if any) are the first "
            "non-docstring statements."
        )
        resp2 = llm.generate(
            [
                {"role": "system", "content": SYSTEM_CODE},
                {"role": "user", "content": repair_prompt},
            ],
            temperature=0.0,
            max_tokens=2400,
        )
        code2 = _sanitize(_extract_code(resp2))
        ok2, _ = _parses(code2)
        if ok2:
            return code2
        if len(code2) > 20:
            return code2

    return code