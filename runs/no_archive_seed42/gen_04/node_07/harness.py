"""
Gen-4 Harness: baseline + AST-validated repair loop + structured two-stage hardening.

Contract:
    def solve(task: dict, llm, sandbox) -> str
"""

import ast
import re

HARNESS_VERSION = "gen_4_structured_harden"


_SYS = (
    "You are an expert Python programmer. Return ONLY valid, concise, self-contained "
    "Python code inside a single ```python ... ``` block that satisfies the specification. "
    "Do not include explanation or extra prose."
)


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


def _has_budget(llm, min_tokens=600):
    try:
        if llm.remaining_calls is None or llm.remaining_calls < 1:
            return False
        if llm.remaining_tokens is None or llm.remaining_tokens < min_tokens:
            return False
        return True
    except Exception:
        return False


def _safe_gen(llm, messages, max_tokens=2400, temperature=0.2):
    if not _has_budget(llm, min_tokens=500):
        return None
    try:
        mt = max(400, min(max_tokens, int(llm.remaining_tokens) - 200))
        return llm.generate(messages, temperature=temperature, max_tokens=mt)
    except Exception:
        return None


def _safe_run(sandbox, code, tests, timeout=3.0):
    if not code or not tests:
        return None
    try:
        if sandbox.remaining_execs is not None and sandbox.remaining_execs < 1:
            return None
    except Exception:
        pass
    try:
        return sandbox.run_code(code, tests, timeout=timeout)
    except Exception:
        return None


def _defined_names(code):
    """Top-level defs/assigns in code, or None if code fails to parse."""
    try:
        tree = ast.parse(code)
    except Exception:
        return None
    names = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    names.add(t.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
    return names


_BUILTINS = {
    "print", "len", "range", "list", "dict", "set", "tuple", "int", "str", "float",
    "bool", "sorted", "sum", "min", "max", "abs", "all", "any", "enumerate", "zip",
    "map", "filter", "isinstance", "type", "round", "open", "repr", "hash", "iter",
    "next", "setattr", "hasattr", "callable", "reversed", "slice", "bytes",
    "bytearray", "AssertionError", "Exception", "ValueError", "TypeError",
    "KeyError", "IndexError", "StopIteration",
}


def _required_names(tests):
    """Names invoked as top-level calls in test code (best-effort API discovery)."""
    try:
        tree = ast.parse(tests)
    except Exception:
        return set()
    local = set()
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            local.add(node.name)
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    local.add(t.id)
    req = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            nm = node.func.id
            if nm not in local and nm not in _BUILTINS:
                req.add(nm)
    return req


def _summarize_err(err):
    if not err:
        return ""
    lines = [l for l in err.splitlines() if l.strip()]
    if len(lines) <= 12:
        return err[-1000:]
    return "\n".join(lines[-12:])[-1000:]


def _base_user(prompt, starter, tests):
    u = prompt
    if tests:
        u += (
            "\n\nThe following visible tests will be used to check your solution. "
            "Your code MUST pass all of them:\n```python\n" + tests + "\n```"
        )
    if starter:
        u += (
            "\n\nExisting code to fix (do NOT ignore this; it may contain the "
            "hidden structure or the bug):\n```python\n" + starter + "\n```"
        )
    return u


def _name_check(code, req_names):
    """Return (ok, hint). Hint is a message about missing / unparseable symbols."""
    defined = _defined_names(code)
    if defined is None:
        return False, "Your code failed to parse as valid Python. Ensure it is a complete, syntactically valid module."
    if not req_names:
        return True, ""
    missing = req_names - defined
    if missing:
        return False, (
            "The visible tests call these top-level names but your code does not define them: "
            + ", ".join(sorted(missing))
            + ". Define them with the exact spelling used in the tests."
        )
    return True, ""


def _harden_structured(llm, prompt, code, tests):
    """Two-stage: enumerate subtle edge cases -> re-implement. Returns new code or None."""
    # Stage A: enumerate edge cases
    enum_user = (
        prompt
        + "\n\nA working solution that already passes the visible tests:\n```python\n"
        + code
        + "\n```"
        + "\n\nStage 1 (analysis): Carefully re-read the specification and list the 5 most "
        "likely HIDDEN-TEST corner cases that the current solution may still mishandle. "
        "Consider: empty/degenerate inputs, boundary values (0, negative, max), tie-breaking "
        "and deterministic ordering, whitespace/quote preservation in parsers, normalization "
        "of keys/paths, state isolation across repeated calls, strict vs lenient error "
        "handling, and large-input time complexity. For each case give the concrete input "
        "and the exact expected output. Respond with a short numbered list (no code)."
    )
    edge = _safe_gen(
        llm,
        [{"role": "system", "content": "You are a meticulous code reviewer."},
         {"role": "user", "content": enum_user}],
        max_tokens=700,
        temperature=0.3,
    )
    # Stage B: re-implement against enumerated cases
    cases_block = (edge or "").strip()
    recode_user = (
        prompt
        + "\n\nVisible tests:\n```python\n" + tests + "\n```"
        + "\n\nCurrent solution:\n```python\n" + code + "\n```"
    )
    if cases_block:
        recode_user += (
            "\n\nEdge cases to guard against (from prior analysis):\n" + cases_block
        )
    recode_user += (
        "\n\nProduce a COMPLETE, self-contained improved solution that passes the visible "
        "tests AND handles the above edge cases. Keep the same public function/class names. "
        "Return ONLY the code in a ```python``` block."
    )
    resp = _safe_gen(
        llm,
        [{"role": "system", "content": _SYS}, {"role": "user", "content": recode_user}],
        max_tokens=2400,
        temperature=0.15,
    )
    return _extract_code(resp) if resp else None


def solve(task, llm, sandbox):
    prompt = task.get("prompt", "") or ""
    starter = task.get("starter_code") or ""
    public_tests = task.get("public_tests") or ""

    req_names = _required_names(public_tests) if public_tests else set()

    # --- Pass 1: baseline generation ---
    resp = _safe_gen(
        llm,
        [{"role": "system", "content": _SYS},
         {"role": "user", "content": _base_user(prompt, starter, public_tests)}],
        max_tokens=2400,
        temperature=0.2,
    )
    code = _extract_code(resp) if resp else ""

    if not code:
        return code

    # If no tests, we cannot verify; do one best-effort API check only.
    if not public_tests:
        return code

    res = _safe_run(sandbox, code, public_tests)
    passed = bool(res.get("passed")) if res else None

    # --- Repair loop (verify after every repair; up to 2 attempts) ---
    if passed is False:
        last_err = _summarize_err(
            (res.get("stderr") or res.get("stdout") or "") if res else ""
        )
        for _ in range(2):
            if not _has_budget(llm, min_tokens=600):
                break
            ok_names, hint = _name_check(code, req_names)
            name_note = "" if ok_names else ("\n\nIMPORTANT: " + hint)
            repair_user = (
                prompt
                + "\n\nVisible tests:\n```python\n" + public_tests + "\n```"
                + "\n\nYour previous solution FAILED the visible tests. Error output:\n"
                + "```\n" + last_err + "\n```\n\n"
                + "Previous code:\n```python\n" + code + "\n```"
                + name_note
                + "\n\nFix the bug(s) and related edge cases (empty inputs, ties, "
                "whitespace, boundary values). Return a COMPLETE corrected solution "
                "in a ```python``` block, keeping the exact public names used by the tests."
            )
            r2 = _safe_gen(
                llm,
                [{"role": "system", "content": _SYS},
                 {"role": "user", "content": repair_user}],
                max_tokens=2400,
                temperature=0.15,
            )
            cand = _extract_code(r2) if r2 else ""
            if not cand:
                break
            ok2, _ = _name_check(cand, req_names)
            if not ok2:
                # Keep the candidate only if we can't improve; continue trying.
                code = cand
                last_err = "Symbol/parse check still failing: " + hint
                continue
            res2 = _safe_run(sandbox, cand, public_tests)
            if res2 and res2.get("passed"):
                code = cand
                passed = True
                break
            else:
                code = cand
                last_err = _summarize_err(
                    (res2.get("stderr") or res2.get("stdout") or "") if res2 else last_err
                )

    # --- Hardening pass (only if base now passes visible tests) ---
    if passed is True and _has_budget(llm, min_tokens=1400):
        # Ensure we can afford the two-stage prompt; keep margin for safety.
        hard_code = _harden_structured(llm, prompt, code, public_tests)
        if hard_code and hard_code != code:
            ok_h, _ = _name_check(hard_code, req_names)
            if ok_h:
                res_h = _safe_run(sandbox, hard_code, public_tests)
                if res_h and res_h.get("passed"):
                    code = hard_code

    return code