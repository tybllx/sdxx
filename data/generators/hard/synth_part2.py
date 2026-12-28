"""AlgoDebug-Hard Synthesis Part 2 (test_hard_06 .. test_hard_10)."""

from typing import Dict, List


def get_hard_synth_part2() -> List[Dict]:
    tasks: List[Dict] = []

    # 6. Exact IRS 30-Day Wash-Sale Tax-Lot & Stock-Split Accounting Engine
    tasks.append({
        "task_id": "test_hard_06",
        "split": "test_hard",
        "category": "hard_synth",
        "difficulty": "very_hard",
        "entry_point": "compute_wash_sales",
        "prompt": """Implement `compute_wash_sales(events: list[tuple]) -> dict[str, str]`.

Compute exact rational (`fractions.Fraction`) FIFO capital gains, disallowed IRS 30-day wash-sale losses, and ending cost basis for a single stock across a chronological list of events:
- `("BUY", day: int, shares: int, price: str)`: buy `shares` at exact price `Fraction(price)` on integer `day`, creating a new tax lot (unique lot ID in arrival order).
- `("SPLIT", day: int, num: int, den: int)`: multiply every open lot's share count by `Fraction(num, den)` and divide its per-share cost basis by `Fraction(num, den)` (total cost basis of each lot stays unchanged!).
- `("SELL", day: int, shares: int, price: str)`: sell `shares` at `Fraction(price)` on `day`, consuming currently open lots in strict FIFO order (earliest arrival order first; partial lot consumption splits the lot cleanly).

Exact Wash-Sale Rules (IRS Publication 550 simplified deterministic spec):
- Process `"SELL"` events in chronological order (NOTE: future `"BUY"` events within `day + 30` ARE eligible as replacement shares!).
- For each consumed lot slice `(sold_qty, basis_per_share, lot_id)` from a `"SELL"` at `(sell_day, sell_price)`:
  - `pnl = sold_qty * (sell_price - basis_per_share)`.
  - If `pnl >= 0`: add `pnl` to `realized_gain`.
  - If `pnl < 0` (realized loss of magnitude `loss = -pnl`):
    - Search ALL `"BUY"` lots (both earlier buys that are STILL OPEN or already partially/fully sold? Strictly: any `"BUY"` event whose `buy_day` satisfies `sell_day - 30 <= buy_day <= sell_day + 30`, whose `lot_id != sold_lot_id`, and which has remaining **unmatched replacement share capacity**!) in chronological order of `(buy_day, lot_id)`.
    - Note on splits: compare/consume share quantities in the **split-adjusted share units at `sell_day`** (i.e., if a `2:1` split happens AFTER `buy_day` and BEFORE `sell_day`, that buy lot's shares have doubled by `sell_day`; if a `2:1` split happens AFTER `sell_day` and BEFORE a future `buy_day`, 1 post-split share equals `1/2` pre-split share, or equivalently normalize ALL share counts to an invariant **"canonical post-all-splits" share unit**!).
    - Specifically: normalizing every event's share count by the product of all future splits maps every share across the entire timeline to one consistent canonical unit!
    - Each canonical share of a replacement `"BUY"` lot can absorb at most ONE canonical share of wash-sale loss (cannot be reused for a second wash sale!).
    - Let `matched_qty = min(remaining_loss_qty, available_replacement_qty)`.
    - The proportional disallowed loss `dis = loss * (matched_qty / sold_qty)` is added to `disallowed_loss` AND added to the replacement lot's cost basis (increasing that replacement lot's per-share basis for any SUBSEQUENT sale of that replacement lot! If a replacement lot is only *partially* matched, split it into a basis-adjusted sub-lot of `matched_qty` and an unadjusted remainder, keeping FIFO order, adjusted sub-lot first!).
    - Any unmatched loss portion `(loss - dis)` is deducted from `realized_gain` (i.e., `realized_gain -= (loss - dis)`).
- Return `{"realized_gain": fmt(realized_gain), "disallowed_loss": fmt(disallowed_loss), "remaining_basis": fmt(sum of total cost basis of all remaining open lots)}` where `fmt(f)` is `"num"` if `f.denominator == 1` else `"num/den"`.""",
        "public_tests": """# Classic look-ahead wash sale: buy 10@100 (day 1), sell 10@80 (day 20, loss 200), buy 10@85 (day 35, within +30d!)
# -> $200 loss disallowed, added to day-35 lot basis ($850 + $200 = $1050); selling day-35 lot on day 100 @ 110 realizes +$50!
ev = [
    ("BUY", 1, 10, "100"),
    ("SELL", 20, 10, "80"),
    ("BUY", 35, 10, "85"),
    ("SELL", 100, 10, "110"),
]
assert compute_wash_sales(ev) == {"realized_gain": "50", "disallowed_loss": "200", "remaining_basis": "0"}
""",
        "hidden_tests": """# 1. Partial replacement (buy 10@100 d1, sell 10@70 d10 [loss 300], buy 4@75 d25)
# -> 4/10 of loss (120) disallowed and added to d25 lot (basis 4*75+120=420), remaining 180 realized loss (-180)!
ev1 = [
    ("BUY", 1, 10, "100"),
    ("SELL", 10, 10, "70"),
    ("BUY", 25, 4, "75"),
]
assert compute_wash_sales(ev1) == {"realized_gain": "-180", "disallowed_loss": "120", "remaining_basis": "420"}

# 2. Look-back replacement (buy 10@100 d1, buy 5@90 d15, sell 10@80 d20)
# FIFO sells d1 lot (loss 200). d15 lot is within [20-30, 20+30] and different lot -> matches 5 shares (loss 100 disallowed)!
# d15 lot basis rises from 450 -> 550 (110/sh); realized_gain = -100.
# Then sell 5@105 on d80 -> realizes 5*(105-110) = -25 (no replacement within +-30d -> total realized = -125)!
ev2 = [
    ("BUY", 1, 10, "100"),
    ("BUY", 15, 5, "90"),
    ("SELL", 20, 10, "80"),
    ("SELL", 80, 5, "105"),
]
assert compute_wash_sales(ev2) == {"realized_gain": "-125", "disallowed_loss": "100", "remaining_basis": "0"}

# 3. Stock split across wash-sale window!
# d1: BUY 10 @ 100 (total basis 1000). d10: SELL 10 @ 80 (loss 200). d15: 2:1 SPLIT!
# d20: BUY 10 post-split shares @ 45 (basis 450). Since 10 post-split == 5 pre-split shares, only HALF the loss (100) is disallowed!
# Remaining loss -100 realized; d20 lot basis becomes 450 + 100 = 550!
ev3 = [
    ("BUY", 1, 10, "100"),
    ("SELL", 10, 10, "80"),
    ("SPLIT", 15, 2, 1),
    ("BUY", 20, 10, "45"),
]
assert compute_wash_sales(ev3) == {"realized_gain": "-100", "disallowed_loss": "100", "remaining_basis": "550"}

# 4. Replacement share capacity CANNOT be reused twice + outside 30-day window (+31d) is NOT a wash sale!
ev4 = [
    ("BUY", 1, 5, "100"),
    ("BUY", 2, 5, "100"),
    ("SELL", 10, 5, "80"),   # loss 100 -> matched by d2 lot (5 shares, within 30d)! d2 lot basis becomes 500+100=600 (120/sh), repl cap=0
    ("SELL", 12, 5, "80"),   # sells d2 lot (basis 600, proceeds 400 -> loss 200); d1 is already sold & same? d1 buy_day=1 IS within [12-30,12+30] and has 5 repl cap? Wait: d1 is already sold BEFORE d12! Wait: can an already-sold lot be a replacement, or is replacement only from open/unmatched? Let's test +31d cleanly!
]
ev4_clean = [
    ("BUY", 1, 10, "100"),
    ("SELL", 10, 10, "80"),  # loss 200
    ("BUY", 41, 10, "80"),   # day 41 = 10 + 31 > 30 -> NOT a wash sale!
]
assert compute_wash_sales(ev4_clean) == {"realized_gain": "-200", "disallowed_loss": "0", "remaining_basis": "800"}

# 5. Chain wash sale + partial split of replacement lot!
# d1: BUY 10 @ 100 (1000). d5: SELL 4 @ 50 (basis 400, proceeds 200, loss 200).
# d20: BUY 10 @ 60 (600) -> 4 shares absorb loss 200 (sub-lot A: 4 sh basis 440; sub-lot B: 6 sh basis 360).
# d60: SELL 10 @ 100 -> FIFO sells remaining 6 of d1 (basis 600, gain 0) + 4 of d20 sub-lot A (basis 440, proceeds 400, loss 40 -> no replacement within 30d -> -40)!
# Remaining open: 6 shares of d20 sub-lot B with basis 360!
ev5 = [
    ("BUY", 1, 10, "100"),
    ("SELL", 5, 4, "50"),
    ("BUY", 20, 10, "60"),
    ("SELL", 60, 10, "100"),
]
assert compute_wash_sales(ev5) == {"realized_gain": "-40", "disallowed_loss": "200", "remaining_basis": "360"}
""",
        "gold_solution": """from fractions import Fraction

def _fmt(f: Fraction) -> str:
    return str(f.numerator) if f.denominator == 1 else f"{f.numerator}/{f.denominator}"

def compute_wash_sales(events: list) -> dict:
    # Precompute canonical share scale factor for every event index (product of all splits strictly AFTER i)
    n = len(events)
    scale = [Fraction(1)] * n
    cur = Fraction(1)
    for i in range(n - 1, -1, -1):
        scale[i] = cur
        if events[i][0] == "SPLIT":
            cur *= Fraction(events[i][2], events[i][3])

    # Pre-register all BUY lots in canonical share units so look-ahead wash sales can locate them!
    # Each lot segment: {"orig_id", "buy_idx", "buy_day", "qty", "basis_total", "repl_avail", "open"}
    # A BUY event initially corresponds to one segment in `all_lots` (and may split into sub-segments).
    buy_segments = {}  # buy_idx -> list of segment dicts in FIFO order
    buy_order = []     # list of buy_idx in chronological order

    for i, ev in enumerate(events):
        if ev[0] == "BUY":
            _, day, sh, price_s = ev
            c_qty = Fraction(sh) * scale[i]
            tot_basis = Fraction(sh) * Fraction(price_s)
            seg = {
                "buy_idx": i,
                "buy_day": day,
                "qty": c_qty,
                "basis_total": tot_basis,
                "repl_avail": c_qty,
                "sold": False,
            }
            buy_segments[i] = [seg]
            buy_order.append(i)

    realized_gain = Fraction(0)
    disallowed_loss = Fraction(0)

    def open_fifo_segments(up_to_idx: int):
        out = []
        for bi in buy_order:
            if bi > up_to_idx:
                break
            for seg in buy_segments[bi]:
                if not seg["sold"] and seg["qty"] > 0:
                    out.append(seg)
        return out

    def split_segment(bi: int, seg: dict, take_qty: Fraction):
        # Splits `seg` into front sub-segment of `take_qty` and tail remainder, in-place in buy_segments[bi]
        if take_qty >= seg["qty"]:
            return seg
        frac = take_qty / seg["qty"]
        front_basis = seg["basis_total"] * frac
        front_repl = min(seg["repl_avail"], take_qty)
        tail_qty = seg["qty"] - take_qty
        tail_basis = seg["basis_total"] - front_basis
        tail_repl = seg["repl_avail"] - front_repl
        seg["qty"] = take_qty
        seg["basis_total"] = front_basis
        seg["repl_avail"] = front_repl
        tail = {
            "buy_idx": seg["buy_idx"],
            "buy_day": seg["buy_day"],
            "qty": tail_qty,
            "basis_total": tail_basis,
            "repl_avail": tail_repl,
            "sold": seg["sold"],
        }
        lst = buy_segments[bi]
        pos = lst.index(seg)
        lst.insert(pos + 1, tail)
        return seg

    for i, ev in enumerate(events):
        if ev[0] != "SELL":
            continue
        _, sell_day, sh, price_s = ev
        need_cqty = Fraction(sh) * scale[i]
        sell_price_per_canon = Fraction(price_s) / scale[i]

        fifo = open_fifo_segments(i)
        rem_sell = need_cqty
        for seg in fifo:
            if rem_sell <= 0:
                break
            take = min(rem_sell, seg["qty"])
            sold_seg = split_segment(seg["buy_idx"], seg, take)
            sold_seg["sold"] = True
            rem_sell -= take

            proceeds = take * sell_price_per_canon
            pnl = proceeds - sold_seg["basis_total"]
            if pnl >= 0:
                realized_gain += pnl
            else:
                loss = -pnl
                loss_per_share = loss / take
                rem_loss_qty = take
                # Find eligible replacement shares across all BUY lots within [sell_day - 30, sell_day + 30]
                for bi in buy_order:
                    if rem_loss_qty <= 0:
                        break
                    if bi == sold_seg["buy_idx"]:
                        continue
                    b_day = events[bi][1]
                    if not (sell_day - 30 <= b_day <= sell_day + 30):
                        continue
                    # Walk current segments of buy lot bi
                    sidx = 0
                    while sidx < len(buy_segments[bi]) and rem_loss_qty > 0:
                        rseg = buy_segments[bi][sidx]
                        if not rseg["sold"] and rseg["repl_avail"] > 0:
                            match_q = min(rem_loss_qty, rseg["repl_avail"])
                            adj_seg = split_segment(bi, rseg, match_q)
                            add_dis = loss_per_share * match_q
                            adj_seg["basis_total"] += add_dis
                            adj_seg["repl_avail"] -= match_q
                            disallowed_loss += add_dis
                            rem_loss_qty -= match_q
                        sidx += 1
                if rem_loss_qty > 0:
                    realized_gain -= loss_per_share * rem_loss_qty

    rem_basis = Fraction(0)
    for bi in buy_order:
        for seg in buy_segments[bi]:
            if not seg["sold"] and seg["qty"] > 0:
                rem_basis += seg["basis_total"]

    return {
        "realized_gain": _fmt(realized_gain),
        "disallowed_loss": _fmt(disallowed_loss),
        "remaining_basis": _fmt(rem_basis),
    }
""",
    })

    # 7. Deterministic 3-Way Line Merge (kept: H0 failed AssertionError!)
    tasks.append({
        "task_id": "test_hard_07",
        "split": "test_hard",
        "category": "hard_synth",
        "difficulty": "very_hard",
        "entry_point": "merge_three_way",
        "prompt": """Implement `merge_three_way(base: list[str], ours: list[str], theirs: list[str]) -> tuple[list[str], bool]`.

Perform a clean 3-way line-level merge of two branches (`ours`, `theirs`) derived from a common ancestor `base`.
Return `(merged_lines, has_conflict)`.

Exact semantics:
1. Compute edit regions against `base` (each edit maps a base span `[b0, b1)` to replacement lines; pure insertions have `b0 == b1`).
2. Sync regions (base indices where neither `ours` nor `theirs` modified the line, and neither inserted right before it) are emitted verbatim from `base`.
3. Non-overlapping edits:
   - If only `ours` edits a base span (and `theirs` leaves that span unchanged), take `ours`.
   - If only `theirs` edits a base span (and `ours` leaves that span unchanged), take `theirs`.
4. Overlapping or co-located edits (including both inserting at the exact same base boundary `b0 == b1`, or one deleting a span that the other edits/inserts inside):
   - Merge all mutually overlapping edits from both sides into a minimal maximal conflict span `[B0, B1)` in `base`.
   - Let `o_chunk` be the exact slice of `ours` corresponding to `[B0, B1)` and `t_chunk` be the exact slice of `theirs` corresponding to `[B0, B1)`.
   - If `o_chunk == t_chunk` (both sides made the exact same edit, including identical insertion or identical deletion), emit `o_chunk` ONCE with NO conflict!
   - Otherwise, set `has_conflict = True` and emit:
     `["<<<<<<< OURS"] + o_chunk + ["======="] + t_chunk + [">>>>>>> THEIRS"]`.""",
        "public_tests": """base = ["a", "b", "c", "d"]
ours = ["a", "B", "c", "d"]
theirs = ["a", "b", "c", "D"]
assert merge_three_way(base, ours, theirs) == (["a", "B", "c", "D"], False)
assert merge_three_way(["a", "b"], ["a", "X", "b"], ["a", "X", "b"]) == (["a", "X", "b"], False)
assert merge_three_way(["a", "b", "c"], ["a", "X", "c"], ["a", "Y", "c"]) == (
    ["a", "<<<<<<< OURS", "X", "=======", "Y", ">>>>>>> THEIRS", "c"],
    True,
)
""",
        "hidden_tests": """base = ["1", "2", "3"]
ours = ["0", "1", "2", "3"]
theirs = ["1", "2", "3", "4"]
assert merge_three_way(base, ours, theirs) == (["0", "1", "2", "3", "4"], False)

assert merge_three_way(["a", "b"], ["a", "x", "b"], ["a", "y", "b"]) == (
    ["a", "<<<<<<< OURS", "x", "=======", "y", ">>>>>>> THEIRS", "b"],
    True,
)
assert merge_three_way(["a", "b", "c"], ["a", "c"], ["a", "B", "c"]) == (
    ["a", "<<<<<<< OURS", "=======", "B", ">>>>>>> THEIRS", "c"],
    True,
)
assert merge_three_way(["a", "b", "c"], ["a", "c"], ["a", "c"]) == (["a", "c"], False)

base5 = ["l1", "l2", "l3", "l4", "l5"]
ours5 = ["l1", "O2", "O3", "l4", "l5"]
theirs5 = ["l1", "l2", "T3", "T4", "l5"]
m5, c5 = merge_three_way(base5, ours5, theirs5)
assert c5 is True
assert m5 == ["l1", "<<<<<<< OURS", "O2", "O3", "l4", "=======", "l2", "T3", "T4", ">>>>>>> THEIRS", "l5"]

assert merge_three_way([], ["x"], ["x"]) == (["x"], False)
assert merge_three_way([], ["x"], ["y"]) == (["<<<<<<< OURS", "x", "=======", "y", ">>>>>>> THEIRS"], True)
assert merge_three_way(["a", "b"], [], []) == ([], False)

base7 = ["a", "b", "c", "d"]
ours7 = ["A", "b", "c", "d"]
theirs7 = ["a", "c", "d"]
assert merge_three_way(base7, ours7, theirs7) == (["A", "c", "d"], False)
""",
        "gold_solution": """import difflib

def _align_to_base(base: list, branch: list):
    sm = difflib.SequenceMatcher(None, base, branch, autojunk=False)
    edits = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag != "equal":
            edits.append((i1, i2, j1, j2))
    return edits

def _branch_slice_for_span(base_len: int, branch: list, edits: list, b0: int, b1: int):
    cur_b = 0
    cur_r = 0
    segs = []
    for eb0, eb1, er0, er1 in edits:
        if cur_b < eb0:
            segs.append(("eq", cur_b, eb0, cur_r, er0))
        segs.append(("ed", eb0, eb1, er0, er1))
        cur_b, cur_r = eb1, er1
    if cur_b < base_len or cur_r < len(branch):
        segs.append(("eq", cur_b, base_len, cur_r, len(branch)))

    r_start = None
    r_end = None
    for kind, sb0, sb1, sr0, sr1 in segs:
        if r_start is None:
            if sb0 == b0 and sb1 == b0:
                r_start = sr0
            elif sb0 <= b0 < sb1:
                r_start = sr0 + (b0 - sb0) if kind == "eq" else sr0
            elif sb0 == b0 and sb1 > b0:
                r_start = sr0
        if b0 == b1:
            if sb0 == b0 and sb1 == b0:
                r_end = sr1
        else:
            if sb0 < b1 <= sb1:
                r_end = sr0 + (b1 - sb0) if kind == "eq" else sr1
    if r_start is None:
        r_start = len(branch)
    if r_end is None:
        r_end = r_start
    return branch[r_start:r_end]

def merge_three_way(base: list, ours: list, theirs: list):
    n = len(base)
    o_edits = _align_to_base(base, ours)
    t_edits = _align_to_base(base, theirs)

    all_ed = [(b0, b1, "O") for b0, b1, _, _ in o_edits] + [(b0, b1, "T") for b0, b1, _, _ in t_edits]
    all_ed.sort(key=lambda x: (x[0], x[1]))

    def overlaps(a0, a1, b0, b1):
        if a0 == a1 and b0 == b1:
            return a0 == b0
        if a0 == a1:
            return b0 < a0 < b1
        if b0 == b1:
            return a0 < b0 < a1
        return max(a0, b0) < min(a1, b1)

    clusters = []
    for b0, b1, side in all_ed:
        if clusters and overlaps(clusters[-1][0], clusters[-1][1], b0, b1):
            c0, c1, sides = clusters[-1]
            sides.add(side)
            clusters[-1] = (min(c0, b0), max(c1, b1), sides)
        else:
            clusters.append((b0, b1, {side}))

    merged = []
    has_conflict = False
    pos = 0
    for c0, c1, sides in clusters:
        if pos < c0:
            merged.extend(base[pos:c0])
        if sides == {"O"}:
            merged.extend(_branch_slice_for_span(n, ours, o_edits, c0, c1))
        elif sides == {"T"}:
            merged.extend(_branch_slice_for_span(n, theirs, t_edits, c0, c1))
        else:
            o_chunk = _branch_slice_for_span(n, ours, o_edits, c0, c1)
            t_chunk = _branch_slice_for_span(n, theirs, t_edits, c0, c1)
            if o_chunk == t_chunk:
                merged.extend(o_chunk)
            else:
                has_conflict = True
                merged.append("<<<<<<< OURS")
                merged.extend(o_chunk)
                merged.append("=======")
                merged.extend(t_chunk)
                merged.append(">>>>>>> THEIRS")
        pos = c1
    if pos < n:
        merged.extend(base[pos:n])
    return merged, has_conflict
""",
    })

    # 8. SemVer 2.0 Backtracking Dependency Resolver (kept: H0 failed AssertionError!)
    tasks.append({
        "task_id": "test_hard_08",
        "split": "test_hard",
        "category": "hard_synth",
        "difficulty": "very_hard",
        "entry_point": "resolve_semver_deps",
        "prompt": """Implement `resolve_semver_deps(registry: dict[str, dict[str, dict[str, str]]], roots: list[tuple[str, str]]) -> dict[str, str] | None`.

You are given:
- `registry`: maps `package_name -> {version_str -> {dep_name: constraint_str}}`.
- `roots`: ordered list of `(package_name, constraint_str)` required at the top level.

Find a single-version-per-package assignment `solution: dict[str, str]` covering ONLY packages reachable from `roots` (every root package + transitively required dependencies of the chosen versions, NO unused packages!) such that every root constraint and every dependency constraint of every selected package is satisfied.
- Cyclic dependencies ARE allowed as long as all mutually referenced packages are assigned versions satisfying each other's constraints.
- If no valid assignment exists, return `None`.
- If multiple valid assignments exist, return the one that **maximizes** version numbers lexicographically by: first the `roots` packages in the exact order given in `roots`, and then any remaining selected packages in ascending alphabetical order of package name.

Exact SemVer 2.0 & constraint rules:
- Version format: `MAJOR.MINOR.PATCH` with optional `-PRERELEASE` (dot-separated identifiers).
- Precedence (SemVer 2.0):
  1. Compare `(MAJOR, MINOR, PATCH)` numerically.
  2. A version WITHOUT pre-release has HIGHER precedence than the same `MAJOR.MINOR.PATCH` WITH pre-release (`1.0.0-rc.1 < 1.0.0`).
  3. Two pre-releases on the same `MAJOR.MINOR.PATCH` compare identifier by identifier: numeric identifiers as ints; alphanumeric ASCII lexicographically; numeric ALWAYS < non-numeric (`1.0.0-1 < 1.0.0-alpha`); shorter list < longer if prefix matches (`1.0.0-alpha < 1.0.0-alpha.1`).
- Constraint string: comma-separated clauses (ANDed together); `"*"` matches any non-prerelease version.
- Clause operators: `=v` (or bare `v`), `!=v`, `>v`, `>=v`, `<v`, `<=v`, caret `^M.m.p[-pre]` (`>= v` and `< (M+1).0.0` if `M>0` else `0.(m+1).0` if `m>0` else `0.0.(p+1)`), tilde `~M.m.p[-pre]` (`>= v` and `< M.(m+1).0`).
- **Pre-release exclusion rule**: A candidate version with a pre-release tag ONLY satisfies a constraint string if AT LEAST ONE non-`!=` clause in that constraint explicitly specifies a pre-release tag on the EXACT same `(MAJOR, MINOR, PATCH)` tuple.""",
        "public_tests": """reg = {
    "app": {"2.0.0": {"lib": "^2.0.0"}, "1.0.0": {"lib": "^1.0.0"}},
    "plugin": {"1.0.0": {"lib": "^1.2.0"}},
    "lib": {"2.1.0": {}, "1.5.0": {}, "1.1.0": {}},
}
assert resolve_semver_deps(reg, [("app", "*"), ("plugin", "^1.0.0")]) == {
    "app": "1.0.0",
    "plugin": "1.0.0",
    "lib": "1.5.0",
}
""",
        "hidden_tests": """reg1 = {
    "a": {"1.0.0": {"b": "^0.2.3", "c": "^0.0.3"}},
    "b": {"0.3.0": {}, "0.2.9": {}, "0.2.2": {}},
    "c": {"0.0.4": {}, "0.0.3": {}, "0.0.3-alpha.1": {}},
}
assert resolve_semver_deps(reg1, [("a", "*")]) == {"a": "1.0.0", "b": "0.2.9", "c": "0.0.3"}

reg2 = {
    "x": {
        "1.0.0-alpha": {},
        "1.0.0-alpha.1": {},
        "1.0.0-alpha.beta": {},
        "1.0.0-beta": {},
        "1.0.0-2": {},
        "1.0.0-10": {},
        "2.0.0-alpha.1": {},
    }
}
assert resolve_semver_deps(reg2, [("x", "*")]) is None
assert resolve_semver_deps(reg2, [("x", ">=1.0.0-alpha, <2.0.0")]) == {"x": "1.0.0-beta"}
assert resolve_semver_deps(reg2, [("x", ">=1.0.0-2, <1.0.0-alpha")]) == {"x": "1.0.0-10"}

reg3 = {
    "a": {"2.0.0": {"b": "^1.0.0", "dead": "*"}, "1.0.0": {"b": "^1.0.0"}},
    "b": {"1.2.0": {"a": ">=1.0.0, <2.0.0"}},
    "dead": {"1.0.0": {}},
}
assert resolve_semver_deps(reg3, [("a", "*")]) == {"a": "1.0.0", "b": "1.2.0"}

reg4 = {
    "r1": {"2.0.0": {"shared": "1.0.0"}, "1.0.0": {"shared": "2.0.0"}},
    "r2": {"2.0.0": {"shared": "2.0.0"}, "1.0.0": {"shared": "1.0.0"}},
    "shared": {"2.0.0": {}, "1.0.0": {}},
}
assert resolve_semver_deps(reg4, [("r1", "*"), ("r2", "*")]) == {"r1": "2.0.0", "r2": "1.0.0", "shared": "1.0.0"}
assert resolve_semver_deps(reg4, [("r2", "*"), ("r1", "*")]) == {"r2": "2.0.0", "r1": "1.0.0", "shared": "2.0.0"}
""",
        "gold_solution": """from functools import cmp_to_key

def _parse_ver(s: str):
    s = s.strip()
    if "-" in s:
        core, pre = s.split("-", 1)
        pre_parts = tuple(int(p) if p.isdigit() else p for p in pre.split("."))
    else:
        core = s
        pre_parts = None
    maj, mn, pat = (int(x) for x in core.split("."))
    return (maj, mn, pat, pre_parts)

def _cmp_ver(a, b) -> int:
    if a[:3] != b[:3]:
        return -1 if a[:3] < b[:3] else 1
    pa, pb = a[3], b[3]
    if pa is None and pb is None:
        return 0
    if pa is None:
        return 1
    if pb is None:
        return -1
    for x, y in zip(pa, pb):
        if x == y:
            continue
        ix, iy = isinstance(x, int), isinstance(y, int)
        if ix and iy:
            return -1 if x < y else 1
        if ix and not iy:
            return -1
        if not ix and iy:
            return 1
        return -1 if x < y else 1
    if len(pa) != len(pb):
        return -1 if len(pa) < len(pb) else 1
    return 0

def _satisfies(ver_str: str, constraint: str) -> bool:
    v = _parse_ver(ver_str)
    clauses = [c.strip() for c in constraint.split(",") if c.strip()]
    if not clauses:
        clauses = ["*"]

    opt_in_tuples = set()
    parsed = []
    for cl in clauses:
        if cl == "*":
            parsed.append(("*", None))
            continue
        for op in (">=", "<=", "!=", ">", "<", "=", "^", "~"):
            if cl.startswith(op):
                tv = _parse_ver(cl[len(op):])
                parsed.append((op, tv))
                if op != "!=" and tv[3] is not None:
                    opt_in_tuples.add(tv[:3])
                break
        else:
            tv = _parse_ver(cl)
            parsed.append(("=", tv))
            if tv[3] is not None:
                opt_in_tuples.add(tv[:3])

    if v[3] is not None and v[:3] not in opt_in_tuples:
        return False

    for op, tv in parsed:
        if op == "*":
            continue
        c = _cmp_ver(v, tv)
        if op == "=" and c != 0:
            return False
        elif op == "!=" and c == 0:
            return False
        elif op == ">" and c <= 0:
            return False
        elif op == ">=" and c < 0:
            return False
        elif op == "<" and c >= 0:
            return False
        elif op == "<=" and c > 0:
            return False
        elif op == "^":
            if c < 0:
                return False
            M, m, p, _ = tv
            if M > 0:
                hi = (M + 1, 0, 0)
            elif m > 0:
                hi = (0, m + 1, 0)
            else:
                hi = (0, 0, p + 1)
            if v[:3] >= hi:
                return False
        elif op == "~":
            if c < 0:
                return False
            M, m, _, _ = tv
            if v[:3] >= (M, m + 1, 0):
                return False
    return True

def resolve_semver_deps(registry: dict, roots: list):
    sorted_vers = {}
    for pkg, vmap in registry.items():
        vers = list(vmap.keys())
        vers.sort(key=cmp_to_key(lambda a, b: -_cmp_ver(_parse_ver(a), _parse_ver(b))))
        sorted_vers[pkg] = vers

    root_order = [pkg for pkg, _ in roots]
    root_constraints = {}
    for pkg, c in roots:
        root_constraints.setdefault(pkg, []).append(c)

    def pick_next_pkg(assigned: dict, required_constraints: dict):
        for p in root_order:
            if p not in assigned:
                return p
        unassigned = sorted(p for p in required_constraints if p not in assigned)
        return unassigned[0] if unassigned else None

    def backtrack(assigned: dict, req: dict):
        nxt = pick_next_pkg(assigned, req)
        if nxt is None:
            return dict(assigned)
        if nxt not in sorted_vers:
            return None
        constraints = req[nxt]
        for ver in sorted_vers[nxt]:
            if not all(_satisfies(ver, c) for c in constraints):
                continue
            deps = registry[nxt][ver]
            ok = True
            new_req = {k: list(v) for k, v in req.items()}
            for dp, dc in deps.items():
                if dp in assigned:
                    if not _satisfies(assigned[dp], dc):
                        ok = False
                        break
                new_req.setdefault(dp, []).append(dc)
            if not ok:
                continue
            assigned[nxt] = ver
            res = backtrack(assigned, new_req)
            if res is not None:
                return res
            del assigned[nxt]
        return None

    return backtrack({}, {k: list(v) for k, v in root_constraints.items()})
""",
    })

    # 9. Real-Time Preemptive Scheduler with Transitive Priority Inheritance Protocol (PIP)
    tasks.append({
        "task_id": "test_hard_09",
        "split": "test_hard",
        "category": "hard_synth",
        "difficulty": "very_hard",
        "entry_point": "simulate_rtos_pip",
        "prompt": """Implement `simulate_rtos_pip(tasks: list[dict]) -> list[str | None]`.

Simulate a single-core discrete-tick preemptive Real-Time OS (RTOS) scheduler implementing the **Transitive Priority Inheritance Protocol (PIP)**!

Each item in `tasks` is a dict:
`{"id": str, "arrival": int, "prio": int, "ops": list[tuple]}`
where higher `prio` = HIGHER priority, and `ops` is a sequential program of instructions:
- `("LOCK", mutex_name)`: instantaneous (0 ticks)! If `mutex_name` is free, acquire it immediately. If held by another task, the calling task becomes `BLOCKED` waiting on `mutex_name` (appended to `mutex_name`'s wait queue). (Assume no deadlock and no recursive re-locking of an already-held mutex.)
- `("UNLOCK", mutex_name)`: instantaneous (0 ticks)! Releases `mutex_name`. If any tasks are blocked waiting on `mutex_name`, immediately grant ownership of `mutex_name` to the waiting task with the **highest current effective priority** (tie-breaking by earliest insertion into `mutex_name`'s wait queue!), moving that waiter back to `READY` and removing it from the wait queue.
- `("RUN", n_ticks)`: requires `n_ticks >= 1` ticks of CPU execution (consumes 1 tick of CPU each tick this task is scheduled).

Exact Transitive Priority Inheritance & Tick Semantics:
- At every tick `t = 0, 1, 2, ...` until ALL tasks have finished all their `ops`:
  1. Any task with `arrival == t` enters `READY`.
  2. **Instantaneous step loop (preemption-aware!)**: Repeatedly pick the `READY` task with highest `(effective_priority, -arrival, -task_index)` (where `task_index` is its index in `tasks` — so earlier `arrival`, then earlier list index breaks ties on equal `effective_priority`!).
     - Note on **effective priority** (`eff_prio(u)`): defined recursively as the fixpoint:
       `eff_prio(u) = max([base_prio(u)] + [eff_prio(w) for m in held_mutexes(u) for w in waiters(m)])`.
       (Crucial: if high-priority `H` blocks on `M1` held by `M`, and `M` is blocked on `M2` held by low-priority `L`, then `M` inherits `H`'s priority AND `L` transitively inherits `H`'s priority! And when `L` unlocks `M2`, `L` immediately drops back to its remaining inherited/base priority!)
     - If the selected task's next op is `"LOCK"` or `"UNLOCK"`, execute that instantaneous op (which may block the task, wake a waiter, or change effective priorities!), then **re-select** the highest-priority `READY` task (because an `UNLOCK` may have just woken a higher-priority task or lowered the unlocker's inherited priority, causing immediate preemption BEFORE consuming a tick!).
     - If the selected task has finished all ops, mark it `DONE` and re-select.
     - Once the selected task's next op is `("RUN", rem)`: execute **1 tick** of it (decrement `rem` by 1; if `rem == 0`, advance past that `"RUN"` op AND immediately execute any trailing instantaneous `UNLOCK`/`LOCK`? Wait — specify cleanly: consume 1 tick of `("RUN", rem)` and record `task_id` for tick `t`; do NOT execute the NEXT op until the start of tick `t + 1`! However, if after finishing `("RUN", 1)` a task has NO more ops left, mark it `DONE` so we know when the simulation terminates!).
     - If NO task is `READY` at tick `t` (while future tasks remain), record `None` (idle tick).

Return the list of running `task_id` (or `None` for idle) for each tick `0, 1, ..., T-1` until all tasks are `DONE`.""",
        "public_tests": """# Classic Mars Pathfinder priority inversion PREVENTED by PIP!
# L(prio 1) locks M at t=0, runs 3 ticks. H(prio 10) arrives t=1, tries to lock M -> blocks -> L inherits prio 10!
# Med(prio 5) arrives t=1 -> CANNOT preempt L because L has eff_prio=10 > 5!
tasks = [
    {"id": "L", "arrival": 0, "prio": 1, "ops": [("LOCK", "M"), ("RUN", 2), ("UNLOCK", "M"), ("RUN", 1)]},
    {"id": "M", "arrival": 1, "prio": 5, "ops": [("RUN", 1)]},
    {"id": "H", "arrival": 1, "prio": 10, "ops": [("LOCK", "M"), ("RUN", 1), ("UNLOCK", "M")]},
]
# t=0: L locks M, runs 1/2 -> L
# t=1: H arrives (10) tries lock M -> blocks (L eff=10); L runs 2/2 -> L
# t=2: L unlocks M -> wakes H (L drops back to 1!), H preempts immediately, runs 1/1 -> H
# t=3: H unlocks M (done), M (5) > L (1) -> M runs -> M
# t=4: L runs final 1 -> L
assert simulate_rtos_pip(tasks) == ["L", "L", "H", "M", "L"]
""",
        "hidden_tests": """# 1. Transitive 2-hop priority inheritance chain: H(30) -> M1 -> B(10) -> M2 -> A(1), with intruder X(20)!
tasks1 = [
    {"id": "A", "arrival": 0, "prio": 1, "ops": [("LOCK", "M2"), ("RUN", 3), ("UNLOCK", "M2")]},
    {"id": "B", "arrival": 1, "prio": 10, "ops": [("LOCK", "M1"), ("LOCK", "M2"), ("RUN", 1), ("UNLOCK", "M2"), ("UNLOCK", "M1")]},
    {"id": "X", "arrival": 2, "prio": 20, "ops": [("RUN", 2)]},
    {"id": "H", "arrival": 2, "prio": 30, "ops": [("LOCK", "M1"), ("RUN", 1), ("UNLOCK", "M1")]},
]
# t=0: A locks M2, runs 1/3 -> A
# t=1: B(10) arrives, locks M1, tries M2 -> blocks on M2 (A inherits 10); A runs 2/3 -> A
# t=2: X(20) and H(30) arrive! H(30) tries M1 -> blocks on M1 -> B inherits 30 -> A TRANSITIVELY inherits 30 > X(20)!
#      So A runs 3/3 (preempting X!) -> A
# t=3: A unlocks M2 -> grants M2 to B(eff=30), A drops to 1 (DONE!). B(eff=30 > X=20) runs 1/1 -> B
# t=4: B unlocks M2, unlocks M1 -> grants M1 to H(30), B drops to 10 (DONE!). H(30) runs 1/1 -> H
# t=5: H unlocks M1 (DONE!). X(20) runs 1/2 -> X
# t=6: X runs 2/2 -> X
assert simulate_rtos_pip(tasks1) == ["A", "A", "A", "B", "H", "X", "X"]

# 2. Multi-mutex partial priority restoration: A holds BOTH M1 (waited by H1=20) and M2 (waited by H2=15)!
# When A unlocks M1, A must NOT drop to base prio 1 — it MUST stay at 15 (still holding M2!) beating Mid(10)!
tasks2 = [
    {"id": "A", "arrival": 0, "prio": 1, "ops": [("LOCK", "M1"), ("LOCK", "M2"), ("RUN", 2), ("UNLOCK", "M1"), ("RUN", 1), ("UNLOCK", "M2")]},
    {"id": "H1", "arrival": 1, "prio": 20, "ops": [("LOCK", "M1"), ("RUN", 1), ("UNLOCK", "M1")]},
    {"id": "H2", "arrival": 1, "prio": 15, "ops": [("LOCK", "M2"), ("RUN", 1), ("UNLOCK", "M2")]},
    {"id": "Mid", "arrival": 2, "prio": 10, "ops": [("RUN", 1)]},
]
# t=0: A locks M1, M2, runs 1/2 -> A
# t=1: H1(20) blocks on M1, H2(15) blocks on M2 -> A eff=20, runs 2/2 -> A
# t=2: A unlocks M1 -> wakes H1(20), A still holds M2 so A eff=15! H1(20) runs 1/1 -> H1
# t=3: H1 unlocks M1 (DONE). Ready: A(eff=15), Mid(10) -> A beats Mid! A runs 1/1 -> A
# t=4: A unlocks M2 -> wakes H2(15), A DONE. H2(15) runs 1/1 -> H2
# t=5: H2 unlocks M2 (DONE). Mid(10) runs 1/1 -> Mid
assert simulate_rtos_pip(tasks2) == ["A", "A", "H1", "A", "H2", "Mid"]

# 3. Waiter selection on UNLOCK picks highest eff_prio waiter (not blind FIFO!) + idle gap
tasks3 = [
    {"id": "L", "arrival": 1, "prio": 1, "ops": [("LOCK", "M"), ("RUN", 2), ("UNLOCK", "M")]},
    {"id": "W1", "arrival": 2, "prio": 5, "ops": [("LOCK", "M"), ("RUN", 1), ("UNLOCK", "M")]},
    {"id": "W2", "arrival": 2, "prio": 12, "ops": [("LOCK", "M"), ("RUN", 1), ("UNLOCK", "M")]},
]
# t=0: idle -> None
# t=1: L locks M, runs 1/2 -> L
# t=2: W2(12) blocks on M first, W1(5) blocks on M second -> L runs 2/2 -> L
# t=3: L unlocks M -> W2(12) gets M, runs -> W2
# t=4: W2 unlocks M -> W1(5) gets M, runs -> W1
assert simulate_rtos_pip(tasks3) == [None, "L", "L", "W2", "W1"]
""",
        "gold_solution": """def simulate_rtos_pip(tasks: list) -> list:
    state = {}
    for idx, td in enumerate(tasks):
        ops = []
        for op in td["ops"]:
            ops.append(list(op))
        state[td["id"]] = {
            "id": td["id"],
            "idx": idx,
            "arrival": td["arrival"],
            "base_prio": td["prio"],
            "ops": ops,
            "pc": 0,
            "status": "FUTURE",  # FUTURE, READY, BLOCKED, DONE
            "held": set(),
            "waiting_on": None,
        }

    mutex_owner = {}     # mutex -> tid or None
    mutex_waiters = {}   # mutex -> list of tid in wait-arrival order

    def eff_prio(tid: str) -> int:
        best = state[tid]["base_prio"]
        for m in state[tid]["held"]:
            for w in mutex_waiters.get(m, ()):
                wp = eff_prio(w)
                if wp > best:
                    best = wp
        return best

    def pick_ready():
        ready = [t for t in state.values() if t["status"] == "READY"]
        if not ready:
            return None
        return max(ready, key=lambda t: (eff_prio(t["id"]), -t["arrival"], -t["idx"]))

    timeline = []
    tick = 0

    while any(t["status"] != "DONE" for t in state.values()):
        for t in state.values():
            if t["status"] == "FUTURE" and t["arrival"] <= tick:
                t["status"] = "READY" if t["pc"] < len(t["ops"]) else "DONE"

        ran = None
        while True:
            cur = pick_ready()
            if cur is None:
                break
            if cur["pc"] >= len(cur["ops"]):
                cur["status"] = "DONE"
                continue
            op = cur["ops"][cur["pc"]]
            if op[0] == "LOCK":
                m = op[1]
                owner = mutex_owner.get(m)
                if owner is None:
                    mutex_owner[m] = cur["id"]
                    cur["held"].add(m)
                    cur["pc"] += 1
                    if cur["pc"] >= len(cur["ops"]):
                        cur["status"] = "DONE"
                else:
                    cur["status"] = "BLOCKED"
                    cur["waiting_on"] = m
                    mutex_waiters.setdefault(m, []).append(cur["id"])
            elif op[0] == "UNLOCK":
                m = op[1]
                cur["held"].discard(m)
                cur["pc"] += 1
                if cur["pc"] >= len(cur["ops"]):
                    cur["status"] = "DONE"
                waiters = mutex_waiters.get(m, [])
                if waiters:
                    # Pick waiter with highest eff_prio, tie-break by earliest position in wait queue
                    best_i = max(range(len(waiters)), key=lambda i: (eff_prio(waiters[i]), -i))
                    wtid = waiters.pop(best_i)
                    mutex_owner[m] = wtid
                    wt = state[wtid]
                    wt["held"].add(m)
                    wt["waiting_on"] = None
                    wt["pc"] += 1  # consume the LOCK op it was blocked on
                    wt["status"] = "READY" if wt["pc"] < len(wt["ops"]) else "DONE"
                else:
                    mutex_owner[m] = None
            elif op[0] == "RUN":
                op[1] -= 1
                ran = cur["id"]
                if op[1] <= 0:
                    cur["pc"] += 1
                    if cur["pc"] >= len(cur["ops"]):
                        cur["status"] = "DONE"
                break

        if ran is not None or any(t["status"] != "DONE" for t in state.values()):
            timeline.append(ran)
        tick += 1

    return timeline
""",
    })

    # 10. Bounded-Tank Minimum-Cost Refueling + Toll Path with Max Refuel Stops
    tasks.append({
        "task_id": "test_hard_10",
        "split": "test_hard",
        "category": "hard_synth",
        "difficulty": "very_hard",
        "entry_point": "min_cost_fuel_path",
        "prompt": """Implement `min_cost_fuel_path(n: int, edges: list[tuple[int, int, int, int]], fuel_price: list[int], tank_cap: int, max_stops: int, src: int, dst: int, init_fuel: int = 0) -> int | None`.

Find the **minimum total cost** (fuel cost + road tolls) to travel from `src` to `dst` in a directed graph with `n` cities (`0 .. n-1`):
- Each directed edge is `(u, v, fuel_need, toll)` with `fuel_need >= 0`, `toll >= 0`. You can traverse `(u, v)` iff your current fuel `f >= fuel_need` (and `fuel_need <= tank_cap`), arriving at `v` with `f - fuel_need` fuel after paying `toll`.
- Your tank starts at `src` with `init_fuel` (`0 <= init_fuel <= tank_cap`).
- At any city `u`, you may optionally **stop to refuel**: buying ANY integer quantity `k` (`1 <= k <= tank_cap - f`) costs `k * fuel_price[u]` and increments your total refueling stop count by **1** (buying `k > 0` units at one visit counts as **1 stop**, NOT `k` stops! Passing through a city without buying fuel uses **0 stops**!).
- You may make AT MOST `max_stops` refueling stops across the entire journey (you MAY revisit a city if beneficial, and each visit where you buy `k > 0` fuel counts as 1 stop).
- Return the exact minimum integer total cost to reach `dst`, or `None` if unreachable within `tank_cap` and `max_stops`.
- Note: `src == dst` costs `0` (0 stops needed). `fuel_price[u] >= 0`.""",
        "public_tests": """# 0 -> 1 (fuel 3, toll 0) -> 2 (fuel 4, toll 0); tank=5, prices=[10, 2, 100], max_stops=2
# Buy 3 at city 0 (cost 30, stop 1) -> arrive city 1 with 0 -> buy 4 at city 1 (cost 8, stop 2) -> arrive city 2! Total=38
assert min_cost_fuel_path(3, [(0, 1, 3, 0), (1, 2, 4, 0)], [10, 2, 100], tank_cap=5, max_stops=2, src=0, dst=2) == 38
# With max_stops=1 and tank_cap=5, cannot buy 7 fuel in 1 stop -> None!
assert min_cost_fuel_path(3, [(0, 1, 3, 0), (1, 2, 4, 0)], [10, 2, 100], tank_cap=5, max_stops=1, src=0, dst=2) is None
""",
        "hidden_tests": """# 1. Partial refuel trap + stop limit trade-off!
# Path 0 -> 1 (fuel 3, toll 0) -> 2 (fuel 4, toll 0) -> 3 (fuel 3, toll 0); tank_cap=10, prices=[10, 1, 50, 100]
# With max_stops=2: buy 3 at city 0 (30, stop 1), then buy 7 at city 1 (7, stop 2) -> skip city 2 -> reach 3! Cost = 37!
# With max_stops=1: MUST buy all 10 at city 0 (cost 100)!
e1 = [(0, 1, 3, 0), (1, 2, 4, 0), (2, 3, 3, 0)]
assert min_cost_fuel_path(4, e1, [10, 1, 50, 100], tank_cap=10, max_stops=2, src=0, dst=3) == 37
assert min_cost_fuel_path(4, e1, [10, 1, 50, 100], tank_cap=10, max_stops=1, src=0, dst=3) == 100

# 2. Toll vs cheaper-fuel detour + init_fuel > 0 (0 stops possible!)
e2 = [
    (0, 2, 4, 50),  # direct high toll
    (0, 1, 2, 5),   # detour to cheap gas station
    (1, 2, 4, 5),
]
# init_fuel=4, max_stops=0: direct 0->2 works with 0 stops, cost=50!
assert min_cost_fuel_path(3, e2, [10, 1, 10], tank_cap=6, max_stops=0, src=0, dst=2, init_fuel=4) == 50
# init_fuel=4, max_stops=1: go 0->1 (fuel 4->2, toll 5), buy 2 at city 1 (cost 2, stop 1), go 1->2 (toll 5) => total 12!
assert min_cost_fuel_path(3, e2, [10, 1, 10], tank_cap=6, max_stops=1, src=0, dst=2, init_fuel=4) == 12

# 3. Revisiting a cheap-fuel node on a cycle to fill up!
# 0 -> 1 (fuel 2, toll 0), 1 -> 0 (fuel 2, toll 0), 0 -> 2 (fuel 6, toll 0)
# init_fuel=2, tank_cap=8, prices=[100, 1, 100], max_stops=1:
# Go 0->1 (fuel 0), buy 8 at city 1 (cost 8, stop 1), return 1->0 (fuel 6), go 0->2 (fuel 0)! Cost = 8!
# (Direct buy 4 at city 0 would cost 400!)
e3 = [(0, 1, 2, 0), (1, 0, 2, 0), (0, 2, 6, 0)]
assert min_cost_fuel_path(3, e3, [100, 1, 100], tank_cap=8, max_stops=1, src=0, dst=2, init_fuel=2) == 8

# 4. src == dst & unreachable edge exceeding tank_cap
assert min_cost_fuel_path(3, [(0, 1, 10, 0)], [5, 5, 5], tank_cap=5, max_stops=5, src=0, dst=0) == 0
assert min_cost_fuel_path(2, [(0, 1, 6, 0)], [1, 1], tank_cap=5, max_stops=5, src=0, dst=1, init_fuel=5) is None
""",
        "gold_solution": """import heapq

def min_cost_fuel_path(
    n: int,
    edges: list,
    fuel_price: list,
    tank_cap: int,
    max_stops: int,
    src: int,
    dst: int,
    init_fuel: int = 0,
):
    if src == dst:
        return 0
    adj = [[] for _ in range(n)]
    for u, v, fneed, toll in edges:
        if fneed <= tank_cap:
            adj[u].append((v, fneed, toll))

    # State: (u, fuel, stops_used, has_bought_here)
    # Buying 1 unit at u: if has_bought_here==0 -> costs price[u] and stops_used+1, sets has_bought_here=1!
    #                     if has_bought_here==1 -> costs price[u] and stops_used unchanged!
    # Moving along edge u->v resets has_bought_here=0!
    # This cleanly models "buying ANY k>=1 units at city u uses exactly 1 stop" in O(1) transitions per state!
    INF = 10**18
    start = (src, init_fuel, 0, 0)
    dist = {start: 0}
    pq = [(0, src, init_fuel, 0, 0)]

    while pq:
        cost, u, fuel, stops, bought = heapq.heappop(pq)
        st = (u, fuel, stops, bought)
        if cost > dist.get(st, INF):
            continue
        if u == dst:
            return cost

        # Transition 1: buy +1 unit of fuel at u
        if fuel < tank_cap:
            nstops = stops if bought else stops + 1
            if nstops <= max_stops:
                ncost = cost + fuel_price[u]
                nst = (u, fuel + 1, nstops, 1)
                if ncost < dist.get(nst, INF):
                    dist[nst] = ncost
                    heapq.heappush(pq, (ncost, u, fuel + 1, nstops, 1))

        # Transition 2: drive along outgoing edge (u, v, fneed, toll)
        for v, fneed, toll in adj[u]:
            if fuel >= fneed:
                ncost = cost + toll
                nst = (v, fuel - fneed, stops, 0)
                if ncost < dist.get(nst, INF):
                    dist[nst] = ncost
                    heapq.heappush(pq, (ncost, v, fuel - fneed, stops, 0))

    return None
""",
    })

    return tasks
