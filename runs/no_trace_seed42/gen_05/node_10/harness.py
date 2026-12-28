"""Generation 2 Harness: static pre-check + adversarial edge-case test synthesis.

Contract:
    def solve(task: dict, llm, sandbox) -> str

Strategy:
  1. First-shot synthesis with a deterministic AST pre-check (syntax, entry-point
     presence, mutable-default arguments) before any sandbox exec is spent.
  2. Public-test verification in the sandbox; on failure feed back stdout/stderr
     and iterate (bounded by calls/tokens/execs).
  3. Once public tests pass, have the LLM synthesize 5-8 standalone assert-based
     edge-case tests from the specification, execute them in the sandbox against
     the passing solution; on failure request a repair that must satisfy BOTH the
     public suite AND the adversarial suite before being accepted.
  4. Tiered budget guards (calls/tokens/execs) wrap every step; safe fallback to
     starter_code.
"""

import ast
import re

HARNESS_VERSION = "gen_2_adversarial_verify"


def _extract_code(text, entry=None):
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if not blocks:
        return text.strip()
    if entry:
        for b in blocks:
            if ("def " + entry) in b or ("class " + entry) in b:
                return b.strip()
    return max(blocks, key=len).strip()


def _call(llm, messages, max_tokens, temp=0.2):
    try:
        if llm.remaining_calls <= 0:
            return None
        rt = llm.remaining_tokens
        if rt <= 300:
            return None
        mt = min(max_tokens, max(300, rt - 150))
        return llm.generate(messages, temperature=temp, max_tokens=mt)
    except Exception:
        return None


def _run(sandbox, code, tests):
    try:
        if sandbox.remaining_execs <= 0:
            return None
        return sandbox.run_code(code, tests, timeout=3.0)
    except Exception:
        return None


def _fmt_failure(res):
    return (
        f"returncode={res.get('returncode')} timed_out={res.get('timed_out')} "
        f"error_type={res.get('error_type')}\n"
        f"STDOUT:\n{(res.get('stdout') or '')[-500:]}\n"
        f"STDERR:\n{(res.get('stderr') or '')[-1000:]}"
    )


def _static_check(code, entry):
    issues = []
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return ["SyntaxError: " + str(e)]
    if entry:
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.add(node.name)
            elif isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        names.add(t.id)
        if entry not in names:
            issues.append("Missing entry-point definition '" + entry + "'")
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for d in list(node.args.defaults) + [x for x in node.args.kw_defaults if x]:
                if isinstance(d, (ast.List, ast.Dict, ast.Set)):
                    issues.append("Mutable default argument in '" + node.name + "'")
    return issues


def _synthesize_adv_tests(llm, prompt, code):
    msg = [
        {"role": "system", "content": (
            "You are a rigorous test engineer. Given a spec and a reference implementation, "
            "write 5-8 standalone assert-based Python tests inside ONE ```python ... ``` block. "
            "Focus on edges the reference might get wrong: empty/degenerate input, single "
            "element, negative/zero, duplicates, ties, boundary sizes, large-input performance, "
            "mutable-default reuse, strict error handling. Include all needed imports. Assume "
            "the solution is defined at module level; DO NOT redefine it. Only stdlib. "
            "Output ONLY the test code block."
        )},
        {"role": "user", "content": (
            "SPECIFICATION:\n" + prompt +
            "\n\nREFERENCE IMPLEMENTATION:\n```python\n" + code + "\n```\n\n"
            "Output ONLY the additional test block."
        )},
    ]
    resp = _call(llm, msg, 1400, temp=0.3)
    return _extract_code(resp or "", entry=None) or ""


def solve(task: dict, llm, sandbox) -> str:
    entry = task.get("entry_point") or ""
    prompt = task.get("prompt") or ""
    tests = task.get("public_tests") or ""
    starter = task.get("starter_code") or ""

    sys_msg = (
        "You are an expert Python programmer. Write clean, self-contained Python code that "
        "satisfies the specification. Handle corner cases: empty/degenerate inputs, "
        "single elements, negative/zero, duplicates, ties, boundary sizes, large-input "
        "efficiency, mutable defaults, strict error handling. Use only the stdlib. Return "
        "ONLY a single ```python ... ``` block with the complete solution."
    )

    user_msg = prompt
    if starter:
        user_msg += "\n\nBuggy existing code to fix:\n```python\n" + starter + "\n```"
    if tests:
        user_msg += "\n\nPublic tests that must pass:\n```python\n" + tests + "\n```"

    messages = [
        {"role": "system", "content": sys_msg},
        {"role": "user", "content": user_msg},
    ]

    best_code = ""
    verified = False
    max_attempts = 4

    for _ in range(max_attempts):
        resp = _call(llm, messages, 2400)
        if resp is None:
            break
        code = _extract_code(resp, entry)
        if not code:
            continue

        # Static pre-check: catch syntax / missing entry / mutable defaults cheaply.
        issues = _static_check(code, entry)
        if issues and llm.remaining_calls >= 1 and llm.remaining_tokens >= 500:
            messages.append({"role": "assistant",
                             "content": "```python\n" + code + "\n```"})
            messages.append({
                "role": "user",
                "content": (
                    "Static analysis flagged issues in your code:\n- "
                    + "\n- ".join(issues) +
                    "\n\nFix them and return the FULL corrected code in a single "
                    "```python ... ``` block."
                ),
            })
            continue

        best_code = code

        if not tests:
            verified = True
            break
        res = _run(sandbox, code, tests)
        if res is None:
            break
        if res.get("passed"):
            verified = True
            break

        messages.append({"role": "assistant",
                         "content": "```python\n" + code + "\n```"})
        messages.append({
            "role": "user",
            "content": (
                "This code failed the public tests. Diagnose the bug and return the FULL "
                "corrected code in a single ```python ... ``` block. Do not include test "
                "code.\n\nFailure details:\n" + _fmt_failure(res)
            ),
        })

    # Adversarial edge-case test synthesis + verification (only after public pass).
    if verified and tests and best_code:
        if (llm.remaining_calls >= 2 and llm.remaining_tokens >= 2500
                and sandbox.remaining_execs >= 2):
            adv_tests = _synthesize_adv_tests(llm, prompt, best_code)
            if adv_tests:
                combined = tests + "\n\n# --- adversarial edge-case tests ---\n" + adv_tests
                res_adv = _run(sandbox, best_code, combined)
                if res_adv is not None and not res_adv.get("passed"):
                    # Need a repair that satisfies BOTH suites.
                    repair_msgs = [
                        {"role": "system", "content": (
                            "You are an expert Python debugger. Return ONLY a single "
                            "```python ... ``` block with the complete corrected solution."
                        )},
                        {"role": "user", "content": (
                            "The solution passes the public tests but fails additional "
                            "edge-case tests that probe corner cases from the spec. Fix "
                            "the solution so it satisfies BOTH the public tests AND the "
                            "edge-case tests.\n\nSPECIFICATION:\n" + prompt +
                            "\n\nCURRENT SOLUTION:\n```python\n" + best_code + "\n```\n\n"
                            "FAILURE DETAILS:\n" + _fmt_failure(res_adv)
                        )},
                    ]
                    resp_fix = _call(llm, repair_msgs, 2000, temp=0.15)
                    fixed = _extract_code(resp_fix or "", entry)
                    if fixed:
                        res_fix = _run(sandbox, fixed, combined)
                        if res_fix is not None and res_fix.get("passed"):
                            best_code = fixed
                        # else: keep original passing code (conservative)

    if not best_code:
        best_code = starter
    return best_code