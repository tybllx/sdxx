"""
Generation 4.1 Harness — module-level static verification, future-import
sanitization, categorized repair with fresh-restart fallback, budget-gated
hardening.

Contract:
    def solve(task: dict, llm, sandbox) -> str

Task fields:
    - task["task_id"], task["category"], task["prompt"], task["entry_point"]
    - task["public_tests"]: str   (visible tests runnable in sandbox)
    - task["starter_code"]: str   (optional buggy code to fix)

Interfaces:
    - llm.generate(messages, temperature=0.2, max_tokens=1800) -> str
      Properties: llm.remaining_calls, llm.remaining_tokens
    - sandbox.run_code(code, test_code="", timeout=3.0) -> dict
      Returns: "passed", "returncode", "stdout", "stderr", "timed_out",
               "elapsed_s", "error_type"
      Properties: sandbox.remaining_execs, sandbox.execs_used
"""

import ast
import re

HARNESS_VERSION = "gen_4_1_toplevel_static_futurefix"


# ---------------------------------------------------------------------------
# Code extraction / cleaning
# ---------------------------------------------------------------------------

def _extract_code(text: str) -> str:
    if not text:
        return ""
    blocks = []
    in_block = False
    buf = []
    for ln in text.splitlines():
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


def _sanitize_code(code: str) -> str:
    if not code:
        return ""
    code = re.sub(r"^```(?:python|py)?\s*\n", "", code, count=1, flags=re.IGNORECASE)
    code = re.sub(r"\n```\s*$", "", code, count=1)
    # Strip future imports: sandbox runners may prepend a header line, which
    # would push a `from __future__` directive off line 1 and cause a
    # "must occur at the beginning of the file" SyntaxError.
    lines = code.splitlines()
    filtered = []
    for ln in lines:
        s = ln.strip()
        if s.startswith("from __future__ import") or s.startswith("from __future__"):
            continue
        filtered.append(ln)
    code = "\n".join(filtered)
    return code.strip()


def _shorten(s, limit: int = 1200) -> str:
    if not s:
        return ""
    s = str(s)
    return s if len(s) <= limit else s[:limit] + "\n...[truncated]"


# ---------------------------------------------------------------------------
# Static AST pre-check — enforces entry point at MODULE scope.
#
# Walks control-flow blocks (If/Try/With/For/While) so conditional or
# guarded definitions still count, but deliberately does NOT descend into
# FunctionDef/AsyncFunctionDef/ClassDef bodies (which would mask a nested
# definition that isn't actually reachable at module level).
# ---------------------------------------------------------------------------

def _iter_module_scope(nodes):
    """Yield AST nodes reachable at module scope without entering function
    or class bodies."""
    stack = list(nodes)
    while stack:
        node = stack.pop()
        yield node
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            # Do NOT descend; only the outer name matters at module scope.
            continue
        for child in ast.iter_child_nodes(node):
            stack.append(child)


def _static_check(code: str, entry_point: str):
    """Return (ok, reason). ok=True iff code parses and defines entry_point
    at module scope."""
    if not code or not code.strip():
        return False, "Empty code returned."
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return False, "SyntaxError: %s" % (e,)
    except Exception as e:
        return False, "Parse error: %s" % (e,)

    if not entry_point:
        return True, ""

    found = False
    for node in _iter_module_scope(tree.body):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name == entry_point:
                found = True
                break
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id == entry_point:
                    found = True
                    break
            if found:
                break
        elif isinstance(node, ast.AnnAssign):
            tgt = node.target
            if isinstance(tgt, ast.Name) and tgt.id == entry_point:
                found = True
                break

    if not found:
        return False, (
            "Entry point '%s' is not defined at module (top) level. Name errors "
            "often indicate it was nested inside another function or class, or "
            "misspelled." % entry_point
        )
    return True, ""


# ---------------------------------------------------------------------------
# Error categorization -> tailored repair hint
# ---------------------------------------------------------------------------

def _diagnose(result: dict):
    et = (result.get("error_type") or "").lower()
    stderr = result.get("stderr") or ""
    timed_out = bool(result.get("timed_out")) or ("timeout" in et)
    if timed_out:
        return (
            "timeout",
            "TIMEOUT: your code is too slow. Re-examine algorithmic complexity — "
            "avoid nested loops over large inputs, prefer O(n log n) or O(n) "
            "approaches, and precompute / cache results where possible.",
        )
    if "syntax" in et or "SyntaxError" in stderr:
        return (
            "syntax",
            "SYNTAX ERROR: return a complete, self-contained, valid Python module. "
            "Make sure the code is not truncated and that indentation is consistent.",
        )
    if "assert" in et or "AssertionError" in stderr:
        return (
            "assertion",
            "ASSERTION FAILED: a test failed. Re-read the specification carefully and "
            "double-check edge cases: empty inputs, single-element inputs, duplicates, "
            "ties, negative / zero values, boundary conditions, and tie-breaking rules.",
        )
    if "name" in et or "NameError" in stderr:
        return (
            "name",
            "NAME ERROR: a variable or function is undefined. Check spellings, "
            "parameters, and any imports (only stdlib is allowed). Ensure the "
            "entry-point function is defined at module top level.",
        )
    if "type" in et or "TypeError" in stderr:
        return (
            "type",
            "TYPE ERROR: argument or return types are wrong. Match the signature "
            "and return types described in the specification exactly.",
        )
    if "index" in et or "IndexError" in stderr:
        return (
            "index",
            "INDEX ERROR: list index out of range. Guard access for empty and "
            "short lists (n == 0, n == 1).",
        )
    if "key" in et or "KeyError" in stderr:
        return (
            "key",
            "KEY ERROR: dictionary key missing. Use .get(...) / membership checks "
            "and handle empty dicts.",
        )
    if "value" in et or "ValueError" in stderr:
        return (
            "value",
            "VALUE ERROR: an operation received an invalid value. Validate inputs "
            "and handle degenerate cases.",
        )
    return (
        "generic",
        "TESTS FAILED: review the logic carefully and re-check the specification "
        "for any subtle requirement you may have missed.",
    )


# ---------------------------------------------------------------------------
# LLM prompt builders
# ---------------------------------------------------------------------------

def _attempt_generate(task, llm, prior_code: str = "", feedback: str = "",
                      max_tokens: int = 2400, temperature: float = 0.2) -> str:
    prompt = task.get("prompt") or ""
    starter = task.get("starter_code") or ""
    if starter.strip():
        prompt += "\n\nExisting/buggy code to fix:\n```python\n" + starter + "\n```"

    if prior_code:
        prompt = (
            "Your previous solution failed verification. Please fix it.\n\n"
            "Previous attempt:\n```python\n" + prior_code + "\n```\n\n"
            "Diagnostics:\n" + (feedback or "(none)") + "\n\n"
            "Original specification:\n" + prompt
        )

    messages = [
        {
            "role": "system",
            "content": (
                "You are an expert Python programmer. Return ONLY valid, self-contained "
                "Python code inside a single ```python ... ``` block. Match the required "
                "entry-point name exactly and define it at MODULE TOP LEVEL. Handle "
                "edge cases (empty inputs, single elements, duplicates, ties, "
                "negative/zero values, boundary conditions) and keep algorithmic "
                "complexity reasonable for large inputs. Do not rely on non-stdlib "
                "imports."
            ),
        },
        {"role": "user", "content": prompt},
    ]
    resp = llm.generate(messages, temperature=temperature, max_tokens=max_tokens)
    return _sanitize_code(_extract_code(resp))


def _fresh_restart(task, llm, failure_summary: str,
                   max_tokens: int = 2600, temperature: float = 0.5) -> str:
    """Ask the model for a clean-slate reimplementation when iterative repair
    has stalled, keeping the original specification visible."""
    prompt = task.get("prompt") or ""
    starter = task.get("starter_code") or ""
    if starter.strip():
        prompt += "\n\nExisting/buggy code to fix:\n```python\n" + starter + "\n```"
    messages = [
        {
            "role": "system",
            "content": (
                "You are an expert Python programmer. Rework the solution from "
                "scratch to correct the failing behavior. Return ONLY one complete "
                "self-contained ```python``` code block. The required entry point "
                "must be defined at module top level."
            ),
        },
        {
            "role": "user",
            "content": (
                "A previous attempt failed. Discard its structure and re-implement "
                "the specification cleanly, paying careful attention to the "
                "described failure.\n\n"
                "Prior failures:\n" + (failure_summary or "(none)") + "\n\n"
                "Specification:\n" + prompt
            ),
        },
    ]
    resp = llm.generate(messages, temperature=temperature, max_tokens=max_tokens)
    return _sanitize_code(_extract_code(resp))


def _harden(task, llm, current_code: str, max_tokens: int = 2400) -> str:
    prompt = task.get("prompt") or ""
    messages = [
        {
            "role": "system",
            "content": (
                "You are an expert Python programmer performing a code-hardening review. "
                "Return an improved version of the code that handles ALL edge cases robustly "
                "while preserving correctness. Return ONLY the complete Python code in a "
                "single ```python ... ``` block."
            ),
        },
        {
            "role": "user",
            "content": (
                "Your solution currently passes the visible tests. Public tests typically do "
                "NOT cover: empty inputs, single-element inputs, duplicates, ties, negative "
                "numbers, zero values, large inputs (watch time complexity), boundary "
                "conditions, and formatting edge cases. Review your code carefully against "
                "the specification below.\n\n"
                "Specification:\n" + prompt + "\n\n"
                "Current code:\n```python\n" + current_code + "\n```\n\n"
                "Return a hardened version (or the same code if it is already robust)."
            ),
        },
    ]
    resp = llm.generate(messages, temperature=0.2, max_tokens=max_tokens)
    return _sanitize_code(_extract_code(resp))


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def solve(task: dict, llm, sandbox) -> str:
    entry_point = task.get("entry_point") or ""
    public_tests = task.get("public_tests") or ""
    has_tests = bool(public_tests.strip())

    best_passing = ""
    last_code = ""
    feedback = ""
    failure_summary = ""
    fail_streak = 0

    # Absolute ceilings to stay well within 6 calls / 16000 tokens / 12 execs.
    for attempt in range(6):
        if llm.remaining_calls <= 0:
            break
        if llm.remaining_tokens < 400:
            break

        remaining_tok = llm.remaining_tokens
        max_tokens = 2400 if remaining_tok > 3200 else max(500, remaining_tok - 400)

        # Strategy selection: iterative repair for the first two attempts,
        # then a clean-slate restart when we've stalled in a local minimum.
        if fail_streak >= 2 and llm.remaining_calls >= 2 and remaining_tok >= 2800:
            code = _fresh_restart(
                task,
                llm,
                failure_summary=failure_summary,
                max_tokens=min(2600, remaining_tok - 400),
                temperature=0.5,
            )
            fail_streak = 0  # reset so we resume iterative repair after restart
        else:
            temperature = 0.2 if attempt == 0 else 0.35
            code = _attempt_generate(
                task,
                llm,
                prior_code=last_code,
                feedback=feedback,
                max_tokens=max_tokens,
                temperature=temperature,
            )

        if not code:
            feedback = (
                "No valid Python code was found in your previous response. "
                "Return ONLY a single complete ```python``` code block."
            )
            fail_streak += 1
            continue

        # Static pre-check — avoid wasting sandbox executions on broken code.
        ok, reason = _static_check(code, entry_point)
        if not ok:
            feedback = (
                "STATIC CHECK FAILED: " + reason + "\n"
                "Ensure the code is complete, syntactically valid Python, and the "
                "entry point is defined at module top level."
            )
            failure_summary += "\n- " + reason
            last_code = code
            fail_streak += 1
            continue

        last_code = code

        if not has_tests:
            return code
        if sandbox.remaining_execs <= 0:
            return best_passing or code

        try:
            result = sandbox.run_code(code, test_code=public_tests, timeout=4.5)
        except Exception as exc:
            result = {
                "passed": False,
                "stderr": str(exc),
                "stdout": "",
                "error_type": "HarnessError",
            }

        if result.get("passed"):
            best_passing = code

            # Budget-gated hardening pass targeting the public->hidden gap.
            for _ in range(2):
                if (llm.remaining_calls < 2
                        or llm.remaining_tokens < 4000
                        or sandbox.remaining_execs < 1):
                    break
                hardened = _harden(task, llm, best_passing)
                if not hardened or hardened == best_passing:
                    break
                ok2, _ = _static_check(hardened, entry_point)
                if not ok2:
                    break
                try:
                    r2 = sandbox.run_code(hardened, test_code=public_tests, timeout=4.5)
                except Exception:
                    break
                if r2.get("passed"):
                    best_passing = hardened
                    last_code = hardened
                else:
                    break
            return best_passing

        kind, hint = _diagnose(result)
        stderr = result.get("stderr") or ""
        stdout = result.get("stdout") or ""
        diag = stderr if stderr.strip() else stdout
        feedback = hint + "\n\nError output:\n" + _shorten(diag, 1200)
        failure_summary += "\n- " + kind + ": " + _shorten(diag, 400)
        fail_streak += 1

        if llm.remaining_calls <= 0:
            break

    return best_passing or last_code