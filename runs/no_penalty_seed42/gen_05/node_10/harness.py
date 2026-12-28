"""
Generation 5 Harness — probe-synthesized adversarial verification loop.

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

HARNESS_VERSION = "gen_5_adversarial_probe"


# ---------------------------------------------------------------------------
# Code / text extraction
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
    # would push a `from __future__` directive off line 1 (SyntaxError).
    lines = code.splitlines()
    filtered = []
    for ln in lines:
        s = ln.strip()
        if s.startswith("from __future__ import") or s.startswith("from __future__"):
            continue
        filtered.append(ln)
    return "\n".join(filtered).strip()


def _shorten(s, limit: int = 1200) -> str:
    if not s:
        return ""
    s = str(s)
    return s if len(s) <= limit else s[:limit] + "\n...[truncated]"


# ---------------------------------------------------------------------------
# Static AST pre-check — entry point must exist at MODULE scope.
# ---------------------------------------------------------------------------

def _module_scope_nodes(nodes):
    """Yield nodes reachable at module scope without entering function or
    class bodies (so a nested def does NOT count as a module-level def)."""
    stack = list(nodes)
    while stack:
        node = stack.pop()
        yield node
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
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

    for node in _module_scope_nodes(tree.body):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name == entry_point:
                return True, ""
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id == entry_point:
                    return True, ""
        elif isinstance(node, ast.AnnAssign):
            tgt = node.target
            if isinstance(tgt, ast.Name) and tgt.id == entry_point:
                return True, ""

    return False, (
        "Entry point '%s' is not defined at module (top) level. Name errors "
        "often indicate it was nested inside another function or class, or "
        "misspelled." % entry_point
    )


def _probe_sane(script: str, entry_point: str) -> bool:
    """Cheap sanity gate for a synthesized probe script: must parse and must
    contain at least one assertion or a reference to the entry point."""
    if not script or not script.strip():
        return False
    try:
        ast.parse(script)
    except Exception:
        return False
    if "assert" in script:
        return True
    if entry_point and entry_point in script:
        return True
    return False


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
# Prompt builders
# ---------------------------------------------------------------------------

def _spec_block(task) -> str:
    prompt = task.get("prompt") or ""
    starter = task.get("starter_code") or ""
    if starter.strip():
        prompt += "\n\nExisting/buggy code to fix:\n```python\n" + starter + "\n```"
    return prompt


def _attempt_generate(task, llm, prior_code: str = "", feedback: str = "",
                      max_tokens: int = 2400, temperature: float = 0.2) -> str:
    prompt = _spec_block(task)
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
    prompt = _spec_block(task)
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


def _make_probe_script(task, llm, code: str, max_tokens: int = 1200) -> str:
    """Ask the model to write an executable ADVERSARIAL PROBE SCRIPT (bare
    assertions, no solution code) that targets the corner cases public tests
    usually miss, including a scaled large-input call to expose slowness."""
    entry_point = task.get("entry_point") or ""
    spec = _spec_block(task)
    public_tests = task.get("public_tests") or ""

    messages = [
        {
            "role": "system",
            "content": (
                "You are an expert Python test author. Do NOT rewrite the solution. "
                "You write a short Python snippet of executable `assert` statements "
                "that will be appended after the solution module and run in the same "
                "namespace. The snippet MUST NOT define or shadow the entry point and "
                "MUST NOT redefine any solution helpers. Use only the names the "
                "solution already defines, plus pure Python builtins. Return ONLY one "
                "```python``` block."
            ),
        },
        {
            "role": "user",
            "content": (
                "Write an adversarial probe script for the solution below. The public "
                "tests already pass; your job is to catch what they MISSED.\n\n"
                "Requirements for the probe script:\n"
                "  1. Directly call the entry point and assert exact expected results.\n"
                "  2. Cover: empty input, single-element input, duplicate values, "
                "ties / equal-priority items, negative and zero values, all-equal "
                "input, already-sorted and reverse-sorted input if relevant, and any "
                "documented tie-breaking rule.\n"
                "  3. Add one PERFORMANCE probe: build a moderately large input "
                "(e.g., n ~ 2000 with random-ish deterministic values) and assert the "
                "entry point returns within a reasonable time; this exposes O(n^2) "
                "implementations.\n"
                "  4. Only assert exception behavior if the specification explicitly "
                "defines it (wrap such calls in try/except).\n"
                "  5. Derive the expected values from the SPECIFICATION, not by running "
                "the existing code (never assert that the code agrees with itself).\n"
                "  6. Keep it under 120 lines and make it self-checking (plain "
                "`assert` statements). If you are unsure of an expected value, omit "
                "that assertion rather than guessing wrong.\n\n"
                "SPECIFICATION:\n" + spec + "\n\n"
                "EXISTING PUBLIC TESTS (already pass; do not duplicate them):\n"
                "```python\n" + _shorten(public_tests, 900) + "\n```\n\n"
                "CURRENT SOLUTION (entry_point = '" + entry_point + "'):\n"
                "```python\n" + _shorten(code, 2200) + "\n```\n\n"
                "Return ONLY the probe script in a ```python``` block."
            ),
        },
    ]
    resp = llm.generate(messages, temperature=0.3, max_tokens=max_tokens)
    return _extract_code(resp)


def _repair_from_probe(task, llm, code: str, probe: str, probe_diag: str,
                       max_tokens: int = 2400, temperature: float = 0.25) -> str:
    """Produce a repaired solution given an adversarial-probe failure."""
    spec = _spec_block(task)
    messages = [
        {
            "role": "system",
            "content": (
                "You are an expert Python programmer. Your solution passed the public "
                "tests but FAILED an additional adversarial check. Fix the underlying "
                "logic so that the adversarial case is handled correctly while all "
                "public tests still pass. Return ONLY one complete, self-contained "
                "```python``` code block with the entry point at module top level."
            ),
        },
        {
            "role": "user",
            "content": (
                "SPECIFICATION:\n" + spec + "\n\n"
                "CURRENT SOLUTION:\n```python\n" + _shorten(code, 3000) + "\n```\n\n"
                "ADVERSARIAL CHECK THAT FAILED:\n```python\n"
                + _shorten(probe, 1600) + "\n```\n\n"
                "FAILURE OUTPUT:\n" + _shorten(probe_diag, 1400) + "\n\n"
                "Diagnose the root cause (off-by-one, wrong tie-break, missing empty "
                "input guard, quadratic complexity on large inputs, shared mutable "
                "state between calls, etc.), fix it, and return the full corrected "
                "module."
            ),
        },
    ]
    resp = llm.generate(messages, temperature=temperature, max_tokens=max_tokens)
    return _sanitize_code(_extract_code(resp))


# ---------------------------------------------------------------------------
# Probe-driven hardening: monotone-safe (only accepts solutions that still
# pass the public tests).
# ---------------------------------------------------------------------------

def _harden_with_probes(task, llm, sandbox, code: str, public_tests: str,
                        entry_point: str):
    """Run up to 2 adversarial probe rounds. Returns the best solution seen
    (guaranteed to pass public tests)."""
    current = code
    budgeted_rounds = 2
    for _ in range(budgeted_rounds):
        # Need at least 1 LLM call for probe-gen and 1 sandbox exec for the probe.
        if llm.remaining_calls < 1 or llm.remaining_tokens < 1200:
            break
        if sandbox.remaining_execs < 1:
            break

        probe_tok = min(1200, max(400, llm.remaining_tokens - 400))
        try:
            probe = _make_probe_script(task, llm, current, max_tokens=probe_tok)
        except Exception:
            break

        if not _probe_sane(probe, entry_point):
            # Probe itself is malformed — do not penalize the solution.
            break

        try:
            pres = sandbox.run_code(current, test_code=probe, timeout=4.5)
        except Exception:
            break

        if pres.get("passed"):
            # Solution survived the adversarial probe — good enough.
            break

        # Treat probe-side syntax/name errors as probe bugs, not solution bugs.
        p_et = (pres.get("error_type") or "").lower()
        p_err = pres.get("stderr") or ""
        if "syntax" in p_et or "SyntaxError" in p_err or "IndentationError" in p_err:
            break

        # Probe found a genuine defect. Ask for a repair, but only accept it
        # if it still passes the public tests (monotone-safe acceptance).
        if llm.remaining_calls < 1 or sandbox.remaining_execs < 1:
            break
        if llm.remaining_tokens < 1600:
            break

        pdiag = p_err if p_err.strip() else (pres.get("stdout") or "")
        p_kind, p_hint = _diagnose(pres)
        repair_note = p_hint + "\n\nProbe failure output:\n" + _shorten(pdiag, 1200)

        repair_tok = min(2400, max(600, llm.remaining_tokens - 400))
        try:
            repaired = _repair_from_probe(
                task, llm, current, probe, repair_note, max_tokens=repair_tok
            )
        except Exception:
            break

        ok_r, _ = _static_check(repaired, entry_point)
        if not ok_r:
            break

        # Gate: repaired solution must still pass public tests.
        if sandbox.remaining_execs < 1:
            break
        try:
            rres = sandbox.run_code(repaired, test_code=public_tests, timeout=4.5)
        except Exception:
            break

        if rres.get("passed"):
            current = repaired
            # Loop: re-probe the repaired solution in the next round.
        else:
            # Repair regressed public tests — reject and stop.
            break

    return current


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

    # Hard ceilings: 6 calls / 16000 tokens / 12 execs.
    for attempt in range(6):
        if llm.remaining_calls <= 0:
            break
        if llm.remaining_tokens < 400:
            break

        remaining_tok = llm.remaining_tokens
        max_tokens = 2400 if remaining_tok > 3200 else max(500, remaining_tok - 400)

        if fail_streak >= 2 and llm.remaining_calls >= 2 and remaining_tok >= 2800:
            code = _fresh_restart(
                task,
                llm,
                failure_summary=failure_summary,
                max_tokens=min(2600, remaining_tok - 400),
                temperature=0.5,
            )
            fail_streak = 0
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
            hardened = _harden_with_probes(
                task, llm, sandbox, best_passing, public_tests, entry_point
            )
            return hardened or best_passing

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