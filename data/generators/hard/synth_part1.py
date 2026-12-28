"""AlgoDebug-Hard Synthesis Part 1 (test_hard_01 .. test_hard_05)."""

from typing import Dict, List


def get_hard_synth_part1() -> List[Dict]:
    tasks: List[Dict] = []

    # 1. Spreadsheet formula evaluator with ranges, IF, errors & cycle detection (kept: H0 failed AssertionError!)
    tasks.append({
        "task_id": "test_hard_01",
        "split": "test_hard",
        "category": "hard_synth",
        "difficulty": "very_hard",
        "entry_point": "eval_sheet",
        "prompt": """Implement `eval_sheet(cells: dict[str, str]) -> dict[str, float | str]`.

Evaluate a spreadsheet mapping cell IDs (uppercase letters + 1-based row int, e.g., `"A1"`, `"AA12"`) to raw string values:
- Blank/whitespace-only string evaluates to `0.0`.
- Non-formula strings are numeric literals (int/float, optional leading `-`).
- Formula strings start with `"="`.
- Supported syntax inside formulas:
  1. Numeric literals (`12`, `3.5`), cell refs (`A1`, `B10`), and rectangular ranges (`A1:B3`) inside functions.
  2. Binary arithmetic `+`, `-`, `*`, `/` with standard precedence (`*`, `/` > `+`, `-`, left-associative), unary `+`/`-`, and parentheses `(...)`.
  3. Functions (case-insensitive names):
     - `SUM(arg1, ...)`, `AVG(arg1, ...)`, `MIN(arg1, ...)`, `MAX(arg1, ...)`: each argument is either a range `R1:R2` (iterating all cells in the bounding rectangle; missing cells default to `0.0`) or a general expression. For `AVG`, divide by total count of expanded scalar values (empty -> `#DIV/0!`).
     - `IF(lhs op rhs, true_expr, false_expr)`: comparison `op` in `{"=", "!=", "<", "<=", ">", ">="}`. Short-circuit: ONLY evaluate the chosen branch (do NOT trigger `#DIV/0!` or `#CYCLE!` from the untaken branch!).
- Error handling (propagate errors in evaluated expressions; cycle check takes priority when revisiting an active cell):
  - Circular dependency among evaluated cells -> `"#CYCLE!"`.
  - Division by zero -> `"#DIV/0!"`.
  - Referencing a cell ID outside `cells` as a standalone ref (NOT inside a range) -> `"#REF!"`. (Inside a range like `A1:B2`, missing cells count as `0.0`.)
- Round all numeric results to 6 decimal places (`round(float(val), 6)`), avoiding `-0.0` (normalize to `0.0`).
- Return a dict with the exact same keys as `cells`.""",
        "public_tests": """res = eval_sheet({
    "A1": "10",
    "A2": "=A1*2 + 5",
    "B1": "=SUM(A1:A2)",
    "B2": "=IF(B1 > 30, B1 / 7, 1 / 0)",
})
assert res["A1"] == 10.0 and res["A2"] == 25.0 and res["B1"] == 35.0 and res["B2"] == 5.0
cyc = eval_sheet({"A1": "=B1+1", "B1": "=A1+1"})
assert cyc["A1"] == "#CYCLE!" and cyc["B1"] == "#CYCLE!"
""",
        "hidden_tests": """s1 = eval_sheet({
    "A1": "0",
    "A2": "=IF(A1=0, 42, 10/A1)",
    "A3": "=IF(A1!=0, A3+1, -A2 + 2)",
    "B1": "=AVG(A1:A3, 10)",
    "B2": "=MIN(A1:A3) + MAX(A1:B1)",
})
assert s1["A2"] == 42.0 and s1["A3"] == -40.0
assert s1["B1"] == round((0.0 + 42.0 - 40.0 + 10.0) / 4.0, 6)
assert s1["B2"] == round(-40.0 + 3.0, 6)

s2 = eval_sheet({
    "A1": "4",
    "B2": "6",
    "C1": "=SUM(B2:A1)",
    "C2": "=AVG(A1:B2)",
    "C3": "=Z9 + 1",
    "C4": "=C3 * 2",
    "AA1": "3",
    "AB1": "=AA1 * -2",
    "AC1": "=IF(AB1 <= -6, -0.0, 1)",
})
assert s2["C1"] == 10.0
assert s2["C2"] == 2.5
assert s2["C3"] == "#REF!" and s2["C4"] == "#REF!"
assert s2["AB1"] == -6.0 and s2["AC1"] == 0.0 and str(s2["AC1"]) == "0.0"

s3 = eval_sheet({
    "A1": "=B1",
    "B1": "=C1",
    "C1": "=A1 + 1",
    "D1": "=SUM(A1:A1)",
    "E1": "=10 / (2 - 2)",
    "E2": "=IF(E1 = 0, 1, 2)",
    "F1": "   ",
    "F2": "=--F1 + 3*(2+4)/2 - 1",
})
assert s3["A1"] == "#CYCLE!" and s3["B1"] == "#CYCLE!" and s3["C1"] == "#CYCLE!"
assert s3["D1"] == "#CYCLE!"
assert s3["E1"] == "#DIV/0!" and s3["E2"] == "#DIV/0!"
assert s3["F1"] == 0.0 and s3["F2"] == 8.0
""",
        "gold_solution": """import re

class _Err(Exception):
    def __init__(self, code: str):
        self.code = code

_CELL_RE = re.compile(r"^([A-Z]+)([1-9][0-9]*)$")
_TOK_RE = re.compile(
    r"\\s*(?:(<=|>=|!=|[=+\\-*/(),:<>])|([0-9]+(?:\\.[0-9]+)?)|([A-Za-z_][A-Za-z0-9_]*))"
)

def _col_to_num(col: str) -> int:
    n = 0
    for ch in col:
        n = n * 26 + (ord(ch) - ord("A") + 1)
    return n

def _num_to_col(n: int) -> str:
    out = []
    while n > 0:
        n, r = divmod(n - 1, 26)
        out.append(chr(ord("A") + r))
    return "".join(reversed(out))

def _tokenize(expr: str):
    pos = 0
    toks = []
    while pos < len(expr):
        m = _TOK_RE.match(expr, pos)
        if not m:
            if expr[pos].isspace():
                pos += 1
                continue
            raise _Err("#REF!")
        if m.group(1):
            toks.append(("OP", m.group(1)))
        elif m.group(2):
            toks.append(("NUM", float(m.group(2))))
        else:
            toks.append(("ID", m.group(3).upper()))
        pos = m.end()
    toks.append(("EOF", ""))
    return toks

def eval_sheet(cells: dict) -> dict:
    memo = {}
    visiting = set()

    def get_cell(cid: str, allow_missing: bool = False) -> float:
        if cid not in cells:
            if allow_missing:
                return 0.0
            raise _Err("#REF!")
        if cid in memo:
            v = memo[cid]
            if isinstance(v, str):
                raise _Err(v)
            return v
        if cid in visiting:
            raise _Err("#CYCLE!")
        visiting.add(cid)
        try:
            raw = cells[cid].strip()
            if not raw:
                val = 0.0
            elif not raw.startswith("="):
                val = float(raw)
            else:
                toks = _tokenize(raw[1:])
                p = _Parser(toks)
                val = p.parse_expr()
                if p.peek()[0] != "EOF":
                    raise _Err("#REF!")
            if val == 0.0:
                val = 0.0
            val = round(float(val), 6)
            if val == 0.0:
                val = 0.0
            memo[cid] = val
            return val
        except _Err as e:
            if e.code != "#CYCLE!":
                memo[cid] = e.code
            raise
        finally:
            visiting.discard(cid)

    class _Parser:
        def __init__(self, toks):
            self.toks = toks
            self.i = 0

        def peek(self, off=0):
            idx = self.i + off
            return self.toks[idx] if idx < len(self.toks) else ("EOF", "")

        def eat(self, kind=None, val=None):
            t = self.peek()
            if kind and t[0] != kind:
                raise _Err("#REF!")
            if val is not None and t[1] != val:
                raise _Err("#REF!")
            self.i += 1
            return t

        def _skip_expr(self):
            depth = 0
            while True:
                k, v = self.peek()
                if k == "EOF":
                    break
                if k == "OP" and v == "(":
                    depth += 1
                elif k == "OP" and v == ")":
                    if depth == 0:
                        break
                    depth -= 1
                elif k == "OP" and v == "," and depth == 0:
                    break
                self.i += 1

        def parse_expr(self) -> float:
            val = self.parse_term()
            while self.peek()[0] == "OP" and self.peek()[1] in ("+", "-"):
                op = self.eat()[1]
                rhs = self.parse_term()
                val = val + rhs if op == "+" else val - rhs
            return val

        def parse_term(self) -> float:
            val = self.parse_unary()
            while self.peek()[0] == "OP" and self.peek()[1] in ("*", "/"):
                op = self.eat()[1]
                rhs = self.parse_unary()
                if op == "*":
                    val *= rhs
                else:
                    if rhs == 0.0:
                        raise _Err("#DIV/0!")
                    val /= rhs
            return val

        def parse_unary(self) -> float:
            if self.peek()[0] == "OP" and self.peek()[1] in ("+", "-"):
                op = self.eat()[1]
                v = self.parse_unary()
                return v if op == "+" else -v
            return self.parse_primary()

        def parse_primary(self) -> float:
            k, v = self.peek()
            if k == "NUM":
                self.i += 1
                return v
            if k == "OP" and v == "(":
                self.i += 1
                val = self.parse_expr()
                self.eat("OP", ")")
                return val
            if k == "ID":
                if self.peek(1) == ("OP", "("):
                    return self.parse_func()
                self.i += 1
                if not _CELL_RE.match(v):
                    raise _Err("#REF!")
                return get_cell(v, allow_missing=False)
            raise _Err("#REF!")

        def parse_func(self) -> float:
            name = self.eat("ID")[1]
            self.eat("OP", "(")
            if name == "IF":
                lhs = self.parse_expr()
                op = self.eat("OP")[1]
                rhs = self.parse_expr()
                self.eat("OP", ",")
                cond_map = {
                    "=": lhs == rhs,
                    "!=": lhs != rhs,
                    "<": lhs < rhs,
                    "<=": lhs <= rhs,
                    ">": lhs > rhs,
                    ">=": lhs >= rhs,
                }
                if op not in cond_map:
                    raise _Err("#REF!")
                if cond_map[op]:
                    res = self.parse_expr()
                    self.eat("OP", ",")
                    self._skip_expr()
                else:
                    self._skip_expr()
                    self.eat("OP", ",")
                    res = self.parse_expr()
                self.eat("OP", ")")
                return res

            vals = []
            if self.peek() != ("OP", ")"):
                while True:
                    if (
                        self.peek()[0] == "ID"
                        and self.peek(1) == ("OP", ":")
                        and self.peek(2)[0] == "ID"
                    ):
                        c1 = self.eat("ID")[1]
                        self.eat("OP", ":")
                        c2 = self.eat("ID")[1]
                        m1, m2 = _CELL_RE.match(c1), _CELL_RE.match(c2)
                        if not m1 or not m2:
                            raise _Err("#REF!")
                        col1, row1 = _col_to_num(m1.group(1)), int(m1.group(2))
                        col2, row2 = _col_to_num(m2.group(1)), int(m2.group(2))
                        for r in range(min(row1, row2), max(row1, row2) + 1):
                            for c in range(min(col1, col2), max(col1, col2) + 1):
                                vals.append(get_cell(f"{_num_to_col(c)}{r}", allow_missing=True))
                    else:
                        vals.append(self.parse_expr())
                    if self.peek() == ("OP", ","):
                        self.i += 1
                    else:
                        break
            self.eat("OP", ")")
            if name == "SUM":
                return sum(vals)
            if name == "AVG":
                if not vals:
                    raise _Err("#DIV/0!")
                return sum(vals) / len(vals)
            if name == "MIN":
                if not vals:
                    raise _Err("#REF!")
                return min(vals)
            if name == "MAX":
                if not vals:
                    raise _Err("#REF!")
                return max(vals)
            raise _Err("#REF!")

    result = {}
    for cid in cells:
        try:
            result[cid] = get_cell(cid, allow_missing=False)
        except _Err as e:
            result[cid] = e.code
    return result
""",
    })

    # 2. Business-Hour SLA Deadline Calculator with Split Shifts, Holidays & Multi-Day Blackout Windows
    tasks.append({
        "task_id": "test_hard_02",
        "split": "test_hard",
        "category": "hard_synth",
        "difficulty": "very_hard",
        "entry_point": "calc_sla_deadline",
        "prompt": """Implement `calc_sla_deadline(start: tuple[int,int,int,int,int], sla_minutes: int, weekly_hours: dict[int, list[tuple[tuple[int,int], tuple[int,int]]]], holidays: set[tuple[int,int,int]], blackouts: list[tuple[tuple[int,int,int,int,int], tuple[int,int,int,int,int]]]) -> tuple[int,int,int,int,int]`.

Compute the exact SLA completion timestamp `(year, month, day, hour, minute)` given:
- `start`: ticket arrival time `(Y, M, D, h, m)` (Gregorian calendar, including leap years).
- `sla_minutes >= 0`: required working minutes to accrue.
- `weekly_hours`: maps weekday `0=Mon .. 6=Sun` to a list of half-open daily shift intervals `[((sh, sm), (eh, em)), ...]` where `00:00 <= start < end <= 24:00` (note `(24, 0)` means end-of-day midnight!). Shifts on the same day may be unsorted or overlapping and must be unioned cleanly.
- `holidays`: set of `(Y, M, D)` dates that have ZERO working minutes (even if that weekday normally has shifts).
- `blackouts`: list of half-open maintenance outage windows `[b_start, b_end)` (each a 5-tuple `(Y, M, D, h, m)` that may span across midnight or multiple days, overlap each other, or partially cut through working shifts). During any blackout window, ZERO SLA time accrues!
- **Exact boundary semantics**:
  - When `sla_minutes == 0`: if `start` falls strictly inside an active working interval (i.e., `s <= start < e` after subtracting holidays and blackouts), return `start`; otherwise snap forward to the **exact start** of the next non-empty active working interval!
  - When `sla_minutes > 0`: accrue working minutes across active working intervals `[s, e)` at or after `start`. The deadline is the EXACT moment the `sla_minutes`-th minute finishes — i.e., if an interval `[s, e)` has length `L >= remaining`, return `s + remaining` (even if `s + remaining == e`, meaning it finishes right at the end of that shift, NOT snapping to the next day!). Note: if `s + remaining` reaches `(24, 0)` of day `D`, represent it canonically as `(D+1, 0, 0)`.
- Raise `ValueError` if `sla_minutes < 0` or if `weekly_hours` contains no non-empty shifts at all.""",
        "public_tests": """wh = {0: [((9, 0), (12, 0)), ((13, 0), (17, 0))], 1: [((9, 0), (17, 0))]}
# Mon 2024-01-01 is a holiday; Tue 2024-01-02 has blackout 10:00-11:30
res = calc_sla_deadline(
    start=(2024, 1, 1, 10, 0),
    sla_minutes=120,
    weekly_hours=wh,
    holidays={(2024, 1, 1)},
    blackouts=[((2024, 1, 2, 10, 0), (2024, 1, 2, 11, 30))],
)
# Tue: 09:00-10:00 (60m), blackout 10:00-11:30, 11:30-12:30 (60m) -> 12:30!
assert res == (2024, 1, 2, 12, 30)
""",
        "hidden_tests": """# 1. Exact finish at shift end (does NOT jump to next shift!) vs sla=0 snapping at shift end!
wh = {
    0: [((9, 0), (12, 0)), ((11, 0), (13, 0)), ((14, 0), (24, 0))],  # overlapping shifts union to [9:00,13:00) & [14:00,24:00)
    1: [((0, 0), (6, 0))],
}
# Mon 2024-02-26 09:00 + 240 min -> finishes RIGHT at 13:00 (NOT 14:00!)
assert calc_sla_deadline((2024, 2, 26, 9, 0), 240, wh, set(), []) == (2024, 2, 26, 13, 0)
# sla=0 at 13:00 (outside [9,13) since half-open!) MUST snap forward to 14:00!
assert calc_sla_deadline((2024, 2, 26, 13, 0), 0, wh, set(), []) == (2024, 2, 26, 14, 0)
# sla=0 inside active interval returns start unchanged
assert calc_sla_deadline((2024, 2, 26, 14, 30), 0, wh, set(), []) == (2024, 2, 26, 14, 30)

# 2. Midnight (24, 0) rollover & leap-year Feb 29 2024!
# Thu 2024-02-29: weekday=3
wh_leap = {3: [((22, 0), (24, 0))], 4: [((0, 0), (2, 0))]}
# Exact finish at 24:00 of Feb 28? No, starts Feb 29 22:00 + 120m -> 2024-03-01 00:00!
assert calc_sla_deadline((2024, 2, 29, 22, 0), 120, wh_leap, set(), []) == (2024, 3, 1, 0, 0)
# Multi-day blackout covering part of Feb 29 23:00 through Mar 1 01:00 -> 60m on Feb 29 + 60m on Mar 1 01:00-02:00 = 120m!
assert calc_sla_deadline(
    (2024, 2, 29, 22, 0),
    120,
    wh_leap,
    set(),
    [((2024, 2, 29, 23, 0), (2024, 3, 1, 1, 0))],
) == (2024, 3, 1, 2, 0)

# 3. Multiple overlapping blackouts punching 2 holes inside a single shift + start inside blackout
wh3 = {2: [((8, 0), (18, 0))]}  # Wednesday 2024-05-01
b3 = [
    ((2024, 5, 1, 8, 30), (2024, 5, 1, 10, 0)),
    ((2024, 5, 1, 9, 30), (2024, 5, 1, 11, 0)),   # merges to [8:30, 11:00)
    ((2024, 5, 1, 12, 0), (2024, 5, 1, 13, 0)),
]
# Start at 09:00 (inside blackout) with sla=0 -> snaps to 11:00!
assert calc_sla_deadline((2024, 5, 1, 9, 0), 0, wh3, set(), b3) == (2024, 5, 1, 11, 0)
# Start at 08:15 with sla=120m -> 15m (8:15-8:30) + 60m (11:00-12:00) + 45m (13:00-13:45) -> 13:45!
assert calc_sla_deadline((2024, 5, 1, 8, 15), 120, wh3, set(), b3) == (2024, 5, 1, 13, 45)

# 4. Invalid inputs
try:
    calc_sla_deadline((2024, 1, 1, 9, 0), -5, wh, set(), [])
    assert False
except ValueError:
    pass
try:
    calc_sla_deadline((2024, 1, 1, 9, 0), 10, {}, set(), [])
    assert False
except ValueError:
    pass
""",
        "gold_solution": """import datetime

def _merge_intervals(ivs: list) -> list:
    if not ivs:
        return []
    ivs = sorted(ivs)
    out = [list(ivs[0])]
    for s, e in ivs[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return [(s, e) for s, e in out if s < e]

def _subtract_intervals(base: list, cuts: list) -> list:
    res = base
    for cs, ce in cuts:
        if cs >= ce:
            continue
        nxt = []
        for s, e in res:
            if ce <= s or cs >= e:
                nxt.append((s, e))
            else:
                if s < cs:
                    nxt.append((s, cs))
                if ce < e:
                    nxt.append((ce, e))
        res = nxt
    return res

def calc_sla_deadline(start: tuple, sla_minutes: int, weekly_hours: dict, holidays: set, blackouts: list) -> tuple:
    if sla_minutes < 0:
        raise ValueError("sla_minutes must be non-negative")

    norm_wh = {}
    has_any = False
    for wd, shifts in weekly_hours.items():
        day_ivs = []
        for (sh, sm), (eh, em) in shifts:
            a = sh * 60 + sm
            b = eh * 60 + em
            if b > a:
                day_ivs.append((a, b))
        merged = _merge_intervals(day_ivs)
        if merged:
            norm_wh[wd] = merged
            has_any = True
    if not has_any:
        raise ValueError("No working hours configured")

    norm_blackouts = []
    for bs, be in blackouts:
        ds = datetime.datetime(*bs)
        de = datetime.datetime(*be)
        if de > ds:
            norm_blackouts.append((ds, de))
    norm_blackouts = _merge_intervals(norm_blackouts)

    start_dt = datetime.datetime(*start)
    cur_date = start_dt.date()
    rem = sla_minutes

    while True:
        key = (cur_date.year, cur_date.month, cur_date.day)
        wd = cur_date.weekday()
        if key not in holidays and wd in norm_wh:
            day_base = datetime.datetime(cur_date.year, cur_date.month, cur_date.day, 0, 0)
            day_end = day_base + datetime.timedelta(days=1)
            active = [
                (day_base + datetime.timedelta(minutes=a), day_base + datetime.timedelta(minutes=b))
                for a, b in norm_wh[wd]
            ]
            # Clip against start_dt
            clipped = []
            for s, e in active:
                if e <= start_dt:
                    continue
                clipped.append((max(s, start_dt), e))
            # Subtract overlapping blackouts
            day_cuts = []
            for bs, be in norm_blackouts:
                if be <= day_base or bs >= day_end:
                    continue
                day_cuts.append((max(bs, day_base), min(be, day_end)))
            avail = _subtract_intervals(clipped, day_cuts)

            for s, e in avail:
                if rem == 0:
                    return (s.year, s.month, s.day, s.hour, s.minute)
                dur = int((e - s).total_seconds() // 60)
                if dur >= rem:
                    fin = s + datetime.timedelta(minutes=rem)
                    return (fin.year, fin.month, fin.day, fin.hour, fin.minute)
                rem -= dur

        cur_date += datetime.timedelta(days=1)
""",
    })

    # 3. Fuzzy Unified Diff Patch Applier (Multi-Hunk + Cumulative Offset + Spiral Fuzzing)
    tasks.append({
        "task_id": "test_hard_03",
        "split": "test_hard",
        "category": "hard_synth",
        "difficulty": "very_hard",
        "entry_point": "apply_unified_patch",
        "prompt": """Implement `apply_unified_patch(orig_lines: list[str], patch_text: str, max_fuzz: int = 3) -> list[str]`.

Apply a standard unified diff (`patch_text`, containing one or more `@@ -old_start[,old_count] +new_start[,new_count] @@` hunks; optional `---`/`+++` header lines before the first hunk should be ignored) to `orig_lines` and return the patched list of lines WITHOUT mutating `orig_lines`.

Exact rules:
1. Hunk header `@@ -old_start[,old_count] +new_start[,new_count] @@` (optional trailing text after the closing `@@`):
   - If `,old_count` is omitted, `old_count = 1`; same for `new_count`.
   - Line prefix inside each hunk: `' '` (context, belongs to both old & new), `'-'` (deleted from old), `'+'` (added to new).
   - Verify hunk line counts: number of `' '` + `'-'` lines MUST equal `old_count`, and `' '` + `'+'` lines MUST equal `new_count` (else raise `ValueError`).
2. **Expected 0-based target index & cumulative drift**:
   - Maintain cumulative `offset = 0` updated after each applied hunk by `offset += (new_count - old_count)`.
   - Also track `min_pos = 0` (the index in the *current* working document right after the previous applied hunk — subsequent hunks MUST NOT overlap earlier hunks, i.e., match index `>= min_pos`!).
   - For a hunk with `old_count == 0` (pure insertion): `old_start == 0` targets index `0`, otherwise `old_start` means *after* 1-based line `old_start`, i.e., base 0-based index `old_start + offset`!
   - For a hunk with `old_count > 0`: base 0-based index is `(old_start - 1) + offset`.
3. **Spiral fuzz search**:
   - Let `expected_old` be the list of lines expected in the document (`' '` and `'-'` lines in hunk order).
   - Search candidate start indices `cand = base + delta` for `delta` in `[0, +1, -1, +2, -2, ..., +max_fuzz, -max_fuzz]`.
   - A `cand` is valid iff `min_pos <= cand <= len(doc) - len(expected_old)` and `doc[cand : cand + len(expected_old)] == expected_old`.
   - Apply at the FIRST valid `cand` (smallest `|delta|`, preferring `+delta` over `-delta` on tie): replace `doc[cand : cand + len(expected_old)]` with `new_lines` (`' '` and `'+'` lines), update `offset = (cand - base) + offset + (new_count - old_count)`? CAREFUL: let's specify cumulative offset cleanly: `offset` tracks the **actual shift** of subsequent lines: `actual_delta = cand - base`, so after replacement `offset += actual_delta + (new_count - old_count)` (Wait: `cand` was `orig_base + old_offset + actual_delta`; subsequent hunks in the same file shifted by the same drift `actual_delta` plus `(new_count - old_count)`, i.e., `offset += actual_delta + (new_count - old_count)`!), and `min_pos = cand + len(new_lines)`.
   - If NO valid `cand` matches within `max_fuzz`, raise `ValueError("Hunk failed to apply")`!""",
        "public_tests": """orig = ["a", "b", "c", "d", "e"]
patch = '''--- a/f.txt
+++ b/f.txt
@@ -2,3 +2,4 @@
 b
-c
+C1
+C2
 d
'''
assert apply_unified_patch(orig, patch) == ["a", "b", "C1", "C2", "d", "e"]
assert orig == ["a", "b", "c", "d", "e"]
""",
        "hidden_tests": r"""# 1. Multi-hunk with shifted file (+2 lines inserted at top of file) -> hunk 1 fuzzes by +2, hunk 2 inherits drift!
orig1 = ["H1", "H2", "a", "b", "c", "d", "e", "f", "g", "h"]
patch1 = '''@@ -1,3 +1,4 @@
 a
-b
+B1
+B2
 c
@@ -6,3 +7,2 @@
 f
-g
 h
'''
# Hunk 1: base=0, finds ["a","b","c"] at cand=2 (actual_delta=+2). Replaces with ["a","B1","B2","c"] (len+1).
# Now offset = +2 + 1 = +3! Hunk 2 has old_start=6 -> base = 5 + 3 = 8 -> doc[8:11] == ["f","g","h"] exact hit!
assert apply_unified_patch(orig1, patch1, max_fuzz=3) == ["H1", "H2", "a", "B1", "B2", "c", "d", "e", "f", "h"]

# 2. Pure insertion (old_count=0) at start of empty file (-0,0 +1,2) and after line 2 (-2,0 +3,1)
assert apply_unified_patch([], "@@ -0,0 +1,2 @@\n+x\n+y\n") == ["x", "y"]
assert apply_unified_patch(["a", "b", "c"], "@@ -2,0 +3,1 @@\n+MID\n") == ["a", "b", "MID", "c"]

# 3. Tie-breaking on spiral fuzz: +1 preferred over -1 when both match!
orig3 = ["x", "x", "x", "x"]
patch3 = "@@ -2 +2 @@\n-x\n+Y\n"
# Actually delta=0 matches at idx=1! Now make idx=1 mismatch so +1 (idx=2) and -1 (idx=0) both match:
orig3b = ["x", "z", "x", "w"]
assert apply_unified_patch(orig3b, patch3, max_fuzz=2) == ["x", "z", "Y", "w"]

# 4. Non-overlap guard: second hunk cannot match earlier than end of first hunk!
orig4 = ["k", "k", "k"]
patch4 = "@@ -2,1 +2,1 @@\n-k\n+A\n@@ -2,1 +2,1 @@\n-k\n+B\n"
# Hunk 1 matches idx=1 -> ["k","A","k"], min_pos=2. Hunk 2 base=1 -> delta=0(1<min_pos), +1(idx=2) matches! -> ["k","A","B"]
assert apply_unified_patch(orig4, patch4, max_fuzz=2) == ["k", "A", "B"]

# 5. Malformed hunk counts & unmatchable hunk raise ValueError
for bad_p in [
    "@@ -1,3 +1,2 @@\n a\n-b\n",
    "@@ -1,2 +1,2 @@\n nope\n-x\n+y\n",
]:
    try:
        apply_unified_patch(["a", "b", "c"], bad_p, max_fuzz=1)
        assert False
    except ValueError:
        pass
""",
        "gold_solution": """import re

_HUNK_RE = re.compile(r"^@@ -(\\d+)(?:,(\\d+))? \\+(\\d+)(?:,(\\d+))? @@")

def apply_unified_patch(orig_lines: list, patch_text: str, max_fuzz: int = 3) -> list:
    raw_lines = patch_text.splitlines()
    hunks = []
    i = 0
    n = len(raw_lines)
    while i < n:
        line = raw_lines[i]
        m = _HUNK_RE.match(line)
        if not m:
            if line.startswith(("--- ", "+++ ", "diff ", "index ")) or not hunks and line == "":
                i += 1
                continue
            raise ValueError(f"Unexpected line outside hunk: {line}")
        old_start = int(m.group(1))
        old_count = int(m.group(2)) if m.group(2) is not None else 1
        new_start = int(m.group(3))
        new_count = int(m.group(4)) if m.group(4) is not None else 1
        i += 1
        old_blk = []
        new_blk = []
        while i < n and not _HUNK_RE.match(raw_lines[i]):
            hl = raw_lines[i]
            if hl.startswith(" "):
                old_blk.append(hl[1:])
                new_blk.append(hl[1:])
            elif hl.startswith("-"):
                old_blk.append(hl[1:])
            elif hl.startswith("+"):
                new_blk.append(hl[1:])
            elif hl.startswith("\\\\"):
                pass
            elif hl == "" and len(old_blk) == old_count and len(new_blk) == new_count:
                pass
            else:
                raise ValueError(f"Invalid hunk body line: {hl!r}")
            i += 1
        if len(old_blk) != old_count or len(new_blk) != new_count:
            raise ValueError("Hunk line count mismatch")
        hunks.append((old_start, old_count, new_start, new_count, old_blk, new_blk))

    doc = list(orig_lines)
    offset = 0
    min_pos = 0
    deltas = [0]
    for d in range(1, max_fuzz + 1):
        deltas.append(d)
        deltas.append(-d)

    for old_start, old_count, _, new_count, old_blk, new_blk in hunks:
        if old_count == 0:
            base = (0 if old_start == 0 else old_start) + offset
        else:
            base = (old_start - 1) + offset

        matched_pos = None
        for d in deltas:
            cand = base + d
            if cand < min_pos or cand > len(doc) - old_count:
                continue
            if doc[cand:cand + old_count] == old_blk:
                matched_pos = cand
                break
        if matched_pos is None:
            raise ValueError("Hunk failed to apply")

        actual_delta = matched_pos - base
        doc[matched_pos:matched_pos + old_count] = new_blk
        offset += actual_delta + (new_count - old_count)
        min_pos = matched_pos + new_count

    return doc
""",
    })

    # 4. Lower-Bounded Minimum-Cost Maximum-Flow (kept: H0 failed AssertionError!)
    tasks.append({
        "task_id": "test_hard_04",
        "split": "test_hard",
        "category": "hard_synth",
        "difficulty": "very_hard",
        "entry_point": "solve_bounded_mcmf",
        "prompt": """Implement `solve_bounded_mcmf(n: int, s: int, t: int, edges: list[tuple[int, int, int, int, int]]) -> tuple[int, int] | None`.

You are given a directed graph with `n` vertices (`0 .. n-1`), distinct source `s` and sink `t`, and a list of directed edges `(u, v, low, high, cost)`:
- Flow `f_e` on edge `e` must satisfy `0 <= low <= f_e <= high`.
- `cost` is an integer cost per unit of flow (may be negative or zero; guaranteed no negative-cost directed cycles in the original graph, though residual edges have negated costs).
- Flow conservation holds at every vertex `v not in {s, t}`.
- Parallel edges between the same pair `(u, v)` are allowed.
- Determine if a feasible `s -> t` flow exists. If NO feasible flow exists, return `None`.
- If feasible, return `(max_flow, min_cost)` where `max_flow` is the MAXIMUM possible net flow leaving `s` (entering `t`) among all feasible flows, and `min_cost` is the MINIMUM total cost `sum(f_e * cost_e)` achievable at that `max_flow` (maximize flow first, then minimize cost; include mandatory `low` flow costs).""",
        "public_tests": """edges = [(0, 1, 2, 5, 3), (1, 2, 1, 4, 2), (0, 2, 0, 3, 10)]
assert solve_bounded_mcmf(3, 0, 2, edges) == (7, 4 * 3 + 4 * 2 + 3 * 10)
assert solve_bounded_mcmf(3, 0, 2, [(0, 1, 5, 5, 1), (1, 2, 0, 3, 1)]) is None
""",
        "hidden_tests": """edges1 = [
    (0, 1, 2, 4, 10),
    (0, 2, 0, 4, 1),
    (1, 3, 2, 3, 1),
    (2, 3, 0, 5, 1),
    (2, 1, 0, 2, 0),
]
assert solve_bounded_mcmf(4, 0, 3, edges1) == (7, 41)

edges2 = [
    (0, 1, 1, 3, -5),
    (0, 1, 0, 2, 2),
    (1, 2, 0, 2, 1),
    (2, 1, 1, 2, 1),
    (1, 3, 0, 5, 3),
]
assert solve_bounded_mcmf(4, 0, 3, edges2) == (5, 6)

edges3 = [
    (1, 2, 2, 3, 4),
    (2, 1, 2, 3, 1),
    (0, 1, 0, 0, 1),
    (2, 3, 0, 0, 1),
]
assert solve_bounded_mcmf(4, 0, 3, edges3) == (0, 10)

edges4 = [
    (0, 1, 0, 10, 1),
    (1, 2, 4, 4, 1),
    (2, 3, 0, 10, 1),
    (1, 3, 0, 1, 1),
    (0, 2, 0, 1, 1),
]
assert solve_bounded_mcmf(4, 0, 3, edges4) == (6, 16)
assert solve_bounded_mcmf(2, 0, 1, [(0, 1, 4, 2, 1)]) is None
""",
        "gold_solution": """from collections import deque

class _MCMF:
    def __init__(self, n: int):
        self.n = n
        self.adj = [[] for _ in range(n)]

    def add_edge(self, u: int, v: int, cap: int, cost: int):
        fwd = [v, cap, cost, len(self.adj[v])]
        rev = [u, 0, -cost, len(self.adj[u])]
        self.adj[u].append(fwd)
        self.adj[v].append(rev)
        return fwd

    def spfa_min_cost_max_flow(self, s: int, t: int):
        INF = 10**18
        total_flow = 0
        total_cost = 0
        while True:
            dist = [INF] * self.n
            in_q = [False] * self.n
            parent_v = [-1] * self.n
            parent_e = [-1] * self.n
            dist[s] = 0
            q = deque([s])
            in_q[s] = True
            while q:
                u = q.popleft()
                in_q[u] = False
                du = dist[u]
                for idx, (v, cap, cost, _) in enumerate(self.adj[u]):
                    if cap > 0 and du + cost < dist[v]:
                        dist[v] = du + cost
                        parent_v[v] = u
                        parent_e[v] = idx
                        if not in_q[v]:
                            q.append(v)
                            in_q[v] = True
            if dist[t] == INF:
                break
            push = INF
            cur = t
            while cur != s:
                pv = parent_v[cur]
                pe = parent_e[cur]
                push = min(push, self.adj[pv][pe][1])
                cur = pv
            cur = t
            while cur != s:
                pv = parent_v[cur]
                pe = parent_e[cur]
                edge = self.adj[pv][pe]
                edge[1] -= push
                self.adj[cur][edge[3]][1] += push
                cur = pv
            total_flow += push
            total_cost += push * dist[t]
        return total_flow, total_cost

def solve_bounded_mcmf(n: int, s: int, t: int, edges: list):
    INF = 10**12
    SS = n
    TT = n + 1
    g = _MCMF(n + 2)
    bal = [0] * n
    base_cost = 0

    for u, v, lo, hi, cost in edges:
        if lo < 0 or hi < lo:
            return None
        if cost < 0:
            base_cost += hi * cost
            bal[u] -= hi
            bal[v] += hi
            if hi > lo:
                g.add_edge(v, u, hi - lo, -cost)
        else:
            base_cost += lo * cost
            bal[u] -= lo
            bal[v] += lo
            if hi > lo:
                g.add_edge(u, v, hi - lo, cost)

    ts_edge = g.add_edge(t, s, INF, 0)
    ts_rev = g.adj[s][ts_edge[3]]

    need = 0
    for i in range(n):
        if bal[i] > 0:
            g.add_edge(SS, i, bal[i], 0)
            need += bal[i]
        elif bal[i] < 0:
            g.add_edge(i, TT, -bal[i], 0)

    flow1, cost1 = g.spfa_min_cost_max_flow(SS, TT)
    if flow1 != need:
        return None

    init_flow = ts_rev[1]
    ts_edge[1] = 0
    ts_rev[1] = 0
    for e in g.adj[SS]:
        e[1] = 0
        g.adj[e[0]][e[3]][1] = 0
    for e in g.adj[TT]:
        e[1] = 0
        g.adj[e[0]][e[3]][1] = 0

    flow2, cost2 = g.spfa_min_cost_max_flow(s, t)
    return (init_flow + flow2, base_cost + cost1 + cost2)
""",
    })

    # 5. Stratified Datalog with Negation Fixpoint Evaluator
    tasks.append({
        "task_id": "test_hard_05",
        "split": "test_hard",
        "category": "hard_synth",
        "difficulty": "very_hard",
        "entry_point": "eval_stratified_datalog",
        "prompt": """Implement `eval_stratified_datalog(facts: dict[str, set[tuple]], rules: list[str]) -> dict[str, set[tuple]]`.

Evaluate a Datalog program with stratified negation (`not`) and inequality (`!=`) to its unique stratified least fixpoint.

Syntax & Rules:
- `facts`: initial EDB relations mapping `pred_name -> set of tuples` (constants are strings or ints). Do NOT mutate caller's sets.
- Each rule in `rules` has form: `head_pred(t1, ..., tk) :- body_lit1, body_lit2, ... .` (trailing `.` optional; whitespace flexible).
  - Terms `t`:
    - Variable: starts with uppercase letter (`X`, `Y1`) or wildcard `_` (each `_` is a fresh anonymous variable in body; `_` is NOT allowed in head!).
    - String constant: single-quoted `'abc'` (value `"abc"`).
    - Integer constant: `-?\\d+` (value `int`).
  - Body literals:
    - Positive atom: `pred(t1, ..., tk)`
    - Negative atom: `not pred(t1, ..., tk)`
    - Inequality: `t1 != t2` (or `t1 = t2`)
- **Validation (MUST raise `ValueError`)**:
  1. **Range-restriction (Safety)**: Every variable appearing in the head, in ANY `not` literal, or in ANY `!=` / `=` constraint MUST appear in at least one **positive** body atom (anonymous `_` in a negative atom is allowed—it checks whether ANY tuple matches the remaining bound positions, e.g. `not edge(X, _)` means X has no outgoing edge!).
  2. **Stratifiability**: Build the predicate dependency graph where `head -> body_pred` has a positive edge (for positive body atoms) and a **negative** edge (for `not body_pred`). If ANY strongly connected component (cycle) contains a negative edge, the program is unstratifiable -> raise `ValueError("Unstratifiable program")`!
- **Evaluation**:
  - Partition predicates into strata in topological order (so any `not q(...)` is evaluated ONLY AFTER `q`'s entire stratum has converged to its full fixpoint!).
  - Within each stratum, iterate all rules of that stratum to fixpoint (handles positive recursion such as transitive closure!).
  - Return dict mapping every predicate appearing in `facts` or any rule head to its final `set[tuple]` (even if empty!).""",
        "public_tests": """facts = {"node": {("a",), ("b",), ("c",)}, "edge": {("a", "b")}}
rules = [
    "reach(X, Y) :- edge(X, Y).",
    "reach(X, Z) :- reach(X, Y), edge(Y, Z).",
    "unreach(X) :- node(X), not reach('a', X), X != 'a'.",
]
res = eval_stratified_datalog(facts, rules)
assert res["reach"] == {("a", "b")}
assert res["unreach"] == {("c",)}
""",
        "hidden_tests": """# 1. Multi-stratum negation chain + wildcard in negative literal (`not edge(X, _)` = sink nodes!)
facts1 = {
    "node": {("a",), ("b",), ("c",), ("d",), ("e",)},
    "edge": {("a", "b"), ("b", "c"), ("c", "b"), ("d", "e")},
}
rules1 = [
    "reach(X, Y) :- edge(X, Y).",
    "reach(X, Z) :- reach(X, Y), edge(Y, Z).",
    "in_cycle(X) :- reach(X, X).",
    "sink(X) :- node(X), not edge(X, _).",
    "can_reach_sink(X) :- sink(X).",
    "can_reach_sink(X) :- reach(X, Y), sink(Y).",
    "trapped(X) :- node(X), not can_reach_sink(X).",
]
r1 = eval_stratified_datalog(facts1, rules1)
assert r1["in_cycle"] == {("b",), ("c",)}
assert r1["sink"] == {("e",)}
assert r1["can_reach_sink"] == {("d",), ("e",)}
assert r1["trapped"] == {("a",), ("b",), ("c",)}

# 2. Integer constants, equality, self-join, and empty-result IDB predicate present in output!
facts2 = {"p": {(1, 2), (2, 3), (3, 1)}}
rules2 = [
    "self_loop(X) :- p(X, X).",
    "two_hop(X, Z) :- p(X, Y), p(Y, Z), X != Z.",
    "not_self(X) :- p(X, _), not self_loop(X).",
]
r2 = eval_stratified_datalog(facts2, rules2)
assert r2["self_loop"] == set()
assert r2["two_hop"] == {(1, 3), (2, 1), (3, 2)}
assert r2["not_self"] == {(1,), (2,), (3,)}

# 3. Unstratifiable negative cycle (direct and indirect) MUST raise ValueError!
for bad_rules in [
    ["p(X) :- node(X), not p(X)."],
    ["a(X) :- node(X), not b(X).", "b(X) :- node(X), a(X)."],  # a -neg-> b -pos-> a is a negative cycle!
]:
    try:
        eval_stratified_datalog({"node": {("x",)}}, bad_rules)
        assert False, f"Unstratifiable must raise ValueError: {bad_rules}"
    except ValueError:
        pass

# 4. Unsafe / non-range-restricted rules MUST raise ValueError!
for unsafe_rules in [
    ["bad(X, Y) :- node(X)."],                    # Y unbound
    ["bad(X) :- not node(X)."],                   # X only in negative lit
    ["bad(X) :- node(X), X != Y."],               # Y unbound in !=
    ["bad(_) :- node(X)."],                       # wildcard in head
]:
    try:
        eval_stratified_datalog({"node": {("x",)}}, unsafe_rules)
        assert False, f"Unsafe rule must raise ValueError: {unsafe_rules}"
    except ValueError:
        pass
""",
        "gold_solution": r"""import re

_ATOM_RE = re.compile(r"^\s*(not\s+)?([a-z][a-zA-Z0-9_]*)\s*\(([^)]*)\)\s*$")
_CMP_RE = re.compile(r"^\s*([^\s!=]+)\s*(!=|=)\s*([^\s!=]+)\s*$")

def _parse_term(tok: str):
    tok = tok.strip()
    if tok == "_":
        return ("WILD", "_")
    if len(tok) >= 2 and tok[0] == "'" and tok[-1] == "'":
        return ("CONST", tok[1:-1])
    if re.match(r"^-?\d+$", tok):
        return ("CONST", int(tok))
    if re.match(r"^[A-Z][a-zA-Z0-9_]*$", tok):
        return ("VAR", tok)
    raise ValueError(f"Invalid term: {tok!r}")

def _split_top_commas(s: str) -> list:
    parts = []
    buf = []
    depth = 0
    in_str = False
    for ch in s:
        if ch == "'":
            in_str = not in_str
            buf.append(ch)
        elif not in_str:
            if ch == "(":
                depth += 1
                buf.append(ch)
            elif ch == ")":
                depth -= 1
                buf.append(ch)
            elif ch == "," and depth == 0:
                parts.append("".join(buf).strip())
                buf = []
            else:
                buf.append(ch)
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts

def _parse_rule(rule_str: str):
    s = rule_str.strip()
    if s.endswith("."):
        s = s[:-1].strip()
    if ":-" not in s:
        raise ValueError(f"Missing ':-' in rule: {rule_str}")
    head_s, body_s = s.split(":-", 1)
    hm = _ATOM_RE.match(head_s)
    if not hm or hm.group(1):
        raise ValueError(f"Invalid head: {head_s}")
    hpred = hm.group(2)
    hterms = [_parse_term(x) for x in _split_top_commas(hm.group(3))] if hm.group(3).strip() else []
    if any(k == "WILD" for k, _ in hterms):
        raise ValueError("Wildcard '_' not allowed in rule head")

    pos_lits = []
    neg_lits = []
    cmps = []
    for lit_s in _split_top_commas(body_s):
        am = _ATOM_RE.match(lit_s)
        if am:
            is_neg = bool(am.group(1))
            pred = am.group(2)
            terms = [_parse_term(x) for x in _split_top_commas(am.group(3))] if am.group(3).strip() else []
            if is_neg:
                neg_lits.append((pred, terms))
            else:
                pos_lits.append((pred, terms))
        else:
            cm = _CMP_RE.match(lit_s)
            if not cm:
                raise ValueError(f"Invalid body literal: {lit_s}")
            cmps.append((cm.group(2), _parse_term(cm.group(1)), _parse_term(cm.group(3))))

    # Range-restriction (safety) check
    pos_vars = {v for _, ts in pos_lits for k, v in ts if k == "VAR"}
    head_vars = {v for k, v in hterms if k == "VAR"}
    neg_vars = {v for _, ts in neg_lits for k, v in ts if k == "VAR"}
    cmp_vars = {v for _, a, b in cmps for k, v in (a, b) if k == "VAR"}
    if not (head_vars <= pos_vars and neg_vars <= pos_vars and cmp_vars <= pos_vars):
        raise ValueError(f"Unsafe rule (unbound variable): {rule_str}")

    return (hpred, hterms, pos_lits, neg_lits, cmps)

def eval_stratified_datalog(facts: dict, rules: list) -> dict:
    db = {p: set(ts) for p, ts in facts.items()}
    parsed = [_parse_rule(r) for r in rules]

    preds = set(db.keys())
    deps = {}  # u -> list of (v, is_neg) where u depends on v
    for hpred, _, pos_lits, neg_lits, _ in parsed:
        preds.add(hpred)
        db.setdefault(hpred, set())
        deps.setdefault(hpred, [])
        for pp, _ in pos_lits:
            preds.add(pp)
            deps[hpred].append((pp, False))
        for np, _ in neg_lits:
            preds.add(np)
            deps[hpred].append((np, True))
    for p in preds:
        deps.setdefault(p, [])

    # Tarjan SCC on predicate dependency graph (u -> v means u needs v first)
    idx_cnt = [0]
    indices = {}
    low = {}
    on_stk = set()
    stk = []
    sccs = []
    comp_of = {}

    def dfs(u):
        indices[u] = low[u] = idx_cnt[0]
        idx_cnt[0] += 1
        stk.append(u)
        on_stk.add(u)
        for v, _ in deps[u]:
            if v not in indices:
                dfs(v)
                low[u] = min(low[u], low[v])
            elif v in on_stk:
                low[u] = min(low[u], indices[v])
        if low[u] == indices[u]:
            cid = len(sccs)
            comp = []
            while True:
                w = stk.pop()
                on_stk.remove(w)
                comp_of[w] = cid
                comp.append(w)
                if w == u:
                    break
            sccs.append(comp)

    for p in sorted(preds):
        if p not in indices:
            dfs(p)

    # Check for any negative edge inside an SCC
    for u, edges in deps.items():
        for v, is_neg in edges:
            if is_neg and comp_of[u] == comp_of[v]:
                raise ValueError(f"Unstratifiable negative cycle involving {u} and {v}")

    # Note: Tarjan outputs SCCs in reverse topological order of u->v, i.e., dependencies v come BEFORE u!
    rules_by_comp = {cid: [] for cid in range(len(sccs))}
    for rule in parsed:
        rules_by_comp[comp_of[rule[0]]].append(rule)

    def eval_term(t, env):
        return t[1] if t[0] == "CONST" else env[t[1]]

    def matches_neg(pred, terms, env) -> bool:
        for tup in db.get(pred, ()):
            if len(tup) != len(terms):
                continue
            ok = True
            for (tk, tv), val in zip(terms, tup):
                if tk == "WILD":
                    continue
                if tk == "CONST" and tv != val:
                    ok = False
                    break
                if tk == "VAR" and env[tv] != val:
                    ok = False
                    break
            if ok:
                return True
        return False

    for cid in range(len(sccs)):
        crules = rules_by_comp[cid]
        if not crules:
            continue
        changed = True
        while changed:
            changed = False
            for hpred, hterms, pos_lits, neg_lits, cmps in crules:
                envs = [{}]
                for pp, pterms in pos_lits:
                    next_envs = []
                    rels = db.get(pp, ())
                    for env in envs:
                        for tup in rels:
                            if len(tup) != len(pterms):
                                continue
                            nenv = dict(env)
                            ok = True
                            for (tk, tv), val in zip(pterms, tup):
                                if tk == "WILD":
                                    continue
                                if tk == "CONST":
                                    if tv != val:
                                        ok = False
                                        break
                                else:
                                    if tv in nenv:
                                        if nenv[tv] != val:
                                            ok = False
                                            break
                                    else:
                                        nenv[tv] = val
                            if ok:
                                next_envs.append(nenv)
                    envs = next_envs
                    if not envs:
                        break
                for env in envs:
                    ok = True
                    for op, a, b in cmps:
                        va, vb = eval_term(a, env), eval_term(b, env)
                        if (op == "!=" and va == vb) or (op == "=" and va != vb):
                            ok = False
                            break
                    if not ok:
                        continue
                    for np, nterms in neg_lits:
                        if matches_neg(np, nterms, env):
                            ok = False
                            break
                    if not ok:
                        continue
                    htup = tuple(eval_term(t, env) for t in hterms)
                    if htup not in db[hpred]:
                        db[hpred].add(htup)
                        changed = True

    return {p: set(db.get(p, set())) for p in db}
""",
    })

    return tasks
