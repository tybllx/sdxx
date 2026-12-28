"""
Generation 3 Harness — verification-and-repair loop with strict budget guards.

Contract:
    def solve(task: dict, llm, sandbox) -> str

Available task fields:
    - task["task_id"], task["category"], task["prompt"], task["entry_point"]
    - task["public_tests"]: str  (visible smoke tests runnable in sandbox)
    - task["starter_code"]: str  (optional existing/buggy code)

Interfaces:
    - llm.generate(messages, temperature=0.2, max_tokens=1800) -> str
      Properties: llm.remaining_calls, llm.remaining_tokens, llm.max_calls, llm.max_tokens
    - sandbox.run_code(code, test_code="", timeout=3.0) -> dict
      Returns: {"passed", "returncode", "stdout", "stderr", "timed_out", "elapsed_s", "error_type"}
      Properties: sandbox.remaining_execs, sandbox.execs_used
"""

import re

HARNESS_VERSION = "gen_3_verify_repair"
HARNESS_NOTES = (
    "Generate -> verify against public tests in sandbox -> feed diagnostics back into "
    "repair loop, with strict budget guards on calls/tokens/execs."
)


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
    return code.strip()


def _shorten(s, limit: int = 1200) -> str:
    if not s:
        return ""
    s = str(s)
    return s if len(s) <= limit else s[:limit] + "\n...[truncated]"


def _attempt_generate(task, llm, prior_code: str = "", feedback: str = "", max_tokens: int = 2400) -> str:
    prompt = task.get("prompt", "")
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
                "You are an expert Python programmer. Return ONLY valid, self-contained Python code "
                "inside a single ```python ... ``` block. Make sure the required entry point name "
                "matches the specification exactly. Handle edge cases (empty inputs, ties, "
                "degenerate values) and keep large-input complexity reasonable."
            ),
        },
        {"role": "user", "content": prompt},
    ]
    resp = llm.generate(messages, temperature=0.2, max_tokens=max_tokens)
    return _sanitize_code(_extract_code(resp))


def solve(task: dict, llm, sandbox) -> str:
    public_tests = task.get("public_tests") or ""
    has_tests = bool(public_tests.strip())

    last_code = ""
    feedback = ""
    max_attempts = 4

    for _ in range(max_attempts):
        if llm.remaining_calls <= 0:
            break
        if llm.remaining_tokens < 300:
            break

        remaining = llm.remaining_tokens
        max_tokens = 2400 if remaining > 3000 else max(400, remaining - 400)

        code = _attempt_generate(
            task, llm, prior_code=last_code, feedback=feedback, max_tokens=max_tokens
        )
        if not code:
            feedback = "No valid Python code detected in the previous response. Return ONLY a ```python``` code block."
            continue

        last_code = code

        if not has_tests:
            return code
        if sandbox.remaining_execs <= 0:
            return code

        try:
            result = sandbox.run_code(code, test_code=public_tests, timeout=3.0)
        except Exception as exc:
            result = {"passed": False, "stderr": str(exc), "stdout": "", "error_type": "HarnessError"}

        if result.get("passed"):
            return code

        stderr = result.get("stderr") or ""
        stdout = result.get("stdout") or ""
        diag = stderr if stderr.strip() else stdout
        feedback = "Public tests failed. Error output:\n" + _shorten(diag, 1200)

        if llm.remaining_calls <= 0:
            break

    return last_code