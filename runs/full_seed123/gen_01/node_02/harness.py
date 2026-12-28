"""
Gen-1 Enhanced Harness.

Contract:
    def solve(task: dict, llm, sandbox) -> str

Strategy:
    1. Generate code with an enhanced prompt that enumerates hidden-test edge-case categories.
    2. AST-check that the required entry_point is defined at module top level; one retry if not.
    3. Run public tests once. If all pass -> return immediately (no regression risk).
    4. If any public test fails -> targeted repair loop (max 2 attempts) with stderr + tests.
    5. Every LLM/sandbox call guarded by remaining_calls / remaining_tokens / remaining_execs.
"""

import ast
import re

HARNESS_VERSION = "gen_1_enhanced"
HARNESS_NOTES = "Edge-case prompt + AST entry-point validation + targeted repair on public-test failure."

_EDGE_CASE_CHECKLIST = (
    "CRITICAL: Public tests only sample basic behavior. Hidden tests probe:\n"
    "- Empty inputs ([], {}, \"\", 0 rows) and single-element inputs\n"
    "- Boundary numeric values (0, negative, exactly-at-limit, very large)\n"
    "- Tie-breaking (specify deterministic ordering when outcomes are ambiguous)\n"
    "- State isolation between calls (no shared mutable defaults or caches)\n"
    "- Strict/loose mode flags; error-raising vs returning a sentinel value\n"
    "- Unicode, whitespace, escaped delimiters, quoted literals, trailing separators\n"
    "- Algorithmic complexity (avoid O(n^2) when linear is feasible)\n"
    "- Do NOT mutate caller-supplied inputs unless the spec explicitly permits it\n"
    "- Follow the exact function/class signature and return type from the spec\n"
    "Before writing code, mentally enumerate these edge cases for THIS problem "
    "and make sure your implementation handles every one of them."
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
                in_block, buf = False, []
            else:
                buf.append(ln)
    if in_block and buf:
        blocks.append("\n".join(buf).strip())
    return max(blocks, key=len).strip() if blocks else text.strip()


def _has_entry(code: str, entry: str) -> bool:
    if not entry:
        return True
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return False
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name == entry:
                return True
    return False


def _budget(llm, want: int = 2400, floor: int = 400):
    """Safe max_tokens for the next call, or None if the budget is exhausted."""
    try:
        if llm.remaining_calls <= 0 or llm.remaining_tokens < floor:
            return None
        avail = llm.remaining_tokens - 200
        if avail < floor:
            return None
        return min(want, avail)
    except Exception:
        return None


def _run_tests(sandbox, code: str, tests: str):
    try:
        if sandbox.remaining_execs <= 0 or not tests:
            return None
        return sandbox.run_code(code, tests, timeout=3.0)
    except Exception:
        return None


def solve(task, llm, sandbox) -> str:
    prompt = task.get("prompt", "")
    starter = task.get("starter_code")
    entry = task.get("entry_point", "") or ""
    public_tests = task.get("public_tests", "") or ""

    system = (
        "You are an expert Python programmer who writes correct, complete, self-contained code. "
        "Return ONLY a single ```python ... ``` code block with no prose and no __main__ block. "
        "Define `" + entry + "` at module top level using the exact signature from the spec."
    )

    user = prompt
    if starter:
        user += (
            "\n\nExisting BUGGY code to FIX. Do NOT merely patch the single symptom shown by "
            "the public test -- locate and fix ALL related bugs of the same pattern in the file "
            "(e.g. the same mistake replicated in sibling branches).\n"
            "```python\n" + starter + "\n```"
        )
    user += "\n\n" + _EDGE_CASE_CHECKLIST

    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]

    mt = _budget(llm, 2400)
    if mt is None:
        return ""
    try:
        resp = llm.generate(messages, temperature=0.2, max_tokens=mt)
    except Exception:
        return ""
    code = _extract_code(resp)

    # AST entry-point validation (one corrective retry if the required symbol is missing/broken).
    if not _has_entry(code, entry):
        mt2 = _budget(llm, 2400)
        if mt2 is not None:
            messages.append({"role": "assistant", "content": resp})
            messages.append({
                "role": "user",
                "content": (
                    "Your code did not define `" + entry + "` at module top level "
                    "(or had a syntax error). Return a corrected complete solution in one "
                    "```python``` block."
                ),
            })
            try:
                resp2 = llm.generate(messages, temperature=0.2, max_tokens=mt2)
                code2 = _extract_code(resp2)
                if code2 and _has_entry(code2, entry):
                    code = code2
            except Exception:
                pass

    if not public_tests:
        return code

    result = _run_tests(sandbox, code, public_tests)
    if result is None:
        return code
    if result.get("passed"):
        return code

    # Targeted repair loop (only entered when public tests fail).
    current = code
    last_err = (result.get("stderr") or "")[:900]
    last_out = (result.get("stdout") or "")[:300]
    best_verified = None

    for _attempt in range(2):
        mt = _budget(llm, 2200)
        if mt is None or sandbox.remaining_execs <= 0:
            break
        repair_user = (
            user
            + "\n\nYour previous attempt:\n```python\n" + current + "\n```\n"
            + "It FAILED the public tests.\nStderr:\n```\n" + last_err + "\n```\n"
            + ("Stdout:\n```\n" + last_out + "\n```\n" if last_out else "")
            + "Return a COMPLETE corrected solution in one ```python``` block. "
            + "Fix the root cause, not just the surface symptom, and keep the "
            + "required `" + entry + "` symbol at module top level."
        )
        try:
            r2 = llm.generate(
                [
                    {"role": "system", "content": system},
                    {"role": "user", "content": repair_user},
                ],
                temperature=0.15,
                max_tokens=mt,
            )
        except Exception:
            break
        cand = _extract_code(r2)
        if not cand or not _has_entry(cand, entry):
            continue
        current = cand

        res2 = _run_tests(sandbox, current, public_tests)
        if res2 is None:
            break
        if res2.get("passed"):
            best_verified = current
            break
        last_err = (res2.get("stderr") or "")[:900]
        last_out = (res2.get("stdout") or "")[:300]

    return best_verified if best_verified is not None else current