"""18 hard in-distribution tasks for D_evo (inner-loop evolution set)."""

from typing import Dict, List


def get_evo_tasks() -> List[Dict]:
    tasks: List[Dict] = []

    # ------------------------------------------------------------------
    # evo_01: Expression Evaluator (precedence, right-assoc ^, unary, ternary short-circuit)
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "evo_01",
        "split": "evo",
        "category": "parser_dsl",
        "difficulty": "hard",
        "entry_point": "eval_expr",
        "prompt": """Implement `eval_expr(expr: str, env: dict[str, int] | None = None) -> int`.

Grammar & exact semantics (integer arithmetic only):
1. Literals: non-negative decimal integers (`0`, `42`) and identifier variables `[A-Za-z_][A-Za-z0-9_]*` looked up in `env` (raise `KeyError` if undefined).
2. Precedence from LOWEST to HIGHEST:
   - Ternary conditional (right-associative, SHORT-CIRCUITING): `cond ? true_expr : false_expr`.
     Evaluates `cond`; if non-zero evaluates ONLY `true_expr`, else ONLY `false_expr`.
   - Comparison (non-chaining left-to-right, returns `1` or `0`): `==`, `!=`, `<`, `<=`, `>`, `>=`.
   - Addition / Subtraction (left-associative): `+`, `-`.
   - Multiplication / Division / Modulo (left-associative): `*`, `/`, `%`.
     * `/` MUST truncate toward zero (e.g., `-7 / 2 == -3`, `7 / -2 == -3`). Raise `ZeroDivisionError` on `/ 0`.
     * `%` MUST follow truncated division: `a % b == a - (a / b) * b` (so `-7 % 2 == -1`, `7 % -2 == 1`). Raise `ZeroDivisionError` on `% 0`.
   - Unary prefix (right-associative): `+x`, `-x` (binds LOOSER than `^`, so `-2^2 == -4`, `--3 == 3`, `-(2^2) == -4`).
   - Exponentiation (right-associative): `^` (binds TIGHTER than unary minus on base, while exponent allows unary prefix: `2^3^2 == 512`, `(-2)^2 == 4`, `2^-1` raises `ValueError` for negative exponent).
   - Parentheses `( ... )`.
3. Invalid syntax, trailing tokens, or empty input MUST raise `ValueError`.""",
        "public_tests": """assert eval_expr("1 + 2 * 3") == 7
assert eval_expr("0 ? 1 / 0 : 5 + 2") == 7
""",
        "hidden_tests": """assert eval_expr("-2 ^ 2") == -4
assert eval_expr("(-2) ^ 2") == 4
assert eval_expr("2 ^ 3 ^ 2") == 512
assert eval_expr("-7 / 2") == -3
assert eval_expr("7 / -2") == -3
assert eval_expr("-7 % 2") == -1
assert eval_expr("7 % -2") == 1
assert eval_expr("--5 + +3") == 8
assert eval_expr("1 ? 2 : 3 ? 4 : 5") == 2
assert eval_expr("0 ? 1 : 0 ? 2 : 9") == 9
assert eval_expr("a < b ? b - a : a - b", {"a": 10, "b": 4}) == 6
assert eval_expr("1 == 1 ? (2 != 3 ? 10 : 20) : 30") == 10
for bad_expr, exc in [("2 ^ -1", ValueError), ("1 / 0", ZeroDivisionError), ("5 % 0", ZeroDivisionError), ("x + 1", KeyError), ("1 + * 2", ValueError), ("(1 + 2", ValueError), ("", ValueError)]:
    try:
        eval_expr(bad_expr, {})
        assert False, f"Expected {exc} for {bad_expr}"
    except exc:
        pass
""",
        "gold_solution": """import re

def eval_expr(expr: str, env=None) -> int:
    env = {} if env is None else dict(env)
    token_spec = re.compile(r"\\s*(?:(\\d+)|([A-Za-z_][A-Za-z0-9_]*)|(==|!=|<=|>=|[+\\-*/%^()?:<>])|(.))")
    tokens = []
    for m in token_spec.finditer(expr):
        num, ident, op, bad = m.groups()
        if bad is not None:
            raise ValueError(f"Unexpected char: {bad}")
        if num is not None:
            tokens.append(("NUM", int(num)))
        elif ident is not None:
            tokens.append(("ID", ident))
        else:
            tokens.append(("OP", op))
    if not tokens:
        raise ValueError("Empty expression")
    pos = 0

    def peek():
        return tokens[pos] if pos < len(tokens) else None

    def consume(expected=None):
        nonlocal pos
        tok = peek()
        if tok is None:
            raise ValueError("Unexpected end of input")
        if expected is not None and tok != expected:
            raise ValueError(f"Expected {expected}, got {tok}")
        pos += 1
        return tok

    def parse_ternary(eval_flag: bool) -> int:
        cond = parse_cmp(eval_flag)
        if peek() == ("OP", "?"):
            consume()
            t_val = parse_ternary(eval_flag and (cond != 0))
            consume(("OP", ":"))
            f_val = parse_ternary(eval_flag and (cond == 0))
            return t_val if (eval_flag and cond != 0) else f_val
        return cond

    def parse_cmp(eval_flag: bool) -> int:
        val = parse_add(eval_flag)
        while peek() and peek()[0] == "OP" and peek()[1] in ("==", "!=", "<", "<=", ">", ">="):
            op = consume()[1]
            rhs = parse_add(eval_flag)
            if eval_flag:
                if op == "==": val = int(val == rhs)
                elif op == "!=": val = int(val != rhs)
                elif op == "<": val = int(val < rhs)
                elif op == "<=": val = int(val <= rhs)
                elif op == ">": val = int(val > rhs)
                elif op == ">=": val = int(val >= rhs)
        return val

    def parse_add(eval_flag: bool) -> int:
        val = parse_mul(eval_flag)
        while peek() and peek()[0] == "OP" and peek()[1] in ("+", "-"):
            op = consume()[1]
            rhs = parse_mul(eval_flag)
            if eval_flag:
                val = val + rhs if op == "+" else val - rhs
        return val

    def parse_mul(eval_flag: bool) -> int:
        val = parse_unary(eval_flag)
        while peek() and peek()[0] == "OP" and peek()[1] in ("*", "/", "%"):
            op = consume()[1]
            rhs = parse_unary(eval_flag)
            if eval_flag:
                if op == "*":
                    val = val * rhs
                else:
                    if rhs == 0:
                        raise ZeroDivisionError("division by zero")
                    q = int(val / rhs) if (val * rhs >= 0) else -((-val) // rhs if val < 0 else val // (-rhs))
                    if op == "/":
                        val = q
                    else:
                        val = val - q * rhs
        return val

    def parse_unary(eval_flag: bool) -> int:
        if peek() and peek()[0] == "OP" and peek()[1] in ("+", "-"):
            op = consume()[1]
            v = parse_unary(eval_flag)
            return -v if (eval_flag and op == "-") else v
        return parse_pow(eval_flag)

    def parse_pow(eval_flag: bool) -> int:
        base = parse_primary(eval_flag)
        if peek() == ("OP", "^"):
            consume()
            exp = parse_unary(eval_flag)
            if eval_flag:
                if exp < 0:
                    raise ValueError("Negative exponent")
                return base ** exp
        return base

    def parse_primary(eval_flag: bool) -> int:
        tok = peek()
        if tok is None:
            raise ValueError("Unexpected EOF")
        if tok[0] == "NUM":
            consume()
            return tok[1]
        if tok[0] == "ID":
            consume()
            if not eval_flag:
                return 0
            if tok[1] not in env:
                raise KeyError(tok[1])
            return int(env[tok[1]])
        if tok == ("OP", "("):
            consume()
            val = parse_ternary(eval_flag)
            consume(("OP", ")"))
            return val
        raise ValueError(f"Unexpected token {tok}")

    res = parse_ternary(True)
    if pos != len(tokens):
        raise ValueError("Trailing tokens")
    return res
""",
    })

    # ------------------------------------------------------------------
    # evo_02: Transactional KV Store with Nested Transactions & Named Savepoints
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "evo_02",
        "split": "evo",
        "category": "stateful_sys",
        "difficulty": "hard",
        "entry_point": "TransactionalKV",
        "prompt": """Implement `class TransactionalKV`:

Methods:
- `set(key: str, value) -> None`: sets `key` to `value` (note: `value` itself may be `None`!).
- `get(key: str, default=None)`: returns current value of `key` or `default` if absent/deleted.
- `delete(key: str) -> bool`: deletes `key` if currently present and returns `True`; else `False`.
- `begin() -> None`: starts a new (possibly nested) transaction frame.
- `savepoint(name: str) -> bool`: inside an active transaction, records a named savepoint in the CURRENT innermost transaction frame (if `name` already exists in the current frame, overwrites its position) and returns `True`. If no transaction is active, returns `False`.
- `rollback(name: str | None = None) -> bool`:
  * If no transaction is active, returns `False`.
  * If `name is None`: aborts and pops the entire current innermost transaction frame (discarding its changes and savepoints), returning `True`.
  * If `name` is given: searches ONLY the current innermost transaction frame for savepoint `name`. If not found, returns `False` (making no state change). If found, restores state to that savepoint, KEEPS the transaction frame open, keeps the savepoint `name` itself active (so rolling back to it again works), and discards any savepoints created AFTER `name` in that frame; returns `True`.
- `commit() -> bool`: if no active transaction, returns `False`. Otherwise merges the innermost transaction frame's writes/deletions into its parent frame (or base store if top-level), discards the frame's savepoints, and returns `True`.
- `keys_with_prefix(prefix: str) -> list[str]`: returns sorted list of all currently live (non-deleted) keys starting with `prefix`.""",
        "public_tests": """kv = TransactionalKV()
kv.set("a", 1)
kv.begin()
kv.set("a", 2)
assert kv.get("a") == 2
assert kv.rollback() is True
assert kv.get("a") == 1
""",
        "hidden_tests": """kv = TransactionalKV()
assert kv.commit() is False
assert kv.rollback() is False
assert kv.savepoint("s1") is False
kv.set("x", None)
assert kv.get("x", "MISS") is None
assert kv.keys_with_prefix("x") == ["x"]
kv.begin()
assert kv.delete("x") is True
assert kv.delete("x") is False
assert kv.get("x", "MISS") == "MISS"
assert kv.keys_with_prefix("x") == []
assert kv.savepoint("sp1") is True
kv.set("x", 10)
kv.set("xa", 20)
assert kv.savepoint("sp2") is True
kv.set("xb", 30)
assert kv.rollback("sp1") is True
assert kv.get("x", "MISS") == "MISS"
assert kv.keys_with_prefix("x") == []
assert kv.rollback("sp2") is False
kv.set("xc", 99)
assert kv.rollback("sp1") is True
assert kv.keys_with_prefix("x") == []
# Nested tx
kv.begin()
assert kv.rollback("sp1") is False  # sp1 belongs to outer frame
kv.set("x", 50)
kv.set("y", 60)
assert kv.commit() is True
assert kv.get("x") == 50
assert kv.rollback() is True  # roll back outer frame
assert kv.get("x", "MISS") is None
assert kv.get("y", "MISS") == "MISS"
# Commit deletion to base
kv.begin()
kv.delete("x")
kv.set("z1", 1)
kv.set("z2", 2)
assert kv.commit() is True
assert kv.get("x", "MISS") == "MISS"
assert kv.keys_with_prefix("z") == ["z1", "z2"]
""",
        "gold_solution": """_DELETED = object()

class TransactionalKV:
    def __init__(self):
        self._base = {}
        # Each frame: {"changes": dict[str, Any], "savepoints": list[tuple[str, dict]]}
        self._frames = []

    def _lookup(self, key):
        for frame in reversed(self._frames):
            if key in frame["changes"]:
                return frame["changes"][key]
        return self._base.get(key, _DELETED)

    def set(self, key: str, value) -> None:
        if self._frames:
            self._frames[-1]["changes"][key] = value
        else:
            self._base[key] = value

    def get(self, key: str, default=None):
        val = self._lookup(key)
        return default if val is _DELETED else val

    def delete(self, key: str) -> bool:
        if self._lookup(key) is _DELETED:
            return False
        if self._frames:
            self._frames[-1]["changes"][key] = _DELETED
        else:
            self._base.pop(key, None)
        return True

    def begin(self) -> None:
        self._frames.append({"changes": {}, "savepoints": []})

    def savepoint(self, name: str) -> bool:
        if not self._frames:
            return False
        frame = self._frames[-1]
        snap = dict(frame["changes"])
        frame["savepoints"] = [(n, s) for (n, s) in frame["savepoints"] if n != name]
        frame["savepoints"].append((name, snap))
        return True

    def rollback(self, name=None) -> bool:
        if not self._frames:
            return False
        if name is None:
            self._frames.pop()
            return True
        frame = self._frames[-1]
        for idx, (sp_name, snap) in enumerate(frame["savepoints"]):
            if sp_name == name:
                frame["changes"] = dict(snap)
                frame["savepoints"] = frame["savepoints"][: idx + 1]
                return True
        return False

    def commit(self) -> bool:
        if not self._frames:
            return False
        top = self._frames.pop()
        if self._frames:
            self._frames[-1]["changes"].update(top["changes"])
        else:
            for k, v in top["changes"].items():
                if v is _DELETED:
                    self._base.pop(k, None)
                else:
                    self._base[k] = v
        return True

    def keys_with_prefix(self, prefix: str):
        merged = dict(self._base)
        for frame in self._frames:
            for k, v in frame["changes"].items():
                if v is _DELETED:
                    merged.pop(k, None)
                else:
                    merged[k] = v
        return sorted(k for k in merged if k.startswith(prefix))
""",
    })

    # ------------------------------------------------------------------
    # evo_03: Weighted Job Scheduling with Cooldown, Max Jobs Cap & Strict Tie-Breaking
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "evo_03",
        "split": "evo",
        "category": "algo_constrained",
        "difficulty": "hard",
        "entry_point": "schedule_jobs",
        "prompt": """Implement `schedule_jobs(jobs: list[tuple[str, int, int, int]], gap: int, max_jobs: int) -> tuple[int, list[str]]`.

Each job is `(job_id, start, end, weight)` with `start < end` and positive `weight` (if any job has `weight <= 0`, ignore it).
Select a subset of at most `max_jobs` jobs such that when ordered chronologically `(j_1, j_2, ..., j_m)`, for every consecutive pair:
    `start(j_{r+1}) >= end(j_r) + gap`

Optimization objective (strict priority order):
1. MAXIMIZE total weight.
2. Tie-break by FEWER selected jobs (`len(selected)` minimized).
3. Tie-break by lexicographically SMALLEST `tuple(sorted(selected_job_ids))`.

Return `(best_weight, selected_ids_in_chronological_order)` where chronological order sorts selected jobs by `(start, end, job_id)`.
If `max_jobs <= 0` or no positive-weight job exists, return `(0, [])`.""",
        "public_tests": """jobs = [("a", 0, 3, 5), ("b", 4, 6, 5), ("c", 0, 6, 10)]
assert schedule_jobs(jobs, gap=1, max_jobs=2) == (10, ["c"])
assert schedule_jobs(jobs, gap=2, max_jobs=2) == (10, ["c"])
""",
        "hidden_tests": """jobs1 = [("j2", 0, 2, 4), ("j1", 0, 2, 4), ("j3", 3, 5, 4), ("j4", 2, 5, 4)]
assert schedule_jobs(jobs1, gap=1, max_jobs=2) == (8, ["j1", "j3"])
assert schedule_jobs(jobs1, gap=0, max_jobs=2) == (8, ["j1", "j3"])
jobs2 = [("a", 0, 2, 5), ("b", 2, 4, 5), ("c", 4, 6, 5), ("d", 0, 6, 10)]
assert schedule_jobs(jobs2, gap=0, max_jobs=2) == (10, ["d"])
assert schedule_jobs(jobs2, gap=0, max_jobs=3) == (15, ["a", "b", "c"])
assert schedule_jobs(jobs2, gap=1, max_jobs=3) == (10, ["d"])
jobs3 = [("z", 1, 3, 7), ("a", 4, 6, 3), ("b", 1, 6, 10), ("c", 7, 9, 10), ("d", 7, 9, 10)]
assert schedule_jobs(jobs3, gap=1, max_jobs=2) == (20, ["b", "c"])
assert schedule_jobs([("x", 0, 5, -3), ("y", 1, 2, 0)], gap=0, max_jobs=5) == (0, [])
assert schedule_jobs(jobs3, gap=0, max_jobs=0) == (0, [])
# Larger DP stress test
big = [(f"id{i:02d}", i * 2, i * 2 + 3, (i % 5) + 1) for i in range(30)]
w, sel = schedule_jobs(big, gap=1, max_jobs=8)
assert len(sel) <= 8 and w > 0
""",
        "gold_solution": """import bisect

def schedule_jobs(jobs, gap: int, max_jobs: int):
    if max_jobs <= 0:
        return (0, [])
    valid = [j for j in jobs if j[3] > 0]
    if not valid:
        return (0, [])
    # Sort by end, start, job_id
    valid.sort(key=lambda x: (x[2], x[1], x[0]))
    n = len(valid)
    ends = [j[2] for j in valid]
    prev = []
    for i in range(n):
        target = valid[i][1] - gap
        p = bisect.bisect_right(ends, target) - 1
        prev.append(p)

    # State quality: higher is better -> (weight, -count, inverted_lex_ids)
    # Better: compare via helper
    def better(a, b):
        # a, b are (weight, count, sorted_ids_tuple, chrono_list)
        if a[0] != b[0]:
            return a[0] > b[0]
        if a[1] != b[1]:
            return a[1] < b[1]
        return a[2] < b[2]

    K = min(max_jobs, n)
    empty = (0, 0, (), [])
    dp = [[empty] * (K + 1) for _ in range(n + 1)]

    for i in range(1, n + 1):
        jid, st, en, w = valid[i - 1]
        p = prev[i - 1] + 1  # 1-indexed in dp
        for k in range(1, K + 1):
            best = dp[i - 1][k]
            base = dp[p][k - 1]
            cand_sorted = tuple(sorted(base[2] + (jid,)))
            cand = (base[0] + w, base[1] + 1, cand_sorted, base[3] + [(st, en, jid)])
            if better(cand, best):
                best = cand
            dp[i][k] = best

    ans = empty
    for k in range(1, K + 1):
        if better(dp[n][k], ans):
            ans = dp[n][k]
    chrono = [t[2] for t in sorted(ans[3])]
    return (ans[0], chrono)
""",
    })

    # ------------------------------------------------------------------
    # evo_04: RFC-Style Quoted CSV Parser with Multiline, Escapes & Comments
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "evo_04",
        "split": "evo",
        "category": "parser_dsl",
        "difficulty": "hard",
        "entry_point": "parse_csv",
        "prompt": """Implement `parse_csv(text: str, delimiter: str = ",", comment_char: str | None = "#") -> list[list[str]]`.

Exact specification:
1. Line endings may be `\\r\\n` or `\\n` (normalize line breaks outside quotes; inside quoted fields convert `\\r\\n` to `\\n`).
2. Quoted fields start and end with `"` (double quote). Inside a quoted field:
   - `delimiter` and newlines are literal characters.
   - `""` represents a single literal `"`.
   - After the closing `"`, the ONLY valid characters are `delimiter`, newline, or EOF; otherwise raise `ValueError`.
   - If EOF is reached while inside a quoted field, raise `ValueError`.
3. Unquoted fields:
   - Containing a `"` anywhere in an unquoted field MUST raise `ValueError`.
   - Preserve leading/trailing spaces inside fields (do NOT strip spaces).
4. Comments:
   - If `comment_char` is not None, any line (when NOT inside a quoted field) whose first non-space/tab character is `comment_char` is completely ignored (skipped).
   - A `comment_char` inside a quoted field or after another field on the same line is treated as literal text!
5. Empty input or input with only comments returns `[]`. A trailing newline at EOF does NOT create an extra empty row, whereas an empty line in the middle (not a comment) yields `[""]`.""",
        "public_tests": """assert parse_csv('a,b\\n"c,d","e""f"\\n') == [["a", "b"], ["c,d", 'e"f']]
assert parse_csv('# comment\\nx,y') == [["x", "y"]]
""",
        "hidden_tests": """assert parse_csv('a,"line1\\r\\n# not comment\\nline3",c') == [["a", "line1\\n# not comment\\nline3", "c"]]
assert parse_csv('  # indented comment\\n 1 , 2 \\n# another\\n3,#hash') == [[" 1 ", " 2 "], ["3", "#hash"]]
assert parse_csv('a;b\\n\\nc;d', delimiter=';') == [["a", "b"], [""], ["c", "d"]]
assert parse_csv('""\\n') == [[""]]
assert parse_csv('# only comment\\n') == []
assert parse_csv('') == []
assert parse_csv('a,b,', comment_char=None) == [["a", "b", ""]]
for bad in ['"unclosed', 'a,"b"x,c', 'a,b"c,d']:
    try:
        parse_csv(bad)
        assert False, f"Should fail: {bad}"
    except ValueError:
        pass
""",
        "gold_solution": """def parse_csv(text: str, delimiter: str = ",", comment_char="#"):
    s = text.replace("\\r\\n", "\\n")
    n = len(s)
    i = 0
    rows = []

    while i < n:
        # Check comment line at start of record
        if comment_char is not None:
            j = i
            while j < n and s[j] in (" ", "\\t"):
                j += 1
            if j < n and s[j] == comment_char:
                nl = s.find("\\n", j)
                if nl == -1:
                    break
                i = nl + 1
                continue

        # Parse one record
        row = []
        while True:
            if i < n and s[i] == '"':
                i += 1
                buf = []
                closed = False
                while i < n:
                    ch = s[i]
                    if ch == '"':
                        if i + 1 < n and s[i + 1] == '"':
                            buf.append('"')
                            i += 2
                        else:
                            i += 1
                            closed = True
                            break
                    else:
                        buf.append(ch)
                        i += 1
                if not closed:
                    raise ValueError("Unclosed quoted field")
                row.append("".join(buf))
                if i < n:
                    if s[i] == delimiter:
                        i += 1
                        continue
                    elif s[i] == "\\n":
                        i += 1
                        break
                    else:
                        raise ValueError(f"Unexpected char after quote: {s[i]!r}")
                else:
                    break
            else:
                buf = []
                while i < n and s[i] != delimiter and s[i] != "\\n":
                    if s[i] == '"':
                        raise ValueError("Quote inside unquoted field")
                    buf.append(s[i])
                    i += 1
                row.append("".join(buf))
                if i < n and s[i] == delimiter:
                    i += 1
                    continue
                elif i < n and s[i] == "\\n":
                    i += 1
                    break
                else:
                    break
        rows.append(row)
    return rows
""",
    })

    # ------------------------------------------------------------------
    # evo_05: Limit Order Book Matching Engine (GTC, IOC, FOK, Self-Trade Prevention)
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "evo_05",
        "split": "evo",
        "category": "stateful_sys",
        "difficulty": "hard",
        "entry_point": "OrderBook",
        "prompt": """Implement `class OrderBook` (integer prices and quantities, price-time priority).

Methods:
1. `place_order(order_id: str, side: str, price: int, qty: int, tif: str = "GTC", trader_id: str | None = None) -> list[tuple[str, str, int, int]]`:
   - `side` in `{"BUY", "SELL"}`; `tif` in `{"GTC", "IOC", "FOK"}`; `price > 0`, `qty > 0` (raise `ValueError` otherwise or if duplicate active `order_id`).
   - Matching rules:
     * A BUY order matches resting SELL orders with `sell.price <= buy.price`, prioritized by LOWEST `sell.price`, then EARLIEST arrival time.
     * A SELL order matches resting BUY orders with `buy.price >= sell.price`, prioritized by HIGHEST `buy.price`, then EARLIEST arrival time.
     * Execution price is ALWAYS the RESTING order's price.
     * **Self-Trade Prevention (STP)**: if `trader_id is not None` and equals a resting order's `trader_id`, SKIP that resting order (leave it resting untouched on the book) and continue matching against later/other eligible orders.
   - Time-In-Force rules:
     * `GTC`: execute all possible matches; if remaining `qty > 0`, rest remainder on book.
     * `IOC`: execute all possible matches; discard any remaining qty (do NOT rest).
     * `FOK`: BEFORE executing any trade, check whether total fillable qty across eligible non-self resting orders >= `qty`. If YES, execute completely; if NO, execute ZERO trades, modify NOTHING on the book, and return `[]`.
   - Returns list of executed trades `(aggressor_id, resting_id, exec_price, exec_qty)` in execution order.
2. `cancel(order_id: str) -> bool`: removes active resting order; returns `True` if removed, else `False`.
3. `snapshot() -> dict`: returns `{"bids": [(price, total_qty), ...], "asks": [(price, total_qty), ...]}` aggregated by price level (`bids` descending by price, `asks` ascending by price, excluding 0-qty levels).""",
        "public_tests": """ob = OrderBook()
assert ob.place_order("s1", "SELL", 100, 10) == []
assert ob.place_order("b1", "BUY", 105, 6) == [("b1", "s1", 100, 6)]
assert ob.snapshot() == {"bids": [], "asks": [(100, 4)]}
""",
        "hidden_tests": """ob = OrderBook()
ob.place_order("s1", "SELL", 100, 5, "GTC", trader_id="T1")
ob.place_order("s2", "SELL", 100, 5, "GTC", trader_id="T2")
ob.place_order("s3", "SELL", 101, 10, "GTC", trader_id="T2")
# FOK fails because T1's own s1 is excluded -> only 5 available at <=100
assert ob.place_order("b_fok", "BUY", 100, 8, "FOK", trader_id="T1") == []
assert ob.snapshot()["asks"] == [(100, 10), (101, 10)]
# FOK succeeds across 100 (s2:5) and 101 (s3:3) while skipping s1 (T1)
trades = ob.place_order("b_fok2", "BUY", 101, 8, "FOK", trader_id="T1")
assert trades == [("b_fok2", "s2", 100, 5), ("b_fok2", "s3", 101, 3)]
assert ob.snapshot()["asks"] == [(100, 5), (101, 7)]
# IOC partial fill does not rest
trades2 = ob.place_order("b_ioc", "BUY", 100, 10, "IOC", trader_id="T3")
assert trades2 == [("b_ioc", "s1", 100, 5)]
assert ob.snapshot() == {"bids": [], "asks": [(101, 7)]}
# Cancel resting order & reuse? active check
ob.place_order("b_gtc", "BUY", 99, 4, "GTC", trader_id="T3")
assert ob.cancel("b_gtc") is True
assert ob.cancel("b_gtc") is False
assert ob.snapshot() == {"bids": [], "asks": [(101, 7)]}
# Price-time priority on bids
ob.place_order("b1", "BUY", 95, 3)
ob.place_order("b2", "BUY", 98, 4)
ob.place_order("b3", "BUY", 98, 2)
assert ob.place_order("s_agg", "SELL", 95, 7) == [("s_agg", "b2", 98, 4), ("s_agg", "b3", 98, 2), ("s_agg", "b1", 95, 1)]
assert ob.snapshot()["bids"] == [(95, 2)]
""",
        "gold_solution": """from collections import defaultdict

class OrderBook:
    def __init__(self):
        self._seq = 0
        self._orders = {}  # order_id -> dict

    def _eligible_resting(self, side, price, trader_id):
        opp = "SELL" if side == "BUY" else "BUY"
        cands = []
        for o in self._orders.values():
            if o["side"] != opp or o["qty"] <= 0:
                continue
            if trader_id is not None and o["trader_id"] == trader_id:
                continue
            if side == "BUY" and o["price"] <= price:
                cands.append(o)
            elif side == "SELL" and o["price"] >= price:
                cands.append(o)
        if side == "BUY":
            cands.sort(key=lambda o: (o["price"], o["seq"]))
        else:
            cands.sort(key=lambda o: (-o["price"], o["seq"]))
        return cands

    def place_order(self, order_id: str, side: str, price: int, qty: int, tif: str = "GTC", trader_id=None):
        if side not in ("BUY", "SELL") or tif not in ("GTC", "IOC", "FOK"):
            raise ValueError("Invalid side or tif")
        if price <= 0 or qty <= 0 or order_id in self._orders:
            raise ValueError("Invalid price/qty or duplicate order_id")

        cands = self._eligible_resting(side, price, trader_id)
        if tif == "FOK":
            if sum(o["qty"] for o in cands) < qty:
                return []

        trades = []
        rem = qty
        for o in cands:
            if rem == 0:
                break
            fill = min(rem, o["qty"])
            trades.append((order_id, o["id"], o["price"], fill))
            o["qty"] -= fill
            rem -= fill
            if o["qty"] == 0:
                del self._orders[o["id"]]

        if rem > 0 and tif == "GTC":
            self._seq += 1
            self._orders[order_id] = {
                "id": order_id,
                "side": side,
                "price": price,
                "qty": rem,
                "trader_id": trader_id,
                "seq": self._seq,
            }
        return trades

    def cancel(self, order_id: str) -> bool:
        return self._orders.pop(order_id, None) is not None

    def snapshot(self):
        bids = defaultdict(int)
        asks = defaultdict(int)
        for o in self._orders.values():
            if o["qty"] > 0:
                if o["side"] == "BUY":
                    bids[o["price"]] += o["qty"]
                else:
                    asks[o["price"]] += o["qty"]
        return {
            "bids": sorted(bids.items(), key=lambda x: -x[0]),
            "asks": sorted(asks.items(), key=lambda x: x[0]),
        }
""",
    })

    # ------------------------------------------------------------------
    # evo_06: Multi-State Shortest Path with Keys, Doors, Teleporters & Turn Cost
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "evo_06",
        "split": "evo",
        "category": "algo_constrained",
        "difficulty": "hard",
        "entry_point": "min_cost_path",
        "prompt": """Implement `min_cost_path(grid: list[str], turn_cost: int = 1) -> int`.

Grid symbols:
- `S`: start position (exactly one).
- `E`: exit position (exactly one).
- `#`: impassable wall.
- `.`: open cell.
- `a`–`d`: keys (picking up is automatic when stepping on the cell; key stays collected permanently).
- `A`–`D`: locked doors (can only enter if corresponding lowercase key `a`–`d` has been collected).
- `0`–`9`: paired teleporters (each digit appears either 0 or 2 times).

Movement & Cost rules:
1. You may move 4-directionally (Up/Down/Left/Right) to an adjacent non-wall passable cell:
   - Base move cost is `1`.
   - If you already have a heading from a previous move and the new direction differs from your previous heading, add `turn_cost` (note: a 180-degree reversal is still just ONE direction change costing `+turn_cost`, not `2*turn_cost`).
   - Your VERY FIRST move leaving `S` incurs `0` turn cost (just base move cost `1`).
2. Teleporting:
   - When standing on a digit cell `d`, you MAY teleport to the other cell with the same digit `d` at cost `1` (NO turn cost; your current heading is preserved as-is, even if `None`).
   - You CANNOT teleport twice in a row without making at least one normal grid step in between.
3. Return minimum total cost from `S` to `E`, or `-1` if unreachable.""",
        "public_tests": """g1 = [
    "S..#",
    "##.#",
    "##.E",
]
assert min_cost_path(g1, turn_cost=2) == 9
""",
        "hidden_tests": """# Key + door + turn cost
g2 = [
    "S.a#",
    "#.##",
    "#.AE",
]
# S(0,0)->(0,1)->(0,2)a [2 steps R], reverse L to (0,1) [1+3=4 -> 6], turn D to (1,1) [1+3=4 -> 10], D to (2,1) [1 -> 11], turn R to (2,2)A [1+3=4 -> 15], R to (2,3)E [1 -> 16]
assert min_cost_path(g2, turn_cost=3) == 16
# Teleporter bypasses wall and avoids turn
g3 = [
    "S.0#0.E",
]
# (0,0)->(0,1)[1 R]->(0,2)'0'[1 R]->teleport(0,4)'0'[1, heading R]->(0,5)[1 R]->(0,6)E[1 R] = 5
assert min_cost_path(g3, turn_cost=5) == 5
# Unreachable door
g4 = ["S#E", ".A."]
assert min_cost_path(g4, turn_cost=1) == -1
# Start directly on teleporter? S is distinct from 0, but S adjacent to E
assert min_cost_path(["SE"], turn_cost=10) == 1
# Key behind teleporter, then back through teleporter to door
g5 = [
    "S0#A.E",
    "##0a##",
]
# Wait: (0,0)S -> (0,1)0 [1 R] -> tp (1,2)0 [1 R] -> (1,3)a [1 R] -> (1,2)0 [1+2=3 L] -> tp (0,1)0 [1 L] -> blocked? Wait (0,2) is #!
# Let's make a valid reachable route:
g6 = [
    "S0.A.E",
    "######",
    "##0a##",
]
# S(0,0)->0(0,1)[1 R]->tp 0(2,2)[1 R]->a(2,3)[1 R]->0(2,2)[1+1 L]->tp 0(0,1)[1 L]->.(0,2)[1+1 R]->A(0,3)[1 R]->.(0,4)[1 R]->E(0,5)[1 R] = 11
assert min_cost_path(g6, turn_cost=1) == 11
""",
        "gold_solution": """import heapq

def min_cost_path(grid, turn_cost: int = 1) -> int:
    R, C = len(grid), len(grid[0])
    start = end = None
    tp_pos = {}
    for r in range(R):
        for c in range(C):
            ch = grid[r][c]
            if ch == "S":
                start = (r, c)
            elif ch == "E":
                end = (r, c)
            elif ch.isdigit():
                tp_pos.setdefault(ch, []).append((r, c))

    tp_peer = {}
    for ch, pts in tp_pos.items():
        if len(pts) == 2:
            tp_peer[pts[0]] = pts[1]
            tp_peer[pts[1]] = pts[0]

    # State: (r, c, mask, heading, just_teleported)  heading in {-1, 0, 1, 2, 3}
    init_state = (start[0], start[1], 0, -1, 0)
    dist = {init_state: 0}
    pq = [(0, init_state)]
    dirs = [(-1, 0), (1, 0), (0, -1), (0, 1)]

    while pq:
        d, state = heapq.heappop(pq)
        if d > dist[state]:
            continue
        r, c, mask, heading, just_tp = state
        if (r, c) == end:
            return d

        # Normal moves
        for nd, (dr, dc) in enumerate(dirs):
            nr, nc = r + dr, c + dc
            if not (0 <= nr < R and 0 <= nc < C):
                continue
            ch = grid[nr][nc]
            if ch == "#":
                continue
            if "A" <= ch <= "D":
                bit = 1 << (ord(ch) - ord("A"))
                if not (mask & bit):
                    continue
            nmask = mask
            if "a" <= ch <= "d":
                nmask |= 1 << (ord(ch) - ord("a"))
            step_cost = 1 + (0 if heading == -1 or heading == nd else turn_cost)
            nstate = (nr, nc, nmask, nd, 0)
            ndist = d + step_cost
            if ndist < dist.get(nstate, 10**18):
                dist[nstate] = ndist
                heapq.heappush(pq, (ndist, nstate))

        # Teleport
        if just_tp == 0 and (r, c) in tp_peer:
            tr, tc = tp_peer[(r, c)]
            nstate = (tr, tc, mask, heading, 1)
            ndist = d + 1
            if ndist < dist.get(nstate, 10**18):
                dist[nstate] = ndist
                heapq.heappush(pq, (ndist, nstate))

    return -1
""",
    })

    # ------------------------------------------------------------------
    # evo_07: Glob + Nested Brace Expansion + Character Classes + Escapes
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "evo_07",
        "split": "evo",
        "category": "parser_dsl",
        "difficulty": "hard",
        "entry_point": "glob_match",
        "prompt": """Implement `glob_match(pattern: str, text: str) -> bool`.

Full-string glob matching with:
1. `*`: matches zero or more of ANY character.
2. `?`: matches any single character.
3. `\\c`: escapes the next character `c` so it matches literally (including `\\*`, `\\?`, `\\[`, `\\{`, `\\\\`). Trailing lone `\\` matches literal `\\`.
4. Character classes `[...]`:
   - Leading `!` or `^` immediately after `[` negates the class.
   - A `]` as the very first character of the class (or right after `!`/`^`) is treated as a literal `]`, NOT the closing bracket.
   - Ranges `a-z` match characters `c` with `ord('a') <= ord(c) <= ord('z')`; `-` at start or end of class is literal `-`.
   - Backslash inside `[...]` escapes the next char (e.g. `[\\-a]`).
   - Unclosed `[` is treated as literal `[`.
5. Brace alternation `{p1,p2,...}`:
   - May be NESTED (e.g. `file_{a,{b,c}}.py`), may contain empty options (e.g. `colou{r,}s`), and may contain `*`, `?`, `[...]`, or escaped `\\,`/`\\}`.
   - Unclosed `{` is treated as literal `{`.
6. Must run without exponential backtracking on adversarial `*` patterns like `a*a*a*a*b`.""",
        "public_tests": """assert glob_match("src/{a,b}_*.py", "src/b_test.py") is True
assert glob_match("[!0-9]?", "a5") is True
""",
        "hidden_tests": """assert glob_match("a{b,{c,d}}e", "ade") is True
assert glob_match("a{b,{c,d}}e", "ae") is False
assert glob_match("colou{r,}s", "colous") is True
assert glob_match("colou{r,}s", "colours") is True
assert glob_match("[]a]", "]") is True
assert glob_match("[!]]", "]") is False
assert glob_match("[!]]", "x") is True
assert glob_match("[a-c-]", "-") is True
assert glob_match(r"a\*b\?c", "a*b?c") is True
assert glob_match(r"a\*b\?c", "axbyc") is False
assert glob_match("{a\\,b,c}", "a,b") is True
assert glob_match("{a\\,b,c}", "a") is False
assert glob_match("a*a*a*a*a*a*b", "a" * 30) is False
assert glob_match("a*a*a*a*a*a*b", "a" * 30 + "b") is True
assert glob_match("[unclosed", "[unclosed") is True
assert glob_match("{unclosed,x", "{unclosed,x") is True
""",
        "gold_solution": """from functools import lru_cache

def _expand_braces(pat: str):
    # Find first well-formed top-level {...} respecting escapes and [...]
    n = len(pat)
    i = 0
    in_bracket = False
    while i < n:
        ch = pat[i]
        if ch == "\\\\":
            i += 2
            continue
        if in_bracket:
            if ch == "]":
                in_bracket = False
            i += 1
            continue
        if ch == "[":
            in_bracket = True
            i += 1
            if i < n and pat[i] in ("!", "^"):
                i += 1
            if i < n and pat[i] == "]":
                i += 1
            continue
        if ch == "{":
            # Find matching }
            depth = 1
            j = i + 1
            b_in = False
            splits = [i]
            while j < n and depth > 0:
                c = pat[j]
                if c == "\\\\":
                    j += 2
                    continue
                if b_in:
                    if c == "]":
                        b_in = False
                    j += 1
                    continue
                if c == "[":
                    b_in = True
                    j += 1
                    if j < n and pat[j] in ("!", "^"):
                        j += 1
                    if j < n and pat[j] == "]":
                        j += 1
                    continue
                if c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                    if depth == 0:
                        splits.append(j)
                        break
                elif c == "," and depth == 1:
                    splits.append(j)
                j += 1
            if depth == 0:
                prefix = pat[:i]
                suffix = pat[j + 1:]
                options = [pat[splits[k] + 1:splits[k + 1]] for k in range(len(splits) - 1)]
                res = []
                for opt in options:
                    for sub in _expand_braces(prefix + opt + suffix):
                        res.append(sub)
                return res
        i += 1
    return [pat]

def _tokenize_simple(pat: str):
    tokens = []
    n = len(pat)
    i = 0
    while i < n:
        ch = pat[i]
        if ch == "\\\\":
            if i + 1 < n:
                tokens.append(("LIT", pat[i + 1]))
                i += 2
            else:
                tokens.append(("LIT", "\\\\"))
                i += 1
        elif ch == "*":
            if not tokens or tokens[-1] != ("STAR", None):
                tokens.append(("STAR", None))
            i += 1
        elif ch == "?":
            tokens.append(("ANY", None))
            i += 1
        elif ch == "[":
            j = i + 1
            neg = False
            if j < n and pat[j] in ("!", "^"):
                neg = True
                j += 1
            items = []
            first = True
            closed = False
            while j < n:
                if pat[j] == "]" and not first:
                    closed = True
                    j += 1
                    break
                first = False
                if pat[j] == "\\\\" and j + 1 < n:
                    c1 = pat[j + 1]
                    j += 2
                else:
                    c1 = pat[j]
                    j += 1
                if j + 1 < n and pat[j] == "-" and pat[j + 1] != "]":
                    j += 1
                    if pat[j] == "\\\\" and j + 1 < n:
                        c2 = pat[j + 1]
                        j += 2
                    else:
                        c2 = pat[j]
                        j += 1
                    items.append((c1, c2))
                else:
                    items.append((c1, c1))
            if closed:
                tokens.append(("CLS", (neg, tuple(items))))
                i = j
            else:
                tokens.append(("LIT", "["))
                i += 1
        else:
            tokens.append(("LIT", ch))
            i += 1
    return tuple(tokens)

def _match_tokens(tokens, text: str) -> bool:
    m, n = len(tokens), len(text)
    @lru_cache(maxsize=None)
    def dp(i: int, j: int) -> bool:
        if i == m:
            return j == n
        kind, val = tokens[i]
        if kind == "STAR":
            if dp(i + 1, j):
                return True
            if j < n and dp(i, j + 1):
                return True
            return False
        if j == n:
            return False
        if kind == "ANY":
            return dp(i + 1, j + 1)
        if kind == "LIT":
            return text[j] == val and dp(i + 1, j + 1)
        if kind == "CLS":
            neg, ranges = val
            ch = text[j]
            hit = any(a <= ch <= b for a, b in ranges)
            if neg:
                hit = not hit
            return hit and dp(i + 1, j + 1)
        return False
    return dp(0, 0)

def glob_match(pattern: str, text: str) -> bool:
    for expanded in _expand_braces(pattern):
        toks = _tokenize_simple(expanded)
        if _match_tokens(toks, text):
            return True
    return False
""",
    })

    # ------------------------------------------------------------------
    # evo_08: Temporal Interval Algebra with Multi-Day & Overnight Shift Clipping
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "evo_08",
        "split": "evo",
        "category": "data_transform",
        "difficulty": "hard",
        "entry_point": "subtract_and_clip",
        "prompt": """Implement `subtract_and_clip(intervals: list[tuple[int, int]], exclusions: list[tuple[int, int]], work_start: int, work_end: int) -> list[tuple[int, int]]`.

All timestamps are non-negative integers representing minutes since day 0, 00:00 (1 day = 1440 minutes).
`work_start` and `work_end` are in `[0, 1440]`:
- If `work_start < work_end`: daily active window on each day `d` is `[1440*d + work_start, 1440*d + work_end]`.
- If `work_start > work_end` (overnight shift, e.g., 22:00 to 06:00 -> `work_start=1320, work_end=360`):
  active hours on each day `d` are `[1440*d, 1440*d + work_end]` AND `[1440*d + work_start, 1440*(d+1)]`.
- If `work_start == work_end`: 24-hour full-day availability (no clipping restriction).

Steps:
1. Ignore invalid/empty intervals (`start >= end`).
2. Take the union of `intervals`.
3. Subtract the union of `exclusions`.
4. Intersect with the daily active working hours across all spanned days.
5. Merge any adjacent or overlapping resulting segments (e.g., `[1320, 1440]` and `[1440, 1800]` MUST merge into `[1320, 1800]`), and return sorted list of `(start, end)` tuples with `start < end`.""",
        "public_tests": """assert subtract_and_clip([(500, 1200)], [(600, 700)], 540, 1020) == [(540, 600), (700, 1020)]
assert subtract_and_clip([(1200, 1900)], [], 1320, 360) == [(1320, 1800)]
""",
        "hidden_tests": """# Overnight shift spanning 2 midnights with exclusions
res = subtract_and_clip([(0, 4000)], [(1400, 1500), (2880, 2900)], 1320, 360)
# Day 0: [0,360], [1320,1440]; Day 1: [1440,1800], [2760,2880]; Day 2: [2880,3240]
# Merged windows: [0,360], [1320,1800], [2760,3240]
# Subtract [1400,1500] and [2880,2900]:
assert res == [(0, 360), (1320, 1400), (1500, 1800), (2760, 2880), (2900, 3240)]
# Full 24h when work_start == work_end
assert subtract_and_clip([(10, 50), (40, 100)], [(20, 30), (25, 35)], 540, 540) == [(10, 20), (35, 100)]
# Invalid / empty intervals ignored
assert subtract_and_clip([(100, 100), (200, 150)], [(0, 50)], 0, 1440) == []
# Exclusion covers entire interval
assert subtract_and_clip([(540, 600)], [(500, 700)], 540, 1020) == []
# Multi-day normal shift
assert subtract_and_clip([(500, 2500)], [(1980, 2000)], 540, 1020) == [(540, 1020), (2000, 2460)]
""",
        "gold_solution": """def _merge(ivs):
    valid = sorted((a, b) for a, b in ivs if a < b)
    out = []
    for a, b in valid:
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out

def _subtract(base, excls):
    if not base or not excls:
        return base
    out = []
    j = 0
    m = len(excls)
    for a, b in base:
        cur = a
        while j < m and excls[j][1] <= cur:
            j += 1
        k = j
        while k < m and excls[k][0] < b:
            ea, eb = excls[k]
            if ea > cur:
                out.append((cur, min(ea, b)))
            cur = max(cur, eb)
            if cur >= b:
                break
            k += 1
        if cur < b:
            out.append((cur, b))
    return out

def subtract_and_clip(intervals, exclusions, work_start: int, work_end: int):
    base = _merge(intervals)
    excl = _merge(exclusions)
    rem = _subtract(base, excl)
    if not rem or work_start == work_end:
        return rem

    clipped = []
    for a, b in rem:
        d0 = a // 1440
        d1 = (b - 1) // 1440
        for d in range(d0, d1 + 1):
            base_d = d * 1440
            if work_start < work_end:
                wins = [(base_d + work_start, base_d + work_end)]
            else:
                wins = [(base_d, base_d + work_end), (base_d + work_start, base_d + 1440)]
            for wa, wb in wins:
                lo = max(a, wa)
                hi = min(b, wb)
                if lo < hi:
                    clipped.append((lo, hi))
    return _merge(clipped)
""",
    })

    # ------------------------------------------------------------------
    # evo_09: Semver Transitive Dependency Resolver with Backtracking & Cycles
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "evo_09",
        "split": "evo",
        "category": "stateful_sys",
        "difficulty": "hard",
        "entry_point": "resolve_deps",
        "prompt": """Implement `resolve_deps(registry: dict[str, dict[str, dict[str, str]]], roots: dict[str, str]) -> dict[str, str] | None`.

- `registry[pkg][ver_str]` maps dependency package names to constraint strings.
- `ver_str` is `"major.minor.patch"` (non-negative ints).
- A constraint string is comma-separated atoms (strip whitespace). Supported atoms:
  * `==X.Y.Z`, `!=X.Y.Z`, `>=X.Y.Z`, `<=X.Y.Z`, `>X.Y.Z`, `<X.Y.Z`
  * `^X.Y.Z` (caret):
    - If `X > 0`: `>=X.Y.Z` and `<(X+1).0.0`
    - If `X == 0` and `Y > 0`: `>=0.Y.Z` and `<0.(Y+1).0`
    - If `X == 0` and `Y == 0`: `>=0.0.Z` and `<0.0.(Z+1)`
  * `~X.Y.Z` (tilde): `>=X.Y.Z` and `<X.(Y+1).0`
  * `*`: matches any version.
- Every package required directly by `roots` or transitively by a selected version MUST appear in the returned dict `{pkg: chosen_ver_str}` (and NO unreferenced packages!).
- Every selected package version MUST simultaneously satisfy ALL constraints placed on it by `roots` and by every other selected package.
- Mutual/cyclic dependencies between packages ARE ALLOWED if versions satisfy each other's constraints.
- Preference: among all valid resolutions, pick the one maximizing chosen versions (when comparing two valid solutions over the same/overlapping packages, prefer backtracking in highest-version-first order for packages processed in sorted order; for standard test cases the optimal highest resolution is unique).
- Return `None` if no valid resolution exists.""",
        "public_tests": """reg = {
    "A": {"1.0.0": {"B": "^1.0.0"}, "2.0.0": {"B": "^2.0.0"}},
    "B": {"1.2.0": {}, "2.0.0": {"C": ">=2.0.0"}},
    "C": {"1.5.0": {}},
}
assert resolve_deps(reg, {"A": ">=1.0.0"}) == {"A": "1.0.0", "B": "1.2.0"}
""",
        "hidden_tests": """# Caret edge cases 0.x and 0.0.x, tilde, !=, cycles, diamond backtracking
reg1 = {
    "app": {"1.0.0": {"lib1": "^0.2.3", "lib2": "~1.2.0"}},
    "lib1": {"0.2.2": {}, "0.2.9": {"core": "^0.0.3"}, "0.3.0": {}},
    "lib2": {"1.2.5": {"core": ">=0.0.3, !=0.0.4"}, "1.3.0": {}},
    "core": {"0.0.3": {}, "0.0.4": {}, "0.1.0": {}},
}
assert resolve_deps(reg1, {"app": "*"}) == {"app": "1.0.0", "lib1": "0.2.9", "lib2": "1.2.5", "core": "0.0.3"}

# Cyclic dependency that succeeds
reg2 = {
    "A": {"2.0.0": {"B": "^2.0.0"}, "1.0.0": {"B": "^1.0.0"}},
    "B": {"2.0.0": {"A": "^1.0.0"}, "1.1.0": {"A": "^1.0.0"}},
}
assert resolve_deps(reg2, {"A": ">=1.0.0"}) == {"A": "1.0.0", "B": "1.1.0"}

# Unsatisfiable diamond
reg3 = {
    "A": {"1.0.0": {"B": ">=1.0.0", "C": ">=1.0.0"}},
    "B": {"1.0.0": {"D": "<2.0.0"}},
    "C": {"1.0.0": {"D": ">=2.0.0"}},
    "D": {"1.0.0": {}, "2.0.0": {}},
}
assert resolve_deps(reg3, {"A": "==1.0.0"}) is None

# Missing package in registry
assert resolve_deps({"A": {"1.0.0": {"MISSING": "*"}}}, {"A": "*"}) is None
# Empty roots
assert resolve_deps(reg1, {}) == {}
""",
        "gold_solution": """def _parse_ver(v: str):
    parts = v.strip().split(".")
    return (int(parts[0]), int(parts[1]), int(parts[2]))

def _satisfies_atom(ver, atom: str) -> bool:
    atom = atom.strip()
    if not atom or atom == "*":
        return True
    if atom.startswith("^"):
        x, y, z = _parse_ver(atom[1:])
        if x > 0:
            hi = (x + 1, 0, 0)
        elif y > 0:
            hi = (0, y + 1, 0)
        else:
            hi = (0, 0, z + 1)
        return (x, y, z) <= ver < hi
    if atom.startswith("~"):
        x, y, z = _parse_ver(atom[1:])
        return (x, y, z) <= ver < (x, y + 1, 0)
    for op in ("==", "!=", ">=", "<=", ">", "<"):
        if atom.startswith(op):
            target = _parse_ver(atom[len(op):])
            if op == "==": return ver == target
            if op == "!=": return ver != target
            if op == ">=": return ver >= target
            if op == "<=": return ver <= target
            if op == ">": return ver > target
            if op == "<": return ver < target
    return ver == _parse_ver(atom)

def _satisfies(ver_str: str, constraint: str) -> bool:
    v = _parse_ver(ver_str)
    for atom in constraint.split(","):
        if not _satisfies_atom(v, atom):
            return False
    return True

def resolve_deps(registry, roots):
    if not roots:
        return {}
    # Pre-sort available versions descending
    sorted_vers = {
        pkg: sorted(vers.keys(), key=_parse_ver, reverse=True)
        for pkg, vers in registry.items()
    }

    def backtrack(chosen, constraints):
        # Find unassigned required packages
        unassigned = sorted(p for p in constraints if p not in chosen)
        if not unassigned:
            return dict(chosen)
        pkg = unassigned[0]
        if pkg not in sorted_vers:
            return None
        reqs = constraints[pkg]
        for ver in sorted_vers[pkg]:
            if not all(_satisfies(ver, c) for c in reqs):
                continue
            # Check new deps against already chosen packages
            deps = registry[pkg][ver]
            ok = True
            for dp, dc in deps.items():
                if dp in chosen and not _satisfies(chosen[dp], dc):
                    ok = False
                    break
                if dp == pkg and not _satisfies(ver, dc):
                    ok = False
                    break
            if not ok:
                continue
            new_chosen = dict(chosen)
            new_chosen[pkg] = ver
            new_constraints = {k: list(v) for k, v in constraints.items()}
            for dp, dc in deps.items():
                new_constraints.setdefault(dp, []).append(dc)
            res = backtrack(new_chosen, new_constraints)
            if res is not None:
                return res
        return None

    init_c = {p: [c] for p, c in roots.items()}
    return backtrack({}, init_c)
""",
    })

    # ------------------------------------------------------------------
    # evo_10: Lexicographical Topo Sort OR Shortest Cycle from Smallest Cyclic Node
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "evo_10",
        "split": "evo",
        "category": "algo_constrained",
        "difficulty": "hard",
        "entry_point": "topo_or_cycle",
        "prompt": """Implement `topo_or_cycle(nodes: list[str], edges: list[tuple[str, str]]) -> tuple[str, list[str]]`.

Given a directed graph with vertex list `nodes` and directed edges `(u, v)` (duplicate edges and self-loops `(u, u)` may exist; ignore edges whose endpoints aren't in `nodes`? No, all endpoints are in `nodes`, deduplicate parallel edges):
1. If the graph is a DAG, return `("DAG", order)` where `order` is the LEXICOGRAPHICALLY SMALLEST valid topological ordering of all unique nodes.
2. If the graph contains at least one directed cycle, return `("CYCLE", cycle)` where:
   - `v0` is the LEXICOGRAPHICALLY SMALLEST node that belongs to ANY directed cycle in the graph.
   - `cycle` is `[v0, v1, ..., v_{k-1}, v0]` representing a SHORTEST directed cycle starting and ending at `v0` (for a self-loop `(v0, v0)`, return `[v0, v0]`).
   - Among shortest cycles starting at `v0`, return the LEXICOGRAPHICALLY SMALLEST sequence `[v0, v1, ..., v0]`.""",
        "public_tests": """assert topo_or_cycle(["c", "a", "b"], [("b", "a"), ("c", "a")]) == ("DAG", ["b", "c", "a"])
assert topo_or_cycle(["a", "b", "c"], [("a", "b"), ("b", "c"), ("c", "b")]) == ("CYCLE", ["b", "c", "b"])
""",
        "hidden_tests": """# Self-loop wins as shortest cycle if on smallest cyclic node
assert topo_or_cycle(["a", "b", "c"], [("a", "b"), ("b", "b"), ("b", "c"), ("c", "b")]) == ("CYCLE", ["b", "b"])
# Lexicographically smallest among equal-length shortest cycles
assert topo_or_cycle(
    ["a", "b", "c", "d"],
    [("a", "c"), ("c", "a"), ("a", "b"), ("b", "a"), ("b", "d"), ("d", "a")]
) == ("CYCLE", ["a", "b", "a"])
# Node "a" can reach a cycle but is NOT on a cycle!
assert topo_or_cycle(
    ["a", "b", "c", "d"],
    [("a", "b"), ("b", "c"), ("c", "d"), ("d", "c")]
) == ("CYCLE", ["c", "d", "c"])
# Duplicate edges in DAG
assert topo_or_cycle(["d", "b", "a", "c"], [("d", "a"), ("d", "a"), ("b", "c")]) == ("DAG", ["b", "c", "d", "a"])
# Empty graph
assert topo_or_cycle([], []) == ("DAG", [])
""",
        "gold_solution": """import heapq
from collections import deque

def topo_or_cycle(nodes, edges):
    uniq_nodes = sorted(set(nodes))
    adj = {u: set() for u in uniq_nodes}
    indeg = {u: 0 for u in uniq_nodes}
    for u, v in edges:
        if u in adj and v in adj and v not in adj[u]:
            adj[u].add(v)
            indeg[v] += 1
    adj_sorted = {u: sorted(vs) for u, vs in adj.items()}

    heap = [u for u in uniq_nodes if indeg[u] == 0]
    heapq.heapify(heap)
    order = []
    while heap:
        u = heapq.heappop(heap)
        order.append(u)
        for v in adj_sorted[u]:
            indeg[v] -= 1
            if indeg[v] == 0:
                heapq.heappush(heap, v)
    if len(order) == len(uniq_nodes):
        return ("DAG", order)

    # For each node in lexicographical order, find shortest lex-smallest cycle containing it
    for start in uniq_nodes:
        if start in adj[start]:
            return ("CYCLE", [start, start])
        # BFS from start's sorted neighbors to find shortest path back to start
        # Because neighbors are explored in sorted order and we track full best path per level
        q = deque([[start, nxt] for nxt in adj_sorted[start]])
        visited = {nxt for nxt in adj_sorted[start]}
        found = None
        while q:
            level_len = len(q)
            level_paths = []
            for _ in range(level_len):
                path = q.popleft()
                u = path[-1]
                for v in adj_sorted[u]:
                    if v == start:
                        cand = path + [start]
                        if found is None or cand < found:
                            found = cand
                    elif v not in visited:
                        level_paths.append(path + [v])
            if found is not None:
                return ("CYCLE", found)
            # Deduplicate next level keeping lex-smallest path to each node
            best_next = {}
            for p in level_paths:
                end = p[-1]
                if end not in best_next or p < best_next[end]:
                    best_next[end] = p
            for end in sorted(best_next):
                visited.add(end)
                q.append(best_next[end])
    return ("DAG", order)
""",
    })

    # ------------------------------------------------------------------
    # evo_11: LFU + TTL Cache with Virtual Clock & Purge-Before-Evict
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "evo_11",
        "split": "evo",
        "category": "stateful_sys",
        "difficulty": "hard",
        "entry_point": "TTLFGUCache",
        "prompt": """Implement `class TTLFGUCache`:

Constructor: `TTLFGUCache(capacity: int)` (`capacity >= 0`).
Methods (all take a non-decreasing numeric timestamp `now`):
1. `put(key: str, value, now: float, ttl: float | None = None) -> None`:
   - First purge all expired entries (`expire_at is not None and now >= expire_at`).
   - If `ttl is not None and ttl <= 0`: delete `key` if it exists, and do NOT insert it.
   - If `capacity <= 0`: do nothing.
   - `expire_at = None if ttl is None else now + ttl`.
   - If `key` is already live in cache: update `value`, update `expire_at`, increment its frequency by 1, and update its recency sequence number.
   - If `key` is NOT in cache:
     * If `len(cache) == capacity`: evict the live key with LOWEST frequency, breaking ties by LEAST-RECENTLY-USED (smallest recency sequence number).
     * Insert `key` with frequency `1` and current recency sequence number.
2. `get(key: str, now: float)`:
   - Purge expired entries first (or treat expired as absent and remove it).
   - If `key` is not live, return `None` (increment miss counter).
   - Otherwise increment frequency by 1, update recency sequence number, increment hit counter, and return `value`.
3. `stats(now: float) -> dict`:
   - Purge expired entries first, then return `{"size": int, "hits": int, "misses": int, "evictions": int}` (`evictions` counts ONLY capacity-driven evictions, NOT TTL expirations!).""",
        "public_tests": """c = TTLFGUCache(2)
c.put("a", 1, now=0, ttl=5)
c.put("b", 2, now=1, ttl=10)
assert c.get("a", now=2) == 1
assert c.get("a", now=5) is None
""",
        "hidden_tests": """c = TTLFGUCache(2)
c.put("a", 1, now=0, ttl=5)
c.put("b", 2, now=1, ttl=10)
assert c.get("a", now=2) == 1   # freq a=2, b=1
# At now=5, 'a' expires -> inserting 'c' should NOT evict 'b'!
c.put("c", 3, now=5, ttl=10)
assert c.get("b", now=6) == 2   # freq b=2, c=1
assert c.stats(now=6) == {"size": 2, "hits": 2, "misses": 0, "evictions": 0}
# Now both b(freq 2) and c(freq 1) are live -> inserting 'd' evicts 'c'
c.put("d", 4, now=7, ttl=10)
assert c.get("c", now=7) is None
assert c.get("d", now=7) == 4   # freq d=2 (recency newer than b)
# Tie-break freq=2: b is older than d -> inserting 'e' evicts 'b'
c.put("e", 5, now=8, ttl=None)
assert c.get("b", now=8) is None
assert c.get("d", now=8) == 4
assert c.get("e", now=8) == 5
assert c.stats(now=8)["evictions"] == 2
# Updating existing key with ttl<=0 deletes it
c.put("e", 99, now=9, ttl=0)
assert c.get("e", now=9) is None
# Capacity 0 cache
c0 = TTLFGUCache(0)
c0.put("k", 1, now=0)
assert c0.get("k", now=0) is None
assert c0.stats(now=0) == {"size": 0, "hits": 0, "misses": 1, "evictions": 0}
""",
        "gold_solution": """class TTLFGUCache:
    def __init__(self, capacity: int):
        self.capacity = max(0, int(capacity))
        self._items = {}  # key -> [val, freq, seq, expire_at]
        self._seq = 0
        self._hits = 0
        self._misses = 0
        self._evictions = 0

    def _purge(self, now: float):
        expired = [k for k, v in self._items.items() if v[3] is not None and now >= v[3]]
        for k in expired:
            del self._items[k]

    def put(self, key: str, value, now: float, ttl=None) -> None:
        self._purge(now)
        if ttl is not None and ttl <= 0:
            self._items.pop(key, None)
            return
        if self.capacity <= 0:
            return
        exp = None if ttl is None else now + ttl
        self._seq += 1
        if key in self._items:
            entry = self._items[key]
            entry[0] = value
            entry[1] += 1
            entry[2] = self._seq
            entry[3] = exp
            return
        if len(self._items) >= self.capacity:
            victim = min(self._items.items(), key=lambda kv: (kv[1][1], kv[1][2]))[0]
            del self._items[victim]
            self._evictions += 1
        self._items[key] = [value, 1, self._seq, exp]

    def get(self, key: str, now: float):
        self._purge(now)
        if key not in self._items:
            self._misses += 1
            return None
        self._hits += 1
        self._seq += 1
        entry = self._items[key]
        entry[1] += 1
        entry[2] = self._seq
        return entry[0]

    def stats(self, now: float):
        self._purge(now)
        return {
            "size": len(self._items),
            "hits": self._hits,
            "misses": self._misses,
            "evictions": self._evictions,
        }
""",
    })

    # ------------------------------------------------------------------
    # evo_12: Mini Jinja-Like Template Engine (Nested Loops, If/Elif/Else, Filters, Scoping)
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "evo_12",
        "split": "evo",
        "category": "parser_dsl",
        "difficulty": "hard",
        "entry_point": "render_template",
        "prompt": """Implement `render_template(tpl: str, ctx: dict, strict: bool = False) -> str`.

Supported constructs:
1. Variable / Filter expression: `{{ expr | f1 | f2(arg) }}`
   - `expr` may be a string literal `'...'`/`"..."`, int literal, or dotted path (`user.items.0.name`, supporting dicts and list integer indices).
   - Filters (chained left-to-right):
     * `upper`, `lower`, `strip` (convert value to str first if not None)
     * `length` (returns `len(val)`)
     * `join(sep)` (joins iterable with string arg `sep`, e.g. `join(', ')`)
     * `replace(old, new)` (replaces in `str(val)`)
     * `default(fallback)` (if value is missing/None/empty-string `""`, substitutes `fallback`; ALSO suppresses `KeyError` in `strict=True` mode!)
   - If variable path is missing and no `default` filter handles it: raise `KeyError` when `strict=True`, else render `""`.
2. Conditionals (nestable): `{% if cond %}...{% elif cond %}...{% else %}...{% endif %}`
   - `cond` supports: truthiness of a path/literal, `not <atom>`, `<lhs> == <rhs>`, `<lhs> != <rhs>`, `<lhs> in <rhs>`.
3. Loops (nestable): `{% for var in expr %}...{% endfor %}`
   - Inside loop, `var` binds to current item and `loop` is a dict `{"index": 1-based int, "index0": 0-based int, "first": bool, "last": bool}`.
   - Loop variables MUST be scoped: outer `var` and outer `loop` are restored after `{% endfor %}`!
4. Unmatched tags or unknown filter raise `ValueError`.""",
        "public_tests": """tpl = "Hi {{ user.name | strip | upper }}! {% for x in nums %}{{ loop.index }}:{{ x }}{% if not loop.last %},{% endif %}{% endfor %}"
assert render_template(tpl, {"user": {"name": " alice "}, "nums": [10, 20]}) == "Hi ALICE! 1:10,2:20"
""",
        "hidden_tests": """# Nested loops + outer loop variable preservation
tpl1 = "{% for g in groups %}[{{ loop.index }}:{% for x in g %}{{ x }}{% if not loop.last %}-{% endif %}{% endfor %}]{% endfor %}{{ x }}"
assert render_template(tpl1, {"groups": [[1, 2], [3]], "x": "OUT"}) == "[1:1-2][2:3]OUT"
# If / elif / else and comparisons
tpl2 = "{% if role == 'admin' %}A{% elif 'mod' in roles %}M{% else %}U{% endif %}"
assert render_template(tpl2, {"role": "guest", "roles": ["mod", "user"]}) == "M"
assert render_template(tpl2, {"role": "admin", "roles": []}) == "A"
assert render_template(tpl2, {"role": "guest", "roles": ["user"]}) == "U"
# Filters: join, replace, length, default with strict=True
tpl3 = "{{ items | join('|') | replace('|', '/') }} ({{ items | length }}) {{ missing | default('N/A') }}"
assert render_template(tpl3, {"items": ["a", "b", "c"]}, strict=True) == "a/b/c (3) N/A"
# Strict missing raises KeyError
try:
    render_template("{{ missing.path }}", {}, strict=True)
    assert False
except KeyError:
    pass
# Dotted list index
assert render_template("{{ rows.1.name | lower }}", {"rows": [{"name": "X"}, {"name": "Yo"}]}) == "yo"
# Unclosed tag raises ValueError
try:
    render_template("{% if a %}hi", {"a": True})
    assert False
except ValueError:
    pass
""",
        "gold_solution": """import re

_MISSING = object()
_TAG_RE = re.compile(r"(\\{\\{.*?\\}\\}|\\{%.*?%\\})", re.DOTALL)

def _parse_literal_or_path(expr: str, scope: dict):
    e = expr.strip()
    if (len(e) >= 2 and e[0] == e[-1] and e[0] in ("'", '"')):
        return e[1:-1]
    if re.fullmatch(r"-?\\d+", e):
        return int(e)
    if e == "True": return True
    if e == "False": return False
    if e == "None": return None
    parts = e.split(".")
    cur = scope.get(parts[0], _MISSING)
    if cur is _MISSING:
        return _MISSING
    for p in parts[1:]:
        if isinstance(cur, dict) and p in cur:
            cur = cur[p]
        elif isinstance(cur, (list, tuple)) and p.isdigit() and int(p) < len(cur):
            cur = cur[int(p)]
        else:
            return _MISSING
    return cur

def _split_top_level(s: str, sep: str):
    parts, buf = [], []
    quote = None
    depth = 0
    for ch in s:
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
        else:
            if ch in ("'", '"'):
                quote = ch
                buf.append(ch)
            elif ch == "(":
                depth += 1
                buf.append(ch)
            elif ch == ")":
                depth -= 1
                buf.append(ch)
            elif ch == sep and depth == 0:
                parts.append("".join(buf).strip())
                buf = []
            else:
                buf.append(ch)
    parts.append("".join(buf).strip())
    return parts

def _eval_var(expr: str, scope: dict, strict: bool):
    stages = _split_top_level(expr, "|")
    val = _parse_literal_or_path(stages[0], scope)
    for flt in stages[1:]:
        m = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)(?:\\((.*)\\))?", flt)
        if not m:
            raise ValueError(f"Bad filter: {flt}")
        fname, arg_str = m.group(1), m.group(2)
        args = []
        if arg_str is not None and arg_str.strip():
            for a in _split_top_level(arg_str, ","):
                av = _parse_literal_or_path(a, scope)
                args.append("" if av is _MISSING else av)
        if fname == "default":
            fb = args[0] if args else ""
            if val is _MISSING or val is None or val == "":
                val = fb
        else:
            if val is _MISSING:
                if strict:
                    raise KeyError(stages[0])
                val = ""
            if fname == "upper": val = str(val).upper()
            elif fname == "lower": val = str(val).lower()
            elif fname == "strip": val = str(val).strip()
            elif fname == "length": val = len(val)
            elif fname == "join":
                sep = str(args[0]) if args else ""
                val = sep.join(str(x) for x in val)
            elif fname == "replace":
                val = str(val).replace(str(args[0]), str(args[1]))
            else:
                raise ValueError(f"Unknown filter: {fname}")
    if val is _MISSING:
        if strict:
            raise KeyError(stages[0])
        return ""
    return "" if val is None else str(val)

def _eval_cond(cond: str, scope: dict) -> bool:
    c = cond.strip()
    if c.startswith("not "):
        return not _eval_cond(c[4:], scope)
    for op in (" == ", " != ", " in "):
        if op in c:
            lhs_s, rhs_s = c.split(op, 1)
            l = _parse_literal_or_path(lhs_s, scope)
            r = _parse_literal_or_path(rhs_s, scope)
            if l is _MISSING: l = None
            if r is _MISSING: r = None
            if op == " == ": return l == r
            if op == " != ": return l != r
            if op == " in ": return (l in r) if r is not None else False
    v = _parse_literal_or_path(c, scope)
    return False if v is _MISSING else bool(v)

def _tokenize_tpl(tpl: str):
    toks = []
    pos = 0
    for m in _TAG_RE.finditer(tpl):
        if m.start() > pos:
            toks.append(("TEXT", tpl[pos:m.start()]))
        raw = m.group(0)
        if raw.startswith("{{"):
            toks.append(("VAR", raw[2:-2].strip()))
        else:
            toks.append(("BLK", raw[2:-2].strip()))
        pos = m.end()
    if pos < len(tpl):
        toks.append(("TEXT", tpl[pos:]))
    return toks

def _parse_nodes(toks, idx, stop_keywords=()):
    nodes = []
    n = len(toks)
    while idx < n:
        kind, val = toks[idx]
        if kind in ("TEXT", "VAR"):
            nodes.append((kind, val))
            idx += 1
        else:
            kw = val.split()[0] if val.split() else ""
            if kw in stop_keywords:
                return nodes, idx
            if kw == "if":
                branches = []
                cond = val[2:].strip()
                body, idx = _parse_nodes(toks, idx + 1, ("elif", "else", "endif"))
                branches.append((cond, body))
                while idx < n and toks[idx][1].split()[0] == "elif":
                    econd = toks[idx][1][4:].strip()
                    ebody, idx = _parse_nodes(toks, idx + 1, ("elif", "else", "endif"))
                    branches.append((econd, ebody))
                else_body = []
                if idx < n and toks[idx][1].split()[0] == "else":
                    else_body, idx = _parse_nodes(toks, idx + 1, ("endif",))
                if idx >= n or toks[idx][1].split()[0] != "endif":
                    raise ValueError("Unclosed if block")
                idx += 1
                nodes.append(("IF", (branches, else_body)))
            elif kw == "for":
                m = re.fullmatch(r"for\\s+([A-Za-z_][A-Za-z0-9_]*)\\s+in\\s+(.+)", val)
                if not m:
                    raise ValueError(f"Bad for tag: {val}")
                vname, iter_expr = m.group(1), m.group(2).strip()
                body, idx = _parse_nodes(toks, idx + 1, ("endfor",))
                if idx >= n or toks[idx][1].split()[0] != "endfor":
                    raise ValueError("Unclosed for block")
                idx += 1
                nodes.append(("FOR", (vname, iter_expr, body)))
            else:
                raise ValueError(f"Unexpected block tag: {val}")
    if stop_keywords:
        raise ValueError(f"Unclosed block expecting {stop_keywords}")
    return nodes, idx

def _render_nodes(nodes, scope: dict, strict: bool, out: list):
    for kind, val in nodes:
        if kind == "TEXT":
            out.append(val)
        elif kind == "VAR":
            out.append(_eval_var(val, scope, strict))
        elif kind == "IF":
            branches, else_body = val
            matched = False
            for cond, body in branches:
                if _eval_cond(cond, scope):
                    _render_nodes(body, scope, strict, out)
                    matched = True
                    break
            if not matched:
                _render_nodes(else_body, scope, strict, out)
        elif kind == "FOR":
            vname, iter_expr, body = val
            seq = _parse_literal_or_path(iter_expr, scope)
            if seq is _MISSING:
                if strict:
                    raise KeyError(iter_expr)
                seq = []
            seq = list(seq)
            old_v = scope.get(vname, _MISSING)
            old_loop = scope.get("loop", _MISSING)
            total = len(seq)
            for i, item in enumerate(seq):
                scope[vname] = item
                scope["loop"] = {
                    "index": i + 1,
                    "index0": i,
                    "first": i == 0,
                    "last": i == total - 1,
                }
                _render_nodes(body, scope, strict, out)
            if old_v is _MISSING:
                scope.pop(vname, None)
            else:
                scope[vname] = old_v
            if old_loop is _MISSING:
                scope.pop("loop", None)
            else:
                scope["loop"] = old_loop

def render_template(tpl: str, ctx: dict, strict: bool = False) -> str:
    toks = _tokenize_tpl(tpl)
    nodes, _ = _parse_nodes(toks, 0, ())
    out = []
    _render_nodes(nodes, dict(ctx), strict, out)
    return "".join(out)
""",
    })

    # ------------------------------------------------------------------
    # evo_13: 2D Skyline Area, Perimeter, Keypoints & Connected Components
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "evo_13",
        "split": "evo",
        "category": "algo_constrained",
        "difficulty": "hard",
        "entry_point": "skyline_metrics",
        "prompt": """Implement `skyline_metrics(rects: list[tuple[int, int, int]]) -> dict`.

Input: list of axis-aligned buildings `(left, right, height)` resting on `y = 0` (`left < right`, `height > 0`; ignore any invalid rect with `left >= right` or `height <= 0`).
Return a dictionary with exact keys:
- `"area"`: total area of the union of all buildings (int).
- `"perimeter"`: total boundary perimeter of the union polygon(s), INCLUDING both the top/vertical silhouette AND the bottom edges along `y = 0`!
  * Example: a single rectangle `(0, 2, 3)` has `area = 6`, `perimeter = 10` (`3 + 2 + 3 + 2`).
  * Two touching rectangles `(0, 2, 3)` and `(2, 4, 3)` merge into one `(0, 4, 3)` with `area = 12`, `perimeter = 14`, `components = 1`.
  * Two touching rectangles `(0, 2, 3)` and `(2, 4, 5)` share the vertical segment `x=2, y in [0,3]`, so they form `1` connected component with `area = 16`, `perimeter = 3 + 2 + 2 + 2 + 5 + 4 = 18`.
- `"keypoints"`: standard minimal skyline keypoints `[(x, new_h), ...]` where height changes (ending with `(max_right, 0)` if non-empty, `[]` if empty).
- `"components"`: number of maximal contiguous horizontal intervals where skyline height > 0 (int).""",
        "public_tests": """assert skyline_metrics([(0, 2, 3), (2, 4, 5)]) == {
    "area": 16, "perimeter": 18, "keypoints": [(0, 3), (2, 5), (4, 0)], "components": 1
}
""",
        "hidden_tests": """assert skyline_metrics([]) == {"area": 0, "perimeter": 0, "keypoints": [], "components": 0}
assert skyline_metrics([(0, 2, 3), (3, 5, 2)]) == {
    "area": 10, "perimeter": 18, "keypoints": [(0, 3), (2, 0), (3, 2), (5, 0)], "components": 2
}
# Nested & overlapping buildings
m = skyline_metrics([(1, 10, 4), (3, 7, 8), (5, 12, 6)])
# Segments: [1,3]:4, [3,7]:8, [7,12]:6 -> area=8+32+30=70
# Verticals: 0->4 (4), 4->8 (4), 8->6 (2), 6->0 (6) => 16
# Horizontals: top=11, bottom=11 => 22; total perim = 38
assert m == {
    "area": 70,
    "perimeter": 38,
    "keypoints": [(1, 4), (3, 8), (7, 6), (12, 0)],
    "components": 1,
}
# Duplicate identical rectangles and invalid rects
assert skyline_metrics([(2, 5, 4), (2, 5, 4), (5, 2, 10), (1, 3, 0)]) == {
    "area": 12, "perimeter": 14, "keypoints": [(2, 4), (5, 0)], "components": 1
}
# Large coordinates (tests coordinate compression / sweep line, not pixel grid!)
big = skyline_metrics([(0, 10**6, 10**5), (5 * 10**5, 15 * 10**5, 2 * 10**5)])
assert big["area"] == 5 * 10**5 * 10**5 + 10**6 * 2 * 10**5
assert big["components"] == 1
""",
        "gold_solution": """import heapq

def skyline_metrics(rects):
    valid = [(l, r, h) for (l, r, h) in rects if l < r and h > 0]
    if not valid:
        return {"area": 0, "perimeter": 0, "keypoints": [], "components": 0}

    events = sorted(set([l for l, _, _ in valid] + [r for _, r, _ in valid]))
    by_left = {}
    for l, r, h in valid:
        by_left.setdefault(l, []).append((h, r))

    heap = []  # (-h, r)
    keypoints = []
    area = 0
    perim = 0
    components = 0
    prev_h = 0
    prev_x = events[0]

    for x in events:
        dx = x - prev_x
        if prev_h > 0 and dx > 0:
            area += prev_h * dx
            perim += 2 * dx  # top + bottom
        for h, r in by_left.get(x, ()):
            heapq.heappush(heap, (-h, r))
        while heap and heap[0][1] <= x:
            heapq.heappop(heap)
        cur_h = -heap[0][0] if heap else 0
        if cur_h != prev_h:
            if prev_h == 0 and cur_h > 0:
                components += 1
            perim += abs(cur_h - prev_h)
            keypoints.append((x, cur_h))
        prev_h = cur_h
        prev_x = x

    return {
        "area": area,
        "perimeter": perim,
        "keypoints": keypoints,
        "components": components,
    }
""",
    })

    # ------------------------------------------------------------------
    # evo_14: Three-Way Structured JSON Merge with Array Key-Matching & Conflicts
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "evo_14",
        "split": "evo",
        "category": "data_transform",
        "difficulty": "hard",
        "entry_point": "three_way_merge",
        "prompt": """Implement `three_way_merge(base, ours, theirs, array_key: str = "id") -> tuple[object, list[str]]`.

Performs a three-way structural merge of JSON-like values (`dict`, `list`, `str`, `int`, `float`, `bool`, `None`) with deterministic conflict reporting:
1. Base equality shortcuts:
   - If `ours == theirs`: return `(deepcopy(ours), [])`.
   - If `ours == base`: return `(deepcopy(theirs), [])`.
   - If `theirs == base`: return `(deepcopy(ours), [])`.
2. When all three (`base`, `ours`, `theirs`) are `dict`:
   - For every key `k` in `set(base) | set(ours) | set(theirs)`:
     * Present in all 3: recursively merge `(base[k], ours[k], theirs[k])` at path `f"{path}/{k}"`.
     * Present in `base` and `ours`, deleted in `theirs`: if `ours[k] == base[k]`, delete `k`; else CONFLICT at `f"{path}/{k}"` with sentinel `{"__conflict__": True, "base": base[k], "ours": ours[k], "theirs": "__DELETED__"}`.
     * Present in `base` and `theirs`, deleted in `ours`: symmetric (`"ours": "__DELETED__"`).
     * Present in `base` only (deleted by both): omit `k`.
     * Added only in `ours` or only in `theirs`: include it.
     * Added in BOTH `ours` and `theirs` (not in `base`): if equal include it; else CONFLICT with `"base": "__ABSENT__"`.
3. When all three are `list` AND every item across all three lists is a `dict` containing `array_key` (with unique keys within each list):
   - Merge element-wise by `array_key` using the exact same three-way rules as dicts (add/delete/recursive merge, path `f"{path}[{key_val}]"`).
   - Output order: surviving items in `ours` order first, followed by newly added items from `theirs` sorted by `str(item[array_key])`.
4. Otherwise (primitives, mismatched types, or plain lists where both `ours` and `theirs` changed differently from `base`):
   - CONFLICT at `path` (or `"$"` at root) with sentinel `{"__conflict__": True, "base": deepcopy(base), "ours": deepcopy(ours), "theirs": deepcopy(theirs)}`.
Return `(merged_value, sorted(conflict_paths))` where root path prefix is `"$"` (e.g. `"$/a/b"`, `"$/items[2]/name"`).""",
        "public_tests": """b = {"a": 1, "b": 2}
o = {"a": 10, "b": 2}
t = {"a": 1, "b": 20, "c": 3}
m, conf = three_way_merge(b, o, t)
assert m == {"a": 10, "b": 20, "c": 3} and conf == []
""",
        "hidden_tests": """# Delete vs modify conflict
b = {"x": 1, "y": 2}
o = {"x": 9, "y": 2}
t = {"y": 2}
m, conf = three_way_merge(b, o, t)
assert conf == ["$/x"]
assert m["x"] == {"__conflict__": True, "base": 1, "ours": 9, "theirs": "__DELETED__"}
# Keyed array merge: modify, delete, add, and nested conflict
b2 = {"items": [{"id": 1, "v": "a", "k": 1}, {"id": 2, "v": "b"}]}
o2 = {"items": [{"id": 1, "v": "a2", "k": 1}, {"id": 3, "v": "c"}]}
t2 = {"items": [{"id": 1, "v": "a", "k": 9}, {"id": 2, "v": "b"}, {"id": 4, "v": "d"}]}
m2, conf2 = three_way_merge(b2, o2, t2)
assert conf2 == []
assert m2 == {"items": [{"id": 1, "v": "a2", "k": 9}, {"id": 3, "v": "c"}, {"id": 4, "v": "d"}]}
# Both add same key with different value
m3, conf3 = three_way_merge({}, {"a": 1}, {"a": 2})
assert conf3 == ["$/a"] and m3["a"]["base"] == "__ABSENT__"
# Plain list atomic conflict
m4, conf4 = three_way_merge({"l": [1, 2]}, {"l": [1, 3]}, {"l": [1, 4]})
assert conf4 == ["$/l"] and m4["l"]["__conflict__"] is True
# Root conflict
m5, conf5 = three_way_merge(1, 2, 3)
assert conf5 == ["$"] and m5 == {"__conflict__": True, "base": 1, "ours": 2, "theirs": 3}
""",
        "gold_solution": """import copy

def _is_keyed_list(lst, key):
    if not isinstance(lst, list):
        return False
    seen = set()
    for item in lst:
        if not isinstance(item, dict) or key not in item:
            return False
        k = item[key]
        if k in seen:
            return False
        seen.add(k)
    return True

def three_way_merge(base, ours, theirs, array_key: str = "id"):
    conflicts = []

    def merge(b, o, t, path: str):
        if o == t:
            return copy.deepcopy(o)
        if o == b:
            return copy.deepcopy(t)
        if t == b:
            return copy.deepcopy(o)

        if isinstance(b, dict) and isinstance(o, dict) and isinstance(t, dict):
            out = {}
            all_keys = sorted(set(b) | set(o) | set(t), key=str)
            for k in all_keys:
                sub = f"{path}/{k}"
                in_b, in_o, in_t = k in b, k in o, k in t
                if in_b and in_o and in_t:
                    out[k] = merge(b[k], o[k], t[k], sub)
                elif in_b and in_o and not in_t:
                    if o[k] != b[k]:
                        conflicts.append(sub)
                        out[k] = {"__conflict__": True, "base": copy.deepcopy(b[k]), "ours": copy.deepcopy(o[k]), "theirs": "__DELETED__"}
                elif in_b and not in_o and in_t:
                    if t[k] != b[k]:
                        conflicts.append(sub)
                        out[k] = {"__conflict__": True, "base": copy.deepcopy(b[k]), "ours": "__DELETED__", "theirs": copy.deepcopy(t[k])}
                elif not in_b and in_o and not in_t:
                    out[k] = copy.deepcopy(o[k])
                elif not in_b and not in_o and in_t:
                    out[k] = copy.deepcopy(t[k])
                elif not in_b and in_o and in_t:
                    if o[k] == t[k]:
                        out[k] = copy.deepcopy(o[k])
                    else:
                        conflicts.append(sub)
                        out[k] = {"__conflict__": True, "base": "__ABSENT__", "ours": copy.deepcopy(o[k]), "theirs": copy.deepcopy(t[k])}
            return out

        if _is_keyed_list(b, array_key) and _is_keyed_list(o, array_key) and _is_keyed_list(t, array_key):
            mb = {x[array_key]: x for x in b}
            mo = {x[array_key]: x for x in o}
            mt = {x[array_key]: x for x in t}
            out_list = []
            # Process keys in `ours` order first
            seen = set()
            for item in o:
                k = item[array_key]
                seen.add(k)
                sub = f"{path}[{k}]"
                if k in mb and k in mt:
                    out_list.append(merge(mb[k], mo[k], mt[k], sub))
                elif k in mb and k not in mt:
                    if mo[k] != mb[k]:
                        conflicts.append(sub)
                        out_list.append({"__conflict__": True, "base": copy.deepcopy(mb[k]), "ours": copy.deepcopy(mo[k]), "theirs": "__DELETED__"})
                elif k not in mb and k in mt:
                    if mo[k] == mt[k]:
                        out_list.append(copy.deepcopy(mo[k]))
                    else:
                        conflicts.append(sub)
                        out_list.append({"__conflict__": True, "base": "__ABSENT__", "ours": copy.deepcopy(mo[k]), "theirs": copy.deepcopy(mt[k])})
                else:
                    out_list.append(copy.deepcopy(mo[k]))
            # Then keys only in theirs (sorted by str(k))
            theirs_only = sorted([k for k in mt if k not in seen], key=str)
            for k in theirs_only:
                sub = f"{path}[{k}]"
                if k in mb:
                    if mt[k] != mb[k]:
                        conflicts.append(sub)
                        out_list.append({"__conflict__": True, "base": copy.deepcopy(mb[k]), "ours": "__DELETED__", "theirs": copy.deepcopy(mt[k])})
                else:
                    out_list.append(copy.deepcopy(mt[k]))
            return out_list

        conflicts.append(path)
        return {"__conflict__": True, "base": copy.deepcopy(b), "ours": copy.deepcopy(o), "theirs": copy.deepcopy(t)}

    merged = merge(base, ours, theirs, "$")
    return merged, sorted(conflicts)
""",
    })

    # ------------------------------------------------------------------
    # evo_15: POSIX Path Resolver with True Symlink Semantics & Cycle Detection
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "evo_15",
        "split": "evo",
        "category": "parser_dsl",
        "difficulty": "hard",
        "entry_point": "resolve_path",
        "prompt": """Implement `resolve_path(path: str, cwd: str, symlinks: dict[str, str], max_links: int = 16) -> str`.

Implements true POSIX realpath resolution on a virtual filesystem:
1. If `path` is relative (does not start with `/`), resolve starting from `cwd` (which is itself resolved first, including any symlinks in `cwd`!).
2. Components are processed strictly LEFT-TO-RIGHT:
   - Empty components (from `//`) and `.` are ignored.
   - `..` pops the last resolved component (staying at `/` if already at root).
   - Regular name `comp` is appended to current resolved prefix `cur`.
   - IMMEDIATELY after forming `cur`, check if `cur` is a key in `symlinks`!
     * Crucial POSIX rule: `symlinks` MUST be expanded BEFORE processing any subsequent `..`!
       For example, if `symlinks={"/a/b": "/x/y/z"}`, then `"/a/b/.."` expands `/a/b` -> `/x/y/z` first, and then `..` yields `"/x/y"`, NOT `"/a"`!
     * If the symlink target is relative (e.g., `symlinks={"/a/b": "../c/d"}`), it is resolved relative to the symlink's PARENT directory (`/a`), yielding `/c/d` before continuing with remaining path components!
     * Symlink targets may themselves contain symlinks, `.`, `..`, and chains of symlinks.
3. Each symlink expansion increments a counter; if total expansions exceed `max_links`, raise `RuntimeError("SymlinkLoop")`.
4. Return normalized absolute path with no trailing slash (except `"/"`).""",
        "public_tests": """assert resolve_path("/a/b/..", "/", {"/a/b": "/x/y/z"}) == "/x/y"
assert resolve_path("sub/file", "/home/u", {}) == "/home/u/sub/file"
""",
        "hidden_tests": """# Relative symlink target + chained symlinks
links = {
    "/a/b": "../c/d",
    "/c/d": "/real/dir",
    "/real/dir/link": "sub/../leaf",
}
assert resolve_path("/a/b/link/..", "/", links) == "/real/dir"
assert resolve_path("/a/b/link", "/", links) == "/real/dir/leaf"
# Symlink inside cwd!
assert resolve_path("../k", "/a/b", links) == "/real/k"
# Root .. clamping & repeated slashes
assert resolve_path("///a//./../../b/.", "/", {}) == "/b"
assert resolve_path("..", "/", {}) == "/"
# Symlink cycle detection
try:
    resolve_path("/loop/x", "/", {"/loop": "/loop2", "/loop2": "/loop"}, max_links=10)
    assert False
except RuntimeError as e:
    assert "SymlinkLoop" in str(e)
# Exact max_links boundary (1 expansion with max_links=1 succeeds, 2 fails)
assert resolve_path("/p", "/", {"/p": "/q"}, max_links=1) == "/q"
try:
    resolve_path("/p", "/", {"/p": "/q", "/q": "/r"}, max_links=1)
    assert False
except RuntimeError:
    pass
""",
        "gold_solution": """from collections import deque

def resolve_path(path: str, cwd: str, symlinks: dict, max_links: int = 16) -> str:
    links_used = [0]

    def _resolve_from(raw: str, base_stack: list):
        stack = list(base_stack)
        if raw.startswith("/"):
            stack = []
        queue = deque(p for p in raw.split("/") if p)

        while queue:
            comp = queue.popleft()
            if comp == ".":
                continue
            if comp == "..":
                if stack:
                    stack.pop()
                continue
            stack.append(comp)
            cur = "/" + "/".join(stack)
            if cur in symlinks:
                links_used[0] += 1
                if links_used[0] > max_links:
                    raise RuntimeError("SymlinkLoop")
                target = symlinks[cur]
                if target.startswith("/"):
                    stack = []
                else:
                    stack.pop()  # relative to symlink's parent directory
                t_parts = [p for p in target.split("/") if p]
                for tp in reversed(t_parts):
                    queue.appendleft(tp)
        return stack

    if path.startswith("/"):
        final_stack = _resolve_from(path, [])
    else:
        cwd_stack = _resolve_from(cwd, [])
        final_stack = _resolve_from(path, cwd_stack)
    return "/" + "/".join(final_stack)
""",
    })

    # ------------------------------------------------------------------
    # evo_16: Bounded Coin Change with Max Distinct Denominations & Strict Tie-Breaking
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "evo_16",
        "split": "evo",
        "category": "algo_constrained",
        "difficulty": "hard",
        "entry_point": "make_change",
        "prompt": """Implement `make_change(amount: int, inventory: dict[int, int], max_distinct: int | None = None) -> dict[int, int] | None`.

Given target `amount >= 0`, available `inventory` mapping `{denomination: max_count}` (denomination > 0, count >= 0), and optional `max_distinct`:
1. Find counts `{denom: used}` (`0 < used <= inventory[denom]`) summing to `amount`, using AT MOST `max_distinct` distinct denominations (if `max_distinct is not None`).
2. Optimization priority:
   - MINIMIZE total number of coins/bills used (`sum(used)`).
   - Tie-break by preferring LARGER denominations: compare the sorted descending list of individual coin values (e.g., `[8, 4]` beats `[6, 6]`; `[10, 5, 5]` beats `[10, 4, 4, 2]`, Wait: fewer coins beats more coins first, so among EQUAL total coin count, compare descending coin tuples lexicographically and pick the LARGEST!).
3. If `amount == 0`, return `{}`. If impossible, return `None`. Omit denominations with 0 used in the returned dict.""",
        "public_tests": """assert make_change(12, {8: 1, 6: 2, 4: 1}) == {8: 1, 4: 1}
assert make_change(12, {8: 1, 6: 2, 4: 1}, max_distinct=1) == {6: 2}
""",
        "hidden_tests": """assert make_change(0, {5: 2}) == {}
assert make_change(7, {2: 10}) is None
assert make_change(11, {10: 1, 6: 2, 5: 2, 1: 1}) == {6: 1, 5: 1}  # 2 coins, [6,5] > [10,1]? Wait [10,1] > [6,5]!
""",
        "gold_solution": "",
    })
    # Fix that comment/assertion carefully: [10, 1] has 2 coins and (10, 1) > (6, 5) lexicographically!
    tasks[-1]["hidden_tests"] = """assert make_change(0, {5: 2}) == {}
assert make_change(7, {2: 10}) is None
# Both {10:1, 1:1} and {6:1, 5:1} use 2 coins; descending tuple (10, 1) > (6, 5)
assert make_change(11, {10: 1, 6: 2, 5: 2, 1: 1}) == {10: 1, 1: 1}
# With inventory {10:0, ...} ignored
assert make_change(11, {10: 0, 6: 2, 5: 2, 1: 5}) == {6: 1, 5: 1}
# Greedy traps: 18 with {10:1, 9:2, 1:8} -> {9:2} (2 coins) beats {10:1, 1:8} (9 coins)
assert make_change(18, {10: 1, 9: 2, 1: 8}) == {9: 2}
# Max distinct forces suboptimal coin count: 15 with {10:1, 5:1, 3:5} and max_distinct=1 -> {3:5}
assert make_change(15, {10: 1, 5: 1, 3: 5}, max_distinct=1) == {3: 5}
assert make_change(15, {10: 1, 5: 1, 3: 5}, max_distinct=2) == {10: 1, 5: 1}
assert make_change(15, {10: 1, 5: 1, 3: 5}, max_distinct=0) is None
# Multi-coin larger amount
assert make_change(63, {25: 2, 21: 3, 10: 2, 1: 5}) == {21: 3}
"""
    tasks[-1]["gold_solution"] = """def make_change(amount: int, inventory: dict, max_distinct=None):
    if amount == 0:
        return {}
    if amount < 0 or (max_distinct is not None and max_distinct <= 0):
        return None
    denoms = sorted(((d, c) for d, c in inventory.items() if d > 0 and c > 0), reverse=True)
    if not denoms:
        return None
    D = len(denoms) if max_distinct is None else min(len(denoms), max_distinct)

    # dp[a][k] = (total_coins, desc_tuple) or None
    # Better: smaller total_coins, then LARGER desc_tuple
    def better(cand, cur):
        if cur is None:
            return True
        if cand[0] != cur[0]:
            return cand[0] < cur[0]
        return cand[1] > cur[1]

    dp = [[None] * (D + 1) for _ in range(amount + 1)]
    dp[0][0] = (0, ())

    for d, cnt in denoms:
        new_dp = [row[:] for row in dp]
        for a in range(amount + 1):
            for k in range(D):
                base = dp[a][k]
                if base is None:
                    continue
                max_u = min(cnt, (amount - a) // d)
                for u in range(1, max_u + 1):
                    na = a + u * d
                    # Since denoms are processed in strictly descending order, appending (d,)*u preserves descending order!
                    cand = (base[0] + u, base[1] + (d,) * u)
                    if better(cand, new_dp[na][k + 1]):
                        new_dp[na][k + 1] = cand
        dp = new_dp

    best = None
    for k in range(1, D + 1):
        if dp[amount][k] is not None and better(dp[amount][k], best):
            best = dp[amount][k]
    if best is None:
        return None
    out = {}
    for c in best[1]:
        out[c] = out.get(c, 0) + 1
    return out
"""

    # ------------------------------------------------------------------
    # evo_17: Continuous Token Bucket Rate Limiter with Debt Borrowing & Out-of-Order Events
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "evo_17",
        "split": "evo",
        "category": "data_transform",
        "difficulty": "hard",
        "entry_point": "simulate_rate_limiter",
        "prompt": """Implement `simulate_rate_limiter(events: list[tuple[float, str, float]], rate_per_sec: float, capacity: float, max_debt: float = 0.0) -> list[tuple[str, bool, float]]`.

Events are `(timestamp, req_id, cost)` and may arrive OUT OF ORDER:
1. Sort events chronologically by `timestamp`, breaking equal-timestamp ties by ORIGINAL input order (stable sort).
2. If `events` is empty, return `[]`.
3. Bucket state starts FULL (`tokens = float(capacity)`) at the timestamp of the FIRST chronological event.
4. For each event `(ts, req_id, cost)` in chronological order:
   - First refill: `tokens = min(float(capacity), tokens + (ts - last_ts) * rate_per_sec)`, then set `last_ts = ts`.
   - Admission rule (with burst borrowing `max_debt >= 0`):
     * If `cost <= 0`: always allowed (deduct 0).
     * Else a request is ALLOWED iff `tokens > 1e-12` (bucket is NOT already empty or in debt) AND `tokens - cost >= -max_debt - 1e-12`.
     * If allowed: `tokens -= cost` (note: `tokens` may become negative down to `-max_debt`, and subsequent refills pay off debt before accumulating positive tokens!).
     * If rejected: `tokens` is unchanged.
   - Record `(req_id, allowed, round(tokens, 6))` (normalize `-0.0` to `0.0`).
5. Return the list of records in chronological processing order.""",
        "public_tests": """ev = [(0.0, "r1", 6.0), (0.0, "r2", 2.0), (2.0, "r3", 2.0)]
assert simulate_rate_limiter(ev, rate_per_sec=1.0, capacity=5.0, max_debt=2.0) == [
    ("r1", True, -1.0), ("r2", False, -1.0), ("r3", True, -1.0)
]
""",
        "hidden_tests": """# Out-of-order events + stable tie-break
ev1 = [(2.0, "b", 3.0), (0.0, "a1", 4.0), (0.0, "a2", 4.0)]
assert simulate_rate_limiter(ev1, rate_per_sec=2.0, capacity=5.0, max_debt=3.0) == [
    ("a1", True, 1.0),
    ("a2", True, -3.0),
    ("b", True, -2.0),  # at t=2, refill +4 -> +1.0, then -3.0 = -2.0
]
# Cannot borrow when tokens == 0.0 exactly!
ev2 = [(0.0, "x", 5.0), (0.0, "y", 1.0), (0.5, "z", 2.0)]
assert simulate_rate_limiter(ev2, rate_per_sec=2.0, capacity=5.0, max_debt=5.0) == [
    ("x", True, 0.0),
    ("y", False, 0.0),
    ("z", True, -1.0),
]
# Capacity cap prevents over-refill
ev3 = [(0.0, "a", 2.0), (100.0, "b", 6.0), (100.0, "c", 5.0)]
assert simulate_rate_limiter(ev3, rate_per_sec=10.0, capacity=5.0, max_debt=0.0) == [
    ("a", True, 3.0), ("b", False, 5.0), ("c", True, 0.0)
]
assert simulate_rate_limiter([], 1.0, 5.0) == []
""",
        "gold_solution": """def simulate_rate_limiter(events, rate_per_sec: float, capacity: float, max_debt: float = 0.0):
    if not events:
        return []
    indexed = sorted(enumerate(events), key=lambda x: (x[1][0], x[0]))
    tokens = float(capacity)
    last_ts = float(indexed[0][1][0])
    out = []
    eps = 1e-12
    for _, (ts, req_id, cost) in indexed:
        ts = float(ts)
        cost = float(cost)
        tokens = min(float(capacity), tokens + (ts - last_ts) * float(rate_per_sec))
        last_ts = ts
        if cost <= 0:
            allowed = True
        elif tokens > eps and (tokens - cost) >= (-float(max_debt) - eps):
            allowed = True
            tokens -= cost
        else:
            allowed = False
        val = round(tokens, 6)
        if val == 0.0:
            val = 0.0
        out.append((req_id, allowed, val))
    return out
""",
    })

    # ------------------------------------------------------------------
    # evo_18: Optimal RLE Compression After <= K Deletions (With Lex Tie-Breaking)
    # ------------------------------------------------------------------
    tasks.append({
        "task_id": "evo_18",
        "split": "evo",
        "category": "algo_constrained",
        "difficulty": "hard",
        "entry_point": "min_rle_after_deletions",
        "prompt": """Implement `min_rle_after_deletions(s: str, max_deletions: int) -> tuple[int, str]`.

Run-length encoding (RLE) of a string replaces each maximal contiguous run of `k` copies of char `c` by:
- `c` if `k == 1`
- `f"{c}{k}"` if `k >= 2` (e.g., `"aaab"` -> `"a3b"`, `"a" * 10` -> `"a10"` of length 3).

Given lowercase ASCII string `s` (`len(s) <= 80`) and `max_deletions >= 0`:
You may delete AT MOST `max_deletions` characters from `s` (leaving a subsequence `t`).
Find the subsequence `t` whose RLE string `rle(t)` has:
1. MINIMUM length `len(rle(t))`.
2. Tie-break by LEXICOGRAPHICALLY SMALLEST `rle(t)`.
Return `(len(best_rle), best_rle)`.""",
        "public_tests": """assert min_rle_after_deletions("aaabcccd", 2) == (4, "a3c3")
assert min_rle_after_deletions("aabbaa", 2) == (2, "a4")
""",
        "hidden_tests": """assert min_rle_after_deletions("aaaaaaaaaaa", 0) == (3, "a11")
assert min_rle_after_deletions("aaaaaaaaaaa", 2) == (2, "a9")
assert min_rle_after_deletions("abca", 1) == (3, "aba")  # delete c -> aba vs delete b -> aca vs delete a -> abc; "aba" < "abc" < "aca"!
assert min_rle_after_deletions("abc", 3) == (0, "")
assert min_rle_after_deletions("bbbaaabbb", 3) == (2, "b6")
assert min_rle_after_deletions("zzyyxx", 2) == (4, "x2y2")  # wait deleting zz -> y2x2, wait order of subsequence! Deleting z,z leaves "yyxx" -> "y2x2", deleting x,x leaves "zzyy" -> "z2y2", deleting y,y leaves "zzxx" -> "z2x2"; smallest is "y2x2"!
""",
        "gold_solution": """""",
    })
    # Fix the test expectation for "zzyyxx" with k=2:
    # Deleting zz -> "yyxx" -> "y2x2"; deleting yy -> "zzxx" -> "z2x2"; deleting xx -> "zzyy" -> "z2y2".
    # Smallest lex is "y2x2"! And "abca" k=1 -> delete b:"aca", delete c:"aba", delete first a:"bca", delete last a:"abc" -> "aba"!
    tasks[-1]["hidden_tests"] = """assert min_rle_after_deletions("aaaaaaaaaaa", 0) == (3, "a11")
assert min_rle_after_deletions("aaaaaaaaaaa", 2) == (2, "a9")
assert min_rle_after_deletions("abca", 1) == (3, "aba")
assert min_rle_after_deletions("abc", 3) == (0, "")
assert min_rle_after_deletions("bbbaaabbb", 3) == (2, "b6")
assert min_rle_after_deletions("zzyyxx", 2) == (4, "y2x2")
assert min_rle_after_deletions("a" * 10 + "b" + "a" * 2, 4) == (2, "a9")
assert min_rle_after_deletions("a" * 10 + "b" + "a" * 2, 3) == (3, "a10")
assert min_rle_after_deletions("", 5) == (0, "")
"""
    tasks[-1]["gold_solution"] = """from functools import lru_cache

def _rle_chunk(ch: str, cnt: int) -> str:
    return ch if cnt == 1 else f"{ch}{cnt}"

def min_rle_after_deletions(s: str, max_deletions: int):
    n = len(s)
    if max_deletions >= n:
        return (0, "")

    @lru_cache(maxsize=None)
    def dp(i: int, k: int):
        # Returns (min_len, lex_best_rle) for s[i:] with <= k deletions
        if n - i <= k:
            return (0, "")
        if i == n:
            return (0, "")
        # Option 1: delete s[i]
        best = (10**9, "")
        if k > 0:
            best = dp(i + 1, k - 1)
        # Option 2: keep s[i] as start of a run of character ch = s[i]
        # We can extend this run up to any j >= i where s[j] == ch, deleting non-ch chars in between,
        # OR optionally also deleting some occurrences of ch inside the run!
        # Note: deleting an occurrence of ch inside the same run can shorten e.g. 10 -> 9!
        ch = s[i]
        # Collect all indices of ch starting at i; for each end index j with s[j]==ch,
        # let non_ch = count of non-ch in (i..j), ch_cnt = count of ch in [i..j].
        # We MUST delete all non_ch; we may also delete extra_del in [0, min(ch_cnt - 1, k - non_ch)] copies of ch.
        # In fact, only keeping c in {1, 9, ch_cnt} (or any valid c = ch_cnt - extra_del) matters — wait
        # for lex tie-breaking ("a9" vs "a8" vs "a2": "a2" < "a8" < "a9"!), ANY c with smaller lex can win!
        non_ch = 0
        ch_cnt = 0
        for j in range(i, n):
            if s[j] == ch:
                ch_cnt += 1
                if non_ch > k:
                    break
                rem_k = k - non_ch
                # Choose how many of the ch_cnt copies to delete (at most ch_cnt - 1 so we keep >= 1)
                max_drop = min(ch_cnt - 1, rem_k)
                # Try every kept count c in [ch_cnt - max_drop .. ch_cnt]
                for drop in range(max_drop + 1):
                    kept = ch_cnt - drop
                    chunk = _rle_chunk(ch, kept)
                    sub_len, sub_str = dp(j + 1, rem_k - drop)
                    cand = (len(chunk) + sub_len, chunk + sub_str)
                    if cand[0] < best[0] or (cand[0] == best[0] and cand[1] < best[1]):
                        best = cand
            else:
                non_ch += 1
                if non_ch > k:
                    break
        return best

    return dp(0, max_deletions)
"""

    return tasks
