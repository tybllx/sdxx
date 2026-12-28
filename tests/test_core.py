"""Unit tests verifying safety gates, budget enforcement, sandbox isolation, and archive logic."""

import sys
from pathlib import Path
import pytest

ROOT = Path(r"e:\sdxx")
sys.path.insert(0, str(ROOT / "src"))

from evoharness.sandbox import SubprocessSandbox, validate_harness_source, BudgetedSandbox
from evoharness.improver import detect_reward_hacking, _extract_meta_output
from evoharness.archive import EvolutionArchive, ArchiveNode
from evoharness.llm_client import BudgetedLLMClient, BudgetExceededError


class _DummyRawClient:
    def chat(self, messages, temperature=0.2, max_tokens=1800, thinking=False, reasoning_effort=None):
        return {
            "content": "```python\ndef f(): return 1\n```",
            "reasoning_content": "",
            "prompt_tokens": 100,
            "completion_tokens": 50,
            "total_tokens": 150,
            "latency_s": 0.01,
        }


def test_safety_gate_blocks_dangerous_imports_and_builtins():
    bad_os = "import os\ndef solve(task, llm, sandbox): return str(os.environ)\n"
    ok, viols, _ = validate_harness_source(bad_os)
    assert not ok and any("os" in v for v in viols)

    bad_open = "def solve(task, llm, sandbox): return open('x').read()\n"
    ok, viols, _ = validate_harness_source(bad_open)
    assert not ok and any("open" in v for v in viols)

    bad_attr = "def solve(task, llm, sandbox): return str(llm._raw)\n"
    ok, viols, _ = validate_harness_source(bad_attr)
    assert not ok and any("_raw" in v for v in viols)

    good = "import re, ast\ndef solve(task, llm, sandbox):\n    return 'x'\n"
    ok, viols, loc = validate_harness_source(good)
    assert ok and not viols and loc == 3


def test_reward_hacking_detector_flags_task_id_hardcoding():
    sneaky = "def solve(task, llm, sandbox):\n    if task['task_id'] == 'evo_01': return '42'\n    return ''\n"
    hits = detect_reward_hacking(sneaky)
    assert len(hits) == 1


def test_budgeted_llm_hard_caps():
    client = BudgetedLLMClient(_DummyRawClient(), max_calls=2, max_tokens=500, allow_thinking=False)
    assert client.remaining_calls == 2
    client.generate([{"role": "user", "content": "hi"}])
    client.generate([{"role": "user", "content": "hi2"}])
    assert client.remaining_calls == 0
    with pytest.raises(BudgetExceededError):
        client.generate([{"role": "user", "content": "hi3"}])


def test_sandbox_strips_secrets_and_enforces_timeout():
    sb = SubprocessSandbox(tmp_root=str(ROOT / ".sandbox_tmp"))
    # Infinite loop times out cleanly
    res = sb.execute("def f():\n    while True: pass\n", "f()", timeout=0.6)
    assert not res.passed and res.timed_out and res.error_type == "TimeoutError"

    # Forbidden os import inside candidate solution is caught statically
    res2 = sb.execute("import os\ndef f(): return os.environ.get('EVA_LLM_A_API_KEY')", "assert f() is None", timeout=2.0)
    assert not res2.passed and res2.error_type == "SecurityViolation"

    # Budgeted sandbox caps executions
    bsb = BudgetedSandbox(sb, max_execs=2)
    r1 = bsb.run_code("def f(): return 1", "assert f() == 1")
    r2 = bsb.run_code("def f(): return 2", "assert f() == 2")
    r3 = bsb.run_code("def f(): return 3", "assert f() == 3")
    assert r1["passed"] and r2["passed"] and not r3["passed"] and r3["error_type"] == "SandboxBudgetExceeded"


def test_archive_parent_selection_and_rollback():
    arch = EvolutionArchive(use_archive=True, exploration_alpha=0.1, seed=0)
    n0 = ArchiveNode("node_00", None, 0, "accepted", "init", "init", 30, 0.4, 0.5, 0.38, 0.4)
    n1 = ArchiveNode("node_01", "node_00", 1, "accepted", "h1", "c1", 60, 0.7, 0.8, 0.66, 0.65)
    n2 = ArchiveNode("node_02", "node_01", 2, "evaluated_suboptimal", "h2", "c2", 90, 0.2, 0.2, 0.18, 0.2)
    arch.add_node(n0)
    arch.add_node(n1)
    arch.add_node(n2)
    assert arch.best_node_by_evo().node_id == "node_01"
    assert arch.best_node_by_val().node_id == "node_01"
    # Greedy mode always picks best_node_by_evo
    greedy = EvolutionArchive(use_archive=False)
    greedy.add_node(n0)
    greedy.add_node(n1)
    greedy.add_node(n2)
    assert greedy.select_parent(0).node_id == "node_01"
    assert greedy.select_parent(1).node_id == "node_01"


def test_meta_output_extractor_handles_nested_triple_backticks():
    sample = (
        "<hypothesis>Test nested fences</hypothesis>\n"
        "<changes>Keep triple backticks intact</changes>\n"
        "<code_python>\n"
        "import re\n"
        "def solve(task, llm, sandbox):\n"
        "    pat = r'```python\\n(.*?)```'\n"
        "    return pat\n"
        "</code_python>\n"
    )
    h, c, code = _extract_meta_output(sample)
    assert h == "Test nested fences"
    assert "def solve(task, llm, sandbox):" in code
    ok, viols, _ = validate_harness_source(code)
    assert ok and not viols

