"""Reference baselines evaluated under identical budget and sandbox conditions."""

from __future__ import annotations

import ast
import re
from typing import Any, Dict, List, Tuple


def _extract_code(text: str) -> str:
    if not text:
        return ""
    lines = text.splitlines()
    blocks = []
    in_block = False
    buf = []
    for ln in lines:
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


def _is_valid_syntax(code: str) -> bool:
    try:
        ast.parse(code)
        return bool(code.strip())
    except SyntaxError:
        return False


def solve_best_of_n(task: Dict[str, Any], llm, sandbox) -> str:
    """
    Equal-Budget Best-of-N baseline (N = llm.max_calls = 6).

    Samples independent solutions at temperature=0.6 without iterative repair,
    verifies each against `public_tests` in sandbox, and returns the first passing
    solution (or the longest syntactically valid candidate if none pass).
    """
    user_content = task["prompt"]
    if task.get("starter_code"):
        user_content += "\n\nExisting code to fix:\n```python\n" + task["starter_code"] + "\n```"

    messages = [
        {
            "role": "system",
            "content": (
                "You are an expert Python programmer. Return ONLY valid, self-contained Python code "
                "inside a ```python ... ``` block that satisfies the specification."
            ),
        },
        {"role": "user", "content": user_content},
    ]

    best_fallback = ""
    public_tests = task.get("public_tests", "")

    while llm.remaining_calls > 0 and llm.remaining_tokens > 400:
        resp = llm.generate(messages, temperature=0.6, max_tokens=2600)
        code = _extract_code(resp)
        if _is_valid_syntax(code) and len(code) > len(best_fallback):
            best_fallback = code
        if public_tests and sandbox.remaining_execs > 0:
            res = sandbox.run_code(code, public_tests, timeout=3.0)
            if res["passed"]:
                return code
        elif _is_valid_syntax(code):
            return code
    return best_fallback


def solve_fixed_reflexion(task: Dict[str, Any], llm, sandbox) -> str:
    """
    Human-crafted Fixed Reflexion / Iterative Repair baseline.

    Generates an initial solution, executes `public_tests`, and if failing,
    feeds the exact stderr/traceback back to the LLM to repair iteratively
    until passing `public_tests` or exhausting the 6-call budget.
    """
    user_content = task["prompt"]
    if task.get("starter_code"):
        user_content += "\n\nExisting code to fix:\n```python\n" + task["starter_code"] + "\n```"
    public_tests = task.get("public_tests", "")

    messages: List[Dict[str, str]] = [
        {
            "role": "system",
            "content": (
                "You are an expert Python programmer. Write clean, bug-free, self-contained Python code "
                "inside a ```python ... ``` block. When given test failure tracebacks, diagnose the root cause "
                "and output the complete corrected code."
            ),
        },
        {"role": "user", "content": user_content},
    ]

    best_code = ""
    while llm.remaining_calls > 0 and llm.remaining_tokens > 400:
        resp = llm.generate(messages, temperature=0.2, max_tokens=2600)
        code = _extract_code(resp)
        if code:
            best_code = code
        if not public_tests or sandbox.remaining_execs <= 0:
            return best_code
        res = sandbox.run_code(code, public_tests, timeout=3.0)
        if res["passed"]:
            return code

        err_msg = (res.get("stderr") or res.get("stdout") or "Unknown failure")[-1200:]
        messages.append({"role": "assistant", "content": f"```python\n{code}\n```"})
        messages.append(
            {
                "role": "user",
                "content": (
                    f"Your solution failed public tests with `{res.get('error_type')}`:\n"
                    f"```\n{err_msg}\n```\n"
                    "Analyze the root cause and provide the complete fixed Python code inside ```python ... ```."
                ),
            }
        )
        # Keep conversation window bounded to avoid token explosion
        if len(messages) > 7:
            messages = messages[:2] + messages[-4:]
    return best_code


def solve_thinking_zeroshot(task: Dict[str, Any], llm, sandbox) -> str:
    """
    Single-shot baseline identical to h0_naive.py, but with max_tokens=8192 so
    built-in reasoning_content + final code do not truncate under thinking=enabled.
    """
    user_content = task["prompt"]
    if task.get("starter_code"):
        user_content += "\n\nExisting code to fix:\n```python\n" + task["starter_code"] + "\n```"

    messages = [
        {
            "role": "system",
            "content": (
                "You are an expert Python programmer. Return ONLY valid, concise, self-contained Python code "
                "inside a ```python ... ``` block that satisfies the specification."
            ),
        },
        {"role": "user", "content": user_content},
    ]
    response = llm.generate(messages, temperature=0.2, max_tokens=8192)
    return _extract_code(response)

