"""Build and gold-verify all 30 tasks of AlgoDebug-Hard (test_hard.jsonl)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(r"e:\sdxx")
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from data.generators.hard.synth_part1 import get_hard_synth_part1
from data.generators.hard.synth_part2 import get_hard_synth_part2
from data.generators.hard.synth_part3 import get_hard_synth_part3
from data.generators.hard.debug_part1 import get_hard_debug_part1
from data.generators.hard.debug_part2 import get_hard_debug_part2
from data.generators.hard.debug_part3 import get_hard_debug_part3
from evoharness.sandbox import SubprocessSandbox


def main() -> None:
    out_path = ROOT / "data" / "tasks" / "test_hard.jsonl"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sandbox = SubprocessSandbox(tmp_root=str(ROOT / ".sandbox_tmp"))

    tasks = (
        get_hard_synth_part1()
        + get_hard_synth_part2()
        + get_hard_synth_part3()
        + get_hard_debug_part1()
        + get_hard_debug_part2()
        + get_hard_debug_part3()
    )

    assert len(tasks) == 30, f"Expected 30 tasks, got {len(tasks)}"
    seen_ids = set()
    failures = []
    lines = []

    print(f"=== Verifying AlgoDebug-Hard ({len(tasks)} tasks) ===", flush=True)
    for t in tasks:
        tid = t["task_id"]
        assert tid not in seen_ids, f"Duplicate task_id: {tid}"
        seen_ids.add(tid)
        full_tests = t["public_tests"] + "\n\n# --- HIDDEN ---\n" + t["hidden_tests"]

        rg = sandbox.execute(t["gold_solution"], full_tests, timeout=5.0)
        if not rg.passed:
            failures.append((tid, "GOLD_FAILED", f"{rg.error_type}: {rg.stderr[:300]}"))
            print(f"  [FAIL] {tid}: GOLD failed! {rg.error_type}: {rg.stderr[:180]}")
        else:
            if t.get("starter_code"):
                rb = sandbox.execute(t["starter_code"], full_tests, timeout=4.0)
                if rb.passed:
                    failures.append((tid, "STARTER_PASSED", "Buggy starter unexpectedly passed!"))
                    print(f"  [FAIL] {tid}: Buggy starter unexpectedly PASSED!")
                else:
                    print(f"  [OK]   {tid} ({t['category']}) - gold PASS, starter BUG ({rb.error_type})")
            else:
                print(f"  [OK]   {tid} ({t['category']}) - gold PASS")

        t.setdefault("starter_code", "")
        lines.append(json.dumps(t, ensure_ascii=False))

    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nTotal tasks built: {len(tasks)} | Failures: {len(failures)}")
    if failures:
        for tid, kind, msg in failures:
            print(f"  FAILURE {tid} [{kind}]: {msg}")
        sys.exit(1)
    print(f"ALL 30 ALGODEBUG-HARD TASKS VERIFIED -> {out_path}")


if __name__ == "__main__":
    main()
