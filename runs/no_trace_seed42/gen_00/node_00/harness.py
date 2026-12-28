"""
Generation 0 Baseline Harness (h0_naive.py).

Contract:
    def solve(task: dict, llm, sandbox) -> str

Available task fields:
    - task["task_id"]: str
    - task["category"]: str
    - task["prompt"]: str  (full problem specification and required signature)
    - task["entry_point"]: str  (required function or class name)
    - task["public_tests"]: str  (visible smoke tests runnable in sandbox)
    - task["starter_code"]: str  (optional existing/buggy code for debugging tasks)

Available interfaces:
    - llm.generate(messages, temperature=0.2, max_tokens=1800) -> str
      Properties: llm.remaining_calls, llm.remaining_tokens, llm.max_calls, llm.max_tokens
    - sandbox.run_code(code: str, test_code: str = "", timeout: float = 3.0) -> dict
      Returns: {"passed", "returncode", "stdout", "stderr", "timed_out", "elapsed_s", "error_type"}
      Properties: sandbox.remaining_execs, sandbox.execs_used
"""

import re

HARNESS_VERSION = "gen_0_naive"
HARNESS_NOTES = "Baseline single-shot code generation without sandbox execution or self-verification."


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


def solve(task: dict, llm, sandbox) -> str:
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
    response = llm.generate(messages, temperature=0.2, max_tokens=2600)
    return _extract_code(response)
