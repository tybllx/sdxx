"""Build and gold-verify all 70 tasks of AlgoDebug-Bench across 4 disjoint splits."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(r"e:\sdxx")
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from data.generators.tasks_evo import get_evo_tasks
from data.generators.tasks_val import get_val_tasks
from data.generators.tasks_test_id import get_test_id_tasks
from data.generators.tasks_test_ood import get_test_ood_tasks
from evoharness.sandbox import SubprocessSandbox


def main() -> None:
    out_dir = ROOT / "data" / "tasks"
    out_dir.mkdir(parents=True, exist_ok=True)
    sandbox = SubprocessSandbox(tmp_root=str(ROOT / ".sandbox_tmp"))

    splits = {
        "evo": get_evo_tasks(),
        "val": get_val_tasks(),
        "test_id": get_test_id_tasks(),
        "test_ood": get_test_ood_tasks(),
    }

    total_tasks = 0
    failures = []

    for split_name, tasks in splits.items():
        path = out_dir / f"{split_name}.jsonl"
        lines = []
        print(f"=== Verifying split `{split_name}` ({len(tasks)} tasks) ===", flush=True)
        for t in tasks:
            total_tasks += 1
            tid = t["task_id"]
            gold = t["gold_solution"]
            pub = t["public_tests"]
            hid = t["hidden_tests"]
            full_tests = pub + "\n\n# --- HIDDEN ---\n" + hid

            # 1) Verify gold passes BOTH public and hidden tests
            res_gold = sandbox.execute(gold, full_tests, timeout=5.0)
            if not res_gold.passed:
                failures.append((tid, "GOLD_FAILED", res_gold.stderr[:400]))
                print(f"  [FAIL] {tid}: GOLD failed! {res_gold.error_type}: {res_gold.stderr[:200]}")
            else:
                # 2) For OOD debug tasks, verify buggy starter_code FAILS full tests!
                if t.get("starter_code"):
                    res_bug = sandbox.execute(t["starter_code"], full_tests, timeout=4.0)
                    if res_bug.passed:
                        failures.append((tid, "BUGGY_PASSED", "Starter code unexpectedly passed all tests!"))
                        print(f"  [FAIL] {tid}: Buggy starter_code unexpectedly PASSED!")
                    else:
                        print(f"  [OK]   {tid} ({t['category']}) - gold PASS, starter BUG confirmed ({res_bug.error_type})")
                else:
                    print(f"  [OK]   {tid} ({t['category']}) - gold PASS")

            t.setdefault("starter_code", "")
            lines.append(json.dumps(t, ensure_ascii=False))

        path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"\nTotal tasks built: {total_tasks} | Failures: {len(failures)}")
    if failures:
        for tid, kind, msg in failures:
            print(f"  FAILURE {tid} [{kind}]: {msg}")
        sys.exit(1)
    print("ALL 70 BENCHMARK TASKS VERIFIED SUCCESSFULLY!")


if __name__ == "__main__":
    main()
