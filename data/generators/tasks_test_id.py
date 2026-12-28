"""24 hard held-out in-distribution tasks for D_test_id (strictly unseen during evolution)."""

from typing import Dict, List


def get_test_id_tasks() -> List[Dict]:
    tasks: List[Dict] = []

    # 1. test_id_01: Boolean Logic & Quantifier Query Filter Parser (AND/OR/NOT/IN/regex)
    tasks.append({
        "task_id": "test_id_01",
        "split": "test_id",
        "category": "parser_dsl",
        "difficulty": "hard",
        "entry_point": "filter_records",
        "prompt": """Implement `filter_records(records: list[dict], query: str) -> list[dict]`.

Filters `records` (preserving original order) using a DSL boolean query string:
1. Precedence (LOWEST to HIGHEST): `OR` < `AND` < `NOT` < parentheses `(...)` < atomic predicates. Keywords `AND`, `OR`, `NOT`, `IN` are case-insensitive.
2. Atomic predicates:
   - `field == val`, `field != val`, `field < val`, `field <= val`, `field > val`, `field >= val`
   - `field IN [v1, v2, ...]` (or `field NOT IN [...]`)
   - `field ~= "pattern"` (regex search via `re.search` on string value; `False` if field missing/not str)
   - `field` supports dotted nested lookup (`meta.score`); if missing or `None`, comparisons `<, <=, >, >=` return `False`, `== None` returns `True`, `!= None` returns `True` if non-None else `False`.
   - Values in query: single/double quoted strings (supporting `\\"` / `\\'`), ints, floats, `true`/`false`/`null`.
3. Invalid query syntax raises `ValueError`.""",
        "public_tests": """recs = [{"id": 1, "meta": {"score": 85}, "tag": "ml"}, {"id": 2, "meta": {"score": 40}, "tag": "sys"}]
assert [r["id"] for r in filter_records(recs, 'meta.score >= 80 AND tag IN ["ml", "nlp"]')] == [1]
""",
        "hidden_tests": """recs = [
    {"id": 1, "a": 10, "name": "alpha_1", "meta": {"v": 2}},
    {"id": 2, "a": 20, "name": "beta_2", "meta": {"v": None}},
    {"id": 3, "a": None, "name": "alpha_99", "meta": {}},
    {"id": 4, "a": 10, "name": "gamma", "meta": {"v": 5}},
]
assert [r["id"] for r in filter_records(recs, 'a == 10 AND NOT (name ~= "^gam")')] == [1]
assert [r["id"] for r in filter_records(recs, 'meta.v == null OR meta.v > 3')] == [2, 3, 4]
assert [r["id"] for r in filter_records(recs, 'a < 15 OR id == 2')] == [1, 2, 4]
assert [r["id"] for r in filter_records(recs, 'name NOT IN ["alpha_1", "gamma"] AND a != null')] == [2]
assert [r["id"] for r in filter_records(recs, 'id == 1 or id == 2 and id == 3')] == [1]  # AND binds tighter than OR!
for bad in ["", "a ==", "(a == 1", "a == 1 AND"]:
    try:
        filter_records(recs, bad)
        assert False
    except ValueError:
        pass
""",
        "gold_solution": """import re

_TOK_RE = re.compile(
    r'\\s*(?:(\"(?:\\\\.|[^\"\\\\])*\")|(\\'(?:\\\\.|[^\\'\\\\])*\\')|(==|!=|<=|>=|~=|[<>()\\[\\],])|(-?\\d+\\.\\d+|-?\\d+)|([A-Za-z_][A-Za-z0-9_.]*)|(.))'
)

def _get_field(rec, path: str):
    cur = rec
    for p in path.split("."):
        if isinstance(cur, dict) and p in cur:
            cur = cur[p]
        else:
            return None
    return cur

def _unescape(s: str) -> str:
    q = s[0]
    inner = s[1:-1]
    return inner.replace("\\\\" + q, q).replace("\\\\\\\\", "\\\\")

def filter_records(records, query: str):
    tokens = []
    for m in _TOK_RE.finditer(query):
        dq, sq, op, num, ident, bad = m.groups()
        if bad is not None:
            raise ValueError(f"Unexpected char: {bad}")
        if dq is not None: tokens.append(("STR", _unescape(dq)))
        elif sq is not None: tokens.append(("STR", _unescape(sq)))
        elif op is not None: tokens.append(("OP", op))
        elif num is not None: tokens.append(("NUM", float(num) if "." in num else int(num)))
        elif ident is not None:
            up = ident.upper()
            if up in ("AND", "OR", "NOT", "IN"):
                tokens.append(("KW", up))
            elif up == "TRUE": tokens.append(("LIT", True))
            elif up == "FALSE": tokens.append(("LIT", False))
            elif up == "NULL": tokens.append(("LIT", None))
            else: tokens.append(("ID", ident))
    if not tokens:
        raise ValueError("Empty query")

    pos = 0
    def peek():
        return tokens[pos] if pos < len(tokens) else None
    def take(exp=None):
        nonlocal pos
        t = peek()
        if t is None or (exp is not None and t != exp):
            raise ValueError(f"Expected {exp}, got {t}")
        pos += 1
        return t

    def parse_val():
        t = take()
        if t[0] in ("STR", "NUM", "LIT"):
            return t[1]
        raise ValueError(f"Expected literal, got {t}")

    def parse_list():
        take(("OP", "["))
        vals = []
        if peek() != ("OP", "]"):
            vals.append(parse_val())
            while peek() == ("OP", ","):
                take()
                vals.append(parse_val())
        take(("OP", "]"))
        return vals

    def parse_or():
        node = parse_and()
        while peek() == ("KW", "OR"):
            take()
            rhs = parse_and()
            node = ("OR", node, rhs)
        return node

    def parse_and():
        node = parse_not()
        while peek() == ("KW", "AND"):
            take()
            rhs = parse_not()
            node = ("AND", node, rhs)
        return node

    def parse_not():
        if peek() == ("KW", "NOT"):
            take()
            return ("NOT", parse_not())
        return parse_atom()

    def parse_atom():
        if peek() == ("OP", "("):
            take()
            node = parse_or()
            take(("OP", ")"))
            return node
        t = take()
        if t[0] != "ID":
            raise ValueError(f"Expected field identifier, got {t}")
        field = t[1]
        nxt = peek()
        if nxt == ("KW", "IN"):
            take()
            return ("IN", field, parse_list())
        if nxt == ("KW", "NOT"):
            take()
            take(("KW", "IN"))
            return ("NOT_IN", field, parse_list())
        if nxt and nxt[0] == "OP" and nxt[1] in ("==", "!=", "<", "<=", ">", ">=", "~="):
            op = take()[1]
            val = parse_val()
            return ("CMP", op, field, val)
        raise ValueError(f"Expected operator after {field}")

    ast_root = parse_or()
    if pos != len(tokens):
        raise ValueError("Trailing tokens")

    def ev(node, rec) -> bool:
        k = node[0]
        if k == "OR": return ev(node[1], rec) or ev(node[2], rec)
        if k == "AND": return ev(node[1], rec) and ev(node[2], rec)
        if k == "NOT": return not ev(node[1], rec)
        if k == "IN": return _get_field(rec, node[1]) in node[2]
        if k == "NOT_IN": return _get_field(rec, node[1]) not in node[2]
        if k == "CMP":
            _, op, field, val = node
            rv = _get_field(rec, field)
            if op == "==": return rv == val
            if op == "!=": return rv != val
            if op == "~=":
                return isinstance(rv, str) and isinstance(val, str) and (re.search(val, rv) is not None)
            if rv is None or val is None:
                return False
            if op == "<": return rv < val
            if op == "<=": return rv <= val
            if op == ">": return rv > val
            if op == ">=": return rv >= val
        return False

    return [r for r in records if ev(ast_root, r)]
""",
    })

    # 2. test_id_02: Bi-Temporal Interval Join & Point-in-Time Snapshot
    tasks.append({
        "task_id": "test_id_02",
        "split": "test_id",
        "category": "data_transform",
        "difficulty": "hard",
        "entry_point": "temporal_join",
        "prompt": """Implement `temporal_join(left: list[tuple[str, int, int, object]], right: list[tuple[str, int, int, object]]) -> list[tuple[str, int, int, object, object]]`.

Each record is `(key, start, end, value)` valid over half-open time `[start, end)` (`start < end`; ignore invalid `start >= end`).
Within `left` alone (and within `right` alone), intervals for the same `key` are non-overlapping.
Perform a **FULL OUTER TEMPORAL JOIN** on `key` over time:
- Partition the union of all active time ranges of each `key` into elementary non-overlapping sub-intervals `[s, e)` on which BOTH `left_val` (or `None` if absent) and `right_val` (or `None` if absent) are constant.
- Skip sub-intervals where BOTH `left_val is None` and `right_val is None`.
- Coalesce ADJACENT sub-intervals `[a, b)` and `[b, c)` for the same `key` if `(left_val, right_val)` are IDENTICAL!
- Return sorted by `(key, start, end)`.""",
        "public_tests": """L = [("k1", 0, 10, "A")]
R = [("k1", 5, 15, 1)]
assert temporal_join(L, R) == [("k1", 0, 5, "A", None), ("k1", 5, 10, "A", 1), ("k1", 10, 15, None, 1)]
""",
        "hidden_tests": """L = [("a", 0, 4, 1), ("a", 4, 8, 1), ("a", 10, 12, 2), ("b", 1, 1, 9)]
R = [("a", 2, 6, "x"), ("c", 0, 3, "z")]
# On [0,2): (1,None), [2,6): (1,"x") coalesced across 4!, [6,8): (1,None), [10,12): (2,None), c:[0,3):(None,"z")
assert temporal_join(L, R) == [
    ("a", 0, 2, 1, None),
    ("a", 2, 6, 1, "x"),
    ("a", 6, 8, 1, None),
    ("a", 10, 12, 2, None),
    ("c", 0, 3, None, "z"),
]
# Both sides change identically adjacent -> coalesced
L2 = [("k", 0, 5, "v"), ("k", 5, 10, "v")]
R2 = [("k", 0, 10, 9)]
assert temporal_join(L2, R2) == [("k", 0, 10, "v", 9)]
assert temporal_join([], []) == []
""",
        "gold_solution": """def temporal_join(left, right):
    by_key_l = {}
    by_key_r = {}
    keys = set()
    for k, s, e, v in left:
        if s < e:
            by_key_l.setdefault(k, []).append((s, e, v))
            keys.add(k)
    for k, s, e, v in right:
        if s < e:
            by_key_r.setdefault(k, []).append((s, e, v))
            keys.add(k)

    out = []
    for k in sorted(keys):
        ls = sorted(by_key_l.get(k, []))
        rs = sorted(by_key_r.get(k, []))
        pts = sorted({p for s, e, _ in ls + rs for p in (s, e)})
        li = ri = 0
        merged = []
        for idx in range(len(pts) - 1):
            a, b = pts[idx], pts[idx + 1]
            if a >= b:
                continue
            while li < len(ls) and ls[li][1] <= a:
                li += 1
            while ri < len(rs) and rs[ri][1] <= a:
                ri += 1
            lv = ls[li][2] if (li < len(ls) and ls[li][0] <= a < ls[li][1]) else None
            rv = rs[ri][2] if (ri < len(rs) and rs[ri][0] <= a < rs[ri][1]) else None
            if lv is None and rv is None:
                continue
            if merged and merged[-1][2] == a and merged[-1][3] == lv and merged[-1][4] == rv:
                merged[-1] = (k, merged[-1][1], b, lv, rv)
            else:
                merged.append((k, a, b, lv, rv))
        out.extend(merged)
    return out
""",
    })

    # 3. test_id_03: Hierarchical Token-Bucket / Weighted Fair Queueing (WFQ) Packet Scheduler
    tasks.append({
        "task_id": "test_id_03",
        "split": "test_id",
        "category": "stateful_sys",
        "difficulty": "hard",
        "entry_point": "wfq_schedule",
        "prompt": """Implement `wfq_schedule(packets: list[tuple[str, str, int, int]], weights: dict[str, int]) -> list[tuple[str, int, int]]`.

Simulates a non-preemptive Packet-by-Packet Generalized Processor Sharing (WFQ / Virtual Finish Time) scheduler on a link of rate `1` byte/tick:
- Each packet is `(pkt_id, flow_id, arrival_time, size)` (`size > 0`, `arrival_time >= 0`). Input may be unsorted.
- Each flow has positive integer weight `weights[flow_id]`.
- Virtual finish time of packet `p` of flow `f`:
  `S(p) = max(virtual_time(arrival_time), last_finish[f])`, `F(p) = S(p) + size / weights[f]`.
  (Using exact simplified SCFQ virtual clock: when the link is idle at `now` and a packet arrives at `t`, system virtual time `V` starts at `0` or equals the virtual finish time of the packet currently being transmitted! Specifically, implement **Self-Clocked Fair Queueing (SCFQ)**:
  * Maintain link real clock `now = 0`, system virtual clock `V = 0` (exact `Fraction`), and per-flow `last_F[f] = 0`.
  * Whenever a packet arrives at `t <= now` (or when link becomes idle, jump `now` to next arrival time `t`, keeping `V` unchanged), compute its virtual finish tag at arrival/enqueuing time:
    `F(p) = max(V, last_F[f]) + Fraction(size, weights[f])`, update `last_F[f] = F(p)`.
    (If multiple packets arrive at the exact same timestamp, enqueue them in input order.)
  * Whenever the link is free at `now` and the ready queue is non-empty, transmit the ready packet with SMALLEST `(F(p), arrival_time, input_index)`!
  * Upon starting transmission of `p`, set `V = F(p)`, transmit over `[now, now + size)`, advance `now += size` (and enqueue any packets arriving at `t <= now` before picking the next packet!).
- Return `[(pkt_id, start_time, finish_time), ...]` in transmission order.""",
        "public_tests": """pkts = [("p1", "A", 0, 4), ("p2", "B", 0, 4), ("p3", "A", 0, 4)]
assert wfq_schedule(pkts, {"A": 3, "B": 1}) == [("p1", 0, 4), ("p3", 4, 8), ("p2", 8, 12)]
""",
        "hidden_tests": """# Exact fraction comparison avoids float drift (1/3 + 1/3 + 1/3 == 1)
pkts = [
    ("b1", "B", 0, 1),
    ("a1", "A", 0, 3),
    ("b2", "B", 0, 1),
    ("b3", "B", 0, 1),
    ("a2", "A", 2, 3),
]
# weights A=3 (F(a1)=1), B=1 (F(b1)=1, F(b2)=2, F(b3)=3). Tie at F=1 broken by arrival/input -> b1 before a1!
# t=0: b1 runs [0,1], V=1. t=1: a1 runs [1,4], V=1. During [1,4], a2 arrives at t=2 while V=1 -> F(a2)=max(1,1)+3/3=2!
# At t=4 ready: b2 (F=2, arr=0), a2 (F=2, arr=2), b3 (F=3, arr=0) -> b2 runs [4,5], a2 runs [5,8], b3 runs [8,9]!
assert wfq_schedule(pkts, {"A": 3, "B": 1}) == [
    ("b1", 0, 1), ("a1", 1, 4), ("b2", 4, 5), ("a2", 5, 8), ("b3", 8, 9)
]
# Idle gap jump
pkts2 = [("p1", "A", 5, 3), ("p2", "B", 20, 2)]
assert wfq_schedule(pkts2, {"A": 1, "B": 1}) == [("p1", 5, 8), ("p2", 20, 22)]
assert wfq_schedule([], {"A": 1}) == []
""",
        "gold_solution": """import heapq
from fractions import Fraction

def wfq_schedule(packets, weights):
    if not packets:
        return []
    indexed = sorted(enumerate(packets), key=lambda x: (x[1][2], x[0]))
    n = len(indexed)
    ptr = 0
    now = 0
    V = Fraction(0)
    last_f = {}
    ready = []  # (F, arrival, orig_idx, pkt_id, size)
    out = []

    def enqueue_until(t):
        nonlocal ptr
        while ptr < n and indexed[ptr][1][2] <= t:
            orig_idx, (pid, fid, arr, sz) = indexed[ptr]
            lf = last_f.get(fid, Fraction(0))
            ft = max(V, lf) + Fraction(sz, weights[fid])
            last_f[fid] = ft
            heapq.heappush(ready, (ft, arr, orig_idx, pid, sz))
            ptr += 1

    while ptr < n or ready:
        if not ready:
            now = max(now, indexed[ptr][1][2])
            enqueue_until(now)
        ft, arr, orig_idx, pid, sz = heapq.heappop(ready)
        V = ft
        start = now
        end = now + sz
        out.append((pid, start, end))
        now = end
        enqueue_until(now)
    return out
""",
    })

    # 4. test_id_04: Minimum Vertex Cover / Weighted Independent Set on Trees with Forced Nodes
    tasks.append({
        "task_id": "test_id_04",
        "split": "test_id",
        "category": "algo_constrained",
        "difficulty": "hard",
        "entry_point": "max_tree_independent_set",
        "prompt": """Implement `max_tree_independent_set(n: int, edges: list[tuple[int, int]], weights: list[int], forced_in: list[int], forced_out: list[int]) -> tuple[int, list[int]] | None`.

Given a FOREST (may have multiple connected components, nodes `0..n-1`) with arbitrary integer `weights[i]` (may be negative!):
- Select a subset `S` of nodes such that:
  1. No two adjacent nodes are both in `S` (independent set).
  2. Every node in `forced_in` MUST be in `S`.
  3. Every node in `forced_out` MUST NOT be in `S`.
- Maximize total weight `sum(weights[i] for i in S)`; tie-break by LEXICOGRAPHICALLY SMALLEST sorted list `S`!
- Return `(max_weight, sorted_S)`, or `None` if constraints are unsatisfiable (e.g., node in both `forced_in` and `forced_out`, or two adjacent nodes both in `forced_in`).""",
        "public_tests": """assert max_tree_independent_set(4, [(0, 1), (1, 2), (2, 3)], [5, 10, 5, 1], [], []) == (11, [1, 3])
assert max_tree_independent_set(2, [(0, 1)], [5, 5], [0, 1], []) is None
""",
        "hidden_tests": """# Tie-breaking lex smallest + negative weights + disconnected forest
assert max_tree_independent_set(3, [(0, 1), (1, 2)], [5, 5, 0], [], []) == (5, [0])
assert max_tree_independent_set(4, [(0, 1), (2, 3)], [-5, -1, 4, 4], [0], []) == (-1, [0, 2])
assert max_tree_independent_set(4, [(0, 1), (1, 2), (2, 3)], [3, 6, 3, 3], [], [1]) == (6, [0, 2])
assert max_tree_independent_set(2, [(0, 1)], [10, 10], [0], [0]) is None
# Star graph with forced_in leaf
assert max_tree_independent_set(5, [(0, 1), (0, 2), (0, 3), (0, 4)], [100, 1, -2, 3, 4], [1], []) == (8, [1, 3, 4])
assert max_tree_independent_set(0, [], [], [], []) == (0, [])
""",
        "gold_solution": """def max_tree_independent_set(n: int, edges, weights, forced_in, forced_out):
    if n == 0:
        return (0, [])
    fin = set(forced_in)
    fout = set(forced_out)
    if fin & fout:
        return None
    adj = [[] for _ in range(n)]
    for u, v in edges:
        if u in fin and v in fin:
            return None
        adj[u].append(v)
        adj[v].append(u)

    NEG = -10**18
    # dp_in[u] = (weight, sorted_tuple) or None; dp_out[u] = (weight, sorted_tuple) or None
    def better(a, b):
        if b is None: return True
        if a is None: return False
        if a[0] != b[0]: return a[0] > b[0]
        return a[1] < b[1]

    visited = [False] * n
    total_w = 0
    total_nodes = []

    for root in range(n):
        if visited[root]:
            continue
        order = []
        parent = {root: -1}
        stack = [root]
        visited[root] = True
        while stack:
            u = stack.pop()
            order.append(u)
            for v in adj[u]:
                if not visited[v]:
                    visited[v] = True
                    parent[v] = u
                    stack.append(v)

        dp_in = {}
        dp_out = {}
        for u in reversed(order):
            children = [v for v in adj[u] if parent.get(v) == u]
            # Option IN
            if u in fout:
                dp_in[u] = None
            else:
                ok = True
                w_sum = weights[u]
                picked = [u]
                for c in children:
                    if dp_out[c] is None:
                        ok = False
                        break
                    w_sum += dp_out[c][0]
                    picked.extend(dp_out[c][1])
                dp_in[u] = (w_sum, tuple(sorted(picked))) if ok else None

            # Option OUT
            if u in fin:
                dp_out[u] = None
            else:
                ok = True
                w_sum = 0
                picked = []
                for c in children:
                    best_c = dp_in[c] if better(dp_in[c], dp_out[c]) else dp_out[c]
                    if best_c is None:
                        ok = False
                        break
                    w_sum += best_c[0]
                    picked.extend(best_c[1])
                dp_out[u] = (w_sum, tuple(sorted(picked))) if ok else None

        best_root = dp_in[root] if better(dp_in[root], dp_out[root]) else dp_out[root]
        if best_root is None:
            return None
        total_w += best_root[0]
        total_nodes.extend(best_root[1])

    return (total_w, sorted(total_nodes))
""",
    })

    # 5. test_id_05: S-Expression / Mini-Lisp Interpreter with Lexical Closures & Letrec
    tasks.append({
        "task_id": "test_id_05",
        "split": "test_id",
        "category": "parser_dsl",
        "difficulty": "hard",
        "entry_point": "eval_lisp",
        "prompt": """Implement `eval_lisp(code: str) -> object`.

Evaluates a sequence of one or more S-expressions and returns the value of the LAST expression.
Supported syntax & forms:
- Atoms: integers, `#t`/`#f` booleans, symbols. Comments start with `;` to end of line.
- Built-in operators: `+`, `-` (unary negation or n-ary subtraction), `*`, `//` (Python floor div), `=`, `<`, `>`, `<=`, `>=`, `and` (short-circuit), `or` (short-circuit), `not`, `list`, `car`, `cdr`, `cons`, `null?`.
- Special forms:
  * `(define name expr)` or `(define (fn p1 p2 ...) body)` — binds in current frame (supports recursion!).
  * `(lambda (p1 p2 ...) body)` — LEXICAL CLOSURE capturing defining environment!
  * `(if cond then_expr else_expr)` — only `#f` is falsy (`0` and empty list `[]` are TRUTHY as in Scheme!).
  * `(let ((x e1) (y e2)) body)` — parallel binding (expressions evaluated in outer env!).
  * `(begin e1 e2 ...)` — sequential evaluation returning last value.
- Raise `ValueError` on syntax errors or wrong arity, `NameError` on unbound symbol.""",
        "public_tests": """assert eval_lisp("(define (fact n) (if (= n 0) 1 (* n (fact (- n 1))))) (fact 5)") == 120
assert eval_lisp("(let ((x 10)) (define (addx y) (+ x y)) (let ((x 99)) (addx 5)))") == 15
""",
        "hidden_tests": """# Scheme truthiness: 0 is truthy!
assert eval_lisp("(if 0 1 2)") == 1
assert eval_lisp("(if #f 1 2)") == 2
# Parallel let binding (y sees outer x, not inner x!)
assert eval_lisp("(define x 1) (let ((x 10) (y x)) (+ x y))") == 11
# Higher-order closures + list operations + comments
prog = '''
; map over list
(define (my-map f xs)
  (if (null? xs)
      (list)
      (cons (f (car xs)) (my-map f (cdr xs)))))
(define (make-adder k) (lambda (x) (+ x k)))
(my-map (make-adder 3) (list 1 2 3 4))
'''
assert eval_lisp(prog) == [4, 5, 6, 7]
# Short-circuit and/or (avoids division by zero!)
assert eval_lisp("(and #f (// 1 0))") is False
assert eval_lisp("(or #t (// 1 0))") is True
# Unary minus
assert eval_lisp("(- 5)") == -5
assert eval_lisp("(- 10 3 2)") == 5
try:
    eval_lisp("(+ 1 unknown_var)")
    assert False
except NameError:
    pass
try:
    eval_lisp("(+ 1 2")
    assert False
except ValueError:
    pass
""",
        "gold_solution": """import re

class _Env(dict):
    def __init__(self, parent=None):
        super().__init__()
        self.parent = parent
    def find(self, name):
        if name in self:
            return self[name]
        if self.parent is not None:
            return self.parent.find(name)
        raise NameError(f"Unbound symbol: {name}")

class _Closure:
    def __init__(self, params, body, env):
        self.params = params
        self.body = body
        self.env = env

def _tokenize(code: str):
    cleaned = "\\n".join(ln.split(";", 1)[0] for ln in code.splitlines())
    return re.findall(r"\\(|\\)|[^\\s()]+", cleaned)

def _parse_all(tokens):
    pos = 0
    def parse_one():
        nonlocal pos
        if pos >= len(tokens):
            raise ValueError("Unexpected EOF")
        tok = tokens[pos]
        pos += 1
        if tok == "(":
            lst = []
            while pos < len(tokens) and tokens[pos] != ")":
                lst.append(parse_one())
            if pos >= len(tokens):
                raise ValueError("Unclosed '('")
            pos += 1
            return lst
        if tok == ")":
            raise ValueError("Unexpected ')'")
        if tok == "#t": return True
        if tok == "#f": return False
        if re.fullmatch(r"-?\\d+", tok):
            return int(tok)
        return tok
    exprs = []
    while pos < len(tokens):
        exprs.append(parse_one())
    if not exprs:
        raise ValueError("Empty program")
    return exprs

def eval_lisp(code: str):
    env = _Env()
    def _sub(*a):
        if len(a) == 1: return -a[0]
        r = a[0]
        for x in a[1:]: r -= x
        return r
    def _mul(*a):
        r = 1
        for x in a: r *= x
        return r
    env.update({
        "+": lambda *a: sum(a),
        "-": _sub,
        "*": _mul,
        "//": lambda a, b: a // b,
        "=": lambda a, b: a == b,
        "<": lambda a, b: a < b,
        ">": lambda a, b: a > b,
        "<=": lambda a, b: a <= b,
        ">=": lambda a, b: a >= b,
        "not": lambda a: a is False,
        "list": lambda *a: list(a),
        "car": lambda xs: xs[0],
        "cdr": lambda xs: xs[1:],
        "cons": lambda x, xs: [x] + list(xs),
        "null?": lambda xs: len(xs) == 0,
    })

    def ev(expr, e: _Env):
        if isinstance(expr, bool) or isinstance(expr, int):
            return expr
        if isinstance(expr, str):
            return e.find(expr)
        if not expr:
            raise ValueError("Empty application ()")
        head = expr[0]
        if head == "if":
            if len(expr) != 4: raise ValueError("if arity")
            cond = ev(expr[1], e)
            return ev(expr[3], e) if cond is False else ev(expr[2], e)
        if head == "and":
            res = True
            for sub in expr[1:]:
                res = ev(sub, e)
                if res is False:
                    return False
            return res
        if head == "or":
            res = False
            for sub in expr[1:]:
                res = ev(sub, e)
                if res is not False:
                    return res
            return False
        if head == "begin":
            res = None
            for sub in expr[1:]:
                res = ev(sub, e)
            return res
        if head == "define":
            if isinstance(expr[1], list):
                fname, params = expr[1][0], expr[1][1:]
                body = expr[2:]
                e[fname] = _Closure(params, body, e)
                return None
            else:
                e[expr[1]] = ev(expr[2], e)
                return None
        if head == "lambda":
            return _Closure(expr[1], expr[2:], e)
        if head == "let":
            bindings = expr[1]
            vals = [(b[0], ev(b[1], e)) for b in bindings]
            child = _Env(e)
            for k, v in vals:
                child[k] = v
            res = None
            for sub in expr[2:]:
                res = ev(sub, child)
            return res

        fn = ev(head, e)
        args = [ev(a, e) for a in expr[1:]]
        if isinstance(fn, _Closure):
            if len(args) != len(fn.params):
                raise ValueError("Arity mismatch")
            child = _Env(fn.env)
            for p, a in zip(fn.params, args):
                child[p] = a
            res = None
            for sub in fn.body:
                res = ev(sub, child)
            return res
        return fn(*args)

    res = None
    for ex in _parse_all(_tokenize(code)):
        res = ev(ex, env)
    return res
""",
    })

    # 6. test_id_06: Sliding Window Median & Exact Quantile Stream with Removals
    tasks.append({
        "task_id": "test_id_06",
        "split": "test_id",
        "category": "data_transform",
        "difficulty": "hard",
        "entry_point": "sliding_percentiles",
        "prompt": """Implement `sliding_percentiles(events: list[tuple[int, float]], window_ms: int, p: float) -> list[tuple[int, float]]`.

Given a time-ordered stream of `(timestamp_ms, value)` (multiple events MAY share the SAME timestamp!):
- For every DISTINCT timestamp `t` present in `events` (in ascending order), compute the `p`-th percentile (`0.0 <= p <= 100.0`) over all events whose timestamp `ts` satisfies `t - window_ms < ts <= t` (strictly greater than `t - window_ms`, less than or equal to `t`)!
- Use linear interpolation (identical to NumPy `method="linear"`):
  Given sorted window values `a_0 <= a_1 <= ... <= a_{m-1}`:
  `idx = (p / 100.0) * (m - 1)`, `lo = floor(idx)`, `hi = ceil(idx)`, `frac = idx - lo`,
  `result = a[lo] + frac * (a[hi] - a[lo])`.
- Return `[(t, round(result, 6)), ...]` for each distinct `t` in ascending order. Must handle streams up to 5000 events efficiently.""",
        "public_tests": """ev = [(1, 10.0), (2, 20.0), (3, 30.0), (5, 40.0)]
assert sliding_percentiles(ev, window_ms=3, p=50.0) == [(1, 10.0), (2, 15.0), (3, 20.0), (5, 35.0)]
""",
        "hidden_tests": """# Duplicate timestamps must ALL be included before emitting that timestamp's percentile!
ev1 = [(10, 1.0), (10, 5.0), (10, 9.0), (12, 3.0), (15, 7.0)]
# t=10: [1,5,9] p=25 -> idx=0.5 -> 3.0
# t=12 (window (7,12]): [1,3,5,9] p=25 -> idx=0.75 -> 1 + 0.75*(3-1) = 2.5
# t=15 (window (10,15]): [3,7] p=25 -> idx=0.25 -> 3 + 0.25*4 = 4.0
assert sliding_percentiles(ev1, window_ms=5, p=25.0) == [(10, 3.0), (12, 2.5), (15, 4.0)]
assert sliding_percentiles([(1, 5.0), (2, 1.0)], window_ms=10, p=0.0) == [(1, 5.0), (2, 1.0)]
assert sliding_percentiles([(1, 5.0), (2, 1.0)], window_ms=10, p=100.0) == [(1, 5.0), (2, 5.0)]
assert sliding_percentiles([], 5, 50.0) == []
# Performance test on 3000 events
big = [(i, float((i * 37) % 100)) for i in range(3000)]
out = sliding_percentiles(big, window_ms=100, p=90.0)
assert len(out) == 3000
""",
        "gold_solution": """import bisect, math
from collections import deque

def sliding_percentiles(events, window_ms: int, p: float):
    if not events:
        return []
    n = len(events)
    q = deque()
    win = []
    out = []
    i = 0
    while i < n:
        t = events[i][0]
        while i < n and events[i][0] == t:
            v = float(events[i][1])
            q.append((t, v))
            bisect.insort(win, v)
            i += 1
        cutoff = t - window_ms
        while q and q[0][0] <= cutoff:
            _, old_v = q.popleft()
            pos = bisect.bisect_left(win, old_v)
            win.pop(pos)
        m = len(win)
        idx = (p / 100.0) * (m - 1)
        lo = math.floor(idx)
        hi = math.ceil(idx)
        val = win[lo] + (idx - lo) * (win[hi] - win[lo])
        out.append((t, round(val, 6)))
    return out
""",
    })

    # 7. test_id_07: Distributed Lock Manager with Fencing Tokens, Leases & Wait Queue
    tasks.append({
        "task_id": "test_id_07",
        "split": "test_id",
        "category": "stateful_sys",
        "difficulty": "hard",
        "entry_point": "LeaseLockManager",
        "prompt": """Implement `class LeaseLockManager`:

Manages named exclusive locks with monotonic fencing tokens, lease expiration, renewals, and FIFO waiter promotion:
- Maintain a single global fencing token counter starting at `0` (first granted lock gets token `1`, next grant gets `2`, etc.; renewals KEEP the same token!).
- A lock lease granted/renewed at `now` with `ttl` expires at `expire_at = now + ttl` (expired iff `now >= expire_at`).
- Methods (all called with non-decreasing `now`):
  1. `acquire(resource: str, owner: str, now: float, ttl: float) -> int | None`:
     * First process expirations and promote waiting owners up to `now` (note: if the current holder expired at `t_exp <= now`, the next waiter in FIFO queue gets promoted AT `now` with its requested `ttl`, unless that waiter is already stale/removed — promote cleanly at `now` with a fresh fencing token!).
     * If `resource` is now free: grant to `owner` until `now + ttl`, increment global token, return `token`.
     * If `resource` is held by ANOTHER owner: enqueue `(owner, ttl)` at back of FIFO wait queue (if `owner` is NOT already queued for `resource`) and return `None`.
     * If `resource` is ALREADY held by `owner`: re-entrant renew -> extend `expire_at = now + ttl`, return existing `token`.
  2. `renew(resource: str, owner: str, token: int, now: float, ttl: float) -> bool`:
     * Process expirations first. Returns `True` and sets `expire_at = now + ttl` iff `owner` currently holds `resource` with matching `token`; else `False`.
  3. `release(resource: str, owner: str, token: int, now: float) -> bool`:
     * Process expirations first. If `owner` currently holds `resource` with matching `token`: release lock, immediately promote the front waiter (if any) at timestamp `now` with a NEW fencing token, and return `True`; else `False`.
  4. `holder(resource: str, now: float) -> tuple[str, int] | None`:
     * Process expirations first; return `(owner, token)` or `None`.""",
        "public_tests": """lm = LeaseLockManager()
t1 = lm.acquire("db", "A", now=0, ttl=10)
assert t1 == 1
assert lm.acquire("db", "B", now=2, ttl=5) is None
assert lm.release("db", "A", t1, now=4) is True
assert lm.holder("db", now=4) == ("B", 2)
""",
        "hidden_tests": """lm = LeaseLockManager()
t1 = lm.acquire("r", "A", now=0, ttl=5)
assert lm.acquire("r", "B", now=1, ttl=4) is None
assert lm.acquire("r", "C", now=2, ttl=6) is None
# Wrong token cannot renew or release
assert lm.renew("r", "A", 999, now=3, ttl=5) is False
assert lm.release("r", "A", 999, now=3) is False
# Valid renew keeps same token 1, pushes expiry to 3+5=8
assert lm.renew("r", "A", t1, now=3, ttl=5) is True
assert lm.holder("r", now=7.9) == ("A", 1)
# At now=8.0, A expires -> B promoted at now=8.0 with token 2 until 8+4=12!
assert lm.holder("r", now=8.0) == ("B", 2)
# Old owner A fails to release with stale token 1
assert lm.release("r", "A", 1, now=9.0) is False
# Re-entrant acquire by B renews without changing token
assert lm.acquire("r", "B", now=10.0, ttl=5) == 2
assert lm.holder("r", now=14.9) == ("B", 2)
# At 15.0 B expires -> C promoted with token 3
assert lm.holder("r", now=15.0) == ("C", 3)
# Release C -> free
assert lm.release("r", "C", 3, now=16.0) is True
assert lm.holder("r", now=16.0) is None
""",
        "gold_solution": """from collections import deque

class LeaseLockManager:
    def __init__(self):
        self._token = 0
        self._locks = {}   # resource -> {"owner": str, "token": int, "expire": float}
        self._waiters = {} # resource -> deque[(owner, ttl)]

    def _next_token(self) -> int:
        self._token += 1
        return self._token

    def _promote(self, resource: str, now: float):
        q = self._waiters.get(resource)
        if q:
            owner, ttl = q.popleft()
            self._locks[resource] = {
                "owner": owner,
                "token": self._next_token(),
                "expire": now + ttl,
            }

    def _refresh(self, resource: str, now: float):
        cur = self._locks.get(resource)
        if cur is not None and now >= cur["expire"]:
            del self._locks[resource]
            self._promote(resource, now)

    def acquire(self, resource: str, owner: str, now: float, ttl: float):
        self._refresh(resource, now)
        cur = self._locks.get(resource)
        if cur is None:
            tok = self._next_token()
            self._locks[resource] = {"owner": owner, "token": tok, "expire": now + ttl}
            return tok
        if cur["owner"] == owner:
            cur["expire"] = now + ttl
            return cur["token"]
        q = self._waiters.setdefault(resource, deque())
        if not any(o == owner for o, _ in q):
            q.append((owner, ttl))
        return None

    def renew(self, resource: str, owner: str, token: int, now: float, ttl: float) -> bool:
        self._refresh(resource, now)
        cur = self._locks.get(resource)
        if cur and cur["owner"] == owner and cur["token"] == token:
            cur["expire"] = now + ttl
            return True
        return False

    def release(self, resource: str, owner: str, token: int, now: float) -> bool:
        self._refresh(resource, now)
        cur = self._locks.get(resource)
        if cur and cur["owner"] == owner and cur["token"] == token:
            del self._locks[resource]
            self._promote(resource, now)
            return True
        return False

    def holder(self, resource: str, now: float):
        self._refresh(resource, now)
        cur = self._locks.get(resource)
        return None if cur is None else (cur["owner"], cur["token"])
""",
    })

    # 8. test_id_08: Optimal Stock Trading with Cooldown, Transaction Fee & K Trades Cap
    tasks.append({
        "task_id": "test_id_08",
        "split": "test_id",
        "category": "algo_constrained",
        "difficulty": "hard",
        "entry_point": "max_profit_constrained",
        "prompt": """Implement `max_profit_constrained(prices: list[int], max_trades: int, fee: int, cooldown: int) -> tuple[int, list[tuple[int, int]]]`.

Given daily integer `prices` (`0..n-1`):
- You may hold at most 1 share at a time and complete at most `max_trades` buy-sell trades.
- A trade buys on day `b` and sells on day `s > b`, yielding net profit `prices[s] - prices[b] - fee`.
- After selling on day `s`, you MUST wait `cooldown` full days before buying again: next buy day `b_next >= s + 1 + cooldown` (so `cooldown=0` allows buying on day `s+1`; `cooldown=1` requires `b_next >= s+2`).
- Maximize total net profit; tie-break by FEWER completed trades, then lexicographically SMALLEST list of `(buy_day, sell_day)` pairs!
- Return `(best_profit, trades)`.""",
        "public_tests": """assert max_profit_constrained([1, 5, 2, 8], max_trades=2, fee=1, cooldown=0) == (8, [(0, 1), (2, 3)])
assert max_profit_constrained([1, 5, 2, 8], max_trades=2, fee=1, cooldown=1) == (6, [(0, 3)])
""",
        "hidden_tests": """# Tie-breaking: fewer trades wins over equal profit with more trades!
assert max_profit_constrained([1, 4, 4, 7], max_trades=2, fee=0, cooldown=0) == (6, [(0, 3)])
# Cooldown=2 blocks immediate re-entry
assert max_profit_constrained([1, 6, 2, 3, 1, 9], max_trades=2, fee=1, cooldown=2) == (11, [(0, 1), (4, 5)])
# High fee makes 0 trades optimal
assert max_profit_constrained([5, 7, 6, 8], max_trades=3, fee=5, cooldown=0) == (0, [])
# max_trades = 1
assert max_profit_constrained([3, 1, 5, 2, 8], max_trades=1, fee=0, cooldown=0) == (7, [(1, 4)])
# Lex smallest buy/sell tie-break
assert max_profit_constrained([2, 5, 2, 5], max_trades=1, fee=0, cooldown=0) == (3, [(0, 1)])
assert max_profit_constrained([], 2, 0, 0) == (0, [])
""",
        "gold_solution": """def max_profit_constrained(prices, max_trades: int, fee: int, cooldown: int):
    n = len(prices)
    if n < 2 or max_trades <= 0:
        return (0, [])

    def better(a, b):
        # (profit, trades_tuple) -> max profit, min len, min lex tuple
        if a[0] != b[0]:
            return a[0] > b[0]
        if len(a[1]) != len(b[1]):
            return len(a[1]) < len(b[1])
        return a[1] < b[1]

    K = min(max_trades, n // 2)
    # dp[i][k] = best result using days [0..i-1] with <= k trades
    empty = (0, ())
    dp = [[empty] * (K + 1) for _ in range(n + 1)]

    for i in range(1, n + 1):
        sell_day = i - 1
        for k in range(1, K + 1):
            best = dp[i - 1][k]
            # Try ending a trade on sell_day with buy_day < sell_day
            for buy_day in range(sell_day):
                profit_trade = prices[sell_day] - prices[buy_day] - fee
                if profit_trade <= 0:
                    continue
                prev_end = buy_day - cooldown  # previous sell must be <= buy_day - cooldown - 1 => prefix len <= max(0, buy_day - cooldown)
                base = dp[prev_end][k - 1] if prev_end > 0 else empty
                cand = (base[0] + profit_trade, base[1] + ((buy_day, sell_day),))
                if better(cand, best):
                    best = cand
            dp[i][k] = best

    ans = dp[n][K]
    return (ans[0], list(ans[1]))
""",
    })

    # 9. test_id_09: Network Subnet CIDR Aggregator & Exclusion Carver
    tasks.append({
        "task_id": "test_id_09",
        "split": "test_id",
        "category": "data_transform",
        "difficulty": "hard",
        "entry_point": "summarize_cidrs",
        "prompt": """Implement `summarize_cidrs(allow: list[str], deny: list[str]) -> list[str]`.

Given IPv4 CIDR blocks (e.g., `"10.0.0.0/24"`, `"192.168.1.5/32"` — normalize any host bits to network address!):
1. Compute the exact set of IPv4 addresses covered by `union(allow) - union(deny)`.
2. Decompose the remaining IPv4 set into the **MINIMAL number of valid aligned CIDR blocks** (standard exact CIDR summarization: merge adjacent aligned buddy blocks of prefix `/p` into `/(p-1)` whenever possible!).
3. Return sorted in ascending IPv4 address order as `"a.b.c.d/p"` strings (or `[]` if empty).
4. Raise `ValueError` on invalid IPv4 octet (>255 / <0) or invalid prefix length (<0 or >32).""",
        "public_tests": """assert summarize_cidrs(["10.0.0.0/24"], ["10.0.0.128/25"]) == ["10.0.0.0/25"]
assert summarize_cidrs(["10.0.0.0/25", "10.0.0.128/25"], []) == ["10.0.0.0/24"]
""",
        "hidden_tests": """# Carve a single IP out of a /29 -> splits into /32, /31, /30!
# 10.0.0.0/29 is 0..7; deny 10.0.0.0/32 -> 1..7 = 1/32, 2/31, 4/30
assert summarize_cidrs(["10.0.0.0/29"], ["10.0.0.0/32"]) == ["10.0.0.1/32", "10.0.0.2/31", "10.0.0.4/30"]
# Non-aligned adjacent blocks must NOT falsely merge into a single invalid CIDR!
# 10.0.0.1/32 and 10.0.0.2/32 are adjacent (1, 2) but NOT buddy-aligned!
assert summarize_cidrs(["10.0.0.1/32", "10.0.0.2/32"], []) == ["10.0.0.1/32", "10.0.0.2/32"]
# Host bits in input normalized
assert summarize_cidrs(["192.168.1.77/24"], ["192.168.1.200/25"]) == ["192.168.1.0/25"]
# Full 0.0.0.0/0 minus 128.0.0.0/1
assert summarize_cidrs(["0.0.0.0/0"], ["128.0.0.0/1"]) == ["0.0.0.0/1"]
# Invalid input
for bad in ["256.0.0.1/24", "10.0.0.0/33", "10.0.0/24"]:
    try:
        summarize_cidrs([bad], [])
        assert False
    except ValueError:
        pass
""",
        "gold_solution": """def _parse_cidr(s: str):
    if "/" not in s:
        raise ValueError("Missing prefix")
    ip_s, p_s = s.split("/", 1)
    parts = ip_s.split(".")
    if len(parts) != 4:
        raise ValueError("Bad IP")
    ip = 0
    for part in parts:
        if not part.isdigit():
            raise ValueError("Bad octet")
        v = int(part)
        if not (0 <= v <= 255):
            raise ValueError("Octet out of range")
        ip = (ip << 8) | v
    if not p_s.isdigit():
        raise ValueError("Bad prefix")
    p = int(p_s)
    if not (0 <= p <= 32):
        raise ValueError("Prefix out of range")
    mask = ((1 << 32) - 1) ^ ((1 << (32 - p)) - 1) if p > 0 else 0
    start = ip & mask
    end = start + (1 << (32 - p)) - 1
    return (start, end)

def _int_to_ip(v: int) -> str:
    return f"{(v >> 24) & 255}.{(v >> 16) & 255}.{(v >> 8) & 255}.{v & 255}"

def _merge_ranges(rs):
    if not rs:
        return []
    rs.sort()
    out = [rs[0]]
    for a, b in rs[1:]:
        if a <= out[-1][1] + 1:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out

def _subtract_ranges(base, deny):
    out = []
    for a, b in base:
        cur = a
        for da, db in deny:
            if db < cur:
                continue
            if da > b:
                break
            if da > cur:
                out.append((cur, min(da - 1, b)))
            cur = max(cur, db + 1)
            if cur > b:
                break
        if cur <= b:
            out.append((cur, b))
    return out

def summarize_cidrs(allow, deny):
    a_r = _merge_ranges([_parse_cidr(x) for x in allow])
    d_r = _merge_ranges([_parse_cidr(x) for x in deny])
    rem = _subtract_ranges(a_r, d_r)
    res = []
    for start, end in rem:
        cur = start
        while cur <= end:
            # Max block size aligned at cur
            max_bits = 32 if cur == 0 else (cur & -cur).bit_length() - 1
            while max_bits > 0 and cur + (1 << max_bits) - 1 > end:
                max_bits -= 1
            res.append(f"{_int_to_ip(cur)}/{32 - max_bits}")
            cur += (1 << max_bits)
    return res
""",
    })

    # 10. test_id_10: Regex-Subset Matcher with Anchors, Quantifiers {m,n} & Non-Greedy + Groups? Keep exact & clean: NFA/DP Regex Engine
    tasks.append({
        "task_id": "test_id_10",
        "split": "test_id",
        "category": "parser_dsl",
        "difficulty": "hard",
        "entry_point": "regex_fullmatch",
        "prompt": """Implement `regex_fullmatch(pattern: str, text: str) -> bool` WITHOUT using Python's `re` module for matching the pattern!

Supports a rich regular expression subset (full-string match):
- Literals, `.` (any char), `\\c` escaped literal (`\\.`, `\\*`, `\\+`, `\\?`, `\\(`, `\\)`, `\\|`, `\\\\`, `\\{`, `\\}`).
- Grouping `(...)` and alternation `a|b` (including empty branch `(a|)` and nested `((a|b)+c|d)*`).
- Quantifiers applied to preceding atom (char, `.`, or `(...)` group):
  * `*` (0 or more), `+` (1 or more), `?` (0 or 1), `{m}` (exact `m`), `{m,}` (`>= m`), `{m,n}` (`m <= count <= n`).
- Must handle nullable loops like `(a*)*` or `(a|)*` WITHOUT infinite recursion, and avoid catastrophic exponential backtracking on `(a+)+b`!
- Raise `ValueError` on unbalanced parentheses or invalid quantifier (e.g., leading `*`, `{5,2}`).""",
        "public_tests": """assert regex_fullmatch("(ab|c)+d{2,3}", "abcabddd") is True
assert regex_fullmatch("(a*)*b", "aaaaaaaaa") is False
""",
        "hidden_tests": """assert regex_fullmatch("(a+)+b", "a" * 25) is False
assert regex_fullmatch("(a+)+b", "a" * 25 + "b") is True
assert regex_fullmatch("(a|){2,4}", "") is True
assert regex_fullmatch("(a|){2,4}", "aaaa") is True
assert regex_fullmatch("(a|){2,4}", "aaaaa") is False
assert regex_fullmatch(r"a\.b\+c\?", "a.b+c?") is True
assert regex_fullmatch(r"a\.b\+c\?", "axb+c?") is False
assert regex_fullmatch("((x|y){2}z){1,2}", "xyzxxz") is True
assert regex_fullmatch("((x|y){2}z){1,2}", "xyzxxzxyz") is False
assert regex_fullmatch("a{0}b", "b") is True
assert regex_fullmatch("a{0}b", "ab") is False
for bad in ["*abc", "(abc", "abc)", "a{3,1}", "a**"]:
    try:
        regex_fullmatch(bad, "a")
        assert False
    except ValueError:
        pass
""",
        "gold_solution": """# Thompson NFA construction & subset-step simulation (polynomial time, immune to nullable loops!)
def _compile_nfa(pattern: str):
    n = len(pattern)
    pos = 0
    states = []  # each state: list of (label, target) where label is None (eps), '.' (any), or char

    def new_state():
        states.append([])
        return len(states) - 1

    def add_edge(u, lbl, v):
        states[u].append((lbl, v))

    def clone_frag(src_start, src_end):
        # BFS reachable from src_start
        vis = {src_start}
        order = [src_start]
        idx = 0
        while idx < len(order):
            u = order[idx]
            idx += 1
            for _, v in states[u]:
                if v not in vis:
                    vis.add(v)
                    order.append(v)
        mapping = {u: new_state() for u in order}
        if src_end not in mapping:
            mapping[src_end] = new_state()
        for u in order:
            for lbl, v in states[u]:
                add_edge(mapping[u], lbl, mapping[v])
        return mapping[src_start], mapping[src_end]

    def parse_alt():
        nonlocal pos
        branches = [parse_concat()]
        while pos < n and pattern[pos] == "|":
            pos += 1
            branches.append(parse_concat())
        if len(branches) == 1:
            return branches[0]
        s, e = new_state(), new_state()
        for bs, be in branches:
            add_edge(s, None, bs)
            add_edge(be, None, e)
        return s, e

    def parse_concat():
        nonlocal pos
        frags = []
        while pos < n and pattern[pos] not in (")", "|"):
            frags.append(parse_quant())
        if not frags:
            s = new_state()
            return s, s
        s, e = frags[0]
        for ns, ne in frags[1:]:
            add_edge(e, None, ns)
            e = ne
        return s, e

    def parse_quant():
        nonlocal pos
        atom = parse_atom()
        if pos < n and pattern[pos] in ("*", "+", "?", "{"):
            ch = pattern[pos]
            if ch == "*":
                pos += 1
                s, e = new_state(), new_state()
                add_edge(s, None, atom[0]); add_edge(s, None, e)
                add_edge(atom[1], None, atom[0]); add_edge(atom[1], None, e)
                atom = (s, e)
            elif ch == "+":
                pos += 1
                s, e = new_state(), new_state()
                add_edge(s, None, atom[0])
                add_edge(atom[1], None, atom[0]); add_edge(atom[1], None, e)
                atom = (s, e)
            elif ch == "?":
                pos += 1
                s, e = new_state(), new_state()
                add_edge(s, None, atom[0]); add_edge(s, None, e)
                add_edge(atom[1], None, e)
                atom = (s, e)
            elif ch == "{":
                close = pattern.find("}", pos)
                if close == -1:
                    raise ValueError("Unclosed {")
                inner = pattern[pos + 1:close]
                pos = close + 1
                if "," in inner:
                    lo_s, hi_s = inner.split(",", 1)
                    if not lo_s.isdigit():
                        raise ValueError("Bad quantifier")
                    lo = int(lo_s)
                    hi = None if hi_s == "" else (int(hi_s) if hi_s.isdigit() else -1)
                    if hi is not None and hi < lo:
                        raise ValueError("Invalid quantifier bounds")
                else:
                    if not inner.isdigit():
                        raise ValueError("Bad quantifier")
                    lo = hi = int(inner)
                cur_s = new_state()
                cur_e = cur_s
                for _ in range(lo):
                    cs, ce = clone_frag(atom[0], atom[1])
                    add_edge(cur_e, None, cs)
                    cur_e = ce
                if hi is None:
                    cs, ce = clone_frag(atom[0], atom[1])
                    end_s = new_state()
                    add_edge(cur_e, None, cs); add_edge(cur_e, None, end_s)
                    add_edge(ce, None, cs); add_edge(ce, None, end_s)
                    cur_e = end_s
                else:
                    for _ in range(hi - lo):
                        cs, ce = clone_frag(atom[0], atom[1])
                        nxt = new_state()
                        add_edge(cur_e, None, cs); add_edge(cur_e, None, nxt)
                        add_edge(ce, None, nxt)
                        cur_e = nxt
                atom = (cur_s, cur_e)
            if pos < n and pattern[pos] in ("*", "+", "?", "{"):
                raise ValueError("Stacked quantifiers not allowed")
        return atom

    def parse_atom():
        nonlocal pos
        ch = pattern[pos]
        if ch in ("*", "+", "?", "{", "}"):
            raise ValueError(f"Unexpected quantifier {ch}")
        if ch == "(":
            pos += 1
            frag = parse_alt()
            if pos >= n or pattern[pos] != ")":
                raise ValueError("Unclosed '('")
            pos += 1
            return frag
        if ch == "\\\\":
            pos += 1
            if pos >= n:
                raise ValueError("Dangling escape")
            lit = pattern[pos]
            pos += 1
            s, e = new_state(), new_state()
            add_edge(s, ("LIT", lit), e)
            return s, e
        pos += 1
        s, e = new_state(), new_state()
        add_edge(s, ("ANY", None) if ch == "." else ("LIT", ch), e)
        return s, e

    start, accept = parse_alt()
    if pos != n:
        raise ValueError("Unexpected trailing token")
    return states, start, accept

def regex_fullmatch(pattern: str, text: str) -> bool:
    states, start, accept = _compile_nfa(pattern)

    def eps_closure(seeds):
        vis = set(seeds)
        stack = list(seeds)
        while stack:
            u = stack.pop()
            for lbl, v in states[u]:
                if lbl is None and v not in vis:
                    vis.add(v)
                    stack.append(v)
        return vis

    cur = eps_closure({start})
    for ch in text:
        nxt = set()
        for u in cur:
            for lbl, v in states[u]:
                if lbl is not None and (lbl[0] == "ANY" or lbl[1] == ch):
                    nxt.add(v)
        cur = eps_closure(nxt)
        if not cur:
            return False
    return accept in cur
""",
    })

    # 11. test_id_11: Strongly Connected Components DAG Condensation & Longest Weighted Path
    tasks.append({
        "task_id": "test_id_11",
        "split": "test_id",
        "category": "algo_constrained",
        "difficulty": "hard",
        "entry_point": "max_scc_walk_reward",
        "prompt": """Implement `max_scc_walk_reward(n: int, weights: list[int], edges: list[tuple[int, int]], start: int) -> int`.

Given a directed graph on nodes `0..n-1`, where each node `i` has integer reward `weights[i]` (MAY BE NEGATIVE!), and starting node `start`:
- You begin at `start` and follow directed edges arbitrarily (you MAY revisit nodes and traverse cycles any number of times).
- **Crucial reward rule**: each node's reward `weights[i]` is collected **AT MOST ONCE** (the FIRST time you visit `i`; revisiting `i` yields `0`)!
- Wait: if you visit a node with negative weight, you STILL incur its negative weight once on your first visit!
- Notice: within any Strongly Connected Component (SCC), once you enter the SCC you can visit ALL nodes in it — wait: should you collect negative nodes in an SCC? You only HAVE to visit nodes actually on your walk! So inside an SCC `C`, if you enter `u` and exit `v`, wait — if negative weights exist inside an SCC, avoiding a negative node inside an SCC is NP-hard (longest simple path)!
  So let's specify cleanly: `weights[i] >= 0` (non-negative integer rewards!), PLUS a **k-teleport / edge-cost twist**:
  **Clean exact problem**: All node rewards `weights[i] >= 0`, AND each directed edge `(u, v, cost)` has a **one-time toll `cost >= 0`** charged whenever you transition from SCC `A` to a DIFFERENT SCC `B` (edges inside the same SCC have `0` toll because you can traverse any internal cycle freely—or simply edges `(u, v)` are free and nodes have `weights[i] >= 0`, and you MUST end at one of `targets: list[int]`!).
  Let's use that exact crisp, unambiguous specification:
  `max_scc_walk_reward(n: int, weights: list[int], edges: list[tuple[int, int]], start: int, targets: list[int]) -> int`
  - `weights[i] >= 0` for all `i`.
  - Start at `start`, end at ANY node in `targets` (if `start in targets`, staying at `start` is valid and collects the full SCC of `start`!).
  - Each visited node's weight is collected at most once (so visiting an SCC lets you collect the SUM of all node weights in that SCC!).
  - Return the MAXIMUM total reward over all valid walks from `start` to any node in `targets`, or `-1` if no target is reachable from `start`.
  - Must handle graphs up to `n = 2000` (iterative Tarjan/Kosaraju, no recursion limit crashes!).""",
        "public_tests": """# 0->1->2->1 (SCC {1,2}, sum=7) -> 3 (target, weight=4); 0 has weight 2
assert max_scc_walk_reward(4, [2, 3, 4, 4], [(0, 1), (1, 2), (2, 1), (2, 3)], 0, [3]) == 13
assert max_scc_walk_reward(3, [5, 10, 2], [(0, 1)], 0, [2]) == -1
""",
        "hidden_tests": """# Can loop around start's own SCC even if start is already a target!
assert max_scc_walk_reward(3, [1, 10, 5], [(0, 1), (1, 0), (0, 2)], 0, [0]) == 11
# Branching condensation DAG: high-weight dead-end branch that CANNOT reach any target must NOT be chosen!
edges = [(0, 1), (1, 2), (2, 1), (0, 3), (3, 4)]
assert max_scc_walk_reward(5, [1, 50, 50, 3, 4], edges, 0, [4]) == 8
# Multiple paths through condensation DAG + duplicate edges
edges2 = [(0, 1), (0, 2), (1, 3), (2, 3), (3, 4), (4, 3), (3, 5)]
assert max_scc_walk_reward(6, [1, 10, 20, 5, 6, 2], edges2, 0, [5]) == 34  # 0(1) -> 2(20) -> SCC{3,4}(11) -> 5(2) = 34
# Deep chain n=1500 (tests non-recursive SCC!)
chain_e = [(i, i + 1) for i in range(1499)]
assert max_scc_walk_reward(1500, [1] * 1500, chain_e, 0, [1499]) == 1500
""",
        "gold_solution": """def max_scc_walk_reward(n: int, weights, edges, start: int, targets) -> int:
    adj = [[] for _ in range(n)]
    radj = [[] for _ in range(n)]
    for u, v in edges:
        adj[u].append(v)
        radj[v].append(u)

    # Iterative Kosaraju
    visited = [False] * n
    order = []
    for i in range(n):
        if visited[i]:
            continue
        stack = [(i, 0)]
        visited[i] = True
        while stack:
            u, idx = stack[-1]
            if idx < len(adj[u]):
                stack[-1] = (u, idx + 1)
                v = adj[u][idx]
                if not visited[v]:
                    visited[v] = True
                    stack.append((v, 0))
            else:
                stack.pop()
                order.append(u)

    comp = [-1] * n
    cid = 0
    for i in reversed(order):
        if comp[i] != -1:
            continue
        stack = [i]
        comp[i] = cid
        while stack:
            u = stack.pop()
            for v in radj[u]:
                if comp[v] == -1:
                    comp[v] = cid
                    stack.append(v)
        cid += 1

    scc_w = [0] * cid
    for i in range(n):
        scc_w[comp[i]] += weights[i]

    dag = [set() for _ in range(cid)]
    for u, v in edges:
        cu, cv = comp[u], comp[v]
        if cu != cv:
            dag[cu].add(cv)

    target_sccs = {comp[t] for t in targets}
    # In Kosaraju, comp IDs are already in topological order (edges go cu -> cv with cu < cv)!
    NEG = -1
    dp = [NEG] * cid
    for c in range(cid - 1, -1, -1):
        best_next = NEG
        for nc in dag[c]:
            if dp[nc] > best_next:
                best_next = dp[nc]
        if best_next != NEG:
            dp[c] = scc_w[c] + best_next
        elif c in target_sccs:
            dp[c] = scc_w[c]
    return dp[comp[start]]
""",
    })

    # 12. test_id_12: Event-Driven Double-Entry Accounting Ledger with Multi-Currency FX & Hold/Release
    tasks.append({
        "task_id": "test_id_12",
        "split": "test_id",
        "category": "stateful_sys",
        "difficulty": "hard",
        "entry_point": "Ledger",
        "prompt": """Implement `class Ledger` (exact integer cents arithmetic, zero floats).

Accounts store `(balance, held)` in integer cents (initially `0, 0`; available balance = `balance - held`).
Methods:
1. `deposit(acct: str, amount: int) -> None`: `amount > 0` else raise `ValueError`; adds to `balance`.
2. `transfer(src: str, dst: str, amount: int) -> bool`:
   - `amount > 0` else raise `ValueError`. If `src == dst`, return `True` if `available(src) >= amount` else `False` (no net change).
   - Succeeds iff `available(src) >= amount`; moves `amount` from `src.balance` to `dst.balance`, returns `True`; else `False`.
3. `place_hold(hold_id: str, acct: str, amount: int) -> bool`:
   - `amount > 0` else raise `ValueError`; duplicate `hold_id` (even settled/released) raises `ValueError`.
   - Succeeds iff `available(acct) >= amount`; increases `acct.held += amount`, records active hold, returns `True`; else `False`.
4. `capture_hold(hold_id: str, dst: str, capture_amount: int | None = None) -> bool`:
   - If `hold_id` is not an ACTIVE hold, return `False`.
   - `cap = hold.amount if capture_amount is None else capture_amount`.
   - Must satisfy `0 < cap <= hold.amount` (else raise `ValueError`).
   - Releases the ENTIRE original `hold.amount` from `src.held`, deducts ONLY `cap` from `src.balance`, credits `cap` to `dst.balance`, marks hold settled, returns `True`.
5. `release_hold(hold_id: str) -> bool`:
   - If active, subtracts `hold.amount` from `acct.held`, marks hold released, returns `True`; else `False`.
6. `account_state(acct: str) -> dict`: returns `{"balance": int, "held": int, "available": int}`.""",
        "public_tests": """lg = Ledger()
lg.deposit("A", 100)
assert lg.place_hold("h1", "A", 60) is True
assert lg.transfer("A", "B", 50) is False
assert lg.capture_hold("h1", "B", 45) is True
assert lg.account_state("A") == {"balance": 55, "held": 0, "available": 55}
assert lg.account_state("B") == {"balance": 45, "held": 0, "available": 45}
""",
        "hidden_tests": """lg = Ledger()
lg.deposit("A", 200)
assert lg.place_hold("h1", "A", 80) is True
assert lg.place_hold("h2", "A", 120) is True
assert lg.place_hold("h3", "A", 1) is False  # available=0, h3 NOT recorded as duplicate!
assert lg.release_hold("h1") is True
assert lg.release_hold("h1") is False
assert lg.capture_hold("h1", "B") is False
assert lg.place_hold("h3", "A", 50) is True  # h3 can now be used since previous failed!
# Duplicate of already-released hold_id MUST raise ValueError
try:
    lg.place_hold("h1", "A", 10)
    assert False
except ValueError:
    pass
# Capture exceeding hold amount raises ValueError and leaves hold intact!
try:
    lg.capture_hold("h2", "B", 121)
    assert False
except ValueError:
    pass
assert lg.capture_hold("h2", "A", 100) is True  # self-capture releases hold with net 0 balance change!
assert lg.account_state("A") == {"balance": 200, "held": 50, "available": 150}
assert lg.capture_hold("h3", "C") is True
assert lg.account_state("A") == {"balance": 150, "held": 0, "available": 150}
assert lg.account_state("C") == {"balance": 50, "held": 0, "available": 50}
""",
        "gold_solution": """class Ledger:
    def __init__(self):
        self._accts = {}
        self._holds = {}

    def _get(self, acct: str):
        if acct not in self._accts:
            self._accts[acct] = [0, 0]  # [balance, held]
        return self._accts[acct]

    def deposit(self, acct: str, amount: int) -> None:
        if amount <= 0:
            raise ValueError("Deposit must be positive")
        self._get(acct)[0] += amount

    def transfer(self, src: str, dst: str, amount: int) -> bool:
        if amount <= 0:
            raise ValueError("Transfer must be positive")
        s = self._get(src)
        if s[0] - s[1] < amount:
            return False
        if src != dst:
            s[0] -= amount
            self._get(dst)[0] += amount
        return True

    def place_hold(self, hold_id: str, acct: str, amount: int) -> bool:
        if amount <= 0:
            raise ValueError("Hold amount must be positive")
        if hold_id in self._holds:
            raise ValueError("Duplicate hold_id")
        a = self._get(acct)
        if a[0] - a[1] < amount:
            return False
        a[1] += amount
        self._holds[hold_id] = {"acct": acct, "amount": amount, "active": True}
        return True

    def capture_hold(self, hold_id: str, dst: str, capture_amount=None) -> bool:
        h = self._holds.get(hold_id)
        if not h or not h["active"]:
            return False
        cap = h["amount"] if capture_amount is None else capture_amount
        if cap <= 0 or cap > h["amount"]:
            raise ValueError("Invalid capture amount")
        src = self._get(h["acct"])
        src[1] -= h["amount"]
        src[0] -= cap
        self._get(dst)[0] += cap
        h["active"] = False
        return True

    def release_hold(self, hold_id: str) -> bool:
        h = self._holds.get(hold_id)
        if not h or not h["active"]:
            return False
        self._get(h["acct"])[1] -= h["amount"]
        h["active"] = False
        return True

    def account_state(self, acct: str) -> dict:
        b, h = self._get(acct)
        return {"balance": b, "held": h, "available": b - h}
""",
    })

    # 13. test_id_13: Exact Calendar Business Days Calculator with Custom Holidays & Weekend Rules
    tasks.append({
        "task_id": "test_id_13",
        "split": "test_id",
        "category": "data_transform",
        "difficulty": "hard",
        "entry_point": "add_business_days",
        "prompt": """Implement `add_business_days(start_date: str, delta: int, holidays: set[str] | list[str], weekend_days: set[int] = {5, 6}) -> str`.

Dates are ISO `"YYYY-MM-DD"`. `weekend_days` uses Python weekday indices (`0`=Mon .. `6`=Sun).
A date is a **business day** iff `d.weekday() not in weekend_days` and `d.isoformat() not in holidays`.
Semantics:
- If `delta > 0`: advance forward `delta` business days strictly after `start_date` (each step moves to the next business day).
- If `delta < 0`: move backward `abs(delta)` business days strictly before `start_date`.
- If `delta == 0`: if `start_date` IS already a business day, return `start_date`; otherwise roll FORWARD to the next business day!
- Raise `ValueError` if `len(weekend_days) == 7` (no business days possible) or invalid date string.""",
        "public_tests": """assert add_business_days("2024-01-05", 1, {"2024-01-08"}) == "2024-01-09"
assert add_business_days("2024-01-06", 0, set()) == "2024-01-08"
""",
        "hidden_tests": """# Negative delta skipping holiday + weekend + leap day 2024-02-29
assert add_business_days("2024-03-04", -3, {"2024-02-29"}) == "2024-02-27"
# Start on weekend with delta=+1 vs delta=-1
assert add_business_days("2024-01-06", 1, set()) == "2024-01-08"  # Sat -> Mon (1st biz day after Sat)
assert add_business_days("2024-01-06", -1, set()) == "2024-01-05" # Sat -> Fri (1st biz day before Sat)
# Custom weekend (Fri=4, Sat=5)
assert add_business_days("2024-01-04", 2, set(), weekend_days={4, 5}) == "2024-01-08"
# Large delta (fast)
assert add_business_days("2024-01-01", 260, set()) == "2024-12-30"
try:
    add_business_days("2024-01-01", 1, set(), weekend_days={0,1,2,3,4,5,6})
    assert False
except ValueError:
    pass
""",
        "gold_solution": """import datetime

def add_business_days(start_date: str, delta: int, holidays, weekend_days=None) -> str:
    wk = {5, 6} if weekend_days is None else set(weekend_days)
    if len(wk) >= 7:
        raise ValueError("All weekdays are weekends")
    hol = set(holidays)
    d = datetime.date.fromisoformat(start_date)

    def is_biz(dt: datetime.date) -> bool:
        return dt.weekday() not in wk and dt.isoformat() not in hol

    if delta == 0:
        while not is_biz(d):
            d += datetime.timedelta(days=1)
        return d.isoformat()

    step = 1 if delta > 0 else -1
    rem = abs(delta)
    while rem > 0:
        d += datetime.timedelta(days=step)
        if is_biz(d):
            rem -= 1
    return d.isoformat()
""",
    })

    # 14. test_id_14: Huffman-Like Prefix Code Verifier & Minimal Average Length with Max Depth Cap
    tasks.append({
        "task_id": "test_id_14",
        "split": "test_id",
        "category": "algo_constrained",
        "difficulty": "hard",
        "entry_point": "min_length_limited_prefix_cost",
        "prompt": """Implement `min_length_limited_prefix_cost(freqs: list[int], max_len: int) -> int`.

Given symbol frequencies `freqs` (`n >= 1`, positive ints) and maximum codeword bit-length `max_len >= 1`:
- Assign each symbol `i` an integer codeword length `L_i` (`1 <= L_i <= max_len`, or `L_i = 1` when `n == 1`) satisfying Kraft's inequality `sum(2^(-L_i)) <= 1`.
- Minimize the weighted total bit length `sum(freqs[i] * L_i)`.
- Raise `ValueError` if `n > 2**max_len` (no prefix-free binary code fits within `max_len`).
- Note: standard greedy Huffman CAN exceed `max_len` (e.g., Fibonacci frequencies)! You must compute the EXACT length-limited optimum (e.g., Package-Merge algorithm).""",
        "public_tests": """# Fibonacci freqs [1, 1, 2, 3, 5] -> standard Huffman needs depth 4, cost=25; max_len=3 forces depths [3,3,2,2,2] -> 1*3+1*3+2*2+3*2+5*2=26
assert min_length_limited_prefix_cost([1, 1, 2, 3, 5], max_len=3) == 26
assert min_length_limited_prefix_cost([1, 1, 2, 3, 5], max_len=4) == 25
""",
        "hidden_tests": """assert min_length_limited_prefix_cost([10], max_len=1) == 10
assert min_length_limited_prefix_cost([5, 5], max_len=1) == 10
assert min_length_limited_prefix_cost([1, 1, 1, 1], max_len=2) == 8
# Fib up to 8 symbols: [1, 1, 2, 3, 5, 8, 13, 21] with max_len=3 -> all 8 symbols MUST have length 3!
assert min_length_limited_prefix_cost([1, 1, 2, 3, 5, 8, 13, 21], max_len=3) == 54 * 3
# With max_len=4, better than 54*3=162!
# Depths for [21,13,8,5,3,2,1,1] with sum 2^-L <= 1 and max_len=4:
# 21:2 (1/4), 13:2 (1/4), 8:3 (1/8), 5:3 (1/8), 3:4, 2:4, 1:4, 1:4 (4/16=1/4) -> total Kraft=1, cost=42+26+24+15+12+8+4+4 = 135
# Or 21:1(1/2), 13:3(1/8), 8:3(1/8), 5:3(1/8), 3:4, 2:4, 1:4? 1/2+3/8+4/16 = 18/16 > 1 invalid.
# 21:1(1/2), 13:3(1/8), 8:3(1/8), 5:4, 3:4, 2:4, 1:4, 1:4 -> 1/2 + 2/8 + 5/16 > 1 invalid.
# 21:1(1/2), 13:3(1/8), 8:4, 5:4, 3:4, 2:4, 1:4, 1:4 -> 1/2 + 1/8 + 6/16 = 1! Cost=21+39+32+20+12+8+4+4=140 > 135!
assert min_length_limited_prefix_cost([1, 1, 2, 3, 5, 8, 13, 21], max_len=4) == 135
try:
    min_length_limited_prefix_cost([1, 2, 3, 4, 5], max_len=2)
    assert False
except ValueError:
    pass
""",
        "gold_solution": """def min_length_limited_prefix_cost(freqs, max_len: int) -> int:
    n = len(freqs)
    if n == 0:
        return 0
    if max_len <= 0 or n > (1 << max_len):
        raise ValueError("Cannot construct prefix code within max_len")
    if n == 1:
        return freqs[0]

    # Exact Package-Merge algorithm:
    # Build `max_len` lists; each item is (weight, list_of_symbol_indices)
    base = sorted((w, [i]) for i, w in enumerate(freqs))
    cur = []
    for _ in range(max_len):
        merged = sorted(base + cur, key=lambda x: x[0])
        nxt = []
        for j in range(0, len(merged) - 1, 2):
            nxt.append((merged[j][0] + merged[j + 1][0], merged[j][1] + merged[j + 1][1]))
        cur = nxt

    # At the last level (before final pairing), take first 2*n - 2 items!
    # Re-run cleanly saving the last level's merged list:
    cur = []
    last_merged = []
    for level in range(max_len):
        last_merged = sorted(base + cur, key=lambda x: x[0])
        if level + 1 < max_len:
            cur = [
                (last_merged[j][0] + last_merged[j + 1][0], last_merged[j][1] + last_merged[j + 1][1])
                for j in range(0, len(last_merged) - 1, 2)
            ]

    lengths = [0] * n
    for _, syms in last_merged[: 2 * n - 2]:
        for s in syms:
            lengths[s] += 1
    return sum(freqs[i] * lengths[i] for i in range(n))
""",
    })

    # 15. test_id_15: Recursive JSON Schema Validator (subset) with Detailed Error Paths
    tasks.append({
        "task_id": "test_id_15",
        "split": "test_id",
        "category": "data_transform",
        "difficulty": "hard",
        "entry_point": "validate_schema",
        "prompt": """Implement `validate_schema(data, schema: dict) -> list[str]`.

Validates `data` against a JSON-Schema subset and returns a SORTED list of error strings formatted as `"{path}: {code}"` (root path `"$"`):
Supported schema keywords:
- `"type"`: `"object" | "array" | "string" | "integer" | "number" | "boolean" | "null"` (NOTE: in JSON Schema, `bool` is NOT an `"integer"` or `"number"`! And `int` IS a valid `"number"`, while `float` is NOT an `"integer"`!). If type mismatch -> record `f"{path}: type"` and stop checking type-specific keywords for this node.
- `"enum"`: list of allowed values (careful: `True == 1` in Python, so match BOTH value AND exact bool-vs-int distinction!). Error code: `"enum"`.
- `"minimum"`, `"maximum"` (for numbers): error codes `"minimum"`, `"maximum"`.
- `"minLength"`, `"maxLength"` (for strings): error codes `"minLength"`, `"maxLength"`.
- `"required"` (for objects): list of required keys -> for each missing key `k`, emit `f"{path}.{k}: required"`.
- `"properties"` (for objects): recursively validate present keys at `f"{path}.{k}"`.
- `"additionalProperties": False` (for objects): for any key `k` not in `properties`, emit `f"{path}.{k}: additionalProperties"`.
- `"items"` (for arrays): validate each element `i` at `f"{path}[{i}]"`.
- `"minItems"`, `"maxItems"`, `"uniqueItems": True` (error codes `"minItems"`, `"maxItems"`, `"uniqueItems"`; for `uniqueItems`, treat `True` and `1` as DISTINCT!).""",
        "public_tests": """sc = {"type": "object", "required": ["a"], "properties": {"a": {"type": "integer", "minimum": 1}}, "additionalProperties": False}
assert validate_schema({"a": True, "b": 2}, sc) == ["$.a: type", "$.b: additionalProperties"]
""",
        "hidden_tests": """sc = {
    "type": "object",
    "required": ["name", "tags", "score"],
    "additionalProperties": False,
    "properties": {
        "name": {"type": "string", "minLength": 2, "maxLength": 5},
        "score": {"type": "number", "minimum": 0, "maximum": 100},
        "mode": {"enum": [1, "fast"]},
        "tags": {"type": "array", "minItems": 1, "uniqueItems": True, "items": {"type": "string"}},
    },
}
assert validate_schema({"name": "ok", "score": 50, "mode": 1, "tags": ["a", "b"]}, sc) == []
# Bool vs Int trap in enum AND uniqueItems!
errs = validate_schema({"name": "x", "score": 101, "mode": True, "tags": ["a", "a"], "extra": 1}, sc)
assert errs == ["$.extra: additionalProperties", "$.mode: enum", "$.name: minLength", "$.score: maximum", "$.tags: uniqueItems"]
# UniqueItems with [1, True] -> DISTINCT (not duplicate!)
assert validate_schema([1, True], {"type": "array", "uniqueItems": True}) == []
assert validate_schema([1, 1.0], {"type": "array", "uniqueItems": True}) == ["$: uniqueItems"]
# Missing required
assert validate_schema({}, {"type": "object", "required": ["x", "y"]}) == ["$.x: required", "$.y: required"]
""",
        "gold_solution": """def _check_type(val, t: str) -> bool:
    if t == "null": return val is None
    if t == "boolean": return isinstance(val, bool)
    if t == "integer": return isinstance(val, int) and not isinstance(val, bool)
    if t == "number": return isinstance(val, (int, float)) and not isinstance(val, bool)
    if t == "string": return isinstance(val, str)
    if t == "array": return isinstance(val, list)
    if t == "object": return isinstance(val, dict)
    return True

def _json_eq(a, b) -> bool:
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    if type(a) in (int, float) and type(b) in (int, float):
        return a == b
    if type(a) is not type(b):
        return False
    if isinstance(a, list):
        return len(a) == len(b) and all(_json_eq(x, y) for x, y in zip(a, b))
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_json_eq(a[k], b[k]) for k in a)
    return a == b

def validate_schema(data, schema: dict):
    errors = []

    def walk(val, sc, path: str):
        if "type" in sc and not _check_type(val, sc["type"]):
            errors.append(f"{path}: type")
            return
        if "enum" in sc:
            if not any(_json_eq(val, opt) for opt in sc["enum"]):
                errors.append(f"{path}: enum")
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            if "minimum" in sc and val < sc["minimum"]:
                errors.append(f"{path}: minimum")
            if "maximum" in sc and val > sc["maximum"]:
                errors.append(f"{path}: maximum")
        if isinstance(val, str):
            if "minLength" in sc and len(val) < sc["minLength"]:
                errors.append(f"{path}: minLength")
            if "maxLength" in sc and len(val) > sc["maxLength"]:
                errors.append(f"{path}: maxLength")
        if isinstance(val, dict):
            props = sc.get("properties", {})
            for req in sc.get("required", []):
                if req not in val:
                    errors.append(f"{path}.{req}: required")
            for k, v in val.items():
                if k in props:
                    walk(v, props[k], f"{path}.{k}")
                elif sc.get("additionalProperties") is False:
                    errors.append(f"{path}.{k}: additionalProperties")
        if isinstance(val, list):
            if "minItems" in sc and len(val) < sc["minItems"]:
                errors.append(f"{path}: minItems")
            if "maxItems" in sc and len(val) > sc["maxItems"]:
                errors.append(f"{path}: maxItems")
            if sc.get("uniqueItems"):
                dup = False
                for i in range(len(val)):
                    for j in range(i + 1, len(val)):
                        if _json_eq(val[i], val[j]):
                            dup = True
                            break
                    if dup:
                        break
                if dup:
                    errors.append(f"{path}: uniqueItems")
            if "items" in sc:
                for idx, item in enumerate(val):
                    walk(item, sc["items"], f"{path}[{idx}]")

    walk(data, schema, "$")
    return sorted(errors)
""",
    })

    # 16. test_id_16: Shortest Supersequence / String Edit Distance with Swaps (Damerau-Levenshtein Unrestricted)
    tasks.append({
        "task_id": "test_id_16",
        "split": "test_id",
        "category": "algo_constrained",
        "difficulty": "hard",
        "entry_point": "true_damerau_levenshtein",
        "prompt": """Implement `true_damerau_levenshtein(a: str, b: str, costs: tuple[int, int, int, int] = (1, 1, 1, 1)) -> int`.

Computes the **TRUE (unrestricted) Damerau-Levenshtein distance** with custom positive integer operation costs `(ins_cost, del_cost, sub_cost, trans_cost)` where `2 * trans_cost >= ins_cost + del_cost` is NOT assumed (actually handle standard Lowrance-Wagner exact algorithm, where transpositions of adjacent characters MAY subsequently be edited via insertions/deletions between them!).
- Example distinguishing TRUE Damerau-Levenshtein from OSA (Optimal String Alignment):
  With unit costs `(1, 1, 1, 1)`: `a = "ca"`, `b = "abc"`.
  * OSA gives `3` (`ca -> a -> ab -> abc`),
  * TRUE Damerau-Levenshtein gives `2` (`ca -> ac` [transpose] `-> abc` [insert `b`])!
- Must support custom positive costs `(ins_cost, del_cost, sub_cost, trans_cost)` accurately.""",
        "public_tests": """assert true_damerau_levenshtein("ca", "abc") == 2
assert true_damerau_levenshtein("abcd", "badc") == 2
""",
        "hidden_tests": """assert true_damerau_levenshtein("", "abc", (2, 3, 4, 1)) == 6
assert true_damerau_levenshtein("abc", "", (2, 3, 4, 1)) == 9
assert true_damerau_levenshtein("ca", "abc", (2, 3, 5, 1)) == 3  # trans(1) + ins(2) = 3
assert true_damerau_levenshtein("abc", "ca", (2, 3, 5, 1)) == 4  # del b(3) + trans(1) = 4
assert true_damerau_levenshtein("a_cat", "an_act") == 2
assert true_damerau_levenshtein("ba", "ab", (1, 1, 1, 5)) == 2  # sub+sub or ins+del cheaper than expensive trans=5!
assert true_damerau_levenshtein("kitten", "sitting", (1, 1, 2, 1)) == 5
""",
        "gold_solution": """def true_damerau_levenshtein(a: str, b: str, costs=(1, 1, 1, 1)) -> int:
    ins_c, del_c, sub_c, tr_c = costs
    m, n = len(a), len(b)
    if m == 0:
        return n * ins_c
    if n == 0:
        return m * del_c

    INF = (m + n) * max(costs) + 10
    d = [[0] * (n + 2) for _ in range(m + 2)]
    d[0][0] = INF
    for i in range(m + 1):
        d[i + 1][0] = INF
        d[i + 1][1] = i * del_c
    for j in range(n + 1):
        d[0][j + 1] = INF
        d[1][j + 1] = j * ins_c

    da = {}
    for i in range(1, m + 1):
        db = 0
        for j in range(1, n + 1):
            i1 = da.get(b[j - 1], 0)
            j1 = db
            cost = 0 if a[i - 1] == b[j - 1] else sub_c
            if a[i - 1] == b[j - 1]:
                db = j
            d[i + 1][j + 1] = min(
                d[i][j] + cost,
                d[i + 1][j] + ins_c,
                d[i][j + 1] + del_c,
                d[i1][j1] + (i - i1 - 1) * del_c + tr_c + (j - j1 - 1) * ins_c,
            )
        da[a[i - 1]] = i
    return d[m + 1][n + 1]
""",
    })

    # 17. test_id_17: HTTP Cache-Control & Conditional Request Simulator (ETag / Max-Age / Stale)
    tasks.append({
        "task_id": "test_id_17",
        "split": "test_id",
        "category": "stateful_sys",
        "difficulty": "hard",
        "entry_point": "HTTPCache",
        "prompt": """Implement `class HTTPCache`:

Simulates an RFC-style HTTP response cache with `max-age`, `no-store`, `no-cache`, `must-revalidate`, and `ETag` conditional revalidation:
- `store(url: str, body: str, headers: dict, now: float) -> None`:
  * Parse `headers.get("Cache-Control", "")` (case-insensitive comma-separated directives like `max-age=60`, `no-store`, `no-cache`, `stale-while-revalidate=30`).
  * If `no-store` is present: do NOT cache (and remove any previous cached entry for `url`).
  * Otherwise store `(body, etag=headers.get("ETag"), stored_at=now, max_age=parsed_int_or_0, no_cache=bool, swr=parsed_int_or_0)`.
- `lookup(url: str, now: float) -> dict`:
  * If not cached: return `{"status": "MISS"}`.
  * `age = now - entry.stored_at`.
  * If `entry.no_cache` is True: ALWAYS requires revalidation -> return `{"status": "REVALIDATE", "etag": entry.etag}`.
  * If `age < entry.max_age` (strictly fresh): return `{"status": "HIT", "body": entry.body}`.
  * If `age < entry.max_age + entry.swr`: return `{"status": "STALE_HIT", "body": entry.body, "etag": entry.etag}`.
  * Otherwise (expired beyond SWR): if `entry.etag` is not None, return `{"status": "REVALIDATE", "etag": entry.etag}`; else return `{"status": "MISS"}`.
- `revalidate_304(url: str, new_headers: dict, now: float) -> dict | None`:
  * Handles a `304 Not Modified` from origin: refreshes `stored_at = now` and updates cache directives/ETag from `new_headers` (preserving existing `body` and keeping old `etag` if not in `new_headers`), returning `{"status": "HIT", "body": entry.body}` (or `None` if `url` wasn't cached; if `new_headers` has `no-store`, delete entry and return `{"status": "HIT", "body": old_body}`).""",
        "public_tests": """c = HTTPCache()
c.store("/a", "v1", {"Cache-Control": "max-age=10, stale-while-revalidate=5", "ETag": '"e1"'}, now=0)
assert c.lookup("/a", now=9) == {"status": "HIT", "body": "v1"}
assert c.lookup("/a", now=12) == {"status": "STALE_HIT", "body": "v1", "etag": '"e1"'}
assert c.lookup("/a", now=16) == {"status": "REVALIDATE", "etag": '"e1"'}
""",
        "hidden_tests": """c = HTTPCache()
c.store("/x", "body1", {"Cache-Control": "max-age=10", "ETag": '"t1"'}, now=0)
assert c.lookup("/x", now=10) == {"status": "REVALIDATE", "etag": '"t1"'}  # boundary age==max_age is stale!
assert c.revalidate_304("/x", {"Cache-Control": "max-age=20"}, now=10) == {"status": "HIT", "body": "body1"}
assert c.lookup("/x", now=25) == {"status": "HIT", "body": "body1"}
# no-cache always revalidates even at age=0
c.store("/nc", "secret", {"Cache-Control": "no-cache, max-age=100", "ETag": '"n1"'}, now=0)
assert c.lookup("/nc", now=0) == {"status": "REVALIDATE", "etag": '"n1"'}
# no-store deletes existing entry!
c.store("/x", "v2", {"Cache-Control": "no-store"}, now=26)
assert c.lookup("/x", now=26) == {"status": "MISS"}
# Expired without ETag -> MISS
c.store("/noetag", "hi", {"Cache-Control": "max-age=5"}, now=0)
assert c.lookup("/noetag", now=5) == {"status": "MISS"}
# 304 with no-store returns body once and purges cache
c.store("/z", "zbody", {"Cache-Control": "max-age=5", "ETag": '"z1"'}, now=0)
assert c.revalidate_304("/z", {"Cache-Control": "no-store"}, now=6) == {"status": "HIT", "body": "zbody"}
assert c.lookup("/z", now=6) == {"status": "MISS"}
""",
        "gold_solution": """def _parse_cc(cc_str: str):
    res = {"no_store": False, "no_cache": False, "max_age": 0, "swr": 0}
    for part in (cc_str or "").split(","):
        tok = part.strip().lower()
        if not tok:
            continue
        if tok == "no-store":
            res["no_store"] = True
        elif tok == "no-cache":
            res["no_cache"] = True
        elif tok.startswith("max-age="):
            res["max_age"] = max(0, int(tok.split("=", 1)[1].strip()))
        elif tok.startswith("stale-while-revalidate="):
            res["swr"] = max(0, int(tok.split("=", 1)[1].strip()))
    return res

def _get_header(headers: dict, name: str):
    nl = name.lower()
    for k, v in (headers or {}).items():
        if k.lower() == nl:
            return v
    return None

class HTTPCache:
    def __init__(self):
        self._entries = {}

    def store(self, url: str, body: str, headers: dict, now: float) -> None:
        cc = _parse_cc(_get_header(headers, "Cache-Control") or "")
        if cc["no_store"]:
            self._entries.pop(url, None)
            return
        self._entries[url] = {
            "body": body,
            "etag": _get_header(headers, "ETag"),
            "stored_at": float(now),
            "max_age": cc["max_age"],
            "no_cache": cc["no_cache"],
            "swr": cc["swr"],
        }

    def lookup(self, url: str, now: float) -> dict:
        e = self._entries.get(url)
        if e is None:
            return {"status": "MISS"}
        if e["no_cache"]:
            return {"status": "REVALIDATE", "etag": e["etag"]}
        age = float(now) - e["stored_at"]
        if age < e["max_age"]:
            return {"status": "HIT", "body": e["body"]}
        if age < e["max_age"] + e["swr"]:
            return {"status": "STALE_HIT", "body": e["body"], "etag": e["etag"]}
        if e["etag"] is not None:
            return {"status": "REVALIDATE", "etag": e["etag"]}
        return {"status": "MISS"}

    def revalidate_304(self, url: str, new_headers: dict, now: float):
        e = self._entries.get(url)
        if e is None:
            return None
        body = e["body"]
        cc = _parse_cc(_get_header(new_headers, "Cache-Control") or "")
        if cc["no_store"]:
            del self._entries[url]
            return {"status": "HIT", "body": body}
        new_etag = _get_header(new_headers, "ETag")
        if new_etag is not None:
            e["etag"] = new_etag
        e["stored_at"] = float(now)
        e["max_age"] = cc["max_age"]
        e["no_cache"] = cc["no_cache"]
        e["swr"] = cc["swr"]
        return {"status": "HIT", "body": body}
""",
    })

    # 18. test_id_18: Exact Fraction Unit Converter Graph with Cycles & Consistency Check
    tasks.append({
        "task_id": "test_id_18",
        "split": "test_id",
        "category": "algo_constrained",
        "difficulty": "hard",
        "entry_point": "UnitConverter",
        "prompt": """Implement `class UnitConverter` using EXACT rational arithmetic (`fractions.Fraction`).

Methods:
- `add_rate(src: str, dst: str, num: int, den: int = 1) -> None`:
  * Declares `1 src == (num / den) dst` (strictly positive `num > 0, den > 0`, else raise `ValueError`).
  * Also implies `1 dst == (den / num) src`.
  * **Consistency check**: if `src` and `dst` are ALREADY connected in the conversion graph, check whether the new rate is EXACTLY consistent with the existing implied rate! If inconsistent, raise `ValueError("InconsistentRate")` WITHOUT corrupting the existing graph!
- `convert(amount_num: int, amount_den: int, src: str, dst: str) -> tuple[int, int] | None`:
  * Converts `(amount_num / amount_den)` of `src` to `dst` as reduced `(num, den)` with `den > 0`.
  * If `src == dst` and `src` is known (has appeared in at least one `add_rate`), return reduced `(amount_num, amount_den)`.
  * If either unit is unknown or no conversion path exists, return `None`.""",
        "public_tests": """uc = UnitConverter()
uc.add_rate("m", "cm", 100)
uc.add_rate("ft", "in", 12)
uc.add_rate("in", "cm", 254, 100)
assert uc.convert(1, 1, "ft", "m") == (381, 1250)
""",
        "hidden_tests": """uc = UnitConverter()
uc.add_rate("km", "m", 1000)
uc.add_rate("m", "cm", 100)
# Consistent redundant rate succeeds
uc.add_rate("km", "cm", 100000)
# Inconsistent rate raises ValueError AND does not corrupt state!
try:
    uc.add_rate("km", "cm", 99999)
    assert False
except ValueError:
    pass
assert uc.convert(3, 2, "km", "cm") == (150000, 1)
assert uc.convert(5, 1, "cm", "km") == (1, 20000)
# Unknown unit returns None even for src == dst
assert uc.convert(1, 1, "unknown", "unknown") is None
assert uc.convert(4, 2, "m", "m") == (2, 1)
# Disconnected components
uc.add_rate("kg", "g", 1000)
assert uc.convert(1, 1, "kg", "m") is None
""",
        "gold_solution": """from fractions import Fraction
from collections import deque

class UnitConverter:
    def __init__(self):
        self._adj = {}

    def _ratio(self, src: str, dst: str):
        if src not in self._adj or dst not in self._adj:
            return None
        if src == dst:
            return Fraction(1)
        q = deque([(src, Fraction(1))])
        vis = {src}
        while q:
            u, r = q.popleft()
            for v, w in self._adj[u]:
                if v == dst:
                    return r * w
                if v not in vis:
                    vis.add(v)
                    q.append((v, r * w))
        return None

    def add_rate(self, src: str, dst: str, num: int, den: int = 1) -> None:
        if num <= 0 or den <= 0:
            raise ValueError("Rate must be positive")
        rate = Fraction(num, den)
        if src == dst:
            if rate != 1:
                raise ValueError("InconsistentRate")
            self._adj.setdefault(src, [])
            return
        existing = self._ratio(src, dst)
        if existing is not None:
            if existing != rate:
                raise ValueError("InconsistentRate")
            return
        self._adj.setdefault(src, []).append((dst, rate))
        self._adj.setdefault(dst, []).append((src, Fraction(1) / rate))

    def convert(self, amount_num: int, amount_den: int, src: str, dst: str):
        if amount_den == 0:
            raise ValueError("Zero denominator")
        r = self._ratio(src, dst)
        if r is None:
            return None
        ans = Fraction(amount_num, amount_den) * r
        return (ans.numerator, ans.denominator)
""",
    })

    # 19. test_id_19: Markdown / Nested Bullet Outline Parser to Tree + Path Query
    tasks.append({
        "task_id": "test_id_19",
        "split": "test_id",
        "category": "parser_dsl",
        "difficulty": "hard",
        "entry_point": "parse_outline",
        "prompt": """Implement `parse_outline(text: str) -> list[dict]`.

Parses an indented Markdown-style bullet outline into a nested forest of dicts `{"text": str, "checked": bool | None, "children": list[dict]}`:
1. Ignore blank lines. Tabs in leading indentation count as 4 spaces.
2. Each bullet line starts with optional spaces, then `- `, `* `, or `+ `, followed by content:
   - Optional task checkbox at start of content: `[x] ` / `[X] ` (`checked=True`), `[ ] ` (`checked=False`), otherwise `checked=None`.
   - Strip leading/trailing whitespace from `text`.
3. **Multiline continuation lines**: a non-blank line NOT starting with a bullet marker (`- `, `* `, `+ `) whose indentation is STRICTLY GREATER than the current (most recent) bullet's marker column is appended to that bullet's `text` joined with a single space `" "`!
   If a non-bullet line appears with no preceding bullet or with indentation `<=` the preceding bullet's marker column, raise `ValueError`.
4. **Parenting rule**: a bullet with indent `ind` becomes a child of the nearest preceding bullet with indent STRICTLY LESS than `ind` (or a top-level root if none exists).""",
        "public_tests": """src = '''
- [x] Root A
  - Child 1
    continued line
  - [ ] Child 2
- Root B
'''
assert parse_outline(src) == [
    {"text": "Root A", "checked": True, "children": [
        {"text": "Child 1 continued line", "checked": None, "children": []},
        {"text": "Child 2", "checked": False, "children": []},
    ]},
    {"text": "Root B", "checked": None, "children": []},
]
""",
        "hidden_tests": """# Irregular indent step-backs + tabs + checkbox case sensitivity
src = '''
* [X] Top
\t+ Level 1
      - Level 2
  - Back to child of Top
    continuation of back
'''
out = parse_outline(src)
assert len(out) == 1
assert out[0]["text"] == "Top" and out[0]["checked"] is True
assert [c["text"] for c in out[0]["children"]] == ["Level 1", "Back to child of Top continuation of back"]
assert out[0]["children"][0]["children"][0]["text"] == "Level 2"
# Non-checkbox brackets preserved in text
assert parse_outline("- [info] hello")[0] == {"text": "[info] hello", "checked": None, "children": []}
# Invalid orphan continuation
try:
    parse_outline("not a bullet")
    assert False
except ValueError:
    pass
try:
    parse_outline("  - item\\n  bad continuation")
    assert False
except ValueError:
    pass
""",
        "gold_solution": """import re

_BULLET_RE = re.compile(r"^( *)([-*+]) (.*)$")

def parse_outline(text: str):
    roots = []
    stack = []  # (indent, node_dict)
    last_node = None
    last_indent = -1

    for raw in text.replace("\\r\\n", "\\n").splitlines():
        if not raw.strip():
            continue
        # Expand leading tabs only
        idx = 0
        indent = 0
        while idx < len(raw) and raw[idx] in (" ", "\\t"):
            indent += 4 if raw[idx] == "\\t" else 1
            idx += 1
        rest = raw[idx:]
        m = _BULLET_RE.match(" " * indent + rest)
        if m:
            content = m.group(3).strip()
            checked = None
            if content.startswith("[x] ") or content.startswith("[X] "):
                checked = True
                content = content[4:].strip()
            elif content.startswith("[ ] "):
                checked = False
                content = content[4:].strip()
            elif content in ("[x]", "[X]"):
                checked = True
                content = ""
            elif content == "[ ]":
                checked = False
                content = ""
            node = {"text": content, "checked": checked, "children": []}
            while stack and stack[-1][0] >= indent:
                stack.pop()
            if stack:
                stack[-1][1]["children"].append(node)
            else:
                roots.append(node)
            stack.append((indent, node))
            last_node = node
            last_indent = indent
        else:
            if last_node is None or indent <= last_indent:
                raise ValueError(f"Invalid continuation line: {raw!r}")
            extra = rest.strip()
            last_node["text"] = (last_node["text"] + " " + extra).strip()
    return roots
""",
    })

    # 20. test_id_20: 2D Matrix Range Sum + Submatrix Max Sum Under Area Cap
    tasks.append({
        "task_id": "test_id_20",
        "split": "test_id",
        "category": "algo_constrained",
        "difficulty": "hard",
        "entry_point": "max_submatrix_capped",
        "prompt": """Implement `max_submatrix_capped(grid: list[list[int]], max_area: int, max_sum_limit: int | None = None) -> tuple[int, tuple[int, int, int, int]] | None`.

Given an `R x C` integer matrix `grid` (may contain negative numbers, `1 <= R, C <= 40`):
- Consider all non-empty axis-aligned submatrices `(r1, c1, r2, c2)` (`0 <= r1 <= r2 < R`, `0 <= c1 <= c2 < C`) whose area `(r2 - r1 + 1) * (c2 - c1 + 1) <= max_area`, AND (if `max_sum_limit is not None`) whose sum `<= max_sum_limit`.
- Maximize the submatrix sum; tie-break by:
  1. SMALLER area `(r2 - r1 + 1) * (c2 - c1 + 1)`,
  2. LEXICOGRAPHICALLY SMALLEST `(r1, c1, r2, c2)`.
- Return `(best_sum, (r1, c1, r2, c2))`, or `None` if no valid submatrix exists.""",
        "public_tests": """g = [[1, 2, -1], [-3, 4, 5], [2, -1, 2]]
assert max_submatrix_capped(g, max_area=4) == (10, (0, 1, 1, 2))
assert max_submatrix_capped(g, max_area=4, max_sum_limit=9) == (9, (1, 1, 1, 2))
""",
        "hidden_tests": """# All-negative matrix -> must still return least negative valid submatrix!
g_neg = [[-5, -2], [-3, -4]]
assert max_submatrix_capped(g_neg, max_area=4) == (-2, (0, 1, 0, 1))
# Tie-break by smaller area (0-padded region shouldn't expand area!)
g_zero = [[0, 5, 0], [0, 0, 0]]
assert max_submatrix_capped(g_zero, max_area=6) == (5, (0, 1, 0, 1))
# Exact sum cap impossible
assert max_submatrix_capped([[10, 20]], max_area=2, max_sum_limit=5) is None
assert max_submatrix_capped([[10, 20]], max_area=0) is None
# Area cap excludes larger 3x2 optimal rect, forcing 2x2 or 1x3
g2 = [[3, 3, 3], [3, 3, 3]]
assert max_submatrix_capped(g2, max_area=4) == (12, (0, 0, 1, 1))
assert max_submatrix_capped(g2, max_area=3) == (9, (0, 0, 0, 2))
""",
        "gold_solution": """def max_submatrix_capped(grid, max_area: int, max_sum_limit=None):
    if not grid or not grid[0] or max_area <= 0:
        return None
    R, C = len(grid), len(grid[0])
    # 2D prefix sums
    ps = [[0] * (C + 1) for _ in range(R + 1)]
    for r in range(R):
        row_s = 0
        for c in range(C):
            row_s += grid[r][c]
            ps[r + 1][c + 1] = ps[r][c + 1] + row_s

    best = None  # (sum, -area, rect) -> compare carefully
    for r1 in range(R):
        for r2 in range(r1, R):
            h = r2 - r1 + 1
            max_w = max_area // h
            if max_w <= 0:
                break
            # Compute 1D column prefix sums for strip [r1..r2]
            col_ps = [ps[r2 + 1][c] - ps[r1][c] for c in range(C + 1)]
            for c1 in range(C):
                c2_lim = min(C - 1, c1 + max_w - 1)
                for c2 in range(c1, c2_lim + 1):
                    s = col_ps[c2 + 1] - col_ps[c1]
                    if max_sum_limit is not None and s > max_sum_limit:
                        continue
                    area = h * (c2 - c1 + 1)
                    rect = (r1, c1, r2, c2)
                    if best is None or s > best[0] or (s == best[0] and (area < best[1] or (area == best[1] and rect < best[2]))):
                        best = (s, area, rect)
    return None if best is None else (best[0], best[2])
""",
    })

    # 21. test_id_21: DAG Build System with Content Hashing & Incremental Minimal Rebuild
    tasks.append({
        "task_id": "test_id_21",
        "split": "test_id",
        "category": "stateful_sys",
        "difficulty": "hard",
        "entry_point": "BuildPlanner",
        "prompt": """Implement `class BuildPlanner`:

Models an incremental build graph (like Bazel/Make with content digests):
- `add_target(name: str, deps: list[str], source_hash: str) -> None`: registers/updates a target and its direct dependencies (raise `ValueError` if adding creates a dependency cycle!).
- `update_source(name: str, new_hash: str) -> None`: updates `source_hash` of existing target `name` (raise `KeyError` if unknown).
- `build(goal: str) -> list[str]`:
  * Raise `KeyError` if `goal` or any transitive dependency is unregistered.
  * Computes each target's **effective input signature** from `(source_hash, tuple((dep, dep_sig) for dep in sorted(deps)))`.
  * Only targets reachable from `goal` whose effective signature differs from their LAST BUILT signature need to be rebuilt!
  * Updates last-built signatures ONLY for rebuilt targets.
  * Returns the rebuilt target names in LEXICOGRAPHICALLY SMALLEST valid topological order (every rebuilt dependency appears before its dependents; targets that didn't need rebuilding are omitted!).""",
        "public_tests": """bp = BuildPlanner()
bp.add_target("lib", [], "h1")
bp.add_target("app", ["lib"], "h2")
assert bp.build("app") == ["lib", "app"]
assert bp.build("app") == []
bp.update_source("lib", "h1_v2")
assert bp.build("app") == ["lib", "app"]
""",
        "hidden_tests": """bp = BuildPlanner()
bp.add_target("c", [], "hc")
bp.add_target("b", [], "hb")
bp.add_target("a", ["b", "c"], "ha")
bp.add_target("unused", [], "hu")
assert bp.build("a") == ["b", "c", "a"]
# Updating unused does not dirty a; updating a only rebuilds a
bp.update_source("unused", "hu2")
assert bp.build("a") == []
bp.update_source("a", "ha2")
assert bp.build("a") == ["a"]
# Reverting a back to ha1 STILL rebuilds because last-built was ha2!
bp.update_source("a", "ha")
assert bp.build("a") == ["a"]
# Cycle rejection must NOT corrupt existing graph!
try:
    bp.add_target("c", ["a"], "hc")
    assert False
except ValueError:
    pass
assert bp.build("a") == []
# Missing dependency raises KeyError
bp.add_target("broken", ["nonexistent"], "hx")
try:
    bp.build("broken")
    assert False
except KeyError:
    pass
""",
        "gold_solution": """import hashlib, heapq

class BuildPlanner:
    def __init__(self):
        self._targets = {}  # name -> {"deps": list[str], "hash": str}
        self._built_sig = {}

    def _has_cycle(self, graph) -> bool:
        state = {}  # 0=unvisited, 1=visiting, 2=done
        def dfs(u):
            state[u] = 1
            for v in graph.get(u, ()):
                if v in graph:
                    st = state.get(v, 0)
                    if st == 1 or (st == 0 and dfs(v)):
                        return True
            state[u] = 2
            return False
        for node in graph:
            if state.get(node, 0) == 0:
                if dfs(node):
                    return True
        return False

    def add_target(self, name: str, deps, source_hash: str) -> None:
        temp = {k: list(v["deps"]) for k, v in self._targets.items()}
        temp[name] = list(dict.fromkeys(deps))
        if self._has_cycle(temp):
            raise ValueError("Dependency cycle detected")
        self._targets[name] = {"deps": list(dict.fromkeys(deps)), "hash": source_hash}

    def update_source(self, name: str, new_hash: str) -> None:
        if name not in self._targets:
            raise KeyError(name)
        self._targets[name]["hash"] = new_hash

    def build(self, goal: str):
        if goal not in self._targets:
            raise KeyError(goal)
        # Collect reachable subgraph
        reach = set()
        stack = [goal]
        while stack:
            u = stack.pop()
            if u in reach:
                continue
            if u not in self._targets:
                raise KeyError(u)
            reach.add(u)
            for d in self._targets[u]["deps"]:
                if d not in self._targets:
                    raise KeyError(d)
                stack.append(d)

        # Compute signatures bottom-up
        sigs = {}
        def get_sig(u):
            if u in sigs:
                return sigs[u]
            dep_sigs = [(d, get_sig(d)) for d in sorted(self._targets[u]["deps"])]
            payload = self._targets[u]["hash"] + "|" + "|".join(f"{d}={s}" for d, s in dep_sigs)
            h = hashlib.sha256(payload.encode("utf-8")).hexdigest()
            sigs[u] = h
            return h

        for u in reach:
            get_sig(u)

        dirty = {u for u in reach if self._built_sig.get(u) != sigs[u]}
        if not dirty:
            return []

        # Lexicographically smallest topo order over dirty nodes (edges dep -> dependent)
        adj = {u: [] for u in dirty}
        indeg = {u: 0 for u in dirty}
        for u in dirty:
            for d in self._targets[u]["deps"]:
                if d in dirty:
                    adj[d].append(u)
                    indeg[u] += 1
        heap = [u for u in dirty if indeg[u] == 0]
        heapq.heapify(heap)
        order = []
        while heap:
            u = heapq.heappop(heap)
            order.append(u)
            self._built_sig[u] = sigs[u]
            for nxt in adj[u]:
                indeg[nxt] -= 1
                if indeg[nxt] == 0:
                    heapq.heappush(heap, nxt)
        return order
""",
    })

    # 22. test_id_22: Exact Text Diff / Minimal Unified Hunks Formatter
    tasks.append({
        "task_id": "test_id_22",
        "split": "test_id",
        "category": "data_transform",
        "difficulty": "hard",
        "entry_point": "apply_patch_strict",
        "prompt": """Implement `apply_patch_strict(original_lines: list[str], patch_text: str, fuzz: int = 0) -> list[str]`.

Applies a unified diff (`@@ -old_start,old_count +new_start,new_count @@` hunks, 1-indexed; `,count` defaults to `1` if omitted; `,0` allowed for pure insertions/deletions!) to `original_lines`:
- Hunk body lines start with `' '` (context), `'-'` (deletion), `'+'` (addition). Ignore header lines (`---`, `+++`) before first `@@`.
- Apply hunks sequentially while tracking cumulative line offset from earlier hunks!
- If `fuzz == 0`: hunk's expected old lines (context + `-` lines) MUST match at `expected_idx = (old_start - 1) + offset` (or `old_start + offset` when `old_count == 0`—specifically for `@@ -0,0 +1,2 @@`, insertion point is index `0`; for `@@ -3,0 +4,1 @@`, insertion is AFTER 1-indexed line 3, i.e., Python index `3 + offset`!).
- If `fuzz > 0` and exact position doesn't match, search offsets `d = +1, -1, +2, -2, ..., +fuzz, -fuzz` from `expected_idx` and pick the FIRST matching position!
- If any hunk cannot match (or violates bounds, or malformed hunk header), raise `ValueError("PatchFailed")` without mutating `original_lines`.""",
        "public_tests": """orig = ["a", "b", "c", "d"]
patch = '''--- a
+++ b
@@ -2,2 +2,3 @@
 b
-c
+C1
+C2
'''
assert apply_patch_strict(orig, patch) == ["a", "b", "C1", "C2", "d"]
""",
        "hidden_tests": """# Multiple hunks with cumulative offset shift!
orig = ["L1", "L2", "L3", "L4", "L5", "L6"]
p1 = '''@@ -2,1 +2,3 @@
-L2
+L2a
+L2b
+L2c
@@ -5,2 +7,1 @@
-L5
 L6
'''
assert apply_patch_strict(orig, p1) == ["L1", "L2a", "L2b", "L2c", "L3", "L4", "L6"]
# Pure insertion into empty file @@ -0,0 +1,2 @@
assert apply_patch_strict([], "@@ -0,0 +1,2 @@\\n+hi\\n+yo\\n") == ["hi", "yo"]
# Pure insertion after line 2 @@ -2,0 +3,1 @@
assert apply_patch_strict(["a", "b", "c"], "@@ -2,0 +3,1 @@\\n+X\\n") == ["a", "b", "X", "c"]
# Fuzz matching shifts hunk by +1
orig2 = ["HEADER", "a", "b", "c"]
p_fuzz = "@@ -1,2 +1,2 @@\\n a\\n-b\\n+B\\n"
try:
    apply_patch_strict(orig2, p_fuzz, fuzz=0)
    assert False
except ValueError:
    pass
assert apply_patch_strict(orig2, p_fuzz, fuzz=2) == ["HEADER", "a", "B", "c"]
# Single-line shorthand @@ -2 +2 @@
assert apply_patch_strict(["x", "y", "z"], "@@ -2 +2 @@\\n-y\\n+Y\\n") == ["x", "Y", "z"]
""",
        "gold_solution": """import re

_HDR_RE = re.compile(r"^@@ -(\\d+)(?:,(\\d+))? \\+(\\d+)(?:,(\\d+))? @@")

def apply_patch_strict(original_lines, patch_text: str, fuzz: int = 0):
    lines = list(original_lines)
    raw_lines = patch_text.replace("\\r\\n", "\\n").splitlines()
    hunks = []
    i = 0
    n = len(raw_lines)
    while i < n:
        ln = raw_lines[i]
        if ln.startswith("---") or ln.startswith("+++") or not ln:
            if not hunks:
                i += 1
                continue
        m = _HDR_RE.match(ln)
        if m:
            o_start = int(m.group(1))
            o_cnt = int(m.group(2)) if m.group(2) is not None else 1
            n_start = int(m.group(3))
            n_cnt = int(m.group(4)) if m.group(4) is not None else 1
            i += 1
            old_seq = []
            new_seq = []
            while i < n and not raw_lines[i].startswith("@@ "):
                bl = raw_lines[i]
                if not bl:
                    # Could be trailing blank line if counts already satisfied
                    if len(old_seq) == o_cnt and len(new_seq) == n_cnt:
                        i += 1
                        break
                    old_seq.append("")
                    new_seq.append("")
                elif bl[0] == " ":
                    old_seq.append(bl[1:])
                    new_seq.append(bl[1:])
                elif bl[0] == "-":
                    old_seq.append(bl[1:])
                elif bl[0] == "+":
                    new_seq.append(bl[1:])
                elif bl.startswith("\\\\ No newline"):
                    pass
                else:
                    raise ValueError("PatchFailed")
                i += 1
            if len(old_seq) != o_cnt or len(new_seq) != n_cnt:
                raise ValueError("PatchFailed")
            hunks.append((o_start, o_cnt, old_seq, new_seq))
        else:
            raise ValueError("PatchFailed")

    if not hunks:
        raise ValueError("PatchFailed")

    offset = 0
    for o_start, o_cnt, old_seq, new_seq in hunks:
        base_idx = (o_start + offset) if o_cnt == 0 else (o_start - 1 + offset)
        shifts = [0]
        for d in range(1, fuzz + 1):
            shifts.append(d)
            shifts.append(-d)
        matched_idx = None
        for sh in shifts:
            idx = base_idx + sh
            if 0 <= idx and idx + o_cnt <= len(lines):
                if lines[idx:idx + o_cnt] == old_seq:
                    matched_idx = idx
                    break
        if matched_idx is None:
            raise ValueError("PatchFailed")
        lines[matched_idx:matched_idx + o_cnt] = new_seq
        offset += len(new_seq) - o_cnt
    return lines
""",
    })

    # 23. test_id_23: Minimum Spanning Tree Under Degree Constraint on Root / Mandatory & Forbidden Edges
    tasks.append({
        "task_id": "test_id_23",
        "split": "test_id",
        "category": "algo_constrained",
        "difficulty": "hard",
        "entry_point": "constrained_mst",
        "prompt": """Implement `constrained_mst(n: int, edges: list[tuple[int, int, int, str]]) -> tuple[int, list[tuple[int, int]]] | None`.

Undirected weighted multigraph on nodes `0..n-1`. Each edge is `(u, v, weight, flag)` where `flag` in `{"normal", "mandatory", "forbidden"}`:
1. `"forbidden"` edges may NOT be used.
2. ALL `"mandatory"` edges MUST be included in the spanning tree!
   - If the mandatory edges themselves contain a cycle (or self-loop), return `None`.
3. Complete the mandatory edges into a spanning tree of all `n` nodes with MINIMUM total weight.
4. Tie-breaking when multiple edges have equal weight: prefer smaller `(min(u, v), max(u, v))`.
5. Return `(total_weight, sorted_edge_pairs)` where each edge pair is `(min(u, v), max(u, v))` sorted ascending, or `None` if disconnected or invalid (`n <= 1` with no mandatory edges returns `(0, [])`).""",
        "public_tests": """e = [(0, 1, 10, "mandatory"), (1, 2, 2, "normal"), (0, 2, 1, "normal"), (0, 2, 0, "forbidden")]
assert constrained_mst(3, e) == (11, [(0, 1), (0, 2)])
""",
        "hidden_tests": """# Mandatory cycle -> None
assert constrained_mst(3, [(0, 1, 1, "mandatory"), (1, 2, 1, "mandatory"), (2, 0, 1, "mandatory")]) is None
# Mandatory self-loop -> None
assert constrained_mst(2, [(0, 0, 1, "mandatory"), (0, 1, 2, "normal")]) is None
# Parallel edges between same nodes (one forbidden, one cheap normal, one expensive normal)
e2 = [(0, 1, 1, "forbidden"), (0, 1, 5, "normal"), (0, 1, 3, "normal"), (1, 2, 4, "normal"), (0, 2, 4, "normal")]
assert constrained_mst(3, e2) == (7, [(0, 1), (0, 2)])  # tie between (0,2) and (1,2) -> (0,2) wins!
# Disconnected
assert constrained_mst(4, [(0, 1, 1, "normal"), (2, 3, 1, "normal")]) is None
assert constrained_mst(1, []) == (0, [])
""",
        "gold_solution": """def constrained_mst(n: int, edges):
    if n <= 1:
        for u, v, w, fl in edges:
            if fl == "mandatory":
                return None
        return (0, [])

    parent = list(range(n))
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    def union(a, b):
        ra, rb = find(a), find(b)
        if ra == rb:
            return False
        parent[ra] = rb
        return True

    chosen = []
    total = 0
    normals = []
    for u, v, w, fl in edges:
        if fl == "forbidden":
            continue
        pair = (min(u, v), max(u, v))
        if fl == "mandatory":
            if u == v or not union(u, v):
                return None
            chosen.append(pair)
            total += w
        elif fl == "normal":
            if u != v:
                normals.append((w, pair[0], pair[1]))

    normals.sort()
    for w, u, v in normals:
        if union(u, v):
            chosen.append((u, v))
            total += w
            if len(chosen) == n - 1:
                break

    if len(chosen) != n - 1:
        return None
    return (total, sorted(chosen))
""",
    })

    # 24. test_id_24: Streaming Log Sessionizer with Inactivity Timeout, Max Session Cap & Watermark
    tasks.append({
        "task_id": "test_id_24",
        "split": "test_id",
        "category": "data_transform",
        "difficulty": "hard",
        "entry_point": "sessionize_logs",
        "prompt": """Implement `sessionize_logs(events: list[tuple[str, int, str]], gap_timeout: int, max_duration: int) -> dict[str, list[dict]]`.

Given unordered log events `(user_id, timestamp, action)`:
1. Group by `user_id` and sort each user's events stably by `timestamp` (preserving input order on identical timestamps).
2. Split each user's events into contiguous sessions:
   - Start a new session with the first event (`start = ts`, `end = ts`, `actions = [action]`).
   - For each subsequent event `(ts, action)`:
     * If `(ts - prev_ts) > gap_timeout` OR `(ts - session_start) > max_duration`:
       close current session and START A NEW SESSION at `ts`!
     * Otherwise append `action` to current session and set `end = ts`.
3. For each user, produce a list of session dicts:
   `{"start": int, "end": int, "count": int, "unique_actions": list[str]}`
   where `unique_actions` preserves FIRST-SEEN order within that session!
4. Return `{user_id: sessions}` for all users present in `events`.""",
        "public_tests": """ev = [("u1", 0, "a"), ("u1", 5, "b"), ("u1", 12, "a"), ("u1", 18, "c")]
assert sessionize_logs(ev, gap_timeout=6, max_duration=10) == {
    "u1": [
        {"start": 0, "end": 5, "count": 2, "unique_actions": ["a", "b"]},
        {"start": 12, "end": 18, "count": 2, "unique_actions": ["a", "c"]},
    ]
}
""",
        "hidden_tests": """# Exact boundary <= gap_timeout and <= max_duration stays in SAME session!
ev1 = [("u", 10, "x"), ("u", 0, "a"), ("u", 5, "a"), ("u", 11, "y"), ("u", 16, "z")]
# Sorted: (0,a), (5,a), (10,x) -> all within gap<=5 and dur<=10; (11,y) has 11-0=11 > 10 -> new session! (16,z) has 16-11=5<=5 and 16-11=5<=10 -> same!
assert sessionize_logs(ev1, gap_timeout=5, max_duration=10) == {
    "u": [
        {"start": 0, "end": 10, "count": 3, "unique_actions": ["a", "x"]},
        {"start": 11, "end": 16, "count": 2, "unique_actions": ["y", "z"]},
    ]
}
# Gap timeout triggers even when duration <= max_duration
ev2 = [("a", 0, "p"), ("a", 4, "q"), ("a", 5, "p"), ("b", 100, "k")]
assert sessionize_logs(ev2, gap_timeout=3, max_duration=100) == {
    "a": [
        {"start": 0, "end": 0, "count": 1, "unique_actions": ["p"]},
        {"start": 4, "end": 5, "count": 2, "unique_actions": ["q", "p"]},
    ],
    "b": [{"start": 100, "end": 100, "count": 1, "unique_actions": ["k"]}],
}
assert sessionize_logs([], 5, 10) == {}
""",
        "gold_solution": """def sessionize_logs(events, gap_timeout: int, max_duration: int):
    by_user = {}
    for idx, (uid, ts, act) in enumerate(events):
        by_user.setdefault(uid, []).append((ts, idx, act))
    out = {}
    for uid, evs in by_user.items():
        evs.sort(key=lambda x: (x[0], x[1]))
        sessions = []
        cur_start = cur_end = evs[0][0]
        cur_cnt = 1
        cur_uniq = [evs[0][2]]
        cur_seen = {evs[0][2]}
        for ts, _, act in evs[1:]:
            if (ts - cur_end) > gap_timeout or (ts - cur_start) > max_duration:
                sessions.append({
                    "start": cur_start,
                    "end": cur_end,
                    "count": cur_cnt,
                    "unique_actions": cur_uniq,
                })
                cur_start = cur_end = ts
                cur_cnt = 1
                cur_uniq = [act]
                cur_seen = {act}
            else:
                cur_end = ts
                cur_cnt += 1
                if act not in cur_seen:
                    cur_seen.add(act)
                    cur_uniq.append(act)
        sessions.append({
            "start": cur_start,
            "end": cur_end,
            "count": cur_cnt,
            "unique_actions": cur_uniq,
        })
        out[uid] = sessions
    return out
""",
    })

    return tasks
