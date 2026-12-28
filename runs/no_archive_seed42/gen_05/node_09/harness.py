"""
Gen-5 Harness: baseline + AST-checked repair + edge-assert-verified hardening.

Contract:
    def solve(task: dict, llm, sandbox) -> str
"""

import ast
import re

HARNESS_VERSION = "gen_5_edge_assert_loop"


_SYS = (
    "You are an expert Python programmer. Return ONLY valid, concise, self-contained "
    "Python code inside a single ```python ... ``` block that satisfies the specification. "
    "Do not include explanation or extra prose."
)
_SYS_REVIEW = (
    "You are a meticulous code reviewer writing minimal executable assertion checks."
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
        rc = llm.remaining_calls
        if rc is not None and rc < 1:
            return False
        rt = llm.remaining_tokens
        if rt is not None and rt < min_tokens:
            return False
        return True
    except Exception:
        return False


def _safe_gen(llm, messages, max_tokens=2400, temperature=0.2):
    if not _has_budget(llm, min_tokens=500):
        return None
    try:
        rt = llm.remaining_tokens
        if rt is None:
            mt = max_tokens
        else:
            mt = max(400, min(max_tokens, int(rt) - 200))
        return llm.generate(messages, temperature=temperature, max_tokens=mt)
    except Exception:
        return None


def _safe_run(sandbox, code, tests, timeout=3.0):
    if not code or not tests:
        return None
    try:
        re_ = sandbox.remaining_execs
        if re_ is not None and re_ < 1:
            return None
    except Exception:
        pass
    try:
        return sandbox.run_code(code, tests, timeout=timeout)
    except Exception:
        return None


def _defined_names(code):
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
    "map", "filter", "isinstance", "type", "round", "repr", "hash", "iter", "next",
    "setattr", "hasattr", "callable", "reversed", "slice", "bytes", "bytearray",
    "AssertionError", "Exception", "ValueError", "TypeError", "KeyError",
    "IndexError", "StopIteration", "True", "False", "None",
}


def _required_names(tests):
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
    defined = _defined_names(code)
    if defined is None:
        return False, "Your code failed to parse as valid Python."
    if not req_names:
        return True, ""
    missing = req_names - defined
    if missing:
        return False, (
            "Visible tests call these top-level names but your code does not define them: "
            + ", ".join(sorted(missing))
            + ". Define them with the exact spelling used in the tests."
        )
    return True, ""


def _extract_asserts(text, req_names):
    """Extract only `assert ...` statements from the reviewer's response."""
    if not text:
        return ""
    body = _extract_code(text) if "```" in text else text
    out = []
    for raw in body.splitlines():
        s = raw.strip()
        if not s:
            continue
        if s.startswith("#"):
            continue
        if s.startswith("assert ") or s.startswith("assert("):
            out.append(s)
    if not out:
        return ""
    asserts_src = "\n".join(out)
    # Best-effort guard: must be syntactically valid.
    try:
        ast.parse(asserts_src)
    except Exception:
        return ""
    return asserts_src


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
    if not public_tests:
        return code

    res = _safe_run(sandbox, code, public_tests)
    passed = bool(res.get("passed")) if res else None

    # --- Repair loop ---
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
                + "\n\nFix the bug(s) and related edge cases. Return a COMPLETE "
                "corrected solution in a ```python``` block, keeping the exact "
                "public names used by the tests."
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
            res2 = _safe_run(sandbox, cand, public_tests)
            if res2 and res2.get("passed"):
                code = cand
                passed = True
                break
            code = cand
            last_err = _summarize_err(
                (res2.get("stderr") or res2.get("stdout") or "") if res2 else last_err
            )

    # --- Edge-assert-verified hardening (only after visible tests pass) ---
    if passed is True and _has_budget(llm, min_tokens=1400):
        enum_user = (
            prompt
            + "\n\nA working solution that already passes the visible tests:\n```python\n"
            + code
            + "\n```\n\nWrite 6-10 minimal executable `assert` statements that probe "
            "HIDDEN-TEST corner cases the current solution likely mishandles: empty/"
            "degenerate inputs, boundary values (0, negative, max), tie-breaking and "
            "deterministic ordering, whitespace/quote preservation in parsers, state "
            "isolation across repeated calls, strict-vs-lenient error handling. "
            "Output ONLY the assert statements (no function definitions, no prose, no "
            "code fences needed). Use exact public names and the specification's "
            "expected outputs."
        )
        edge_resp = _safe_gen(
            llm,
            [{"role": "system", "content": _SYS_REVIEW},
             {"role": "user", "content": enum_user}],
            max_tokens=700,
            temperature=0.3,
        )
        edge_asserts = _extract_asserts(edge_resp, req_names)

        # Stage B: reimplement informed by the enumerated edge asserts.
        recode_user = (
            prompt
            + "\n\nVisible tests:\n```python\n" + public_tests + "\n```"
            + "\n\nCurrent solution:\n```python\n" + code + "\n```"
        )
        if edge_asserts:
            recode_user += (
                "\n\nThese hidden-edge assertions MUST also pass:\n```python\n"
                + edge_asserts + "\n```"
            )
        recode_user += (
            "\n\nProduce a COMPLETE, self-contained improved solution that passes "
            "the visible tests AND the hidden-edge assertions. Keep the same public "
            "function/class names. Return ONLY the code in a ```python``` block."
        )
        r3 = _safe_gen(
            llm,
            [{"role": "system", "content": _SYS},
             {"role": "user", "content": recode_user}],
            max_tokens=2400,
            temperature=0.15,
        )
        hard = _extract_code(r3) if r3 else ""

        if hard and hard != code:
            res_h = _safe_run(sandbox, hard, public_tests)
            pub_ok_h = res_h and res_h.get("passed")
            if pub_ok_h:
                edge_ok = True
                edge_err = ""
                if edge_asserts:
                    re_h = _safe_run(sandbox, hard, edge_asserts)
                    edge_ok = bool(re_h and re_h.get("passed"))
                    if not edge_ok:
                        edge_err = _summarize_err(
                            (re_h.get("stderr") or re_h.get("stdout") or "")
                            if re_h else ""
                        )
                if edge_ok:
                    code = hard
                elif edge_err and _has_budget(llm, min_tokens=600):
                    fix_user = (
                        prompt
                        + "\n\nVisible tests:\n```python\n" + public_tests + "\n```"
                        + "\n\nCandidate solution:\n```python\n" + hard + "\n```"
                        + "\n\nIts output FAILED these hidden-edge assertions:\n"
                        + "```\n" + edge_err + "\n```\n\n"
                        + "Edge assertions:\n```python\n" + edge_asserts + "\n```"
                        + "\n\nRepair the candidate so it passes BOTH the visible "
                        "tests AND the hidden-edge assertions. Return a COMPLETE "
                        "corrected solution in a ```python``` block, keeping the "
                        "same public names."
                    )
                    r4 = _safe_gen(
                        llm,
                        [{"role": "system", "content": _SYS},
                         {"role": "user", "content": fix_user}],
                        max_tokens=2400,
                        temperature=0.15,
                    )
                    fixed = _extract_code(r4) if r4 else ""
                    if fixed and fixed != hard:
                        rf = _safe_run(sandbox, fixed, public_tests)
                        if rf and rf.get("passed"):
                            # Accept the repaired candidate only if it also
                            # passes (or improves on) the edge assertions.
                            if not edge_asserts:
                                code = fixed
                            else:
                                re_f = _safe_run(sandbox, fixed, edge_asserts)
                                if re_f and re_f.get("passed"):
                                    code = fixed

    return code