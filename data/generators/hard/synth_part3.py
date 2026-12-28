"""AlgoDebug-Hard Synthesis Part 3 (test_hard_11 .. test_hard_15)."""

from typing import Dict, List


def get_hard_synth_part3() -> List[Dict]:
    tasks: List[Dict] = []

    # 11. Algebraic Structural Subtyping & Variance Checker
    tasks.append({
        "task_id": "test_hard_11",
        "split": "test_hard",
        "category": "hard_synth",
        "difficulty": "very_hard",
        "entry_point": "check_subtype",
        "prompt": """Implement `check_subtype(sub: str, sup: str) -> bool`.

Decide whether type expression `sub` is a subtype of `sup` (`sub <: sup`) in a structural type system with generics, variance, functions, unions, and intersections.

Grammar (precedence highest to lowest: atoms/generics > `->` (right-associative) > `&` > `|`):
- Base & special types: `Top`, `Never`, `bool`, `int`, `float`, `str`
  - Primitive nominal chain: `bool <: int <: float` (reflexive & transitive).
  - `Never <: T` and `T <: Top` for every type `T`.
- Generic constructors:
  - `Seq[T]`: **covariant** in `T` (`Seq[A] <: Seq[B]` iff `A <: B`).
  - `Sink[T]`: **contravariant** in `T` (`Sink[A] <: Sink[B]` iff `B <: A`).
  - `List[T]`: **invariant** in `T` (`List[A] <: List[B]` iff `A <: B` AND `B <: A`, i.e., equivalent types!).
  - `Map[K, V]`: **contravariant** in `K` and **covariant** in `V` (`Map[K1, V1] <: Map[K2, V2]` iff `K2 <: K1` and `V1 <: V2`).
  - `List[T]` is ALSO a subtype of `Seq[T]` (covariant widening: `List[A] <: Seq[B]` iff `A <: B`!).
- Function type: `(T1, ..., Tk) -> R` (parentheses required around 0+ comma-separated parameter types; e.g., `() -> int`, `(int, str) -> bool`):
  - **Contravariant** in each parameter, **covariant** in return type (must have identical arity `k`).
- Union `A | B` and Intersection `A & B` (with parentheses `(T)` for grouping):
  - Exact algebraic rules (including distributivity over `|` / `&` and covariant/contravariant constructors!):
    - `A | B <: C` iff `A <: C` AND `B <: C`.
    - `C <: A & B` iff `C <: A` AND `C <: B`.
    - `A & B <: C`: true if `A <: C` or `B <: C`, AND handle algebraic merges such as:
      - `Seq[A] & Seq[B] <: Seq[A & B]`
      - `Sink[A] & Sink[B] <: Sink[A | B]`
      - `Map[K1, V1] & Map[K2, V2] <: Map[K1 | K2, V1 & V2]`
      - `((P1) -> R1) & ((P2) -> R2) <: (P1 | P2) -> (R1 & R2)` (wait: more generally, `((P1)->R1) & ((P2)->R2) <: (Q)->S` whenever `Q <: P1 | P2`? Even cleaner: `(A -> R1) & (B -> R2) <: (A | B) -> (R1 | R2)` and `(A -> R1) & (A -> R2) <: A -> (R1 & R2)`! Specifically, for intersection of functions `F_1 & ... & F_m <: (Q_1,...,Q_k) -> S`, convert `Q_i` to union of atoms; for each choice of atomic argument tuple `q`, the subset of functions `F_j` accepting `q` must have intersection of their return types `<: S`! And when `Q` is `Never` in any arg, any function accepts `Never`!)
      - Disjoint primitives: `int & str` is equivalent to `Never` (in fact, any intersection of incompatible constructors/primitives like `int & str`, `Seq[int] & Sink[int]`, `(int)->int & str` simplifies to `Never`, whereas `bool & int` simplifies to `bool`, and `List[int] & Seq[float]` simplifies to `List[int]`!).
    - `A <: B | C`: remember `bool <: int | str`, AND `(int | str) <: (float | str)` (MUST split LHS union BEFORE RHS union!), AND `Seq[int & str] <: Never`? No, `Seq[Never]` is NOT `Never` (an empty sequence is still a `Seq`), only `int & str == Never`!
    - Also `List[int | bool]` is equivalent to `List[int]` so `List[int | bool] <: List[int]` is `True`!""",
        "public_tests": """assert check_subtype("bool", "float") is True
assert check_subtype("List[bool]", "Seq[float]") is True
assert check_subtype("List[bool]", "List[int]") is False
assert check_subtype("(float) -> bool", "(int) -> float") is True
assert check_subtype("int | str", "float | str") is True
""",
        "hidden_tests": """# 1. Variance traps: invariant List with equivalent simplified inner type!
assert check_subtype("List[bool | int]", "List[int]") is True
assert check_subtype("List[int]", "List[bool | int]") is True
assert check_subtype("List[int & float]", "List[int]") is True
assert check_subtype("Sink[float]", "Sink[bool]") is True
assert check_subtype("Sink[bool]", "Sink[float]") is False
assert check_subtype("Map[float, bool]", "Map[int, float]") is True
assert check_subtype("Map[int, float]", "Map[float, bool]") is False

# 2. Union / Intersection algebra & decomposition order!
assert check_subtype("int & str", "Never") is True
assert check_subtype("int & str", "List[float]") is True  # Never <: anything!
assert check_subtype("Seq[int] & Seq[float]", "Seq[int]") is True
assert check_subtype("Seq[bool] & Seq[int]", "Seq[bool]") is True
assert check_subtype("Sink[int] & Sink[str]", "Sink[int | str]") is True
assert check_subtype("Seq[int] | Seq[str]", "Seq[int | str]") is True
assert check_subtype("Seq[int | str]", "Seq[int] | Seq[str]") is False
assert check_subtype("Sink[int | str]", "Sink[int] & Sink[str]") is True
assert check_subtype("List[int] & Seq[float]", "List[int]") is True
assert check_subtype("List[int] & Seq[str]", "Never") is True

# 3. Higher-order functions & intersection of overloaded functions!
assert check_subtype("((int) -> float) -> bool", "((float) -> int) -> int") is True
assert check_subtype("((float) -> int) -> bool", "((int) -> float) -> int") is False
assert check_subtype("((int) -> str) & ((str) -> bool)", "(int | str) -> (str | bool)") is True
assert check_subtype("((int) -> int) & ((int) -> bool)", "(int) -> bool") is True
assert check_subtype("((int) -> str) & ((str) -> int)", "(int) -> str") is True
assert check_subtype("((int) -> str) & ((str) -> int)", "(int | str) -> str") is False

# 4. Top / Never & multi-arg functions
assert check_subtype("Never", "() -> Never") is True
assert check_subtype("(Top) -> Never", "(int) -> str") is True
assert check_subtype("(int) -> int", "(int, int) -> int") is False
""",
        "gold_solution": r"""import re

_TOK_RE = re.compile(r"\s*(->|[|&()\[\],]|[A-Za-z_][A-Za-z0-9_]*)")

def _tokenize(s: str):
    toks = []
    pos = 0
    while pos < len(s):
        if s[pos].isspace():
            pos += 1
            continue
        m = _TOK_RE.match(s, pos)
        if not m:
            raise ValueError(f"Bad char at {s[pos:]}")
        toks.append(m.group(1))
        pos = m.end()
    toks.append("$")
    return toks

class _Parser:
    def __init__(self, toks):
        self.toks = toks
        self.i = 0

    def peek(self):
        return self.toks[self.i]

    def eat(self, val=None):
        t = self.toks[self.i]
        if val is not None and t != val:
            raise ValueError(f"Expected {val}, got {t}")
        self.i += 1
        return t

    def parse_union(self):
        items = [self.parse_inter()]
        while self.peek() == "|":
            self.eat("|")
            items.append(self.parse_inter())
        return ("UNION", tuple(items)) if len(items) > 1 else items[0]

    def parse_inter(self):
        items = [self.parse_fun()]
        while self.peek() == "&":
            self.eat("&")
            items.append(self.parse_fun())
        return ("INTER", tuple(items)) if len(items) > 1 else items[0]

    def parse_fun(self):
        if self.peek() == "(":
            save = self.i
            try:
                self.eat("(")
                params = []
                if self.peek() != ")":
                    params.append(self.parse_union())
                    while self.peek() == ",":
                        self.eat(",")
                        params.append(self.parse_union())
                self.eat(")")
                if self.peek() == "->":
                    self.eat("->")
                    ret = self.parse_fun()
                    return ("FUN", tuple(params), ret)
                if len(params) == 1:
                    return params[0]
            except ValueError:
                pass
            self.i = save
        return self.parse_atom()

    def parse_atom(self):
        t = self.peek()
        if t == "(":
            self.eat("(")
            inner = self.parse_union()
            self.eat(")")
            return inner
        name = self.eat()
        if name in ("Top", "Never", "bool", "int", "float", "str"):
            return ("PRIM", name)
        if name in ("Seq", "Sink", "List"):
            self.eat("[")
            arg = self.parse_union()
            self.eat("]")
            return (name.upper(), arg)
        if name == "Map":
            self.eat("[")
            k = self.parse_union()
            self.eat(",")
            v = self.parse_union()
            self.eat("]")
            return ("MAP", k, v)
        raise ValueError(f"Unknown type: {name}")

_PRIM_SUPERS = {
    "bool": {"bool", "int", "float"},
    "int": {"int", "float"},
    "float": {"float"},
    "str": {"str"},
}

def _flatten_union(t):
    if t[0] == "UNION":
        out = []
        for x in t[1]:
            out.extend(_flatten_union(x))
        return out
    return [t]

def _flatten_inter(t):
    if t[0] == "INTER":
        out = []
        for x in t[1]:
            out.extend(_flatten_inter(x))
        return out
    return [t]

def _mk_union(items):
    flat = []
    for x in items:
        for y in _flatten_union(x):
            if y == ("PRIM", "Top"):
                return ("PRIM", "Top")
            if y != ("PRIM", "Never"):
                flat.append(y)
    if not flat:
        return ("PRIM", "Never")
    return flat[0] if len(flat) == 1 else ("UNION", tuple(flat))

def _mk_inter(items):
    flat = []
    for x in items:
        for y in _flatten_inter(x):
            if y == ("PRIM", "Never"):
                return ("PRIM", "Never")
            if y != ("PRIM", "Top"):
                flat.append(y)
    if not flat:
        return ("PRIM", "Top")
    return flat[0] if len(flat) == 1 else ("INTER", tuple(flat))

def _to_dnf(t):
    # Convert to Disjunctive Normal Form: list of conjunctions of atomic terms.
    k = t[0]
    if k == "UNION":
        out = []
        for x in t[1]:
            out.extend(_to_dnf(x))
        return out
    if k == "INTER":
        clauses = [[]]
        for x in t[1]:
            sub = _to_dnf(x)
            nxt = []
            for c in clauses:
                for sc in sub:
                    nxt.append(c + sc)
            clauses = nxt
        return clauses
    return [[t]]

def _is_empty_conj(atoms: list) -> bool:
    # Check if a conjunction of atomic types is uninhabited (equivalent to Never).
    if any(a == ("PRIM", "Never") for a in atoms):
        return True
    atoms = [a for a in atoms if a != ("PRIM", "Top")]
    if not atoms:
        return False
    # Categorize kinds: PRIM, SEQ_LIST (List/Seq compatible!), SINK, MAP, FUN(arity)
    kinds = set()
    prims = []
    lists = []
    seqs = []
    for a in atoms:
        k = a[0]
        if k == "PRIM":
            kinds.add("PRIM")
            prims.append(a[1])
        elif k == "LIST":
            kinds.add("SEQLIST")
            lists.append(a[1])
        elif k == "SEQ":
            kinds.add("SEQLIST")
            seqs.append(a[1])
        elif k == "SINK":
            kinds.add("SINK")
        elif k == "MAP":
            kinds.add("MAP")
        elif k == "FUN":
            kinds.add(("FUN", len(a[1])))
    if len(kinds) > 1:
        return True
    if prims:
        # Must share at least one common primitive subtype!
        common = set(_PRIM_SUPERS.keys())
        for p in prims:
            common &= {c for c, sups in _PRIM_SUPERS.items() if p in sups}
        if not common:
            return True
    if lists:
        # All List[T_i] must have equivalent T_i (non-empty? Wait: List[int] & List[str] -> empty! And List[A] & Seq[B] requires A <: B!)
        for i in range(len(lists)):
            for j in range(i + 1, len(lists)):
                if not (_sub(lists[i], lists[j]) and _sub(lists[j], lists[i])):
                    return True
        for l_arg in lists:
            for s_arg in seqs:
                if not _sub(l_arg, s_arg):
                    return True
    return False

def _sub(a, b) -> bool:
    if a == b:
        return True
    if a == ("PRIM", "Never") or b == ("PRIM", "Top"):
        return True
    # 1. Split LHS union first!
    if a[0] == "UNION":
        return all(_sub(x, b) for x in a[1])
    # 2. Split RHS intersection!
    if b[0] == "INTER":
        return all(_sub(a, y) for y in b[1])
    # 3. Expand LHS intersection into DNF!
    if a[0] == "INTER":
        dnf = _to_dnf(a)
        if len(dnf) > 1:
            return all(_sub(_mk_inter(cl), b) for cl in dnf)
        atoms = [x for x in dnf[0] if x != ("PRIM", "Top")]
        if _is_empty_conj(atoms):
            return True
        if not atoms:
            return _sub(("PRIM", "Top"), b)
        if len(atoms) == 1:
            return _sub(atoms[0], b)
        # If RHS is UNION, check if conjunction is subtype of union via atomic/constructor rules
        if b[0] == "UNION":
            # Special case: if atoms are all primitives, intersect to narrowest primitive!
            if all(x[0] == "PRIM" for x in atoms):
                # Narrowest primitive in bool <: int <: float
                order = ["bool", "int", "float", "str"]
                narrow = min(atoms, key=lambda x: order.index(x[1]))
                return _sub(narrow, b)
            return any(_sub(a, y) for y in b[1])
        # RHS is a single atomic type:
        bk = b[0]
        if bk == "PRIM":
            if b[1] == "Never":
                return False  # already checked _is_empty_conj
            return any(_sub(x, b) for x in atoms)
        if bk == "SEQ":
            # Intersect all Seq/List element types!
            elem_args = [x[1] for x in atoms if x[0] in ("SEQ", "LIST")]
            return bool(elem_args) and _sub(_mk_inter(elem_args), b[1])
        if bk == "LIST":
            return any(x[0] == "LIST" and _sub(x[1], b[1]) and _sub(b[1], x[1]) for x in atoms)
        if bk == "SINK":
            sink_args = [x[1] for x in atoms if x[0] == "SINK"]
            return bool(sink_args) and _sub(b[1], _mk_union(sink_args))
        if bk == "MAP":
            maps = [x for x in atoms if x[0] == "MAP"]
            if not maps:
                return False
            k_union = _mk_union([m[1] for m in maps])
            v_inter = _mk_inter([m[2] for m in maps])
            return _sub(b[1], k_union) and _sub(v_inter, b[2])
        if bk == "FUN":
            funs = [x for x in atoms if x[0] == "FUN" and len(x[1]) == len(b[1])]
            if not funs:
                return False
            # Decompose each parameter of b into union branches; for every branch combination,
            # the subset of funs accepting those params must have intersection of returns <: b[2]!
            param_branches = [_flatten_union(p) for p in b[1]]
            def check_combo(idx, chosen):
                if idx == len(param_branches):
                    # Any arg == Never makes call unreachable -> trivially satisfied
                    if any(c == ("PRIM", "Never") for c in chosen):
                        return True
                    applicable_rets = [
                        f[2] for f in funs
                        if all(_sub(c, fp) for c, fp in zip(chosen, f[1]))
                    ]
                    if not applicable_rets:
                        return False
                    return _sub(_mk_inter(applicable_rets), b[2])
                for br in param_branches[idx]:
                    if not check_combo(idx + 1, chosen + [br]):
                        return False
                return True
            return check_combo(0, [])
        return False

    # 4. Now a is a single atom; if b is UNION, check any branch!
    if b[0] == "UNION":
        return any(_sub(a, y) for y in b[1])

    # 5. Both a and b are single atoms
    ak, bk = a[0], b[0]
    if ak == "PRIM" and bk == "PRIM":
        if a[1] in _PRIM_SUPERS and b[1] in _PRIM_SUPERS[a[1]]:
            return True
        return False
    if ak == "SEQ" and bk == "SEQ":
        return _sub(a[1], b[1])
    if ak == "LIST" and bk == "SEQ":
        return _sub(a[1], b[1])
    if ak == "LIST" and bk == "LIST":
        return _sub(a[1], b[1]) and _sub(b[1], a[1])
    if ak == "SINK" and bk == "SINK":
        return _sub(b[1], a[1])
    if ak == "MAP" and bk == "MAP":
        return _sub(b[1], a[1]) and _sub(a[2], b[2])
    if ak == "FUN" and bk == "FUN":
        if len(a[1]) != len(b[1]):
            return False
        return all(_sub(bp, ap) for ap, bp in zip(a[1], b[1])) and _sub(a[2], b[2])
    return False

def check_subtype(sub: str, sup: str) -> bool:
    p1 = _Parser(_tokenize(sub))
    t1 = p1.parse_union()
    if p1.peek() != "$":
        raise ValueError("Trailing tokens in sub")
    p2 = _Parser(_tokenize(sup))
    t2 = p2.parse_union()
    if p2.peek() != "$":
        raise ValueError("Trailing tokens in sup")
    return _sub(t1, t2)
""",
    })

    # 12. Operational Transformation (OT) Collaborative Text Sync Engine
    tasks.append({
        "task_id": "test_hard_12",
        "split": "test_hard",
        "category": "hard_synth",
        "difficulty": "very_hard",
        "entry_point": "resolve_ot_text",
        "prompt": """Implement `resolve_ot_text(initial_doc: str, incoming_ops: list[dict]) -> str`.

Simulate a centralized Operational Transformation (OT) collaborative text server processing concurrent client edits in arrival order.
Each entry in `incoming_ops` is:
`{"rev": int, "site": int, "op": ("INS", pos, text) | ("DEL", pos, length)}`
where:
- `rev` (`0 <= rev <= current_server_rev`) is the document revision that the client's operation was authored against (revision `0` is `initial_doc`; each committed client edit increments `current_server_rev` by 1!).
- `site`: unique integer site/client ID used for deterministic tie-breaking on concurrent insertions at the exact same position.

Exact OT Transformation Semantics (`transform(client_ops, server_ops, client_site, server_site)`):
Because a single `"DEL"` transformed against a concurrent `"INS"` inside its deleted span MUST preserve the newly inserted text (splitting the `"DEL"` into TWO deletions: before and after the inserted text!), represent every transformed operation internally as an ordered **composite list of atomic ops** `[("INS", pos, text) | ("DEL", pos, length), ...]` applied sequentially!

Exact pairwise atomic inclusion transformation `IT(op_a, op_b, site_a, site_b)` (transforms `op_a` so it can apply AFTER concurrent `op_b`, both authored against the same state):
1. `INS(p1, s1)` vs `INS(p2, s2)`:
   - If `p1 < p2` or (`p1 == p2` and `site_a < site_b`): return `[("INS", p1, s1)]` (smaller `site_id` goes to the LEFT!).
   - Otherwise: return `[("INS", p1 + len(s2), s1)]`.
2. `INS(p1, s1)` vs `DEL(p2, l2)`:
   - If `p1 <= p2`: return `[("INS", p1, s1)]`.
   - If `p1 >= p2 + l2`: return `[("INS", p1 - l2, s1)]`.
   - If `p2 < p1 < p2 + l2`: return `[("INS", p2, s1)]` (insert shifts to start of deleted span; inserted chars survive!).
3. `DEL(p1, l1)` vs `INS(p2, s2)`:
   - If `l1 == 0`: return `[]`.
   - If `p1 + l1 <= p2`: return `[("DEL", p1, l1)]`.
   - If `p1 >= p2`: return `[("DEL", p1 + len(s2), l1)]`.
   - If `p1 < p2 < p1 + l1` (**split case!**): delete `[p1, p2)` and `[p2 + len(s2), p2 + len(s2) + (p1 + l1 - p2))`, keeping `s2` intact! Remember that when executing the two ops sequentially, the first delete `DEL(p1, left_len)` shifts the second delete's start index left by `left_len` -> `[("DEL", p1, p2 - p1), ("DEL", p1 + len(s2), p1 + l1 - p2)]`!
4. `DEL(p1, l1)` vs `DEL(p2, l2)`:
   - Compute overlap of `[p1, p1 + l1)` and `[p2, p2 + l2)`: `ov_l = max(p1, p2)`, `ov_r = min(p1 + l1, p2 + l2)`, `overlap = max(0, ov_r - ov_l)`.
   - Remaining length `rem = l1 - overlap`. If `rem == 0`: return `[]`.
   - New position: `p1` if `p1 <= p2`, else `p2` if `p1 < p2 + l2`, else `p1 - l2`.
   - Return `[("DEL", new_pos, rem)]`.

For composite sequences `A = [a_1, ..., a_m]` vs `B = [b_1, ..., b_k]`, transform every atomic op sequentially across the 2D OT diamond (`(A', B') = transform_seq(A, B)` so that `apply(apply(doc, B), A')` equals the exact concurrent intent!).
Commit each transformed incoming operation onto the server document and history log (`rev = 1, 2, ...`), and return the final document string!""",
        "public_tests": """# Concurrent INS inside concurrent DEL must preserve inserted text!
# Initial: "abcdef". Site 1 inserts "XY" at pos 3 -> "abcXYdef".
# Site 2 (at rev 0) deletes [1, 5) ("bcde") -> must delete "bc" and "de", leaving "aXYf"!
ops = [
    {"rev": 0, "site": 1, "op": ("INS", 3, "XY")},
    {"rev": 0, "site": 2, "op": ("DEL", 1, 4)},
]
assert resolve_ot_text("abcdef", ops) == "aXYf"
""",
        "hidden_tests": """# 1. Symmetric convergence check: opposite arrival order MUST yield the EXACT SAME document!
ops_rev = [
    {"rev": 0, "site": 2, "op": ("DEL", 1, 4)},
    {"rev": 0, "site": 1, "op": ("INS", 3, "XY")},
]
assert resolve_ot_text("abcdef", ops_rev) == "aXYf"

# 2. Same-position concurrent inserts tie-break by smaller site ID on LEFT regardless of arrival order!
tie1 = [
    {"rev": 0, "site": 5, "op": ("INS", 2, "B")},
    {"rev": 0, "site": 2, "op": ("INS", 2, "A")},
]
tie2 = list(reversed(tie1))
assert resolve_ot_text("0123", tie1) == "01AB23"
assert resolve_ot_text("0123", tie2) == "01AB23"

# 3. Overlapping concurrent deletes deduplicate overlap cleanly!
ov_dels = [
    {"rev": 0, "site": 1, "op": ("DEL", 1, 4)},  # deletes "1234"
    {"rev": 0, "site": 2, "op": ("DEL", 3, 4)},  # deletes "3456"
]
assert resolve_ot_text("01234567", ov_dels) == "07"
assert resolve_ot_text("01234567", list(reversed(ov_dels))) == "07"

# 4. Multi-revision 3-replica complex concurrent scenario with TWO inserts inside ONE delete!
# Initial: "0123456789"
# Site 1 @ rev 0: INS(2, "AA")
# Site 2 @ rev 0: INS(6, "BB")
# Site 3 @ rev 0: DEL(1, 7) -> deletes "1234567", MUST preserve both "AA" and "BB" -> "0AABB89"!
# Site 1 @ rev 1 (saw only its own INS(2,"AA") -> "01AA23456789"): INS(4, "!") (right after "AA")
# Final expected: "0AA!BB89"!
multi = [
    {"rev": 0, "site": 1, "op": ("INS", 2, "AA")},
    {"rev": 0, "site": 2, "op": ("INS", 6, "BB")},
    {"rev": 0, "site": 3, "op": ("DEL", 1, 7)},
    {"rev": 1, "site": 1, "op": ("INS", 4, "!")},
]
assert resolve_ot_text("0123456789", multi) == "0AA!BB89"

# 5. Contained delete (DEL inside bigger DEL -> no-op) + insert at exact boundaries of DEL
bops = [
    {"rev": 0, "site": 1, "op": ("DEL", 2, 5)},  # deletes "23456"
    {"rev": 0, "site": 2, "op": ("DEL", 3, 2)},  # subset "34" -> no-op
    {"rev": 0, "site": 3, "op": ("INS", 2, "<")},
    {"rev": 0, "site": 4, "op": ("INS", 7, ">")},
]
assert resolve_ot_text("012345678", bops) == "01<>78"
""",
        "gold_solution": """def _it_atomic(a: tuple, b: tuple, sa: int, sb: int) -> list:
    ka = a[0]
    kb = b[0]
    if ka == "INS" and kb == "INS":
        p1, s1 = a[1], a[2]
        p2, s2 = b[1], b[2]
        if p1 < p2 or (p1 == p2 and sa < sb):
            return [("INS", p1, s1)]
        return [("INS", p1 + len(s2), s1)]
    if ka == "INS" and kb == "DEL":
        p1, s1 = a[1], a[2]
        p2, l2 = b[1], b[2]
        if p1 <= p2:
            return [("INS", p1, s1)]
        if p1 >= p2 + l2:
            return [("INS", p1 - l2, s1)]
        return [("INS", p2, s1)]
    if ka == "DEL" and kb == "INS":
        p1, l1 = a[1], a[2]
        p2, s2 = b[1], b[2]
        if l1 <= 0:
            return []
        if p1 + l1 <= p2:
            return [("DEL", p1, l1)]
        if p1 >= p2:
            return [("DEL", p1 + len(s2), l1)]
        left_len = p2 - p1
        right_len = (p1 + l1) - p2
        return [("DEL", p1, left_len), ("DEL", p1 + len(s2), right_len)]
    # DEL vs DEL
    p1, l1 = a[1], a[2]
    p2, l2 = b[1], b[2]
    if l1 <= 0:
        return []
    ov_l = max(p1, p2)
    ov_r = min(p1 + l1, p2 + l2)
    overlap = max(0, ov_r - ov_l)
    rem = l1 - overlap
    if rem <= 0:
        return []
    if p1 <= p2:
        np = p1
    elif p1 < p2 + l2:
        np = p2
    else:
        np = p1 - l2
    return [("DEL", np, rem)]

def _transform_pair(seq_a: list, seq_b: list, sa: int, sb: int):
    # Returns (seq_a_prime, seq_b_prime) across the 2D OT diamond
    cur_b = list(seq_b)
    out_a = []
    for a_op in seq_a:
        cur_a = [a_op]
        next_b = []
        for b_op in cur_b:
            # Transform cur_a (list) against [b_op], and [b_op] against cur_a!
            # Since cur_a may split into 2 ops, iterate sequentially:
            b_list = [b_op]
            new_cur_a = []
            for a1 in cur_a:
                # Transform a1 against all of b_list, and b_list against a1
                a_after = [a1]
                new_b_list = []
                for b1 in b_list:
                    a_next = []
                    b_cur = [b1]
                    for ax in a_after:
                        # Single atomic diamond (ax, bx)
                        b_after_ax = []
                        ax_cur = [ax]
                        for bx in b_cur:
                            # transform ax_cur vs bx AND bx vs ax_cur
                            new_ax_cur = []
                            bx_cur = [bx]
                            for a_atom in ax_cur:
                                new_bx_cur = []
                                a_tmp = [a_atom]
                                for b_atom in bx_cur:
                                    # Atomic pair (a_atom vs b_atom)
                                    # Note: a_tmp may have >1 if earlier b_atom split it
                                    next_a_tmp = []
                                    b_sub = [b_atom]
                                    for aa in a_tmp:
                                        na_sub = []
                                        next_b_sub = []
                                        for bb in b_sub:
                                            t_a = _it_atomic(aa, bb, sa, sb)
                                            t_b = _it_atomic(bb, aa, sb, sa)
                                            na_sub.extend(t_a)
                                            next_b_sub.extend(t_b)
                                        next_a_tmp.extend(na_sub)
                                        b_sub = next_b_sub
                                    a_tmp = next_a_tmp
                                    new_bx_cur.extend(b_sub)
                                new_ax_cur.extend(a_tmp)
                                bx_cur = new_bx_cur
                            ax_cur = new_ax_cur
                            b_after_ax.extend(bx_cur)
                        a_next.extend(ax_cur)
                        b_cur = b_after_ax
                    a_after = a_next
                    new_b_list.extend(b_cur)
                new_cur_a.extend(a_after)
                b_list = new_b_list
            cur_a = new_cur_a
            next_b.extend(b_list)
        out_a.extend(cur_a)
        cur_b = next_b
    return out_a, cur_b

def _apply_seq(doc: str, seq: list) -> str:
    for op in seq:
        if op[0] == "INS":
            _, pos, text = op
            doc = doc[:pos] + text + doc[pos:]
        else:
            _, pos, length = op
            doc = doc[:pos] + doc[pos + length:]
    return doc

def resolve_ot_text(initial_doc: str, incoming_ops: list) -> str:
    doc = initial_doc
    history = []  # list of (site, composite_ops)
    for item in incoming_ops:
        rev = item["rev"]
        site = item["site"]
        cur_seq = [item["op"]]
        for srv_site, srv_seq in history[rev:]:
            cur_seq, _ = _transform_pair(cur_seq, srv_seq, site, srv_site)
        doc = _apply_seq(doc, cur_seq)
        history.append((site, cur_seq))
    return doc
""",
    })

    # 13. Exact Regular Expression Equivalence via Brzozowski Derivatives + Bisimulation
    tasks.append({
        "task_id": "test_hard_13",
        "split": "test_hard",
        "category": "hard_synth",
        "difficulty": "very_hard",
        "entry_point": "regex_equivalent",
        "prompt": """Implement `regex_equivalent(r1: str, r2: str) -> bool` WITHOUT using Python's `re` module.

Decide whether two regular expressions `r1` and `r2` denote the **EXACT SAME formal language** over the lowercase ASCII alphabet `{'a', ..., 'z'}`!

Syntax (precedence: postfix `*`, `+`, `?` > concatenation > alternation `|`):
- Lowercase letters `'a'..'z'`: literal character.
- `.`: wildcard matching ANY single letter in `'a'..'z'`.
- `@`: epsilon `ε` (matches only the empty string `""`).
- `#`: empty language `∅` (matches NO strings at all, not even `""`! Note: `#* == @`, `a# == #`, `#|a == a`).
- `(...)`: grouping.
- `|`: alternation (empty branch like `a|` or `(|a)` means `@`).
- `*` (0+), `+` (1+), `?` (0 or 1).
- Empty pattern `""` denotes `@` (`ε`).

Must decide equivalence EXACTLY for arbitrary expressions including Kleene-star identities (e.g., `(a|b)* == (a*b*)*`, `a(ba)* == (ab)*a`, `(a*)* == a*`, `a+ == aa*`, `. == a|b|...|z`, `a# == #`) using exact automata minimization or Brzozowski derivative bisimulation!""",
        "public_tests": """assert regex_equivalent("(a|b)*", "(a*b*)*") is True
assert regex_equivalent("a(ba)*", "(ab)*a") is True
assert regex_equivalent("a*b*", "(ab)*") is False
assert regex_equivalent("#*", "@") is True
assert regex_equivalent("a#b|c+", "cc*") is True
""",
        "hidden_tests": """# 1. Deep Kleene algebra & Arden's lemma identities!
assert regex_equivalent("(a|b)*", "(b*a*)*") is True
assert regex_equivalent("(a|b)*", "a*(ba*)*") is True
assert regex_equivalent("((a?)*)+", "a*") is True
assert regex_equivalent("(a|@)*", "a*") is True
assert regex_equivalent("a(b|c)*|a", "a(b|c)*") is True
assert regex_equivalent("(a|b)(a|b)*", "(a|b)+") is True
assert regex_equivalent("a*a*", "a*") is True
assert regex_equivalent("(aa|aaa)*", "@|aa(a*)") is True   # Frobenius coin: {0, 2, 3, 4, 5, ...}!
assert regex_equivalent("(aa|aaa)*", "a*") is False        # misses single "a"!

# 2. Wildcard '.' over a..z vs explicit 26-letter union!
alpha = "|".join(chr(ord("a") + i) for i in range(26))
assert regex_equivalent(".", f"({alpha})") is True
assert regex_equivalent(".*a.*", f"({alpha})*a({alpha})*") is True
assert regex_equivalent(".+", f"({alpha})({alpha})*") is True
assert regex_equivalent("a.", "a(a|b)") is False

# 3. Empty language '#' and empty string '@' edge cases
assert regex_equivalent("", "@") is True
assert regex_equivalent("a|", "a?") is True
assert regex_equivalent("#+", "#") is True
assert regex_equivalent("#?", "@") is True
assert regex_equivalent("(a|b)#(c|d)*", "#") is True
assert regex_equivalent("a*b", "a+b") is False
assert regex_equivalent("(ab|a)*", "(a(b?))*") is True
""",
        "gold_solution": """from collections import deque

_EMPTY = ("EMPTY",)
_EPS = ("EPS",)
_DOT = ("DOT",)
_ALPHA = tuple(chr(ord("a") + i) for i in range(26))

def _mk_alt(items):
    flat = set()
    for x in items:
        if x == _EMPTY:
            continue
        if x[0] == "ALT":
            flat.update(x[1])
        else:
            flat.add(x)
    if not flat:
        return _EMPTY
    if len(flat) == 1:
        return next(iter(flat))
    # If all 26 letters are present alongside/instead of DOT, collapse to DOT
    if _DOT in flat:
        flat = {x for x in flat if x[0] != "LIT"}
    elif all(("LIT", c) in flat for c in _ALPHA):
        flat = {x for x in flat if x[0] != "LIT"}
        flat.add(_DOT)
    if len(flat) == 1:
        return next(iter(flat))
    return ("ALT", tuple(sorted(flat, key=repr)))

def _mk_cat(a, b):
    if a == _EMPTY or b == _EMPTY:
        return _EMPTY
    if a == _EPS:
        return b
    if b == _EPS:
        return a
    # Right-associate concat for canonicalization
    if a[0] == "CAT":
        return _mk_cat(a[1], _mk_cat(a[2], b))
    return ("CAT", a, b)

def _mk_star(a):
    if a == _EMPTY or a == _EPS:
        return _EPS
    if a[0] == "STAR":
        return a
    return ("STAR", a)

def _parse_regex(s: str):
    pos = [0]
    n = len(s)

    def parse_alt():
        branches = [parse_cat()]
        while pos[0] < n and s[pos[0]] == "|":
            pos[0] += 1
            branches.append(parse_cat())
        return _mk_alt(branches)

    def parse_cat():
        items = []
        while pos[0] < n and s[pos[0]] not in "|)":
            items.append(parse_quant())
        res = _EPS
        for it in reversed(items):
            res = _mk_cat(it, res)
        return res

    def parse_quant():
        node = parse_atom()
        while pos[0] < n and s[pos[0]] in "*+?":
            q = s[pos[0]]
            pos[0] += 1
            if q == "*":
                node = _mk_star(node)
            elif q == "+":
                node = _mk_cat(node, _mk_star(node))
            else:
                node = _mk_alt([_EPS, node])
        return node

    def parse_atom():
        ch = s[pos[0]]
        if ch == "(":
            pos[0] += 1
            inner = parse_alt()
            if pos[0] >= n or s[pos[0]] != ")":
                raise ValueError("Unclosed '('")
            pos[0] += 1
            return inner
        pos[0] += 1
        if ch == "@":
            return _EPS
        if ch == "#":
            return _EMPTY
        if ch == ".":
            return _DOT
        return ("LIT", ch)

    res = parse_alt()
    if pos[0] != n:
        raise ValueError("Trailing chars")
    return res

def _nullable(node) -> bool:
    k = node[0]
    if k == "EPS" or k == "STAR":
        return True
    if k in ("EMPTY", "LIT", "DOT"):
        return False
    if k == "ALT":
        return any(_nullable(x) for x in node[1])
    if k == "CAT":
        return _nullable(node[1]) and _nullable(node[2])
    return False

def _deriv(node, ch: str, memo: dict):
    key = (node, ch)
    if key in memo:
        return memo[key]
    k = node[0]
    if k in ("EMPTY", "EPS"):
        res = _EMPTY
    elif k == "DOT":
        res = _EPS
    elif k == "LIT":
        res = _EPS if node[1] == ch else _EMPTY
    elif k == "ALT":
        res = _mk_alt([_deriv(x, ch, memo) for x in node[1]])
    elif k == "CAT":
        a, b = node[1], node[2]
        da_b = _mk_cat(_deriv(a, ch, memo), b)
        res = _mk_alt([da_b, _deriv(b, ch, memo)]) if _nullable(a) else da_b
    elif k == "STAR":
        res = _mk_cat(_deriv(node[1], ch, memo), node)
    else:
        res = _EMPTY
    memo[key] = res
    return res

def _used_chars(node) -> set:
    k = node[0]
    if k == "LIT":
        return {node[1]}
    if k == "ALT":
        s = set()
        for x in node[1]:
            s |= _used_chars(x)
        return s
    if k == "CAT":
        return _used_chars(node[1]) | _used_chars(node[2])
    if k == "STAR":
        return _used_chars(node[1])
    return set()

def regex_equivalent(r1: str, r2: str) -> bool:
    e1 = _parse_regex(r1)
    e2 = _parse_regex(r2)
    # Test all explicit characters plus one representative 'other' character not in used_chars!
    used = _used_chars(e1) | _used_chars(e2)
    test_chars = list(sorted(used))
    for c in _ALPHA:
        if c not in used:
            test_chars.append(c)
            break

    memo = {}
    q = deque([(e1, e2)])
    seen = {(e1, e2)}
    while q:
        a, b = q.popleft()
        if _nullable(a) != _nullable(b):
            return False
        for ch in test_chars:
            na = _deriv(a, ch, memo)
            nb = _deriv(b, ch, memo)
            if (na, nb) not in seen:
                seen.add((na, nb))
                q.append((na, nb))
    return True
""",
    })

    # 14. Exact CFG Parse-Tree Counter with ε-Rules, Unit Cycles & Infinite Ambiguity Detection
    tasks.append({
        "task_id": "test_hard_14",
        "split": "test_hard",
        "category": "hard_synth",
        "difficulty": "very_hard",
        "entry_point": "count_cfg_parses",
        "prompt": """Implement `count_cfg_parses(rules: list[tuple[str, tuple[str, ...]]], start: str, tokens: list[str]) -> int`.

Given an arbitrary Context-Free Grammar (CFG) where:
- `rules`: list of productions `(lhs, rhs)` where `lhs` is a nonterminal string (all LHS symbols are nonterminals; any symbol in `rhs` not appearing as any `lhs` is a terminal; `rhs == ()` is an epsilon `ε` production!). Duplicate identical rules in `rules` count as distinct rules if listed twice (treat rules by index).
- `start`: start nonterminal.
- `tokens`: list of terminal strings to parse (may be empty `[]`).

Count the **EXACT number of distinct derivation trees** rooted at `start` whose leaf yield equals `tokens`:
- If `tokens` is NOT in the language, return `0`.
- If `tokens` has **INFINITELY MANY** distinct derivation trees (for example, a unit cycle `A -> B -> A` or nullable left/right recursion `A -> A E` with `E =>* ε` that actually participates in at least one valid derivation of `tokens`!), return **`-1`**!
- Otherwise return the exact count modulo `1_000_000_007`.

Guarantees: `len(tokens) <= 20`, `len(rules) <= 40`, each `len(rhs) <= 3`.""",
        "public_tests": """# Classic ambiguous arithmetic grammar: E -> E + E | n (Catalan numbers!)
rules = [("E", ("E", "+", "E")), ("E", ("n",))]
assert count_cfg_parses(rules, "E", ["n", "+", "n", "+", "n", "+", "n"]) == 5  # C_3 = 5!

# Cycle A -> A used in derivation -> infinitely many trees -> -1!
rules_inf = [("S", ("A",)), ("A", ("A",)), ("A", ("a",))]
assert count_cfg_parses(rules_inf, "S", ["a"]) == -1
assert count_cfg_parses(rules_inf, "S", ["b"]) == 0
""",
        "hidden_tests": """# 1. Unused infinite cycle MUST NOT poison valid finite derivations!
# S -> a | B; B -> B | b -> "a" has exactly 1 tree, "b" has -1!
rules1 = [("S", ("a",)), ("S", ("B",)), ("B", ("B",)), ("B", ("b",))]
assert count_cfg_parses(rules1, "S", ["a"]) == 1
assert count_cfg_parses(rules1, "S", ["b"]) == -1

# 2. Nullable hidden left recursion: S -> S E | a; E -> () -> "a" has infinitely many trees via S -> S E -> a ε!
rules2 = [("S", ("S", "E")), ("S", ("a",)), ("E", ())]
assert count_cfg_parses(rules2, "S", ["a"]) == -1

# 3. Finite ambiguity with ε-productions AND ternary rules!
# S -> A B; A -> a | (); B -> a | () -> "a" has 2 trees: (A=a, B=ε) and (A=ε, B=a); "" has 1 tree; "aa" has 1 tree!
rules3 = [("S", ("A", "B")), ("A", ("a",)), ("A", ()), ("B", ("a",)), ("B", ())]
assert count_cfg_parses(rules3, "S", []) == 1
assert count_cfg_parses(rules3, "S", ["a"]) == 2
assert count_cfg_parses(rules3, "S", ["a", "a"]) == 1
assert count_cfg_parses(rules3, "S", ["a", "a", "a"]) == 0

# 4. Left-recursive unambiguous grammar (must NOT falsely flag as infinite!)
# E -> E + T | T; T -> n  -> every valid expression has EXACTLY 1 parse tree!
rules4 = [("E", ("E", "+", "T")), ("E", ("T",)), ("T", ("n",))]
assert count_cfg_parses(rules4, "E", ["n", "+", "n", "+", "n", "+", "n"]) == 1

# 5. Nullable empty-string cycle: S -> A; A -> B C; B -> (); C -> A | () -> "" has infinitely many trees (-1)!
rules5 = [("S", ("A",)), ("A", ("B", "C")), ("B", ()), ("C", ("A",)), ("C", ())]
assert count_cfg_parses(rules5, "S", []) == -1

# 6. Ternary ambiguous grammar with balanced parens + ε: S -> ( S ) S | () -> Catalan numbers!
# "()()()" -> C_3 = 5; "(()())()" -> wait: S -> (S)S is UNAMBIGUOUS (every Dyck word has 1 tree!)
# Make ambiguous Dyck: S -> S S | ( S ) | () -> infinite because S -> S S with S =>* ε!
# Finite ambiguous without ε-cycle: S -> S S | ( S ) | ( )
rules6 = [("S", ("S", "S")), ("S", ("(", "S", ")")), ("S", ("(", ")"))]
# "()()()" has 2 trees: (()())()? No: ((())()) -> (()(())) vs ((()())()) -> for 3 pairs "()()()", binary trees on 3 leaves = C_2 = 2!
assert count_cfg_parses(rules6, "S", ["(", ")", "(", ")", "(", ")"]) == 2
""",
        "gold_solution": """MOD = 10**9 + 7

def count_cfg_parses(rules: list, start: str, tokens: list) -> int:
    # Binarize rules of length 3 into fresh helper nonterminals so every rule has len(rhs) in {0, 1, 2}!
    # Note: binarization preserves exact parse-tree multiplicity 1-to-1!
    nonterms = {lhs for lhs, _ in rules}
    nonterms.add(start)
    bin_rules = []  # (lhs, rhs_tuple)
    helper_id = 0
    for lhs, rhs in rules:
        if len(rhs) <= 2:
            bin_rules.append((lhs, tuple(rhs)))
        else:
            cur_lhs = lhs
            for idx in range(len(rhs) - 2):
                nxt = f"__H{helper_id}__"
                helper_id += 1
                nonterms.add(nxt)
                bin_rules.append((cur_lhs, (rhs[idx], nxt)))
                cur_lhs = nxt
            bin_rules.append((cur_lhs, (rhs[-2], rhs[-1])))

    n = len(tokens)
    nts = sorted(nonterms)
    nt_rules = {nt: [] for nt in nts}
    for lhs, rhs in bin_rules:
        nt_rules[lhs].append(rhs)

    # DP over spans (i, j) ordered by length L = j - i from 0 to n.
    # For a fixed span (i, j), nonterminals can depend on each other WITHIN the SAME span (i, j)
    # via unit rules A -> B, or binary rules A -> B C where one of B, C spans empty (0-length)!
    # A nonterminal (A, i, j) has finite count iff its same-span dependency graph has NO cycle
    # reaching any derivable node!
    # Value stored in dp[(A, i, j)]: None (0), int > 0 (mod MOD), or -1 (infinite).
    dp = {}

    for length in range(0, n + 1):
        for i in range(0, n - length + 1):
            j = i + length
            # Step 1: Compute strictly-smaller-span base contributions for each A on (i, j)
            # base_cnt[A]: 0, >0, or -1 (infinite)
            base_cnt = {A: 0 for A in nts}
            # Same-span linear edges: A gets factor * dp[(B, i, j)]
            # edge_weight[(A, B)] = total positive factor (or -1 if factor itself is infinite)
            same_edges = {A: {} for A in nts}

            def add_val(cur, delta):
                if cur == -1 or delta == -1:
                    return -1
                return (cur + delta) % MOD if (cur + delta) > 0 else 0

            def mul_val(a, b):
                if a == 0 or b == 0:
                    return 0
                if a == -1 or b == -1:
                    return -1
                return (a * b) % MOD

            for A in nts:
                for rhs in nt_rules[A]:
                    rlen = len(rhs)
                    if rlen == 0:
                        if length == 0:
                            base_cnt[A] = -1 if base_cnt[A] == -1 else (base_cnt[A] + 1)
                    elif rlen == 1:
                        X = rhs[0]
                        if X in nonterms:
                            same_edges[A][X] = (same_edges[A].get(X, 0) + 1) if same_edges[A].get(X, 0) != -1 else -1
                        else:
                            if length == 1 and tokens[i] == X:
                                base_cnt[A] = -1 if base_cnt[A] == -1 else (base_cnt[A] + 1)
                    else:  # rlen == 2
                        X, Y = rhs
                        for k in range(i, j + 1):
                            left_same = (k == j and X in nonterms)
                            right_same = (k == i and Y in nonterms)
                            if left_same and right_same:
                                # length == 0 and A -> X Y where BOTH X, Y are on (i, i)!
                                # Handled cleanly in Step 2 via fixpoint reachability + cycle check!
                                continue
                            if left_same:
                                # X spans (i, j), Y spans (j, j)
                                yv = (dp.get((Y, j, j), 0) if Y in nonterms else 0)
                                if yv != 0:
                                    old = same_edges[A].get(X, 0)
                                    same_edges[A][X] = -1 if (old == -1 or yv == -1) else (old + yv)
                            elif right_same:
                                # X spans (i, i), Y spans (i, j)
                                xv = (dp.get((X, i, i), 0) if X in nonterms else 0)
                                if xv != 0:
                                    old = same_edges[A].get(Y, 0)
                                    same_edges[A][Y] = -1 if (old == -1 or xv == -1) else (old + xv)
                            else:
                                # Strictly smaller spans!
                                if X in nonterms:
                                    xv = dp.get((X, i, k), 0)
                                else:
                                    xv = 1 if (k - i == 1 and tokens[i] == X) else 0
                                if xv == 0:
                                    continue
                                if Y in nonterms:
                                    yv = dp.get((Y, k, j), 0)
                                else:
                                    yv = 1 if (j - k == 1 and tokens[k] == Y) else 0
                                if yv == 0:
                                    continue
                                prod = mul_val(xv, yv)
                                if base_cnt[A] == -1 or prod == -1:
                                    base_cnt[A] = -1
                                else:
                                    base_cnt[A] = (base_cnt[A] + prod) % MOD
                                    if base_cnt[A] == 0:
                                        # Keep nonzero marker? Wait: exact 0 mod MOD is astronomical; track derivable bool separately!
                                        pass

            # Track exact derivability (handles both length==0 binary self-deps and mod-MOD==0!)
            derivable = {A: (base_cnt[A] != 0) for A in nts}
            changed = True
            while changed:
                changed = False
                for A in nts:
                    if derivable[A]:
                        continue
                    for B in same_edges[A]:
                        if derivable[B]:
                            derivable[A] = True
                            changed = True
                            break
                    if derivable[A] or length > 0:
                        continue
                    # length == 0 binary rules A -> X Y where X, Y both derivable on (i, i)
                    for rhs in nt_rules[A]:
                        if len(rhs) == 2 and rhs[0] in nonterms and rhs[1] in nonterms:
                            if derivable[rhs[0]] and derivable[rhs[1]]:
                                derivable[A] = True
                                changed = True
                                break

            # Build full active dependency graph among derivable nonterminals on this span (i, j)
            # For length == 0, A -> X Y (both derivable) creates edges A -> X and A -> Y!
            active = {A for A in nts if derivable[A]}
            adj = {A: set() for A in active}
            for A in active:
                for B in same_edges[A]:
                    if B in active:
                        adj[A].add(B)
                if length == 0:
                    for rhs in nt_rules[A]:
                        if len(rhs) == 2 and rhs[0] in active and rhs[1] in active:
                            adj[A].add(rhs[0])
                            adj[A].add(rhs[1])

            # Tarjan SCC on active graph: any SCC with a self-loop or size >= 2 is a cycle -> INFINITE (-1)!
            idx_c = [0]
            ind = {}
            low = {}
            stk = []
            on_s = set()
            sccs = []
            comp_of = {}

            def tarjan(u):
                ind[u] = low[u] = idx_c[0]
                idx_c[0] += 1
                stk.append(u)
                on_s.add(u)
                for v in adj[u]:
                    if v not in ind:
                        tarjan(v)
                        low[u] = min(low[u], low[v])
                    elif v in on_s:
                        low[u] = min(low[u], ind[v])
                if low[u] == ind[u]:
                    cid = len(sccs)
                    comp = []
                    while True:
                        w = stk.pop()
                        on_s.remove(w)
                        comp_of[w] = cid
                        comp.append(w)
                        if w == u:
                            break
                    sccs.append(comp)

            for A in active:
                if A not in ind:
                    tarjan(A)

            # Evaluate SCCs in reverse topological order (dependencies v before dependents u)
            span_val = {A: 0 for A in nts}
            for comp in sccs:
                has_cycle = len(comp) > 1 or (comp[0] in adj[comp[0]])
                if has_cycle:
                    for u in comp:
                        span_val[u] = -1
                    continue
                u = comp[0]
                total = base_cnt[u]
                if total != -1:
                    for B, w in same_edges[u].items():
                        if B not in active:
                            continue
                        bv = span_val[B]
                        if bv == -1 or w == -1:
                            total = -1
                            break
                        total = (total + w * bv) % MOD
                if total != -1 and length == 0:
                    for rhs in nt_rules[u]:
                        if len(rhs) == 2 and rhs[0] in active and rhs[1] in active:
                            xv, yv = span_val[rhs[0]], span_val[rhs[1]]
                            if xv == -1 or yv == -1:
                                total = -1
                                break
                            total = (total + xv * yv) % MOD
                span_val[u] = total

            for A in active:
                dp[(A, i, j)] = span_val[A]

    return dp.get((start, 0, n), 0)
""",
    })

    # 15. Coupled Fixpoint Mini-IR Compiler Optimizer (ConstFold + CopyProp + CSE + Side-Effect-Safe DCE)
    tasks.append({
        "task_id": "test_hard_15",
        "split": "test_hard",
        "category": "hard_synth",
        "difficulty": "very_hard",
        "entry_point": "optimize_mini_ir",
        "prompt": """Implement `optimize_mini_ir(program: list[tuple], live_out: set[str]) -> list[tuple]`.

Optimize a straight-line 3-address Intermediate Representation (IR) program to a **coupled fixpoint**!
Each instruction in `program` is a tuple:
- `("MOV", dst, src)`: assigns `dst = src` (where `src` is a variable `str` or integer literal `int`).
- `("ADD" | "SUB" | "MUL" | "DIV", dst, a, b)`: assigns `dst = a op b` (`a`, `b` are `str` var or `int` literal). `DIV` is integer division truncating toward zero (`int(a / b)` in Python, NOT floor `//`! e.g. `-7 / 2 == -3`) and raises a trap if `b == 0`!

Apply the following optimization rules iteratively until **NO further change** occurs (fixpoint):
1. **Copy & Constant Propagation**:
   - Track current known value of every variable as you scan top-to-bottom:
     - After `("MOV", x, c)` (int `c`): `x` maps to constant `c`.
     - After `("MOV", x, y)` (var `y`, `x != y`): `x` is an alias of `y` (resolve chains transitively; invalidate any alias pointing to `z` whenever `z` is reassigned!).
     - Replace variable operands in subsequent instructions with their propagated constant or canonical source variable!
2. **Constant Folding & Algebraic Simplification**:
   - Constant folding: if both `a` and `b` are ints, fold to `("MOV", dst, result)` EXCEPT `("DIV", dst, a, 0)` MUST NOT be folded (keep as-is so runtime trap is preserved!).
   - Algebraic identities (for variable `x`):
     - `ADD x, 0` or `ADD 0, x` -> `("MOV", dst, x)`
     - `SUB x, 0` -> `("MOV", dst, x)`
     - `SUB x, x` -> `("MOV", dst, 0)`
     - `MUL x, 1` or `MUL 1, x` -> `("MOV", dst, x)`
     - `MUL x, 0` or `MUL 0, x` -> `("MOV", dst, 0)`
     - `DIV x, 1` -> `("MOV", dst, x)`
   - Self-move elimination: drop `("MOV", x, x)` immediately.
3. **Local Common Subexpression Elimination (CSE)**:
   - Scanning top-to-bottom, maintain available expressions `(op, norm_a, norm_b) -> defining_var` (for `ADD` and `MUL`, normalize operand pair symmetrically so `(a, b)` and `(b, a)` produce the SAME key!).
   - Whenever an instruction computes an already-available expression `(op, norm_a, norm_b)` mapped to `prev_var`, rewrite it to `("MOV", dst, prev_var)`!
   - **CRITICAL invalidation**: Whenever variable `v` is overwritten (`dst == v`), invalidate ALL available expressions that either USE `v` as an operand OR whose `defining_var == v`!
4. **Side-Effect-Safe Backward Dead-Code Elimination (DCE)**:
   - Compute backward liveness starting from `live = set(live_out)`:
     - An instruction is **side-effecting** iff `op == "DIV"` AND its divisor `b` is NOT a nonzero integer literal (i.e., `b == 0` or `b` is a variable that could be zero at runtime!).
     - Keep an instruction iff `dst in live` OR it is side-effecting.
     - For kept instructions: remove `dst` from `live`, then add any variable operands (`src`, or `a`, `b`) to `live`.
   - Repeat steps 1–4 until the entire instruction list reaches a fixed point!

Return the final optimized `list[tuple]`.""",
        "public_tests": """# CSE (commutative ADD) + CopyProp + Algebraic (SUB t, t -> 0) + DCE!
prog = [
    ("ADD", "t1", "a", "b"),
    ("ADD", "t2", "b", "a"),   # CSE -> MOV t2, t1
    ("SUB", "t3", "t1", "t2"), # CopyProp -> SUB t3, t1, t1 -> MOV t3, 0!
    ("ADD", "res", "t3", "c"), # CopyProp -> ADD res, 0, c -> MOV res, c!
]
assert optimize_mini_ir(prog, {"res"}) == [("MOV", "res", "c")]
""",
        "hidden_tests": """# 1. Variable redefinition MUST invalidate stale CSE & copy aliases!
prog1 = [
    ("ADD", "t1", "x", "y"),
    ("MOV", "x", 10),          # invalidates CSE(ADD, x, y) because x changed!
    ("ADD", "t2", "x", "y"),   # becomes ADD t2, 10, y (NOT MOV t2, t1!)
    ("ADD", "out", "t1", "t2"),
]
assert optimize_mini_ir(prog1, {"out"}) == [
    ("ADD", "t1", "x", "y"),
    ("ADD", "t2", 10, "y"),
    ("ADD", "out", "t1", "t2"),
]

# 2. Side-effect-safe DCE: dead DIV by variable MUST be kept (plus its live inputs!), whereas dead DIV by nonzero const 2 IS eliminated!
prog2 = [
    ("MOV", "k", 2),
    ("DIV", "dead_safe", "a", "k"),   # propagates k->2 -> DIV dead_safe, a, 2 (safe!) -> DCE removes!
    ("ADD", "d", "u", "v"),
    ("DIV", "dead_trap", "a", "d"),   # d is variable (could be 0!) -> MUST KEEP dead_trap AND keep ADD d, u, v!
    ("MOV", "out", "a"),
]
assert optimize_mini_ir(prog2, {"out"}) == [
    ("ADD", "d", "u", "v"),
    ("DIV", "dead_trap", "a", "d"),
    ("MOV", "out", "a"),
]

# 3. Truncating-toward-zero negative division + coupled multi-round fixpoint + alias overwrite safety!
prog3 = [
    ("MOV", "a", -7),
    ("MOV", "b", 2),
    ("DIV", "q", "a", "b"),    # int(-7 / 2) == -3 (NOT -4!)
    ("MOV", "x", "y"),         # x aliases y
    ("MOV", "y", 99),          # overwrites y -> x STILL holds OLD y! Must NOT propagate y=99 into x!
    ("ADD", "z", "x", "q"),    # z = x + (-3)
    ("MUL", "w", "z", 1),      # MOV w, z
    ("ADD", "out", "w", 0),    # MOV out, z
]
assert optimize_mini_ir(prog3, {"out", "y"}) == [
    ("MOV", "x", "y"),
    ("MOV", "y", 99),
    ("ADD", "z", "x", -3),
    ("MOV", "out", "z"),
]

# 4. Div by literal 0 must NOT crash optimizer and must stay preserved!
prog4 = [
    ("SUB", "z", "a", "a"),    # MOV z, 0
    ("DIV", "boom", 10, "z"),  # DIV boom, 10, 0 -> NOT folded, kept by side-effect DCE!
    ("MOV", "out", 5),
]
assert optimize_mini_ir(prog4, {"out"}) == [
    ("DIV", "boom", 10, 0),
    ("MOV", "out", 5),
]
""",
        "gold_solution": """def _op_key(op: str, a, b):
    if op in ("ADD", "MUL"):
        # Canonical deterministic order for commutative ops (ints before strs)
        ka = (0, a) if isinstance(a, int) else (1, a)
        kb = (0, b) if isinstance(b, int) else (1, b)
        return (op, a, b) if ka <= kb else (op, b, a)
    return (op, a, b)

def _fold_or_simplify(ins: tuple):
    op = ins[0]
    if op == "MOV":
        _, dst, src = ins
        return None if dst == src else ins
    _, dst, a, b = ins
    if isinstance(a, int) and isinstance(b, int):
        if op == "ADD":
            return ("MOV", dst, a + b)
        if op == "SUB":
            return ("MOV", dst, a - b)
        if op == "MUL":
            return ("MOV", dst, a * b)
        if op == "DIV":
            if b == 0:
                return ins
            # Truncate toward zero
            q = int(abs(a) // abs(b)) * (-1 if (a < 0) ^ (b < 0) else 1)
            return ("MOV", dst, q)
    if op == "ADD":
        if a == 0:
            return ("MOV", dst, b)
        if b == 0:
            return ("MOV", dst, a)
    elif op == "SUB":
        if b == 0:
            return ("MOV", dst, a)
        if a == b:
            return ("MOV", dst, 0)
    elif op == "MUL":
        if a == 0 or b == 0:
            return ("MOV", dst, 0)
        if a == 1:
            return ("MOV", dst, b)
        if b == 1:
            return ("MOV", dst, a)
    elif op == "DIV":
        if b == 1:
            return ("MOV", dst, a)
    return ins

def _forward_pass(prog: list) -> list:
    # env: var -> int literal OR source var name
    # cse: (op, a, b) -> defining var name
    env = {}
    cse = {}
    out = []

    def resolve(x):
        seen = set()
        cur = x
        while isinstance(cur, str) and cur in env and cur not in seen:
            seen.add(cur)
            cur = env[cur]
        return cur

    def kill_var(v: str):
        # Remove v from env AND any variable whose alias chain points to v!
        env.pop(v, None)
        for k in [k for k, val in env.items() if val == v]:
            del env[k]
        # Remove CSE entries mentioning v as operand or defining_var
        for key in [k for k, dvar in cse.items() if dvar == v or k[1] == v or k[2] == v]:
            del cse[key]

    for ins in prog:
        op = ins[0]
        if op == "MOV":
            _, dst, src = ins
            rsrc = resolve(src)
            cur_ins = _fold_or_simplify(("MOV", dst, rsrc))
        else:
            _, dst, a, b = ins
            ra, rb = resolve(a), resolve(b)
            cur_ins = _fold_or_simplify((op, dst, ra, rb))
            if cur_ins is not None and cur_ins[0] != "MOV":
                ckey = _op_key(cur_ins[0], cur_ins[2], cur_ins[3])
                if ckey in cse:
                    cur_ins = _fold_or_simplify(("MOV", dst, cse[ckey]))

        if cur_ins is None:
            continue

        out.append(cur_ins)
        dst = cur_ins[1]
        kill_var(dst)
        if cur_ins[0] == "MOV":
            rsrc = cur_ins[2]
            if rsrc != dst:
                env[dst] = rsrc
        else:
            _, _, ra, rb = cur_ins
            # Record CSE only if dst does not clobber its own operand!
            if ra != dst and rb != dst:
                cse[_op_key(cur_ins[0], ra, rb)] = dst
    return out

def _backward_dce(prog: list, live_out: set) -> list:
    live = set(live_out)
    kept = []
    for ins in reversed(prog):
        op = ins[0]
        dst = ins[1]
        side_effect = (op == "DIV") and not (isinstance(ins[3], int) and ins[3] != 0)
        if dst in live or side_effect:
            kept.append(ins)
            live.discard(dst)
            for operand in ins[2:]:
                if isinstance(operand, str):
                    live.add(operand)
    kept.reverse()
    return kept

def optimize_mini_ir(program: list, live_out: set) -> list:
    cur = list(program)
    while True:
        nxt = _forward_pass(cur)
        nxt = _backward_dce(nxt, live_out)
        if nxt == cur:
            return cur
        cur = nxt
""",
    })

    return tasks
