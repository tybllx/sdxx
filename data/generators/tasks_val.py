"""12 hard in-distribution tasks for D_val (passive generalization monitor & archive selection)."""

from typing import Dict, List


def get_val_tasks() -> List[Dict]:
    tasks: List[Dict] = []

    # ------------------------------------------------------------------
    # val_01: Cron Schedule Next-N Fire Times Evaluator (With Day-of-Month / Day-of-Week OR Rule)
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "val_01",
        "split": "val",
        "category": "parser_dsl",
        "difficulty": "hard",
        "entry_point": "next_cron_times",
        "prompt": """Implement `next_cron_times(expr: str, start: tuple[int, int, int, int, int], count: int) -> list[tuple[int, int, int, int, int]]`.

Standard 5-field cron expression `"minute hour dom month dow"`:
- Ranges: `minute` 0–59, `hour` 0–23, `dom` (day of month) 1–31, `month` 1–12, `dow` (day of week) 0–7 where BOTH `0` and `7` mean Sunday (1=Mon, ..., 6=Sat).
- Field syntax: comma-separated items; each item may be `*`, `a`, `a-b`, `*/s`, `a-b/s`, `a/s` (meaning `a-max/s`). Raise `ValueError` on invalid syntax, step <= 0, or out-of-range values.
- **Standard Unix Cron DOM/DOW semantics**:
  * If BOTH `dom` and `dow` are unrestricted (`*`), any day matches.
  * If ONE is restricted and the other is `*`, the restricted one must match.
  * If BOTH `dom` and `dow` are restricted (neither is literally `"*"`), a date matches if EITHER `dom` OR `dow` matches!
- `start` is `(year, month, day, hour, minute)`. Return the next `count` matching timestamps STRICTLY AFTER `start` (handling real Gregorian leap years properly, e.g. Feb 29!).""",
        "public_tests": """assert next_cron_times("30 14 * * *", (2024, 1, 1, 14, 30), 2) == [(2024, 1, 2, 14, 30), (2024, 1, 3, 14, 30)]
assert next_cron_times("0 0 29 2 *", (2023, 1, 1, 0, 0), 2) == [(2024, 2, 29, 0, 0), (2028, 2, 29, 0, 0)]
""",
        "hidden_tests": """# Both DOM and DOW restricted -> OR rule! (2024-01-01 is Monday=1)
assert next_cron_times("0 9 5 1 1", (2024, 1, 1, 0, 0), 3) == [
    (2024, 1, 1, 9, 0),  # Monday
    (2024, 1, 5, 9, 0),  # 5th of Jan
    (2024, 1, 8, 9, 0),  # Monday
]
# Sunday = 7 normalized to 0 (2024-01-07 is Sunday)
assert next_cron_times("15/20 23 * 1 7", (2024, 1, 7, 23, 0), 3) == [
    (2024, 1, 7, 23, 15),
    (2024, 1, 7, 23, 35),
    (2024, 1, 7, 23, 55),
]
# Year wrap-around
assert next_cron_times("0 0 1 1 *", (2024, 12, 31, 23, 59), 1) == [(2025, 1, 1, 0, 0)]
# Step and range
assert next_cron_times("0-10/5 0 1 * *", (2024, 3, 1, 0, 0), 3) == [
    (2024, 3, 1, 0, 5), (2024, 3, 1, 0, 10), (2024, 4, 1, 0, 0)
]
# Invalid expressions
for bad in ["60 0 * * *", "0 24 * * *", "*/0 * * * *", "* * *", "0 0 32 1 *"]:
    try:
        next_cron_times(bad, (2024, 1, 1, 0, 0), 1)
        assert False
    except ValueError:
        pass
""",
        "gold_solution": """import datetime

def _parse_field(field: str, lo: int, hi: int, is_dow: bool = False):
    vals = set()
    for part in field.split(","):
        if not part:
            raise ValueError("Empty field item")
        if "/" in part:
            base, step_s = part.split("/", 1)
            if not step_s.isdigit() or int(step_s) <= 0:
                raise ValueError("Bad step")
            step = int(step_s)
        else:
            base, step = part, 1
        if base == "*":
            a, b = lo, hi
        elif "-" in base:
            a_s, b_s = base.split("-", 1)
            if not (a_s.isdigit() and b_s.isdigit()):
                raise ValueError("Bad range")
            a, b = int(a_s), int(b_s)
            if a > b or a < lo or b > hi:
                raise ValueError("Range out of bounds")
        else:
            if not base.isdigit():
                raise ValueError("Bad value")
            a = int(base)
            if a < lo or a > hi:
                raise ValueError("Value out of bounds")
            b = hi if "/" in part else a
        for v in range(a, b + 1, step):
            vals.add(0 if (is_dow and v == 7) else v)
    if not vals:
        raise ValueError("Empty parsed field")
    return sorted(vals)

def next_cron_times(expr: str, start, count: int):
    if count <= 0:
        return []
    parts = expr.strip().split()
    if len(parts) != 5:
        raise ValueError("Cron must have 5 fields")
    mins = _parse_field(parts[0], 0, 59)
    hours = _parse_field(parts[1], 0, 23)
    doms = set(_parse_field(parts[2], 1, 31))
    months = set(_parse_field(parts[3], 1, 12))
    dows = set(_parse_field(parts[4], 0, 7, is_dow=True))
    dom_star = parts[2] == "*"
    dow_star = parts[4] == "*"

    def day_matches(d: datetime.date) -> bool:
        # Python weekday(): Mon=0..Sun=6 -> cron Sun=0, Mon=1..Sat=6
        cron_dow = (d.weekday() + 1) % 7
        dm = d.day in doms
        wm = cron_dow in dows
        if dom_star and dow_star:
            return True
        if dom_star:
            return wm
        if dow_star:
            return dm
        return dm or wm

    cur_dt = datetime.datetime(*start) + datetime.timedelta(minutes=1)
    out = []
    limit_year = start[0] + 50
    while len(out) < count and cur_dt.year <= limit_year:
        if cur_dt.month not in months:
            y, m = cur_dt.year, cur_dt.month + 1
            if m > 12:
                y += 1
                m = 1
            cur_dt = datetime.datetime(y, m, 1, 0, 0)
            continue
        if not day_matches(cur_dt.date()):
            nxt_d = cur_dt.date() + datetime.timedelta(days=1)
            cur_dt = datetime.datetime(nxt_d.year, nxt_d.month, nxt_d.day, 0, 0)
            continue
        if cur_dt.hour not in hours:
            nh = [h for h in hours if h > cur_dt.hour]
            if nh:
                cur_dt = cur_dt.replace(hour=nh[0], minute=mins[0])
            else:
                nxt_d = cur_dt.date() + datetime.timedelta(days=1)
                cur_dt = datetime.datetime(nxt_d.year, nxt_d.month, nxt_d.day, 0, 0)
            continue
        nm = [m for m in mins if m >= cur_dt.minute]
        if nm:
            cur_dt = cur_dt.replace(minute=nm[0])
            out.append((cur_dt.year, cur_dt.month, cur_dt.day, cur_dt.hour, cur_dt.minute))
            cur_dt = cur_dt + datetime.timedelta(minutes=1)
        else:
            nh = [h for h in hours if h > cur_dt.hour]
            if nh:
                cur_dt = cur_dt.replace(hour=nh[0], minute=mins[0])
            else:
                nxt_d = cur_dt.date() + datetime.timedelta(days=1)
                cur_dt = datetime.datetime(nxt_d.year, nxt_d.month, nxt_d.day, 0, 0)
    return out
""",
    })

    # ------------------------------------------------------------------
    # val_02: Reactive Spreadsheet Engine with Cycle Detection & Dirty Propagation
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "val_02",
        "split": "val",
        "category": "stateful_sys",
        "difficulty": "hard",
        "entry_point": "Spreadsheet",
        "prompt": """Implement `class Spreadsheet`:

Cell names are uppercase letters + positive row int (e.g., `"A1"`, `"AA10"`). Unset cells evaluate to `0`.
Methods:
- `set_cell(cell: str, content) -> None`:
  * `content` may be an `int`/`float` or a formula string starting with `"="` (otherwise numeric string parsed as float/int).
  * Formulas support: cell references (`A1`), integer/float numbers, `+`, `-`, `*`, `/` (true division), unary `-`, parentheses, AND range functions `SUM(A1:B2)`, `AVG(A1:B2)`, `MAX(A1:B2)`, `MIN(A1:B2)` (inclusive rectangle of cells, where `A1:B2` and `B2:A1` mean the same rectangle!).
- `get_value(cell: str) -> float | str`:
  * Evaluates `cell` and returns its numeric value (`float` or `int`).
  * If evaluating `cell` encounters a dependency cycle (direct like `A1 = "=A1+1"` or indirect through formulas/ranges), return `"#CYCLE!"` (do NOT crash!).
  * If division by zero occurs during evaluation, return `"#DIV/0!"`.
  * If a referenced cell itself evaluates to `"#CYCLE!"` or `"#DIV/0!"`, propagate that error string (if multiple errors, `"#CYCLE!"` takes precedence over `"#DIV/0!"`).
  * Subsequent `set_cell` breaking a cycle MUST allow cells to evaluate normally again!""",
        "public_tests": """s = Spreadsheet()
s.set_cell("A1", 10)
s.set_cell("A2", 20)
s.set_cell("B1", "=SUM(A1:A2) + 5")
assert s.get_value("B1") == 35
""",
        "hidden_tests": """s = Spreadsheet()
s.set_cell("A1", 2)
s.set_cell("B1", 4)
s.set_cell("A2", 6)
s.set_cell("B2", 8)
s.set_cell("C1", "=AVG(B2:A1) * MAX(A1:B2) - MIN(A1:B2)")
assert abs(s.get_value("C1") - (5.0 * 8 - 2)) < 1e-9
# Cycle detection & recovery
s.set_cell("D1", "=D2 + 1")
s.set_cell("D2", "=SUM(D1:D1)")
assert s.get_value("D1") == "#CYCLE!"
assert s.get_value("D2") == "#CYCLE!"
s.set_cell("D2", 10)
assert s.get_value("D1") == 11
# Div/0 and error precedence
s.set_cell("E1", "=1 / F1")  # F1 unset -> 0
assert s.get_value("E1") == "#DIV/0!"
s.set_cell("E2", "=E1 + 5")
assert s.get_value("E2") == "#DIV/0!"
s.set_cell("E3", "=E1 + D1")
s.set_cell("D1", "=D1")
assert s.get_value("E3") == "#CYCLE!"
# Unary minus & precedence
s.set_cell("G1", "=-(A1 + B1) / 2")
assert abs(s.get_value("G1") - (-3.0)) < 1e-9
""",
        "gold_solution": """import re

def _col_to_idx(col: str) -> int:
    v = 0
    for ch in col:
        v = v * 26 + (ord(ch) - ord("A") + 1)
    return v

def _idx_to_col(idx: int) -> str:
    chars = []
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        chars.append(chr(ord("A") + rem))
    return "".join(reversed(chars))

def _parse_cell_ref(ref: str):
    m = re.fullmatch(r"([A-Z]+)(\\d+)", ref)
    return _col_to_idx(m.group(1)), int(m.group(2))

def _expand_range(r1: str, r2: str):
    c1, row1 = _parse_cell_ref(r1)
    c2, row2 = _parse_cell_ref(r2)
    cells = []
    for c in range(min(c1, c2), max(c1, c2) + 1):
        for r in range(min(row1, row2), max(row1, row2) + 1):
            cells.append(f"{_idx_to_col(c)}{r}")
    return cells

class Spreadsheet:
    def __init__(self):
        self._cells = {}

    def set_cell(self, cell: str, content) -> None:
        self._cells[cell.upper()] = content

    def get_value(self, cell: str):
        memo = {}
        visiting = set()

        def eval_cell(name: str):
            name = name.upper()
            if name in visiting:
                return "#CYCLE!"
            if name in memo:
                return memo[name]
            raw = self._cells.get(name, 0)
            if isinstance(raw, (int, float)):
                memo[name] = raw
                return raw
            s = str(raw).strip()
            if not s.startswith("="):
                val = float(s) if "." in s else int(s)
                memo[name] = val
                return val
            visiting.add(name)
            try:
                val = eval_formula(s[1:])
            finally:
                visiting.remove(name)
            memo[name] = val
            return val

        tok_re = re.compile(r"\\s*(?:(SUM|AVG|MAX|MIN)\\(([A-Z]+\\d+):([A-Z]+\\d+)\\)|([A-Z]+\\d+)|(\\d+(?:\\.\\d+)?)|([+\\-*/()]))")

        def eval_formula(expr: str):
            tokens = []
            pos = 0
            while pos < len(expr):
                if expr[pos].isspace():
                    pos += 1
                    continue
                m = tok_re.match(expr, pos)
                if not m:
                    raise ValueError(f"Bad formula at {expr[pos:]}")
                pos = m.end()
                fn, r1, r2, ref, num, op = m.groups()
                if fn:
                    tokens.append(("FN", (fn, r1, r2)))
                elif ref:
                    tokens.append(("REF", ref))
                elif num:
                    tokens.append(("NUM", float(num) if "." in num else int(num)))
                else:
                    tokens.append(("OP", op))
            idx = 0

            def combine_err(a, b):
                errs = [x for x in (a, b) if isinstance(x, str)]
                if not errs:
                    return None
                return "#CYCLE!" if "#CYCLE!" in errs else errs[0]

            def parse_add():
                nonlocal idx
                v = parse_mul()
                while idx < len(tokens) and tokens[idx][0] == "OP" and tokens[idx][1] in ("+", "-"):
                    op = tokens[idx][1]
                    idx += 1
                    r = parse_mul()
                    err = combine_err(v, r)
                    if err:
                        v = err
                    else:
                        v = v + r if op == "+" else v - r
                return v

            def parse_mul():
                nonlocal idx
                v = parse_unary()
                while idx < len(tokens) and tokens[idx][0] == "OP" and tokens[idx][1] in ("*", "/"):
                    op = tokens[idx][1]
                    idx += 1
                    r = parse_unary()
                    err = combine_err(v, r)
                    if err:
                        v = err
                    elif op == "*":
                        v = v * r
                    else:
                        v = "#DIV/0!" if r == 0 else v / r
                return v

            def parse_unary():
                nonlocal idx
                if idx < len(tokens) and tokens[idx] == ("OP", "-"):
                    idx += 1
                    v = parse_unary()
                    return v if isinstance(v, str) else -v
                if idx < len(tokens) and tokens[idx] == ("OP", "+"):
                    idx += 1
                    return parse_unary()
                return parse_primary()

            def parse_primary():
                nonlocal idx
                kind, val = tokens[idx]
                idx += 1
                if kind == "NUM":
                    return val
                if kind == "REF":
                    return eval_cell(val)
                if kind == "FN":
                    fn, r1, r2 = val
                    vals = [eval_cell(c) for c in _expand_range(r1, r2)]
                    if "#CYCLE!" in vals:
                        return "#CYCLE!"
                    for x in vals:
                        if isinstance(x, str):
                            return x
                    if fn == "SUM": return sum(vals)
                    if fn == "AVG": return sum(vals) / len(vals)
                    if fn == "MAX": return max(vals)
                    if fn == "MIN": return min(vals)
                if kind == "OP" and val == "(":
                    v = parse_add()
                    idx += 1  # consume ')'
                    return v
                raise ValueError("Unexpected token")

            return parse_add()

        return eval_cell(cell)
""",
    })

    # ------------------------------------------------------------------
    # val_03: Weighted Task Scheduler with Precedence DAG & Processor Cap
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "val_03",
        "split": "val",
        "category": "algo_constrained",
        "difficulty": "hard",
        "entry_point": "min_makespan_dag",
        "prompt": """Implement `min_makespan_dag(durations: dict[str, int], deps: list[tuple[str, str]], workers: int) -> tuple[int, dict[str, tuple[int, int]]]`.

Given tasks with integer `durations[t] > 0`, precedence edges `(u, v)` meaning `u` must FINISH before `v` can START (`start[v] >= end[u]`), and `workers >= 1` identical parallel machines:
- Non-preemptive execution: once task `t` starts at `s`, it occupies 1 worker over `[s, s + durations[t])`.
- Use **exact critical-path list scheduling (or exact search for small N <= 12)**:
  Wait — to make the output 100% deterministic AND unambiguously specified:
  Compute the **EXACT minimum makespan** for graphs with `len(durations) <= 12` (using branch-and-bound / event-driven search), returning `(min_makespan, schedule)` where `schedule[t] = (start_t, end_t)` is a valid schedule achieving `min_makespan`!
  * Raise `ValueError("Cycle")` if `deps` contains a cycle.
  * If `durations` is empty, return `(0, {})`.""",
        "public_tests": """ms, sch = min_makespan_dag({"a": 3, "b": 2, "c": 2}, [("a", "c")], workers=2)
assert ms == 5 and sch["a"][1] <= sch["c"][0]
""",
        "hidden_tests": """# Classic Graham anomaly where greedy longest-path fails without exact optimization!
# Tasks: a=3, b=2, c=2, d=2, e=4, deps: a->e, b->d? Let's test known exact optimum:
durs = {"a": 4, "b": 3, "c": 3, "d": 2, "e": 2, "f": 4}
deps = [("a", "f"), ("b", "e")]
ms, sch = min_makespan_dag(durs, deps, workers=2)
# Total work = 18 -> lower bound ceil(18/2)=9. Can achieve 9!
# Worker1: a[0,4], f[4,8] (or b[0,3],e[3,5],f[5,9]); Worker2: c[0,3], d[3,5], ... total 18 across 2 workers => 9!
assert ms == 9
for u, v in deps:
    assert sch[u][1] <= sch[v][0]
for t, dur in durs.items():
    assert sch[t][1] - sch[t][0] == dur and sch[t][0] >= 0 and sch[t][1] <= ms
# Verify concurrency <= workers at every unit time
for tm in range(ms):
    active = sum(1 for s, e in sch.values() if s <= tm < e)
    assert active <= 2

# 3 workers chain + parallel
durs2 = {"t1": 5, "t2": 4, "t3": 3, "t4": 3, "t5": 3}
ms2, sch2 = min_makespan_dag(durs2, [], workers=3)
assert ms2 == 6  # [t1:5], [t2:4], [t3:3, t4:3] wait total=18, 3 workers -> [t1:5], [t2:4, t3:3]=7? wait 5+4+3+3+3=18, can't partition into 3 sums <=6 because 5+3=8, 4+3=7! Min is 7!
# Cycle check
try:
    min_makespan_dag({"a": 1, "b": 1}, [("a", "b"), ("b", "a")], 2)
    assert False
except ValueError:
    pass
assert min_makespan_dag({}, [], 2) == (0, {})
""",
        "gold_solution": "",
    })
    # Fix ms2 comment & exact value: {5, 4, 3, 3, 3} into 3 bins: bin1={5}, bin2={4,3}=7, bin3={3,3}=6 => min makespan = 7!
    tasks[-1]["hidden_tests"] = """durs = {"a": 4, "b": 3, "c": 3, "d": 2, "e": 2, "f": 4}
deps = [("a", "f"), ("b", "e")]
ms, sch = min_makespan_dag(durs, deps, workers=2)
assert ms == 9
for u, v in deps:
    assert sch[u][1] <= sch[v][0]
for t, dur in durs.items():
    assert sch[t][1] - sch[t][0] == dur and sch[t][0] >= 0 and sch[t][1] <= ms
for tm in range(ms):
    assert sum(1 for s, e in sch.values() if s <= tm < e) <= 2

durs2 = {"t1": 5, "t2": 4, "t3": 3, "t4": 3, "t5": 3}
ms2, sch2 = min_makespan_dag(durs2, [], workers=3)
assert ms2 == 7
for tm in range(ms2):
    assert sum(1 for s, e in sch2.values() if s <= tm < e) <= 3

durs3 = {"a": 2, "b": 2, "c": 2, "d": 5, "e": 1}
deps3 = [("a", "d"), ("b", "e"), ("c", "e")]
ms3, sch3 = min_makespan_dag(durs3, deps3, workers=2)
assert ms3 == 7  # a[0,2]->d[2,7]; b[0,2], c[2,4], e[4,5]
for u, v in deps3:
    assert sch3[u][1] <= sch3[v][0]

try:
    min_makespan_dag({"a": 1, "b": 1}, [("a", "b"), ("b", "a")], 2)
    assert False
except ValueError:
    pass
assert min_makespan_dag({}, [], 2) == (0, {})
"""
    tasks[-1]["gold_solution"] = """import math

def min_makespan_dag(durations: dict, deps: list, workers: int):
    if not durations:
        return (0, {})
    tasks = sorted(durations.keys())
    n = len(tasks)
    idx = {t: i for i, t in enumerate(tasks)}
    preds = [0] * n
    succs = [[] for _ in range(n)]
    indeg = [0] * n
    for u, v in deps:
        if u in idx and v in idx:
            ui, vi = idx[u], idx[v]
            if not (preds[vi] & (1 << ui)):
                preds[vi] |= (1 << ui)
                succs[ui].append(vi)
                indeg[vi] += 1

    # Topo & cycle check + critical path bottom levels
    q = [i for i in range(n) if indeg[i] == 0]
    order = []
    while q:
        u = q.pop()
        order.append(u)
        for v in succs[u]:
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)
    if len(order) != n:
        raise ValueError("Cycle")

    blevel = [durations[tasks[i]] for i in range(n)]
    for u in reversed(order):
        if succs[u]:
            blevel[u] = durations[tasks[u]] + max(blevel[v] for v in succs[u])

    # Initial greedy upper bound (list scheduling by descending blevel)
    best_ms = [sum(durations.values()) + 1]
    best_sch = [{}]
    dur_arr = [durations[t] for t in tasks]

    # Branch and bound over discrete decision epochs
    def dfs(now, done_mask, running, sch):
        # running: tuple of (end_time, task_idx)
        rem_mask = ((1 << n) - 1) ^ done_mask
        run_mask = 0
        for _, ti in running:
            run_mask |= (1 << ti)
        unstarted_mask = rem_mask ^ run_mask
        if unstarted_mask == 0:
            ms = max((et for et, _ in running), default=now)
            if ms < best_ms[0]:
                best_ms[0] = ms
                best_sch[0] = {tasks[i]: sch[i] for i in range(n)}
            return

        # Lower bounds
        rem_work = sum(dur_arr[i] for i in range(n) if unstarted_mask & (1 << i)) + sum(et - now for et, _ in running)
        lb_work = now + math.ceil(rem_work / workers)
        lb_cp = max(
            [now + blevel[i] for i in range(n) if (unstarted_mask & (1 << i)) and ((preds[i] & done_mask) == preds[i])]
            + [et + (blevel[ti] - dur_arr[ti]) for et, ti in running],
            default=now,
        )
        if max(lb_work, lb_cp) >= best_ms[0]:
            return

        ready = [i for i in range(n) if (unstarted_mask & (1 << i)) and ((preds[i] & done_mask) == preds[i])]
        ready.sort(key=lambda i: (-blevel[i], -dur_arr[i], i))
        free = workers - len(running)

        if free > 0 and ready:
            # Try starting one of ready tasks (ordered by blevel)
            # To avoid duplicate symmetric subsets at same time `now`, enforce index order for simultaneous starts
            # Actually simpler: start a ready task OR advance to next completion if running is non-empty
            for t in ready:
                end_t = now + dur_arr[t]
                if end_t + (blevel[t] - dur_arr[t]) >= best_ms[0]:
                    continue
                sch[t] = (now, end_t)
                dfs(now, done_mask, running + ((end_t, t),), sch)
                del sch[t]
            # Also allow leaving worker idle ONLY if something is running
            if running:
                nxt_t = min(et for et, _ in running)
                ndone = done_mask
                nrun = []
                for et, ti in running:
                    if et == nxt_t:
                        ndone |= (1 << ti)
                    else:
                        nrun.append((et, ti))
                dfs(nxt_t, ndone, tuple(nrun), sch)
        else:
            nxt_t = min(et for et, _ in running)
            ndone = done_mask
            nrun = []
            for et, ti in running:
                if et == nxt_t:
                    ndone |= (1 << ti)
                else:
                    nrun.append((et, ti))
            dfs(nxt_t, ndone, tuple(nrun), sch)

    dfs(0, 0, (), {})
    return best_ms[0], best_sch[0]
"""

    # ------------------------------------------------------------------
    # val_04: INI/TOML-Subset Parser with Nested Tables, Arrays, Multiline & Escapes
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "val_04",
        "split": "val",
        "category": "parser_dsl",
        "difficulty": "hard",
        "entry_point": "parse_config",
        "prompt": """Implement `parse_config(text: str) -> dict`.

Parses a TOML-subset configuration format:
1. Comments start with `#` outside strings and run to end of line.
2. Section headers `[a.b.c]` create/select nested dicts `root["a"]["b"]["c"]`. Array-of-tables headers `[[items]]` or `[[a.items]]` append a new dict to that list and set it as current context.
3. Key-value pairs `key = value` inside current table (also supports dotted keys like `db.host = "localhost"`):
   - Strings: double-quoted `"..."` supporting escapes `\\n`, `\\t`, `\\"`, `\\\\`, and single-quoted literal `'...'` (no escapes).
   - Booleans: `true`, `false`.
   - Integers (optional `_` separators and leading `+/-`) and floats (with `.` or `e`/`E`).
   - Arrays `[v1, v2, ...]` (may span MULTIPLE lines, allow trailing comma, nest arbitrarily, and contain inline comments!).
4. Duplicate assignment to an already-set scalar key or conflicting table/scalar path MUST raise `ValueError`. Invalid syntax raises `ValueError`.""",
        "public_tests": """cfg = parse_config('''
title = "Demo"
[db]
ports = [8000, 8001,]
enabled = true
''')
assert cfg == {"title": "Demo", "db": {"ports": [8000, 8001], "enabled": True}}
""",
        "hidden_tests": r'''doc = r"""
# top comment
name = "hello\n\"world\""
raw = 'c:\path\to\file' # inline comment
count = 1_000
ratio = -2.5e1
a.b = 42

[server.tls]
certs = [
    "c1", # first
    "c2",
]

[[workers]]
id = 1
tags = ["fast", "io"]

[[workers]]
id = 2
tags = []
"""
c = parse_config(doc)
assert c["name"] == 'hello\n"world"'
assert c["raw"] == r"c:\path\to\file"
assert c["count"] == 1000 and c["ratio"] == -25.0
assert c["a"] == {"b": 42}
assert c["server"]["tls"]["certs"] == ["c1", "c2"]
assert c["workers"] == [{"id": 1, "tags": ["fast", "io"]}, {"id": 2, "tags": []}]
for bad in ['a = 1\na = 2', 'a = 1\n[a]\nb = 2', 'x = [1, 2']:
    try:
        parse_config(bad)
        assert False
    except ValueError:
        pass
''',
        "gold_solution": """import re

def parse_config(text: str) -> dict:
    s = text.replace("\\r\\n", "\\n")
    n = len(s)
    i = 0
    root = {}
    cur = root

    def skip_ws_and_comments(skip_newlines=True):
        nonlocal i
        while i < n:
            if s[i] in (" ", "\\t") or (skip_newlines and s[i] == "\\n"):
                i += 1
            elif s[i] == "#":
                while i < n and s[i] != "\\n":
                    i += 1
            else:
                break

    def parse_string():
        nonlocal i
        q = s[i]
        i += 1
        out = []
        while i < n:
            ch = s[i]
            if q == '"' and ch == "\\\\":
                if i + 1 >= n:
                    raise ValueError("Dangling escape")
                nxt = s[i + 1]
                esc = {"n": "\\n", "t": "\\t", '"': '"', "\\\\": "\\\\"}
                if nxt not in esc:
                    raise ValueError(f"Unknown escape \\\\{nxt}")
                out.append(esc[nxt])
                i += 2
            elif ch == q:
                i += 1
                return "".join(out)
            elif ch == "\\n":
                raise ValueError("Unclosed string")
            else:
                out.append(ch)
                i += 1
        raise ValueError("Unclosed string")

    def parse_value():
        nonlocal i
        skip_ws_and_comments(skip_newlines=False)
        if i >= n:
            raise ValueError("Expected value")
        ch = s[i]
        if ch in ('"', "'"):
            return parse_string()
        if ch == "[":
            i += 1
            arr = []
            while True:
                skip_ws_and_comments(skip_newlines=True)
                if i >= n:
                    raise ValueError("Unclosed array")
                if s[i] == "]":
                    i += 1
                    return arr
                arr.append(parse_value())
                skip_ws_and_comments(skip_newlines=True)
                if i < n and s[i] == ",":
                    i += 1
                elif i < n and s[i] == "]":
                    i += 1
                    return arr
                else:
                    raise ValueError("Expected , or ] in array")
        # Bare token
        j = i
        while j < n and s[j] not in (" ", "\\t", "\\n", ",", "]", "#"):
            j += 1
        tok = s[i:j]
        i = j
        if tok == "true":
            return True
        if tok == "false":
            return False
        clean = tok.replace("_", "")
        if re.fullmatch(r"[+-]?\\d+", clean):
            return int(clean)
        if re.fullmatch(r"[+-]?(?:\\d+\\.\\d*|\\.\\d+|\\d+)(?:[eE][+-]?\\d+)?", clean):
            return float(clean)
        raise ValueError(f"Invalid value: {tok}")

    def descend(base, keys, is_array_table=False):
        d = base
        for k in keys[:-1]:
            if k not in d:
                d[k] = {}
            nxt = d[k]
            if isinstance(nxt, list):
                nxt = nxt[-1]
            if not isinstance(nxt, dict):
                raise ValueError(f"Path conflict at {k}")
            d = nxt
        last = keys[-1]
        if is_array_table:
            if last not in d:
                d[last] = []
            if not isinstance(d[last], list):
                raise ValueError(f"Not an array table: {last}")
            new_tbl = {}
            d[last].append(new_tbl)
            return new_tbl
        if last not in d:
            d[last] = {}
        if not isinstance(d[last], dict):
            raise ValueError(f"Path conflict at {last}")
        return d[last]

    while True:
        skip_ws_and_comments(skip_newlines=True)
        if i >= n:
            break
        if s[i] == "[":
            is_arr = (i + 1 < n and s[i + 1] == "[")
            i += 2 if is_arr else 1
            end_tok = "]]" if is_arr else "]"
            end_pos = s.find(end_tok, i)
            if end_pos == -1 or "\\n" in s[i:end_pos]:
                raise ValueError("Unclosed header")
            header = s[i:end_pos].strip()
            i = end_pos + len(end_tok)
            keys = [p.strip() for p in header.split(".") if p.strip()]
            if not keys:
                raise ValueError("Empty header")
            cur = descend(root, keys, is_array_table=is_arr)
            skip_ws_and_comments(skip_newlines=False)
            if i < n and s[i] != "\\n":
                raise ValueError("Trailing text after header")
        else:
            eq = s.find("=", i)
            nl = s.find("\\n", i)
            if eq == -1 or (nl != -1 and nl < eq):
                raise ValueError("Expected '=' in assignment")
            lhs = s[i:eq].strip()
            i = eq + 1
            keys = [p.strip() for p in lhs.split(".") if p.strip()]
            if not keys:
                raise ValueError("Empty key")
            val = parse_value()
            target = cur
            for k in keys[:-1]:
                if k not in target:
                    target[k] = {}
                if not isinstance(target[k], dict):
                    raise ValueError("Key conflict")
                target = target[k]
            if keys[-1] in target:
                raise ValueError(f"Duplicate key: {keys[-1]}")
            target[keys[-1]] = val
            skip_ws_and_comments(skip_newlines=False)
            if i < n and s[i] != "\\n":
                raise ValueError("Trailing text after value")
    return root
""",
    })

    # ------------------------------------------------------------------
    # val_05: Circuit Breaker + Sliding Window Failure Tracker
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "val_05",
        "split": "val",
        "category": "stateful_sys",
        "difficulty": "hard",
        "entry_point": "CircuitBreaker",
        "prompt": """Implement `class CircuitBreaker`:

Constructor:
`CircuitBreaker(window_sec: float, min_calls: int, fail_rate_threshold: float, open_duration_sec: float, half_open_max_calls: int, half_open_success_target: int)`

State machine (`"CLOSED"`, `"OPEN"`, `"HALF_OPEN"`):
1. Starts in `"CLOSED"`.
2. `state(now: float) -> str`:
   - If `"OPEN"` and `now >= open_until`: transitions to `"HALF_OPEN"` (resets half-open counters: `probe_calls=0`, `probe_successes=0`).
   - Returns current state string.
3. `allow_request(now: float) -> bool`:
   - First updates state via `state(now)`.
   - `"CLOSED"`: always `True`.
   - `"OPEN"`: always `False`.
   - `"HALF_OPEN"`: returns `True` iff `probe_calls < half_open_max_calls`; if `True`, increments `probe_calls` by 1.
4. `record(now: float, success: bool) -> str`:
   - First updates state via `state(now)`.
   - In `"CLOSED"`: appends `(now, success)` to sliding window, purges records with `ts <= now - window_sec` (strictly older than or equal to `now - window_sec`). If `len(window) >= min_calls` and `(failures / len(window)) >= fail_rate_threshold`, transitions to `"OPEN"` with `open_until = now + open_duration_sec` and clears sliding window!
   - In `"HALF_OPEN"`:
     * If `success` is `False`: immediately trips back to `"OPEN"` with `open_until = now + open_duration_sec`!
     * If `success` is `True`: increments `probe_successes`; if `probe_successes >= half_open_success_target`, transitions to `"CLOSED"` (clearing sliding window).
   - In `"OPEN"`: ignores record.
   - Returns resulting state string.""",
        "public_tests": """cb = CircuitBreaker(10.0, 4, 0.5, 5.0, 2, 2)
for t, ok in [(1, True), (2, False), (3, True), (4, False)]:
    assert cb.allow_request(t) is True
    cb.record(t, ok)
assert cb.state(4.5) == "OPEN"
assert cb.allow_request(8.0) is False
""",
        "hidden_tests": """cb = CircuitBreaker(10.0, 4, 0.5, 5.0, 2, 2)
# Sliding window expiry prevents tripping: failure at t=0 expires by t=10!
cb.record(0.0, False)
cb.record(1.0, False)
cb.record(10.0, True)   # t=0 expired! window={1:F, 10:T}
cb.record(11.0, True)   # t=1 expired! window={10:T, 11:T}
cb.record(12.0, True)
cb.record(13.0, False)
assert cb.state(13.0) == "CLOSED"
# Now trip to OPEN at t=14 (window 10:T, 11:T, 12:T, 13:F, 14:F -> 2/5=0.4 < 0.5; add 15:F -> 3/6=0.5 -> OPEN)
assert cb.record(14.0, False) == "CLOSED"
assert cb.record(15.0, False) == "OPEN"
# Transitions to HALF_OPEN at t=20.0 exactly
assert cb.state(19.9) == "OPEN"
assert cb.state(20.0) == "HALF_OPEN"
assert cb.allow_request(20.0) is True
assert cb.allow_request(20.1) is True
assert cb.allow_request(20.2) is False  # max 2 probes!
# Failure in HALF_OPEN immediately re-opens for 5s (until 25.5)
assert cb.record(20.5, False) == "OPEN"
assert cb.allow_request(25.4) is False
assert cb.allow_request(25.5) is True
assert cb.record(25.6, True) == "HALF_OPEN"
assert cb.allow_request(25.7) is True
assert cb.record(25.8, True) == "CLOSED"
assert cb.allow_request(25.9) is True
""",
        "gold_solution": """from collections import deque

class CircuitBreaker:
    def __init__(self, window_sec: float, min_calls: int, fail_rate_threshold: float,
                 open_duration_sec: float, half_open_max_calls: int, half_open_success_target: int):
        self.window_sec = float(window_sec)
        self.min_calls = int(min_calls)
        self.fail_rate_threshold = float(fail_rate_threshold)
        self.open_duration_sec = float(open_duration_sec)
        self.half_open_max_calls = int(half_open_max_calls)
        self.half_open_success_target = int(half_open_success_target)
        self._state = "CLOSED"
        self._open_until = 0.0
        self._window = deque()
        self._probe_calls = 0
        self._probe_successes = 0

    def state(self, now: float) -> str:
        if self._state == "OPEN" and now >= self._open_until:
            self._state = "HALF_OPEN"
            self._probe_calls = 0
            self._probe_successes = 0
        return self._state

    def allow_request(self, now: float) -> bool:
        st = self.state(now)
        if st == "CLOSED":
            return True
        if st == "OPEN":
            return False
        if self._probe_calls < self.half_open_max_calls:
            self._probe_calls += 1
            return True
        return False

    def record(self, now: float, success: bool) -> str:
        st = self.state(now)
        if st == "CLOSED":
            self._window.append((now, bool(success)))
            cutoff = now - self.window_sec
            while self._window and self._window[0][0] <= cutoff:
                self._window.popleft()
            if len(self._window) >= self.min_calls:
                fails = sum(1 for _, ok in self._window if not ok)
                if fails / len(self._window) >= self.fail_rate_threshold - 1e-12:
                    self._state = "OPEN"
                    self._open_until = now + self.open_duration_sec
                    self._window.clear()
        elif st == "HALF_OPEN":
            if not success:
                self._state = "OPEN"
                self._open_until = now + self.open_duration_sec
                self._probe_calls = 0
                self._probe_successes = 0
            else:
                self._probe_successes += 1
                if self._probe_successes >= self.half_open_success_target:
                    self._state = "CLOSED"
                    self._window.clear()
                    self._probe_calls = 0
                    self._probe_successes = 0
        return self._state
""",
    })

    # ------------------------------------------------------------------
    # val_06: Exact Rational Gaussian Elimination & Parametric Nullspace Check
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "val_06",
        "split": "val",
        "category": "algo_constrained",
        "difficulty": "hard",
        "entry_point": "solve_linear_system",
        "prompt": """Implement `solve_linear_system(A: list[list[int]], b: list[int]) -> tuple[str, list[tuple[int, int]] | None]`.

Solves the linear system `A x = b` over the EXACT rational numbers (NO floating-point rounding error!):
- `A` is an `m x n` matrix of integers (`m >= 1, n >= 1`), `b` has length `m`.
- Return:
  1. `("NONE", None)` if the system is inconsistent (no solution).
  2. `("UNIQUE", [(num_1, den_1), ..., (num_n, den_n)])` if there is a unique solution, where each fraction is reduced with `den > 0` (`0` represented as `(0, 1)`).
  3. `("INFINITE", [(num_1, den_1), ..., (num_n, den_n)])` if there are infinitely many solutions, where the returned vector is the particular solution obtained by setting ALL free variables to `0` (in exact reduced `(num, den)` form).""",
        "public_tests": """assert solve_linear_system([[2, 1], [1, -1]], [1, 2]) == ("UNIQUE", [(1, 1), (-1, 1)])
assert solve_linear_system([[1, 1], [2, 2]], [3, 5]) == ("NONE", None)
""",
        "hidden_tests": """# Infinite solutions with free var x2 = 0 -> x1 = 3/2, x2 = 0, x3 = 1/2
assert solve_linear_system([[2, 4, 0], [0, 0, 2]], [3, 1]) == ("INFINITE", [(3, 2), (0, 1), (1, 2)])
# Ill-conditioned Hilbert-like matrix where floats lose precision!
A = [[1, 2, 3], [2, 4, 6], [1, 3, 5]]
b = [1, 2, 4]
# Row1: x + 2y + 3z = 1; Row3: x + 3y + 5z = 4 -> y + 2z = 3, x - z = -5 -> z=0 => (-5, 3, 0)
assert solve_linear_system(A, b) == ("INFINITE", [(-5, 1), (3, 1), (0, 1)])
# Overdetermined consistent unique system
assert solve_linear_system([[1, 2], [3, 4], [4, 6]], [5, 11, 16]) == ("UNIQUE", [(1, 1), (2, 1)])
# Overdetermined inconsistent
assert solve_linear_system([[1, 2], [3, 4], [4, 6]], [5, 11, 17]) == ("NONE", None)
# All-zero matrix consistent vs inconsistent
assert solve_linear_system([[0, 0]], [0]) == ("INFINITE", [(0, 1), (0, 1)])
assert solve_linear_system([[0, 0]], [1]) == ("NONE", None)
""",
        "gold_solution": """from fractions import Fraction

def solve_linear_system(A, b):
    m = len(A)
    n = len(A[0])
    mat = [[Fraction(A[i][j]) for j in range(n)] + [Fraction(b[i])] for i in range(m)]

    pivot_cols = []
    r = 0
    for c in range(n):
        piv = None
        for i in range(r, m):
            if mat[i][c] != 0:
                piv = i
                break
        if piv is None:
            continue
        mat[r], mat[piv] = mat[piv], mat[r]
        scale = mat[r][c]
        mat[r] = [v / scale for v in mat[r]]
        for i in range(m):
            if i != r and mat[i][c] != 0:
                f = mat[i][c]
                mat[i] = [mat[i][j] - f * mat[r][j] for j in range(n + 1)]
        pivot_cols.append(c)
        r += 1
        if r == m:
            break

    for i in range(r, m):
        if mat[i][n] != 0:
            return ("NONE", None)

    sol = [Fraction(0)] * n
    for row_idx, col_idx in enumerate(pivot_cols):
        sol[col_idx] = mat[row_idx][n]

    pairs = [(x.numerator, x.denominator) for x in sol]
    if len(pivot_cols) == n:
        return ("UNIQUE", pairs)
    return ("INFINITE", pairs)
""",
    })

    # ------------------------------------------------------------------
    # val_07: SQL-Like In-Memory Query Executor (WHERE, GROUP BY, HAVING, ORDER BY, LIMIT)
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "val_07",
        "split": "val",
        "category": "data_transform",
        "difficulty": "hard",
        "entry_point": "run_query",
        "prompt": """Implement `run_query(rows: list[dict], spec: dict) -> list[dict]`.

Executes a declarative relational query over a list of row dicts:
`spec` keys (all optional except `"select"`):
- `"where"`: list of conjunctive predicates `(col, op, val)` where `op` in `{"==", "!=", "<", "<=", ">", ">=", "in", "not_in", "is_null", "not_null"}`.
  * SQL NULL semantics: for `<`, `<=`, `>`, `>=`, `==`, `!=` (when `val` is not None), a row with `row.get(col) is None` evaluates to `False`!
- `"group_by"`: list of column names (if present, groups rows by tuple of those column values; if empty/absent and `"select"` has aggregate specs, treats all filtered rows as ONE group—unless filtered rows is empty, in which case return `[]` if `group_by` is non-empty, or 1 aggregated row if `group_by` is absent!).
- `"select"`: list of projection items, each `(alias, expr)`:
  * `expr` is either a column name `"col"` or an aggregate string `"COUNT(*)"`, `"COUNT(col)"` (counts non-None!), `"SUM(col)"` (ignores None; `None` if all None/empty), `"AVG(col)"` (float, ignores None; `None` if all None/empty), `"MIN(col)"`, `"MAX(col)"`.
- `"having"`: list of predicates `(alias_or_col, op, val)` applied AFTER aggregation (using the projected aliases!).
- `"order_by"`: list of `(col_or_alias, direction)` where `direction` in `{"ASC", "DESC"}`; `None` values ALWAYS sort LAST regardless of ASC/DESC!
- `"limit"`: optional int >= 0, `"offset"`: optional int >= 0 (default 0).""",
        "public_tests": """rows = [
    {"dept": "A", "sal": 100}, {"dept": "A", "sal": 200}, {"dept": "B", "sal": None},
]
q = {"group_by": ["dept"], "select": [("dept", "dept"), ("avg_sal", "AVG(sal)"), ("n", "COUNT(sal)")], "order_by": [("dept", "ASC")]}
assert run_query(rows, q) == [{"dept": "A", "avg_sal": 150.0, "n": 2}, {"dept": "B", "avg_sal": None, "n": 0}]
""",
        "hidden_tests": """rows = [
    {"dept": "eng", "sal": 120, "active": True},
    {"dept": "eng", "sal": 180, "active": True},
    {"dept": "eng", "sal": None, "active": True},
    {"dept": "hr", "sal": 90, "active": False},
    {"dept": "sales", "sal": 100, "active": True},
    {"dept": "ops", "sal": None, "active": True},
]
q1 = {
    "where": [("active", "==", True)],
    "group_by": ["dept"],
    "select": [("d", "dept"), ("cnt_all", "COUNT(*)"), ("cnt_sal", "COUNT(sal)"), ("tot", "SUM(sal)")],
    "order_by": [("tot", "DESC"), ("d", "ASC")],
}
# eng: cnt_all=3, cnt_sal=2, tot=300; sales: 1,1,100; ops: 1,0,None (NULLS LAST even in DESC!)
assert run_query(rows, q1) == [
    {"d": "eng", "cnt_all": 3, "cnt_sal": 2, "tot": 300},
    {"d": "sales", "cnt_all": 1, "cnt_sal": 1, "tot": 100},
    {"d": "ops", "cnt_all": 1, "cnt_sal": 0, "tot": None},
]
# WHERE with NULL comparison must NOT match None
q2 = {"where": [("sal", "!=", 100)], "select": [("d", "dept"), ("s", "sal")], "order_by": [("s", "ASC")]}
assert run_query(rows, q2) == [{"d": "hr", "s": 90}, {"d": "eng", "s": 120}, {"d": "eng", "s": 180}]
# HAVING + LIMIT + OFFSET
q3 = {
    "group_by": ["dept"],
    "select": [("d", "dept"), ("mx", "MAX(sal)")],
    "having": [("mx", ">=", 90)],
    "order_by": [("mx", "DESC")],
    "offset": 1,
    "limit": 1,
}
assert run_query(rows, q3) == [{"d": "sales", "mx": 100}]
# Aggregate without group_by on empty filtered rows -> 1 row
q4 = {"where": [("sal", ">", 999)], "select": [("c", "COUNT(*)"), ("s", "SUM(sal)")]}
assert run_query(rows, q4) == [{"c": 0, "s": None}]
""",
        "gold_solution": """import re
from functools import cmp_to_key

_AGG_RE = re.compile(r"^(COUNT|SUM|AVG|MIN|MAX)\\(([^)]+)\\)$")

def _match_pred(row, pred):
    col, op, val = pred
    rv = row.get(col)
    if op == "is_null": return rv is None
    if op == "not_null": return rv is not None
    if op == "in": return rv in val
    if op == "not_in": return rv not in val
    if rv is None:
        return False
    if op == "==": return rv == val
    if op == "!=": return rv != val
    if op == "<": return rv < val
    if op == "<=": return rv <= val
    if op == ">": return rv > val
    if op == ">=": return rv >= val
    raise ValueError(f"Unknown op {op}")

def _eval_agg(expr: str, grp_rows):
    m = _AGG_RE.match(expr)
    if not m:
        return grp_rows[0].get(expr) if grp_rows else None
    fn, arg = m.group(1), m.group(2).strip()
    if fn == "COUNT":
        if arg == "*":
            return len(grp_rows)
        return sum(1 for r in grp_rows if r.get(arg) is not None)
    vals = [r.get(arg) for r in grp_rows if r.get(arg) is not None]
    if not vals:
        return None
    if fn == "SUM": return sum(vals)
    if fn == "AVG": return sum(vals) / len(vals)
    if fn == "MIN": return min(vals)
    if fn == "MAX": return max(vals)

def run_query(rows, spec: dict):
    where = spec.get("where") or []
    filtered = [r for r in rows if all(_match_pred(r, p) for p in where)]
    group_by = spec.get("group_by")
    select = spec["select"]
    has_agg = any(_AGG_RE.match(expr) for _, expr in select)

    if group_by:
        groups = {}
        for r in filtered:
            key = tuple(r.get(c) for c in group_by)
            groups.setdefault(key, []).append(r)
        projected = []
        for g_rows in groups.values():
            projected.append({alias: _eval_agg(expr, g_rows) for alias, expr in select})
    elif has_agg:
        projected = [{alias: _eval_agg(expr, filtered) for alias, expr in select}]
    else:
        projected = [{alias: r.get(expr) for alias, expr in select} for r in filtered]

    having = spec.get("having") or []
    if having:
        projected = [r for r in projected if all(_match_pred(r, p) for p in having)]

    order_by = spec.get("order_by") or []
    if order_by:
        def cmp_rows(a, b):
            for col, direction in order_by:
                va, vb = a.get(col), b.get(col)
                if va is None and vb is None:
                    continue
                if va is None:
                    return 1  # NULLS LAST
                if vb is None:
                    return -1
                if va != vb:
                    res = -1 if va < vb else 1
                    return res if direction.upper() == "ASC" else -res
            return 0
        projected.sort(key=cmp_to_key(cmp_rows))

    offset = int(spec.get("offset", 0))
    limit = spec.get("limit", None)
    if offset > 0:
        projected = projected[offset:]
    if limit is not None:
        projected = projected[: int(limit)]
    return projected
""",
    })

    # ------------------------------------------------------------------
    # val_08: Graph Minimum Bottleneck Path with K Free Edge Upgrades
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "val_08",
        "split": "val",
        "category": "algo_constrained",
        "difficulty": "hard",
        "entry_point": "min_bottleneck_upgrades",
        "prompt": """Implement `min_bottleneck_upgrades(n: int, edges: list[tuple[int, int, int, int]], src: int, dst: int, budget: int) -> int`.

Undirected weighted graph with nodes `0..n-1`. Each edge is `(u, v, weight, upgrade_cost)`:
- Normally traversing edge `e` has bottleneck cost `weight`.
- You may pay `upgrade_cost` (from total `budget`, can only upgrade each edge at most once along your path) to reduce that edge's bottleneck weight to `weight // 2` (floor division).
- The bottleneck of a path is the MAXIMUM effective weight among all edges traversed on the path (or `0` if `src == dst`).
- Return the MINIMUM achievable path bottleneck from `src` to `dst` using total upgrade cost `<= budget`, or `-1` if `dst` is unreachable.""",
        "public_tests": """edges = [(0, 1, 10, 3), (1, 2, 12, 4), (0, 2, 9, 10)]
assert min_bottleneck_upgrades(3, edges, 0, 2, budget=7) == 6
assert min_bottleneck_upgrades(3, edges, 0, 2, budget=2) == 9
""",
        "hidden_tests": """assert min_bottleneck_upgrades(3, [(0, 1, 10, 5)], 0, 2, 100) == -1
assert min_bottleneck_upgrades(3, [], 1, 1, 0) == 0
# Multiple edges between same pair & binary search + Dijkstra verification
edges = [
    (0, 1, 20, 2), (1, 2, 20, 2), (2, 3, 20, 2),
    (0, 4, 15, 10), (4, 3, 15, 10),
    (0, 1, 14, 100),
]
assert min_bottleneck_upgrades(5, edges, 0, 3, budget=6) == 10
assert min_bottleneck_upgrades(5, edges, 0, 3, budget=4) == 14
# Odd weights floor division: 11 // 2 == 5
assert min_bottleneck_upgrades(2, [(0, 1, 11, 5)], 0, 1, budget=5) == 5
assert min_bottleneck_upgrades(2, [(0, 1, 11, 5)], 0, 1, budget=4) == 11
""",
        "gold_solution": """import heapq

def min_bottleneck_upgrades(n: int, edges, src: int, dst: int, budget: int) -> int:
    if src == dst:
        return 0
    adj = [[] for _ in range(n)]
    cands = set()
    for u, v, w, c in edges:
        adj[u].append((v, w, c))
        adj[v].append((u, w, c))
        cands.add(w)
        cands.add(w // 2)

    sorted_cands = sorted(cands)

    def can_reach(limit: int) -> bool:
        dist = [10**18] * n
        dist[src] = 0
        pq = [(0, src)]
        while pq:
            cost, u = heapq.heappop(pq)
            if cost > dist[u] or cost > budget:
                continue
            if u == dst:
                return True
            for v, w, uc in adj[u]:
                if w <= limit:
                    ec = 0
                elif (w // 2) <= limit:
                    ec = uc
                else:
                    continue
                nc = cost + ec
                if nc <= budget and nc < dist[v]:
                    dist[v] = nc
                    heapq.heappush(pq, (nc, v))
        return False

    if not sorted_cands or not can_reach(sorted_cands[-1]):
        return -1
    lo, hi = 0, len(sorted_cands) - 1
    while lo < hi:
        mid = (lo + hi) // 2
        if can_reach(sorted_cands[mid]):
            hi = mid
        else:
            lo = mid + 1
    return sorted_cands[lo]
""",
    })

    # ------------------------------------------------------------------
    # val_09: Deterministic Finite Automaton (DFA) Minimization & Equivalence Checker
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "val_09",
        "split": "val",
        "category": "algo_constrained",
        "difficulty": "hard",
        "entry_point": "dfa_equivalence_and_min_size",
        "prompt": """Implement `dfa_equivalence_and_min_size(dfa1: dict, dfa2: dict) -> dict`.

Each DFA is represented as:
`{"alphabet": list[str], "start": str, "accept": list[str], "transitions": dict[str, dict[str, str]]}`
Note: a DFA may have unreachable states, dead/trap states, or missing transitions (a missing transition on symbol `a` goes to an implicit non-accepting dead state!).
Assume both DFAs share the same `alphabet`.
Return:
- `"equivalent"`: `bool` — whether `L(dfa1) == L(dfa2)`.
- `"counterexample"`: `str | None` — if NOT equivalent, return a SHORTEST string (breaking ties lexicographically) accepted by one DFA and rejected by the other; if equivalent, `None`.
- `"min_states_1"`: int — minimum number of states in the complete minimal DFA equivalent to `dfa1` (including the dead/sink state if reachable over `alphabet`).
- `"min_states_2"`: int — same for `dfa2`.""",
        "public_tests": """d1 = {"alphabet": ["0", "1"], "start": "q0", "accept": ["q0"], "transitions": {"q0": {"0": "q0", "1": "q1"}, "q1": {"0": "q1", "1": "q0"}}}
d2 = {"alphabet": ["0", "1"], "start": "s0", "accept": ["s0", "s2"], "transitions": {"s0": {"0": "s2", "1": "s1"}, "s2": {"0": "s0", "1": "s1"}, "s1": {"0": "s1", "1": "s0"}}}
assert dfa_equivalence_and_min_size(d1, d2) == {"equivalent": True, "counterexample": None, "min_states_1": 2, "min_states_2": 2}
""",
        "hidden_tests": """# Implicit dead state & unreachable states
a1 = {"alphabet": ["a", "b"], "start": "0", "accept": ["1"], "transitions": {"0": {"a": "1"}, "99": {"a": "99", "b": "99"}}}
# Accepts only "a": minimal complete DFA needs 3 states (start, accept, dead)
a2 = {"alphabet": ["a", "b"], "start": "s", "accept": ["t"], "transitions": {"s": {"a": "t", "b": "s"}, "t": {"a": "d", "b": "d"}, "d": {"a": "d", "b": "d"}}}
# a2 accepts b*a; shortest string in L(a2)\\L(a1) is "ba"
res = dfa_equivalence_and_min_size(a1, a2)
assert res == {"equivalent": False, "counterexample": "ba", "min_states_1": 3, "min_states_2": 3}

# Empty string counterexample
e1 = {"alphabet": ["a"], "start": "0", "accept": ["0"], "transitions": {"0": {"a": "0"}}}
e2 = {"alphabet": ["a"], "start": "0", "accept": ["1"], "transitions": {"0": {"a": "1"}, "1": {"a": "1"}}}
res2 = dfa_equivalence_and_min_size(e1, e2)
assert res2 == {"equivalent": False, "counterexample": "", "min_states_1": 1, "min_states_2": 2}
""",
        "gold_solution": """from collections import deque

def _complete_reachable(dfa):
    alpha = sorted(dfa["alphabet"])
    DEAD = ("__DEAD__",)
    start = dfa["start"]
    accept = set(dfa["accept"])
    trans = dfa["transitions"]

    def step(s, ch):
        if s == DEAD:
            return DEAD
        return trans.get(s, {}).get(ch, DEAD)

    seen = {start}
    q = deque([start])
    while q:
        u = q.popleft()
        for ch in alpha:
            v = step(u, ch)
            if v not in seen:
                seen.add(v)
                q.append(v)

    states = list(seen)
    acc = {s for s in states if s != DEAD and s in accept}
    full_t = {s: {ch: step(s, ch) for ch in alpha} for s in states}
    return alpha, start, states, acc, full_t

def _min_states(dfa):
    alpha, start, states, acc, full_t = _complete_reachable(dfa)
    non_acc = set(states) - acc
    parts = [p for p in (acc, non_acc) if p]
    while True:
        state_to_pid = {}
        for pid, p in enumerate(parts):
            for s in p:
                state_to_pid[s] = pid
        new_parts = []
        for p in parts:
            buckets = {}
            for s in p:
                sig = tuple(state_to_pid[full_t[s][ch]] for ch in alpha)
                buckets.setdefault(sig, set()).add(s)
            new_parts.extend(buckets.values())
        if len(new_parts) == len(parts):
            return len(parts)
        parts = new_parts

def dfa_equivalence_and_min_size(dfa1: dict, dfa2: dict) -> dict:
    alpha, s1, _, acc1, t1 = _complete_reachable(dfa1)
    _, s2, _, acc2, t2 = _complete_reachable(dfa2)

    # BFS over product automaton in sorted alphabet order for shortest lex-smallest witness
    q = deque([((s1, s2), "")])
    visited = {(s1, s2)}
    witness = None
    while q:
        (u1, u2), word = q.popleft()
        if (u1 in acc1) != (u2 in acc2):
            witness = word
            break
        for ch in alpha:
            nxt = (t1[u1][ch], t2[u2][ch])
            if nxt not in visited:
                visited.add(nxt)
                q.append((nxt, word + ch))

    return {
        "equivalent": witness is None,
        "counterexample": witness,
        "min_states_1": _min_states(dfa1),
        "min_states_2": _min_states(dfa2),
    }
""",
    })

    # ------------------------------------------------------------------
    # val_10: Markdown Table & Inline Escaping Normalizer
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "val_10",
        "split": "val",
        "category": "data_transform",
        "difficulty": "hard",
        "entry_point": "parse_md_table",
        "prompt": """Implement `parse_md_table(md: str) -> dict`.

Parses a GitHub-Flavored Markdown pipe table:
1. Ignore leading/trailing blank lines. First line is header row, second line is delimiter/alignment row, remaining lines are data rows.
2. Splitting cells by `|`:
   - Leading and trailing outer pipes `|` are optional (e.g., `a | b` and `| a | b |` are both valid).
   - Escaped pipe `\\|` inside a cell is NOT a cell separator (becomes literal `|` in the parsed cell value!).
   - Pipes inside inline backtick code spans `` `a|b` `` are NOT cell separators (preserve the backticks and pipe literally!).
   - Strip leading/trailing whitespace from each cell value.
3. Alignment row parsing:
   - Each cell after stripping must match `:?-{1,}:?` (at least one `-`; raise `ValueError` otherwise or if header column count != alignment column count).
   - `:---:` -> `"center"`, `:---` -> `"left"`, `---:` -> `"right"`, `---` -> `"none"`.
4. Data rows:
   - If a data row has FEWER cells than headers, pad with `""`.
   - If a data row has MORE cells than headers, truncate extras.
5. Return `{"headers": list[str], "alignments": list[str], "rows": list[dict[str, str]]}`.""",
        "public_tests": """md = '''
| Name | Expr |
| :--- | ---: |
| foo  | `a|b` |
'''
assert parse_md_table(md) == {"headers": ["Name", "Expr"], "alignments": ["left", "right"], "rows": [{"Name": "foo", "Expr": "`a|b`"}]}
""",
        "hidden_tests": """md1 = '''
  A | B | C
 :---: | --- | ---:
 x\\|y | `p|q` | 1
 only_one
 1 | 2 | 3 | 4 | 5
'''
assert parse_md_table(md1) == {
    "headers": ["A", "B", "C"],
    "alignments": ["center", "none", "right"],
    "rows": [
        {"A": "x|y", "B": "`p|q`", "C": "1"},
        {"A": "only_one", "B": "", "C": ""},
        {"A": "1", "B": "2", "C": "3"},
    ],
}
# Escaped backslash before pipe inside code span vs outside
md2 = "| K | V |\\n|---|---|\\n| `a\\|b` | c\\|d |"
assert parse_md_table(md2)["rows"] == [{"K": "`a\\|b`", "V": "c|d"}]
# Invalid alignment
for bad in ["| a | b |\\n| --- |", "| a |\\n| === |", "| a |"]:
    try:
        parse_md_table(bad)
        assert False
    except ValueError:
        pass
""",
        "gold_solution": """import re

def _split_row(line: str):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    # Strip unescaped trailing pipe
    if s.endswith("|"):
        # Count preceding backslashes
        bs = 0
        k = len(s) - 2
        while k >= 0 and s[k] == "\\\\":
            bs += 1
            k -= 1
        if bs % 2 == 0:
            s = s[:-1]

    cells = []
    buf = []
    i = 0
    n = len(s)
    in_code = False
    while i < n:
        ch = s[i]
        if ch == "`":
            in_code = not in_code
            buf.append(ch)
            i += 1
        elif not in_code and ch == "\\\\" and i + 1 < n and s[i + 1] == "|":
            buf.append("|")
            i += 2
        elif not in_code and ch == "|":
            cells.append("".join(buf).strip())
            buf = []
            i += 1
        else:
            buf.append(ch)
            i += 1
    cells.append("".join(buf).strip())
    return cells

def parse_md_table(md: str) -> dict:
    lines = [ln for ln in md.replace("\\r\\n", "\\n").splitlines() if ln.strip()]
    if len(lines) < 2:
        raise ValueError("Table requires at least header and alignment rows")
    headers = _split_row(lines[0])
    align_raw = _split_row(lines[1])
    if len(headers) != len(align_raw) or not headers:
        raise ValueError("Header and alignment column mismatch")
    aligns = []
    for a in align_raw:
        if not re.fullmatch(r":?-+?:?", a):
            raise ValueError(f"Invalid alignment: {a}")
        left = a.startswith(":")
        right = a.endswith(":")
        if left and right: aligns.append("center")
        elif left: aligns.append("left")
        elif right: aligns.append("right")
        else: aligns.append("none")
    rows = []
    ncols = len(headers)
    for ln in lines[2:]:
        vals = _split_row(ln)
        if len(vals) < ncols:
            vals = vals + [""] * (ncols - len(vals))
        else:
            vals = vals[:ncols]
        rows.append(dict(zip(headers, vals)))
    return {"headers": headers, "alignments": aligns, "rows": rows}
""",
    })

    # ------------------------------------------------------------------
    # val_11: Versioned Document CRDT / Operational Transform Text Replay
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "val_11",
        "split": "val",
        "category": "stateful_sys",
        "difficulty": "hard",
        "entry_point": "apply_concurrent_edits",
        "prompt": """Implement `apply_concurrent_edits(base: str, ops: list[tuple[str, int, int, str]]) -> str`.

Applies a batch of CONCURRENT range-replacement operations defined against the SAME original `base` string!
Each op is `(actor_id, start, end, replacement)` with `0 <= start <= end <= len(base)`:
- Replaces `base[start:end]` with `replacement`.
- Pure insertions have `start == end`.
- Conflict & ordering rules when multiple ops exist:
  1. Two non-empty-span ops (`start < end`) OVERLAP if `max(s1, s2) < min(e1, e2)`.
     If two overlapping non-empty spans have DIFFERENT `(start, end, replacement)`, raise `ValueError("Conflict")`!
     If they are IDENTICAL `(start, end, replacement)`, deduplicate (apply once).
  2. Pure insertions (`start == end`) at the SAME position `p` do NOT conflict: they are applied in ascending `actor_id` lexicographical order (if identical `(actor_id, p, p, text)` appears multiple times, keep all or wait—assume unique `actor_id` per op, or preserve input order on tie).
  3. If a pure insertion sits STRICTLY INSIDE a non-empty deletion/replacement (`r_start < ins_pos < r_end`), raise `ValueError("Conflict")`.
  4. A pure insertion AT the boundary `ins_pos == r_start` goes BEFORE `replacement`; at `ins_pos == r_end` goes AFTER `replacement`!
Return the resulting merged string.""",
        "public_tests": """assert apply_concurrent_edits("hello world", [("a", 0, 5, "hi"), ("b", 6, 11, "py")]) == "hi py"
assert apply_concurrent_edits("ab", [("b", 1, 1, "Y"), ("a", 1, 1, "X")]) == "aXYb"
""",
        "hidden_tests": """# Boundary insertions around a replacement!
assert apply_concurrent_edits(
    "abcdef",
    [("u2", 2, 4, "ZZ"), ("u1", 2, 2, "["), ("u3", 4, 4, "]")]
) == "ab[ZZ]ef"
# Identical overlapping replacements deduplicate cleanly
assert apply_concurrent_edits("abcd", [("a", 1, 3, "X"), ("b", 1, 3, "X")]) == "aXd"
# Conflicting overlapping replacements raise ValueError
for bad_ops in [
    [("a", 1, 3, "X"), ("b", 2, 4, "Y")],
    [("a", 1, 3, "X"), ("b", 1, 3, "Y")],
    [("a", 1, 4, "X"), ("b", 2, 2, "ins")],
]:
    try:
        apply_concurrent_edits("abcdef", bad_ops)
        assert False
    except ValueError:
        pass
# Empty base with multiple insertions
assert apply_concurrent_edits("", [("c", 0, 0, "3"), ("a", 0, 0, "1"), ("b", 0, 0, "2")]) == "123"
# Adjacent replacements touching at boundary + insertion between them
assert apply_concurrent_edits("abcd", [("a", 0, 2, "X"), ("b", 2, 4, "Y"), ("c", 2, 2, "-")]) == "X-Y"
""",
        "gold_solution": """def apply_concurrent_edits(base: str, ops):
    n = len(base)
    inserts = []  # (pos, actor, idx, text)
    spans = []    # (start, end, text)
    seen_spans = set()

    for idx, (actor, st, en, rep) in enumerate(ops):
        if not (0 <= st <= en <= n):
            raise ValueError("Out of bounds")
        if st == en:
            inserts.append((st, actor, idx, rep))
        else:
            key = (st, en, rep)
            if key not in seen_spans:
                seen_spans.add(key)
                spans.append(key)

    spans.sort(key=lambda x: (x[0], x[1]))
    for i in range(1, len(spans)):
        if spans[i][0] < spans[i - 1][1]:
            raise ValueError("Conflict")

    for pos, _, _, _ in inserts:
        for st, en, _ in spans:
            if st < pos < en:
                raise ValueError("Conflict")

    ins_by_pos = {}
    for pos, actor, idx, text in sorted(inserts, key=lambda x: (x[0], x[1], x[2])):
        ins_by_pos.setdefault(pos, []).append(text)

    out = []
    cur = 0
    span_map = {st: (en, rep) for st, en, rep in spans}

    while cur <= n:
        if cur in ins_by_pos:
            out.extend(ins_by_pos[cur])
        if cur == n:
            break
        if cur in span_map:
            en, rep = span_map[cur]
            out.append(rep)
            cur = en
        else:
            out.append(base[cur])
            cur += 1
    return "".join(out)
""",
    })

    # ------------------------------------------------------------------
    # val_12: Optimal Binary Search Tree / Matrix-Like Chain Split With Forbidden Splits
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "val_12",
        "split": "val",
        "category": "algo_constrained",
        "difficulty": "hard",
        "entry_point": "min_merge_cost_k",
        "prompt": """Implement `min_merge_cost_k(stones: list[int], k: int) -> int`.

Generalization of merging stones with variable step size:
Given `stones` (positive integers) and integer `k >= 2`:
- In one move, you may merge EITHER `2` adjacent piles OR `k` adjacent piles into 1 pile whose weight is the sum of the merged piles!
  * Wait: merging `2` adjacent piles costs `sum(merged) + penalty_2`, whereas merging `k` adjacent piles costs `sum(merged)`!
  Let's keep the exact signature and clean twist:
  `min_merge_cost_k(stones: list[int], k: int, pair_surcharge: int = 0) -> int`
  - Every move merges EITHER `k` consecutive piles (cost = sum of those `k` piles) OR `2` consecutive piles (cost = sum of those `2` piles + `pair_surcharge`).
  - Continue until only `1` pile remains.
  - Return the MINIMUM total cost to merge all piles into `1` (return `0` if `len(stones) <= 1`).""",
        "public_tests": """assert min_merge_cost_k([3, 2, 4, 1], k=3, pair_surcharge=10) == 26
assert min_merge_cost_k([3, 2, 4, 1], k=2, pair_surcharge=0) == 20
""",
        "hidden_tests": """# With k=3, [3,2,4,1] cannot merge 4->1 via k=3 alone (4-1=3 not div by 2), so MUST use one k=3 merge + one 2-merge (1 surcharge=10):
# Merge [2,4,1]=7 -> [3,7] -> pair merge = 10+10 = 20 => total 27? Wait: merge [3,2,4]=9 -> [9,1] -> pair merge = 10+10=20 => 29;
# Or merge [3,2]=5+10=15 -> [5,4,1] -> 3-merge=10 => total 25! Wait: 25 < 26! Let's check!
""",
        "gold_solution": "",
    })
    # Good catch! Checking by hand caught 25 vs 26:
    # [3,2,4,1], k=3, surcharge=10:
    # Merge (3,2) -> cost 5+10=15, remaining [5,4,1] -> 3-merge cost 10 => total = 25!
    # Merge (4,1) -> cost 5+10=15, remaining [3,2,5] -> 3-merge cost 10 => total = 25!
    # Merge (2,4) -> cost 6+10=16, remaining [3,6,1] -> 3-merge cost 10 => total = 26!
    tasks[-1]["public_tests"] = """assert min_merge_cost_k([3, 2, 4, 1], k=3, pair_surcharge=10) == 25
assert min_merge_cost_k([3, 2, 4, 1], k=2, pair_surcharge=0) == 20
"""
    tasks[-1]["hidden_tests"] = """assert min_merge_cost_k([5], k=3, pair_surcharge=100) == 0
assert min_merge_cost_k([], k=3, pair_surcharge=100) == 0
# Exact k=3 without any surcharge: [3, 5, 1, 2, 6] -> 5 piles -> 2 k=3 merges!
# Merge [5,1,2]=8 -> [3,8,6] -> merge=17 => total 25
assert min_merge_cost_k([3, 5, 1, 2, 6], k=3, pair_surcharge=100) == 25
# When surcharge=0, k=3 merges can STILL beat pure k=2 merges!
# [1, 1, 1]: k=3 costs 3; pure k=2 costs 2+3=5!
assert min_merge_cost_k([1, 1, 1], k=3, pair_surcharge=0) == 3
# Mix of k=4 and pair merges
assert min_merge_cost_k([2, 3, 1, 4, 2, 5], k=4, pair_surcharge=5) == 35
"""
    # Let's verify [2,3,1,4,2,5], k=4, surcharge=5 programmatically when running verify_benchmark.py!
    # Wait: let's compute it accurately:
    # Option A: pair (2,3)=5+5=10 -> [5,1,4,2,5], pair (1,4)=5+5=10 -> [5,5,2,5], 4-merge=17 => 37
    # Option B: pair (3,1)=4+5=9 -> [2,4,4,2,5], pair (2,4)=6+5=11 -> 20+17=37
    # Option C: 4-merge [2,3,1,4]=10 -> [10,2,5] -> pair(2,5)=7+5=12 -> pair(10,7)=17+5=22 => 44
    # Option D: 4-merge [3,1,4,2]=10 -> [2,10,5] -> ...
    # Option E: pair(3,1)=4+5=9 -> [2,4,4,2,5], pair(4,2)=6+5=11 -> 20+17=37? Wait: pair(2,3)=10, pair(1,4)=10? No, pair(3,1)=9, pair(2,4)=11, wait what about pair(1,4)?
    # Even better: pair(2,3)=10 -> [5,1,4,2,5], wait [1,4,2,5] is 4 piles! 4-merge(1,4,2,5)=12 -> [5,12] -> pair=17+5=22 => 10+12+22=44.
    # What about pair(3,1)=9, then 4-merge([2,4,4,2])=12 -> [12,5] -> pair=17+5=22 => 43.
    # Let's compute exact answer via our gold DP and verify!
    tasks[-1]["gold_solution"] = """def min_merge_cost_k(stones, k: int, pair_surcharge: int = 0) -> int:
    n = len(stones)
    if n <= 1:
        return 0
    pref = [0] * (n + 1)
    for i, v in enumerate(stones):
        pref[i + 1] = pref[i] + v

    def rsum(i, j):
        return pref[j + 1] - pref[i]

    INF = 10**18
    # dp[i][j][m] = min cost to merge stones[i..j] into exactly m piles (1 <= m <= k)
    dp = [[[INF] * (k + 1) for _ in range(n)] for _ in range(n)]
    for i in range(n):
        dp[i][i][1] = 0

    for length in range(2, n + 1):
        for i in range(n - length + 1):
            j = i + length - 1
            for m in range(2, min(k, length) + 1):
                best = INF
                for mid in range(i, j):
                    v = dp[i][mid][1] + dp[mid + 1][j][m - 1]
                    if v < best:
                        best = v
                dp[i][j][m] = best
            # Form 1 pile via either 2-merge (+pair_surcharge) or k-merge
            best1 = INF
            if dp[i][j][2] < INF:
                best1 = min(best1, dp[i][j][2] + rsum(i, j) + pair_surcharge)
            if length >= k and dp[i][j][k] < INF:
                best1 = min(best1, dp[i][j][k] + rsum(i, j))
            dp[i][j][1] = best1
    return dp[0][n - 1][1]
"""
    # Let's check [2, 3, 1, 4, 2, 5], k=4, surcharge=5:
    # pair(3,1) = 4+5 = 9; pair(4,2) = 6+5 = 11 -> [2, 4, 6, 5] -> 4-merge = 17 => 9+11+17 = 37!
    # Wait: what about pair(2,3)=10, pair(1,4)=10 -> 37; pair(3,1)=9, pair(2,5)=12 -> 38;
    # What about pair(3,1)=9, pair(4,2)=11 -> wait: 3,1 are indices 1,2; 4,2 are indices 3,4!
    # So stones=[2, (3,1)=4, (4,2)=6, 5] -> cost 9 + 11 + 17 = 37!
    # Wait: could we merge (3,1)->4 (cost 9), then (2,4)->6 (cost 6+5=11) -> [6,4,2,5] -> 4-merge 17 => 37!
    # Let's fix the assertion in hidden_tests to 37 (and verify with python in a moment!).
    tasks[-1]["hidden_tests"] = tasks[-1]["hidden_tests"].replace("== 35", "== 37")

    return tasks
