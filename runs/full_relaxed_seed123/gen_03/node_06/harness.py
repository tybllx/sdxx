"""Gen 3 Candidate 2 harness.

Contract: def solve(task, llm, sandbox) -> str

Distinct direction vs parent: (1) a free AST static syntax guard before any
sandbox exec, and (2) a *post-public-pass* adversarial edge-case audit that
closes the public->hidden gap by asking the model to re-check its own code
for corner cases (empty/degenerate inputs, tie-breaking, mutation, state
isolation, large-N). The audit can only replace the code if the revised
version still passes visible tests, so it cannot regress a working solution.
"""

import ast
import re

HARNESS_VERSION = "gen_3_c2"


def _extract_code(text):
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
                in_block, buf = False, []
            else:
                buf.append(ln)
    if in_block and buf:
        blocks.append("\n".join(buf).strip())
    if blocks:
        return max(blocks, key=len).strip()
    return text.strip()


def _ast_err(code):
    try:
        ast.parse(code)
        return None
    except SyntaxError as e:
        return "SyntaxError at line %s: %s" % (getattr(e, "lineno", "?"), e.msg)
    except Exception as e:
        return "Parse error: %s" % e


_SYSTEM = (
    "You are an expert Python engineer. Return ONLY a self-contained Python "
    "file inside a ```python ... ``` block defining the exact required "
    "signature. Handle corner cases rigorously: empty and degenerate inputs, "
    "single-element inputs, tie-breaking and ordering rules, duplicate "
    "handling, negative/zero values, state isolation across calls, mutation "
    "of caller-provided structures, strict error conditions, and efficiency "
    "on large inputs. No prose outside the code block."
)


def _user_prompt(task, extra=""):
    parts = [task["prompt"]]
    if task.get("starter_code"):
        parts.append("Existing code to fix:\n```python\n" + task["starter_code"] + "\n```")
    if extra:
        parts.append(extra)
    return "\n\n".join(parts)


def _gen(llm, messages, max_tokens=2200):
    try:
        return llm.generate(messages, temperature=0.2, max_tokens=max_tokens)
    except Exception:
        return ""


def solve(task, llm, sandbox):
    messages = [
        {"role": "system", "content": _SYSTEM},
        {"role": "user", "content": _user_prompt(task)},
    ]

    can_call = lambda mt: llm.remaining_calls >= 1 and llm.remaining_tokens >= mt

    resp = _gen(llm, messages, 2200)
    code = _extract_code(resp)

    # ---- Static AST syntax guard (no sandbox exec spent) ----
    err = _ast_err(code)
    if err and can_call(2500):
        messages.append({"role": "assistant", "content": resp})
        messages.append({
            "role": "user",
            "content": (
                "Your previous answer has a static syntax error: %s. "
                "Return the complete corrected Python file only in a "
                "```python``` block." % err
            ),
        })
        resp2 = _gen(llm, messages, 2200)
        c2 = _extract_code(resp2)
        if c2 and _ast_err(c2) is None:
            code, resp = c2, resp2

    public_tests = (task.get("public_tests") or "").strip()
    if not public_tests:
        return code

    def run_public(c):
        if sandbox.remaining_execs < 1:
            return None
        try:
            return sandbox.run_code(c, public_tests, timeout=3.0)
        except Exception:
            return None

    res = run_public(code)
    if res is None:
        return code

    # ---- Repair branch: visible tests failed ----
    if not res.get("passed"):
        if can_call(2500) and sandbox.remaining_execs >= 1:
            stderr = (res.get("stderr") or "")[-1200:]
            messages.append({"role": "assistant", "content": code})
            messages.append({
                "role": "user",
                "content": (
                    "Your code failed the visible tests. Fix the logic bug and "
                    "pay close attention to edge cases: empty/degenerate "
                    "inputs, tie-breaking/ordering, duplicates, mutation of "
                    "inputs, state isolation, strict error conditions. Return "
                    "the complete corrected Python file only.\n\n"
                    "Failure traceback:\n" + stderr
                ),
            })
            resp2 = _gen(llm, messages, 2200)
            c2 = _extract_code(resp2)
            if c2:
                if _ast_err(c2) is None:
                    res2 = run_public(c2)
                    if res2 is not None:
                        return c2  # prefer repaired code even if partial
                else:
                    return c2
        return code

    # ---- Audit branch: visible tests passed, hunt for hidden edge cases ----
    if can_call(2500) and sandbox.remaining_execs >= 1:
        audit = (
            "The code passed all visible tests. Now rigorously audit it as if "
            "you were the author of the hidden test suite. Probe: empty and "
            "degenerate inputs, single-element inputs, tie-breaking and stable "
            "ordering, duplicate handling, negative/zero boundaries, mutation "
            "of caller-provided structures, state isolation across repeated "
            "calls, precise error types, and time complexity on large inputs. "
            "Respond with a ```python``` block only: return the SAME code if "
            "no fix is needed, otherwise the fully corrected file."
        )
        messages.append({"role": "assistant", "content": code})
        messages.append({"role": "user", "content": audit})
        resp2 = _gen(llm, messages, 1600)
        c2 = _extract_code(resp2)
        if c2 and c2 != code and _ast_err(c2) is None:
            res2 = run_public(c2)
            if res2 and res2.get("passed"):
                return c2

    return code