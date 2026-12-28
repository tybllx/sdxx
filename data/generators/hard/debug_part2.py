"""AlgoDebug-Hard Multi-Bug Debugging Part 2 (test_hard_21 .. test_hard_25)."""

from typing import Dict, List


def get_hard_debug_part2() -> List[Dict]:
    tasks: List[Dict] = []

    # 21. Buggy In-Memory MiniGitRepo (detached HEAD, dirty checkout, LCA merge-base, 3-way merge)
    tasks.append({
        "task_id": "test_hard_21",
        "split": "test_hard",
        "category": "hard_debug",
        "difficulty": "very_hard",
        "entry_point": "MiniGitRepo",
        "prompt": """Debug and fix `MiniGitRepo` in the provided code (in-memory Git-like VCS supporting `write_file`, `delete_file`, `commit`, `create_branch`, `checkout`, `merge`, `status`).

Specification:
- `checkout(target)` accepts a branch name (attached HEAD) or raw commit ID (detached HEAD: `head_branch = None`), and must raise `RuntimeError` without mutating state if the working tree has uncommitted edits relative to the current HEAD commit tree.
- `commit(msg) -> int` advances `head_commit`, and updates `branches[head_branch]` ONLY when attached (never when detached).
- `merge(branch_name) -> tuple[str, int]`: raises `RuntimeError` if detached or dirty; returns `("UP_TO_DATE", head_commit)` or fast-forwards `("FAST_FORWARD", other)` when one tip is an ancestor of the other; otherwise computes the true multi-parent merge-base (maximal common ancestor in the commit DAG, tie-breaking by largest commit ID) and performs an atomic 3-way file-level merge handling additions, edits, identical convergent edits, clean deletions, and raising `RuntimeError` on any divergent edit/delete/add conflict without mutating state.

Reported symptoms:
- Repeated branch merges trigger spurious merge conflicts, file deletions vanish during merges, detached-HEAD commits corrupt `main`, and uncommitted edits get clobbered on branch switch.

Return the COMPLETE fixed Python code for `MiniGitRepo`.""",
        "starter_code": """class MiniGitRepo:
    def __init__(self):
        self.commits = {}          # cid -> {"id": cid, "parents": [...], "msg": str, "tree": dict}
        self.branches = {"main": None}
        self.head_branch = "main"  # str or None if detached
        self.head_commit = None
        self.working = {}
        self._next_id = 1

    def _head_tree(self) -> dict:
        if self.head_commit is None:
            return {}
        return dict(self.commits[self.head_commit]["tree"])

    def write_file(self, path: str, content: str):
        self.working[path] = content

    def delete_file(self, path: str):
        self.working.pop(path, None)

    def commit(self, msg: str) -> int:
        cid = self._next_id
        self._next_id += 1
        parents = [self.head_commit] if self.head_commit is not None else []
        self.commits[cid] = {"id": cid, "parents": parents, "msg": msg, "tree": dict(self.working)}
        self.head_commit = cid
        self.branches[self.head_branch or "main"] = cid
        return cid

    def create_branch(self, name: str):
        if name in self.branches:
            raise ValueError(f"Branch exists: {name}")
        self.branches[name] = self.head_commit

    def checkout(self, target):
        if target in self.branches:
            self.head_branch = target
            self.head_commit = self.branches[target]
        elif target in self.commits:
            self.head_branch = None
            self.head_commit = target
        else:
            raise KeyError(f"Unknown target: {target}")
        self.working = self._head_tree()

    def _ancestors_first_parent(self, cid):
        out = []
        cur = cid
        while cur is not None:
            out.append(cur)
            ps = self.commits[cur]["parents"]
            cur = ps[0] if ps else None
        return out

    def _find_merge_base(self, c1, c2):
        a1 = set(self._ancestors_first_parent(c1))
        for c in self._ancestors_first_parent(c2):
            if c in a1:
                return c
        return None

    def merge(self, branch_name: str):
        if branch_name not in self.branches:
            raise KeyError(f"Unknown branch: {branch_name}")
        other = self.branches[branch_name]
        ours = self.head_commit
        base = self._find_merge_base(ours, other)
        if base == other:
            return ("UP_TO_DATE", ours)
        if base == ours:
            self.head_commit = other
            self.branches[self.head_branch] = other
            self.working = self._head_tree()
            return ("FAST_FORWARD", other)

        base_t = self.commits[base]["tree"] if base is not None else {}
        ours_t = self.commits[ours]["tree"]
        theirs_t = self.commits[other]["tree"]
        merged = dict(ours_t)
        for k, tv in theirs_t.items():
            if k not in ours_t:
                merged[k] = tv
            elif ours_t[k] != tv:
                if base_t.get(k) == ours_t[k]:
                    merged[k] = tv
                elif base_t.get(k) != tv:
                    raise RuntimeError("Merge conflict")
        cid = self._next_id
        self._next_id += 1
        self.commits[cid] = {"id": cid, "parents": [ours, other], "msg": f"merge {branch_name}", "tree": merged}
        self.head_commit = cid
        self.branches[self.head_branch] = cid
        self.working = dict(merged)
        return ("MERGED", cid)
""",
        "public_tests": """r = MiniGitRepo()
r.write_file("a.txt", "v1")
r.write_file("b.txt", "keep")
c1 = r.commit("init")
r.create_branch("feat")
r.checkout("feat")
r.delete_file("b.txt")
r.write_file("c.txt", "new")
c2 = r.commit("feat deletes b")
r.checkout("main")
r.write_file("a.txt", "v2")
c3 = r.commit("main updates a")
kind, mc = r.merge("feat")
assert kind == "MERGED" and r.working == {"a.txt": "v2", "c.txt": "new"}
""",
        "hidden_tests": """# 1. Dirty checkout guard
r = MiniGitRepo()
r.write_file("x", "1")
c1 = r.commit("c1")
r.create_branch("b1")
r.write_file("x", "dirty")
try:
    r.checkout("b1")
    assert False, "Dirty checkout must raise RuntimeError"
except RuntimeError:
    pass
assert r.working == {"x": "dirty"} and r.head_branch == "main"
r.write_file("x", "1")  # clean again

# 2. Detached HEAD commit must NOT mutate 'main' branch!
r.checkout(c1)
assert r.head_branch is None and r.head_commit == c1
r.write_file("detached.txt", "ok")
cd = r.commit("detached commit")
assert r.branches["main"] == c1 and r.head_commit == cd and r.head_branch is None
# Merging in detached HEAD must fail!
try:
    r.merge("b1")
    assert False, "Cannot merge in detached HEAD"
except RuntimeError:
    pass

# 3. Repeated merge tests true multi-parent LCA (merge-base after previous merge!)
r2 = MiniGitRepo()
r2.write_file("f", "v0")
r2.write_file("g", "g0")
r2.commit("base")
r2.create_branch("dev")
r2.checkout("dev")
r2.write_file("f", "v1")
r2.commit("dev f->v1")
r2.checkout("main")
r2.write_file("g", "g1")
r2.commit("main g->g1")
# Merge dev into main -> now main has f=v1, g=g1, parents=[main, dev]
kind1, m1 = r2.merge("dev")
assert kind1 == "MERGED" and r2.working == {"f": "v1", "g": "g1"}
# Now dev updates f from v1 -> v2! True merge-base of main(m1) and dev is dev's old commit (f=v1), NOT root (f=v0)!
# If LCA only walks first-parent of main, it picks root(f=v0) and falsely flags a conflict on f (main=v1 vs dev=v2)!
r2.checkout("dev")
r2.write_file("f", "v2")
r2.commit("dev f->v2")
r2.checkout("main")
kind2, m2 = r2.merge("dev")
assert kind2 == "MERGED" and r2.working == {"f": "v2", "g": "g1"}

# 4. Modify-vs-delete conflict MUST raise atomically without corrupting state
r2.create_branch("bad")
r2.checkout("bad")
r2.delete_file("g")
r2.commit("delete g")
r2.checkout("main")
r2.write_file("g", "g2")
c_before = r2.commit("edit g")
try:
    r2.merge("bad")
    assert False, "Modify-vs-delete must conflict"
except RuntimeError:
    pass
assert r2.head_commit == c_before and r2.working == {"f": "v2", "g": "g2"}

# 5. Fast-forward & up-to-date
r3 = MiniGitRepo()
r3.write_file("a", "1")
r3.commit("init")
r3.create_branch("topic")
r3.checkout("topic")
r3.write_file("a", "2")
c_top = r3.commit("topic")
r3.checkout("main")
assert r3.merge("topic") == ("FAST_FORWARD", c_top)
assert r3.working == {"a": "2"} and r3.branches["main"] == c_top
assert r3.merge("topic") == ("UP_TO_DATE", c_top)
""",
        "gold_solution": """from collections import deque

class MiniGitRepo:
    def __init__(self):
        self.commits = {}
        self.branches = {"main": None}
        self.head_branch = "main"
        self.head_commit = None
        self.working = {}
        self._next_id = 1

    def _head_tree(self) -> dict:
        if self.head_commit is None:
            return {}
        return dict(self.commits[self.head_commit]["tree"])

    def _is_dirty(self) -> bool:
        return self.working != self._head_tree()

    def write_file(self, path: str, content: str):
        self.working[path] = content

    def delete_file(self, path: str):
        self.working.pop(path, None)

    def commit(self, msg: str) -> int:
        cid = self._next_id
        self._next_id += 1
        parents = [self.head_commit] if self.head_commit is not None else []
        self.commits[cid] = {"id": cid, "parents": parents, "msg": msg, "tree": dict(self.working)}
        self.head_commit = cid
        if self.head_branch is not None:
            self.branches[self.head_branch] = cid
        return cid

    def create_branch(self, name: str):
        if name in self.branches:
            raise ValueError(f"Branch exists: {name}")
        self.branches[name] = self.head_commit

    def checkout(self, target):
        if self._is_dirty():
            raise RuntimeError("Working tree dirty")
        if target in self.branches:
            self.head_branch = target
            self.head_commit = self.branches[target]
        elif target in self.commits:
            self.head_branch = None
            self.head_commit = target
        else:
            raise KeyError(f"Unknown target: {target}")
        self.working = self._head_tree()

    def _all_ancestors(self, cid) -> set:
        if cid is None:
            return set()
        seen = {cid}
        q = deque([cid])
        while q:
            u = q.popleft()
            for p in self.commits[u]["parents"]:
                if p not in seen:
                    seen.add(p)
                    q.append(p)
        return seen

    def _find_merge_base(self, c1, c2):
        if c1 is None or c2 is None:
            return None
        anc1 = self._all_ancestors(c1)
        anc2 = self._all_ancestors(c2)
        common = anc1 & anc2
        if not common:
            return None
        # Maximal common ancestors (not a strict ancestor of any other common ancestor)
        strict_anc_of_common = set()
        for c in common:
            for p in self.commits[c]["parents"]:
                if p in common:
                    strict_anc_of_common |= (self._all_ancestors(p) & common)
        lcas = common - strict_anc_of_common
        return max(lcas)

    def merge(self, branch_name: str):
        if self.head_branch is None:
            raise RuntimeError("Cannot merge in detached HEAD")
        if self._is_dirty():
            raise RuntimeError("Working tree dirty")
        if branch_name not in self.branches:
            raise KeyError(f"Unknown branch: {branch_name}")
        other = self.branches[branch_name]
        ours = self.head_commit
        if other is None or other in self._all_ancestors(ours):
            return ("UP_TO_DATE", ours)
        if ours is None or ours in self._all_ancestors(other):
            self.head_commit = other
            self.branches[self.head_branch] = other
            self.working = self._head_tree()
            return ("FAST_FORWARD", other)

        base = self._find_merge_base(ours, other)
        base_t = self.commits[base]["tree"] if base is not None else {}
        ours_t = self.commits[ours]["tree"]
        theirs_t = self.commits[other]["tree"]

        _MISSING = object()
        all_keys = set(base_t) | set(ours_t) | set(theirs_t)
        merged = {}
        for k in all_keys:
            bv = base_t.get(k, _MISSING)
            ov = ours_t.get(k, _MISSING)
            tv = theirs_t.get(k, _MISSING)
            if ov == tv:
                if ov is not _MISSING:
                    merged[k] = ov
            elif ov == bv:
                if tv is not _MISSING:
                    merged[k] = tv
            elif tv == bv:
                if ov is not _MISSING:
                    merged[k] = ov
            else:
                raise RuntimeError(f"Merge conflict on {k}")

        cid = self._next_id
        self._next_id += 1
        self.commits[cid] = {
            "id": cid,
            "parents": [ours, other],
            "msg": f"merge {branch_name}",
            "tree": merged,
        }
        self.head_commit = cid
        self.branches[self.head_branch] = cid
        self.working = dict(merged)
        return ("MERGED", cid)
""",
    })

    # 22. Buggy Dynamic Half-Open Interval Map (split, coalesce, empty guard, clipped query)
    tasks.append({
        "task_id": "test_hard_22",
        "split": "test_hard",
        "category": "hard_debug",
        "difficulty": "very_hard",
        "entry_point": "IntervalMap",
        "prompt": """Debug and fix `IntervalMap` in the provided code (stores non-overlapping half-open integer intervals `[l, r) -> val` in canonical sorted coalesced form).

Invariants:
- Every stored entry `(l, r, val)` satisfies `l < r`.
- Intervals are strictly disjoint and sorted: `r_i <= l_{i+1}`.
- Adjacent intervals with the SAME value MUST be coalesced: never store `(a, m, v)` followed by `(m, b, v)`.

Specification:
- `assign(l, r, val)` and `delete(l, r)` are no-ops when `l >= r`; falsy values like `0` or `""` are valid values distinct from absent `None`.
- `query_range(l, r)` returns clipped sub-intervals `(max(a, l), min(b, r), val)` strictly overlapping `[l, r)` in sorted order (`[]` if `l >= r`).

Reported symptoms:
- Interior updates drop trailing segments, adjacent same-valued spans remain fragmented, boundary queries leak touching segments, and degenerate ranges corrupt internal state.

Return the COMPLETE fixed Python code for `IntervalMap`.""",
        "starter_code": """class IntervalMap:
    def __init__(self):
        self._segs = []  # sorted list of [l, r, val]

    def assign(self, l: int, r: int, val):
        new_segs = []
        inserted = False
        for a, b, v in self._segs:
            if b <= l:
                new_segs.append([a, b, v])
            elif a >= r:
                if not inserted:
                    new_segs.append([l, r, val])
                    inserted = True
                new_segs.append([a, b, v])
            else:
                if a < l:
                    new_segs.append([a, l, v])
                if not inserted:
                    new_segs.append([l, r, val])
                    inserted = True
                elif b > r:
                    new_segs.append([r, b, v])
        if not inserted:
            new_segs.append([l, r, val])
        self._segs = new_segs

    def delete(self, l: int, r: int):
        new_segs = []
        for a, b, v in self._segs:
            if b <= l or a >= r:
                new_segs.append([a, b, v])
            else:
                if a < l:
                    new_segs.append([a, l, v])
                elif b > r:
                    new_segs.append([r, b, v])
        self._segs = new_segs

    def query_point(self, x: int):
        for a, b, v in self._segs:
            if a <= x < b:
                return v
        return None

    def query_range(self, l: int, r: int) -> list:
        out = []
        for a, b, v in self._segs:
            if b >= l and a <= r:
                out.append((a, b, v))
        return out

    def items(self) -> list:
        return [(a, b, v) for a, b, v in self._segs]
""",
        "public_tests": """im = IntervalMap()
im.assign(0, 10, "A")
im.assign(3, 7, "B")  # splits [0,10) into [0,3) A, [3,7) B, [7,10) A!
assert im.items() == [(0, 3, "A"), (3, 7, "B"), (7, 10, "A")]
im.assign(3, 7, "A")  # must coalesce all three back to [(0, 10, "A")]!
assert im.items() == [(0, 10, "A")]
""",
        "hidden_tests": """im = IntervalMap()
# Empty / inverted no-ops
im.assign(5, 5, "X")
im.assign(10, 2, "Y")
im.delete(3, 3)
assert im.items() == []

# Paint, punch interior hole, paint bridge to coalesce across gap!
im.assign(0, 20, 1)
im.delete(5, 15)
assert im.items() == [(0, 5, 1), (15, 20, 1)]
assert im.query_point(4) == 1 and im.query_point(5) is None and im.query_point(15) == 1
# Paint [5, 15) with value 0 (falsy value must work too!)
im.assign(5, 15, 0)
assert im.items() == [(0, 5, 1), (5, 15, 0), (15, 20, 1)]
assert im.query_point(10) == 0
# Overwrite middle [3, 17) with 1 -> coalesces entire [0, 20) into 1!
im.assign(3, 17, 1)
assert im.items() == [(0, 20, 1)]

# Multi-segment overlap, clipped query_range, exact touch exclusion
im.assign(10, 14, 2)
im.assign(14, 18, 2)  # adjacent identical -> [10, 18, 2]
im.assign(18, 25, 3)
assert im.items() == [(0, 10, 1), (10, 18, 2), (18, 25, 3)]
assert im.query_range(10, 18) == [(10, 18, 2)]  # must NOT include [0,10) or [18,25)!
assert im.query_range(8, 20) == [(8, 10, 1), (10, 18, 2), (18, 20, 3)]
assert im.query_range(12, 12) == []
assert im.query_range(15, 10) == []

# Delete spanning multiple segments
im.delete(9, 19)
assert im.items() == [(0, 9, 1), (19, 25, 3)]
""",
        "gold_solution": """class IntervalMap:
    def __init__(self):
        self._segs = []

    def _coalesce(self, segs: list) -> list:
        out = []
        for a, b, v in segs:
            if a >= b:
                continue
            if out and out[-1][1] == a and out[-1][2] == v:
                out[-1][1] = b
            else:
                out.append([a, b, v])
        return out

    def assign(self, l: int, r: int, val):
        if l >= r:
            return
        new_segs = []
        inserted = False
        for a, b, v in self._segs:
            if b <= l:
                new_segs.append([a, b, v])
            elif a >= r:
                if not inserted:
                    new_segs.append([l, r, val])
                    inserted = True
                new_segs.append([a, b, v])
            else:
                if a < l:
                    new_segs.append([a, l, v])
                if not inserted:
                    new_segs.append([l, r, val])
                    inserted = True
                if b > r:
                    new_segs.append([r, b, v])
        if not inserted:
            new_segs.append([l, r, val])
        self._segs = self._coalesce(new_segs)

    def delete(self, l: int, r: int):
        if l >= r:
            return
        new_segs = []
        for a, b, v in self._segs:
            if b <= l or a >= r:
                new_segs.append([a, b, v])
            else:
                if a < l:
                    new_segs.append([a, l, v])
                if b > r:
                    new_segs.append([r, b, v])
        self._segs = self._coalesce(new_segs)

    def query_point(self, x: int):
        for a, b, v in self._segs:
            if a <= x < b:
                return v
            if a > x:
                break
        return None

    def query_range(self, l: int, r: int) -> list:
        if l >= r:
            return []
        out = []
        for a, b, v in self._segs:
            if b <= l:
                continue
            if a >= r:
                break
            cl = max(a, l)
            cr = min(b, r)
            if cl < cr:
                out.append((cl, cr, v))
        return out

    def items(self) -> list:
        return [(a, b, v) for a, b, v in self._segs]
""",
    })

    # 23. Buggy Priority + Resource-Constrained DAG Task Scheduler
    tasks.append({
        "task_id": "test_hard_23",
        "split": "test_hard",
        "category": "hard_debug",
        "difficulty": "very_hard",
        "entry_point": "TaskDAGScheduler",
        "prompt": """Debug and fix `TaskDAGScheduler` in the provided code (discrete-tick priority & multi-resource DAG scheduler with retries, cooldown backoff, backfilling, and transitive cancellation).

Specification:
- Status lifecycle: `"PENDING"` (waiting for ALL `deps` to be `"DONE"`), `"READY"`, `"COOLDOWN"` (waiting until `self.now >= ready_at`), `"RUNNING"`, `"DONE"`, `"FAILED"`, `"CANCELLED"`.
- `schedule() -> list[str]`: considers eligible tasks (`"READY"`, or `"COOLDOWN"` with `ready_at <= self.now`) sorted by `(-priority, deadline, id)`. Starts any task fitting available `(avail_cpu, avail_mem)`, skipping oversized tasks so smaller lower-priority jobs backfill.
- `fail(tid)`: releases resources; if `retries_left > 0`, decrements `retries_left` and moves to `"COOLDOWN"` until `self.now + retry_delay`; else marks `"FAILED"` and transitively cancels unfinished downstream dependents.
- `cancel(tid)`: marks unfinished task `"CANCELLED"` (releasing resources if `"RUNNING"`) and transitively cancels unfinished downstream dependents.

Reported symptoms:
- Diamond tasks launch prematurely, cluster resources leak on failures/cancellations, large jobs head-of-line block smaller jobs, and failed roots leave orphan tasks stuck in `PENDING`.

Return the COMPLETE fixed Python code for `TaskDAGScheduler`.""",
        "starter_code": """class TaskDAGScheduler:
    def __init__(self, total_cpu: int, total_mem: int):
        self.total_cpu = total_cpu
        self.total_mem = total_mem
        self.avail_cpu = total_cpu
        self.avail_mem = total_mem
        self.now = 0
        self.tasks = {}
        self.children = {}

    def add_task(
        self,
        tid: str,
        cpu: int,
        mem: int,
        priority: int = 0,
        deadline: int = 10**9,
        deps: list = (),
        max_retries: int = 0,
        retry_delay: int = 1,
    ):
        deps = list(deps)
        status = "READY" if not deps else "PENDING"
        self.tasks[tid] = {
            "id": tid,
            "cpu": cpu,
            "mem": mem,
            "priority": priority,
            "deadline": deadline,
            "deps": deps,
            "retries_left": max_retries,
            "retry_delay": retry_delay,
            "ready_at": 0,
            "status": status,
        }
        self.children.setdefault(tid, [])
        for d in deps:
            self.children.setdefault(d, []).append(tid)

    def advance_time(self, ticks: int = 1):
        self.now += ticks

    def schedule(self) -> list:
        cands = [t for t in self.tasks.values() if t["status"] == "READY"]
        cands.sort(key=lambda t: (-t["priority"], t["deadline"], t["id"]))
        started = []
        for t in cands:
            if t["cpu"] <= self.avail_cpu and t["mem"] <= self.avail_mem:
                self.avail_cpu -= t["cpu"]
                self.avail_mem -= t["mem"]
                t["status"] = "RUNNING"
                started.append(t["id"])
            else:
                break
        return started

    def complete(self, tid: str):
        t = self.tasks[tid]
        if t["status"] != "RUNNING":
            raise RuntimeError("Task not running")
        t["status"] = "DONE"
        self.avail_cpu += t["cpu"]
        self.avail_mem += t["mem"]
        for ch in self.children.get(tid, []):
            if self.tasks[ch]["status"] == "PENDING":
                self.tasks[ch]["status"] = "READY"

    def fail(self, tid: str):
        t = self.tasks[tid]
        if t["status"] != "RUNNING":
            raise RuntimeError("Task not running")
        if t["retries_left"] > 0:
            t["retries_left"] -= 1
            t["status"] = "READY"
        else:
            t["status"] = "FAILED"

    def cancel(self, tid: str):
        t = self.tasks[tid]
        if t["status"] in ("DONE", "FAILED", "CANCELLED"):
            return
        t["status"] = "CANCELLED"

    def status(self, tid: str) -> str:
        return self.tasks[tid]["status"]
""",
        "public_tests": """s = TaskDAGScheduler(total_cpu=4, total_mem=8)
s.add_task("a", cpu=2, mem=4, priority=5)
s.add_task("b", cpu=2, mem=4, priority=5)
s.add_task("c", cpu=2, mem=4, priority=1, deps=["a", "b"])
assert s.schedule() == ["a", "b"]
s.complete("a")
# c depends on BOTH a and b -> must still be PENDING!
assert s.status("c") == "PENDING"
s.complete("b")
assert s.status("c") == "READY" and s.schedule() == ["c"]
""",
        "hidden_tests": """# 1. Backfilling + priority/deadline/id tie-breaking + retry cooldown + resource release!
s = TaskDAGScheduler(total_cpu=4, total_mem=8)
s.add_task("big", cpu=4, mem=8, priority=10, deadline=100, max_retries=1, retry_delay=3)
s.add_task("med", cpu=3, mem=4, priority=8, deadline=50)
s.add_task("small", cpu=1, mem=2, priority=2, deadline=10)
s.add_task("down1", cpu=1, mem=1, deps=["big"])
s.add_task("down2", cpu=1, mem=1, deps=["down1"])

assert s.schedule() == ["big"]
assert s.avail_cpu == 0 and s.avail_mem == 0

# Fail 'big' @ t=0 -> retries_left 1->0, enters COOLDOWN until t=3, MUST release 4 cpu / 8 mem!
s.fail("big")
assert s.status("big") == "COOLDOWN" and s.avail_cpu == 4 and s.avail_mem == 8
# Schedule @ t=0 -> med (3 cpu) + small (1 cpu) both fit!
assert s.schedule() == ["med", "small"]
s.complete("med")
# Now 3 cpu free; add huge task (4 cpu, prio=9) and tiny (1 cpu, prio=1) -> huge skipped, tiny backfilled!
s.add_task("huge", cpu=4, mem=4, priority=9)
s.add_task("tiny", cpu=1, mem=1, priority=1)
assert s.schedule() == ["tiny"]
s.complete("small")
s.complete("tiny")
assert s.avail_cpu == 4 and s.avail_mem == 8

# At t=2, big is still in COOLDOWN (ready_at=3), so huge (prio 9) runs!
s.advance_time(2)
assert s.schedule() == ["huge"]
s.complete("huge")

# At t=3, big is eligible again -> runs and fails permanently (retries_left==0) -> cancels down1 & down2!
s.advance_time(1)
assert s.schedule() == ["big"]
s.fail("big")
assert s.status("big") == "FAILED"
assert s.avail_cpu == 4 and s.avail_mem == 8
assert s.status("down1") == "CANCELLED" and s.status("down2") == "CANCELLED"

# 2. Cancel running task releases resources AND transitively cancels downstream
s2 = TaskDAGScheduler(total_cpu=2, total_mem=2)
s2.add_task("p", cpu=2, mem=2)
s2.add_task("q", cpu=1, mem=1, deps=["p"])
s2.add_task("r", cpu=1, mem=1, deps=["q"])
assert s2.schedule() == ["p"]
s2.cancel("p")
assert s2.status("p") == "CANCELLED" and s2.status("q") == "CANCELLED" and s2.status("r") == "CANCELLED"
assert s2.avail_cpu == 2 and s2.avail_mem == 2
""",
        "gold_solution": """from collections import deque

class TaskDAGScheduler:
    def __init__(self, total_cpu: int, total_mem: int):
        self.total_cpu = total_cpu
        self.total_mem = total_mem
        self.avail_cpu = total_cpu
        self.avail_mem = total_mem
        self.now = 0
        self.tasks = {}
        self.children = {}

    def add_task(
        self,
        tid: str,
        cpu: int,
        mem: int,
        priority: int = 0,
        deadline: int = 10**9,
        deps: list = (),
        max_retries: int = 0,
        retry_delay: int = 1,
    ):
        deps = list(deps)
        if not deps:
            status = "READY"
        elif any(self.tasks[d]["status"] in ("FAILED", "CANCELLED") for d in deps if d in self.tasks):
            status = "CANCELLED"
        elif all(d in self.tasks and self.tasks[d]["status"] == "DONE" for d in deps):
            status = "READY"
        else:
            status = "PENDING"
        self.tasks[tid] = {
            "id": tid,
            "cpu": cpu,
            "mem": mem,
            "priority": priority,
            "deadline": deadline,
            "deps": deps,
            "retries_left": max_retries,
            "retry_delay": retry_delay,
            "ready_at": 0,
            "status": status,
        }
        self.children.setdefault(tid, [])
        for d in deps:
            self.children.setdefault(d, []).append(tid)

    def advance_time(self, ticks: int = 1):
        self.now += ticks

    def schedule(self) -> list:
        cands = [
            t for t in self.tasks.values()
            if t["status"] == "READY" or (t["status"] == "COOLDOWN" and t["ready_at"] <= self.now)
        ]
        cands.sort(key=lambda t: (-t["priority"], t["deadline"], t["id"]))
        started = []
        for t in cands:
            if t["cpu"] <= self.avail_cpu and t["mem"] <= self.avail_mem:
                self.avail_cpu -= t["cpu"]
                self.avail_mem -= t["mem"]
                t["status"] = "RUNNING"
                started.append(t["id"])
        return started

    def _cancel_downstream(self, root_tid: str):
        q = deque(self.children.get(root_tid, []))
        while q:
            ch = q.popleft()
            ct = self.tasks[ch]
            if ct["status"] in ("DONE", "FAILED", "CANCELLED"):
                continue
            if ct["status"] == "RUNNING":
                self.avail_cpu += ct["cpu"]
                self.avail_mem += ct["mem"]
            ct["status"] = "CANCELLED"
            q.extend(self.children.get(ch, []))

    def complete(self, tid: str):
        t = self.tasks[tid]
        if t["status"] != "RUNNING":
            raise RuntimeError("Task not running")
        t["status"] = "DONE"
        self.avail_cpu += t["cpu"]
        self.avail_mem += t["mem"]
        for ch in self.children.get(tid, []):
            ct = self.tasks[ch]
            if ct["status"] == "PENDING":
                if all(self.tasks[d]["status"] == "DONE" for d in ct["deps"]):
                    ct["status"] = "READY"

    def fail(self, tid: str):
        t = self.tasks[tid]
        if t["status"] != "RUNNING":
            raise RuntimeError("Task not running")
        self.avail_cpu += t["cpu"]
        self.avail_mem += t["mem"]
        if t["retries_left"] > 0:
            t["retries_left"] -= 1
            t["status"] = "COOLDOWN"
            t["ready_at"] = self.now + t["retry_delay"]
        else:
            t["status"] = "FAILED"
            self._cancel_downstream(tid)

    def cancel(self, tid: str):
        t = self.tasks[tid]
        if t["status"] in ("DONE", "FAILED", "CANCELLED"):
            return
        if t["status"] == "RUNNING":
            self.avail_cpu += t["cpu"]
            self.avail_mem += t["mem"]
        t["status"] = "CANCELLED"
        self._cancel_downstream(tid)

    def status(self, tid: str) -> str:
        return self.tasks[tid]["status"]
""",
    })

    # 24. Buggy Write-Ahead Log (WAL) Transactional KV Store with Checkpointing & Crash Recovery
    tasks.append({
        "task_id": "test_hard_24",
        "split": "test_hard",
        "category": "hard_debug",
        "difficulty": "very_hard",
        "entry_point": "WALStore",
        "prompt": """Debug and fix `WALStore` in the provided code (in-memory simulated WAL + checkpoint snapshot engine with CRC32 integrity verification and crash recovery).

Each WAL record is a JSON line prefixed with its hex CRC32 checksum: `f"{crc:08x}|{payload_json}\\n"` where `crc = zlib.crc32(payload_json.encode("utf-8")) & 0xFFFFFFFF`.
Records have monotonic `lsn` (`1, 2, ...`), `tx_id`, `op` in `{"PUT", "DEL", "COMMIT", "ABORT"}`.

Specification:
- Only committed transactions are durable, applied in exact `COMMIT` LSN order (including transactions that began before a checkpoint and committed after it).
- `checkpoint()` captures an immutable snapshot of `self.data` at `checkpoint_lsn = self.next_lsn - 1`.
- `recover()` rebuilds `self.data` from `checkpoint_data` + committed WAL transactions with `commit_lsn > checkpoint_lsn`, safely truncating any torn/corrupted tail record (bad CRC, missing newline/delimiter, or invalid JSON) from `self.wal_lines`, resetting `self.next_lsn = max(checkpoint_lsn, last_valid_lsn) + 1`, and clearing in-flight buffers.

Reported symptoms:
- Recovery crashes on torn WAL tails, resurrects aborted/uncommitted writes, drops transactions straddling checkpoints, and suffers post-checkpoint snapshot aliasing.

Return the COMPLETE fixed Python code for `WALStore`.""",
        "starter_code": """import json
import zlib

class WALStore:
    def __init__(self):
        self.data = {}
        self.wal_lines = []          # list of encoded str lines
        self.checkpoint_data = {}
        self.checkpoint_lsn = 0
        self.next_lsn = 1
        self._active = {}            # tx_id -> list of (op, key, val)

    def _append_record(self, rec: dict) -> int:
        rec["lsn"] = self.next_lsn
        self.next_lsn += 1
        payload = json.dumps(rec, sort_keys=True)
        crc = zlib.crc32(payload.encode("utf-8")) & 0xFFFFFFFF
        self.wal_lines.append(f"{crc:08x}|{payload}\\n")
        return rec["lsn"]

    def begin(self, tx_id: str):
        self._active[tx_id] = []

    def put(self, tx_id: str, key: str, val):
        self._active[tx_id].append(("PUT", key, val))
        self._append_record({"tx": tx_id, "op": "PUT", "k": key, "v": val})

    def delete(self, tx_id: str, key: str):
        self._active[tx_id].append(("DEL", key, None))
        self._append_record({"tx": tx_id, "op": "DEL", "k": key})

    def commit(self, tx_id: str):
        ops = self._active.pop(tx_id)
        self._append_record({"tx": tx_id, "op": "COMMIT"})
        for op, k, v in ops:
            if op == "PUT":
                self.data[k] = v
            else:
                self.data.pop(k, None)

    def abort(self, tx_id: str):
        self._active.pop(tx_id, None)
        self._append_record({"tx": tx_id, "op": "ABORT"})

    def checkpoint(self):
        self.checkpoint_data = self.data
        self.checkpoint_lsn = self.next_lsn - 1

    def recover(self):
        self.data = dict(self.checkpoint_data)
        self._active = {}
        for line in self.wal_lines:
            crc_hex, payload = line.rstrip("\\n").split("|", 1)
            expected = zlib.crc32(payload.encode("utf-8")) & 0xFFFFFFFF
            if int(crc_hex, 16) != expected:
                raise ValueError("Corrupted WAL")
            rec = json.loads(payload)
            if rec["lsn"] < self.checkpoint_lsn:
                continue
            if rec["op"] == "PUT":
                self.data[rec["k"]] = rec["v"]
            elif rec["op"] == "DEL":
                self.data.pop(rec["k"], None)
""",
        "public_tests": """db = WALStore()
db.begin("t1"); db.put("t1", "a", 1); db.commit("t1")
db.begin("t2"); db.put("t2", "a", 999)  # uncommitted crash!
db.begin("t3"); db.put("t3", "b", 2); db.abort("t3")
db.wal_lines.append("deadbeef|{corrupted torn tail\\n")
# Simulate crash (wipe in-memory data) and recover
db.data = {}
db.recover()
assert db.data == {"a": 1}
""",
        "hidden_tests": """# 1. Transaction spanning across checkpoint!
# t1 commits x=10; t2 starts and writes x=20 BEFORE checkpoint, then checkpoint runs, then t2 commits AFTER checkpoint!
db = WALStore()
db.begin("t1"); db.put("t1", "x", 10); db.put("t1", "y", 100); db.commit("t1")
db.begin("t2"); db.put("t2", "x", 20); db.delete("t2", "y")
db.checkpoint()  # checkpoint_data must snapshot {x: 10, y: 100} cleanly!
db.commit("t2")  # commits AFTER checkpoint_lsn!
# Interleaved commits: t3 writes k=3, t4 writes k=4; t4 commits FIRST, then t3 commits SECOND -> final k must be 3!
db.begin("t3"); db.put("t3", "k", 3)
db.begin("t4"); db.put("t4", "k", 4)
db.commit("t4")
db.commit("t3")
# Uncommitted t5 + torn partial write (no pipe separator)
db.begin("t5"); db.put("t5", "k", 999); db.delete("t5", "x")
db.wal_lines.append("00001234|truncated_no_newline")

db.data = {"stale": True}
db.recover()
assert db.data == {"x": 20, "k": 3}

# 2. Continue writing after recovery (next_lsn must be valid and torn tail must have been truncated!)
db.begin("t6"); db.put("t6", "z", 42); db.commit("t6")
db.data = {}
db.recover()
assert db.data == {"x": 20, "k": 3, "z": 42}

# 3. Checkpoint exact LSN boundary: t1 commits at lsn=C, checkpoint at C, then t2 deletes key from checkpoint
db2 = WALStore()
db2.begin("a"); db2.put("a", "p", 1); db2.commit("a")
db2.checkpoint()
db2.begin("b"); db2.delete("b", "p"); db2.commit("b")
db2.data = {}
db2.recover()
assert db2.data == {}
""",
        "gold_solution": """import json
import zlib

class WALStore:
    def __init__(self):
        self.data = {}
        self.wal_lines = []
        self.checkpoint_data = {}
        self.checkpoint_lsn = 0
        self.next_lsn = 1
        self._active = {}

    def _append_record(self, rec: dict) -> int:
        rec["lsn"] = self.next_lsn
        self.next_lsn += 1
        payload = json.dumps(rec, sort_keys=True)
        crc = zlib.crc32(payload.encode("utf-8")) & 0xFFFFFFFF
        self.wal_lines.append(f"{crc:08x}|{payload}\\n")
        return rec["lsn"]

    def begin(self, tx_id: str):
        self._active[tx_id] = []

    def put(self, tx_id: str, key: str, val):
        self._active[tx_id].append(("PUT", key, val))
        self._append_record({"tx": tx_id, "op": "PUT", "k": key, "v": val})

    def delete(self, tx_id: str, key: str):
        self._active[tx_id].append(("DEL", key, None))
        self._append_record({"tx": tx_id, "op": "DEL", "k": key})

    def commit(self, tx_id: str):
        ops = self._active.pop(tx_id)
        self._append_record({"tx": tx_id, "op": "COMMIT"})
        for op, k, v in ops:
            if op == "PUT":
                self.data[k] = v
            else:
                self.data.pop(k, None)

    def abort(self, tx_id: str):
        self._active.pop(tx_id, None)
        self._append_record({"tx": tx_id, "op": "ABORT"})

    def checkpoint(self):
        self.checkpoint_data = dict(self.data)
        self.checkpoint_lsn = self.next_lsn - 1

    def recover(self):
        self.data = dict(self.checkpoint_data)
        self._active = {}
        valid_lines = []
        tx_buf = {}
        last_valid_lsn = self.checkpoint_lsn

        for line in self.wal_lines:
            if not line.endswith("\\n") or "|" not in line:
                break
            crc_hex, payload = line[:-1].split("|", 1)
            try:
                stored_crc = int(crc_hex, 16)
                expected = zlib.crc32(payload.encode("utf-8")) & 0xFFFFFFFF
                if stored_crc != expected:
                    break
                rec = json.loads(payload)
                lsn = rec["lsn"]
                tx = rec["tx"]
                op = rec["op"]
            except Exception:
                break

            valid_lines.append(line)
            if lsn > last_valid_lsn:
                last_valid_lsn = lsn

            if op == "PUT":
                tx_buf.setdefault(tx, []).append(("PUT", rec["k"], rec["v"]))
            elif op == "DEL":
                tx_buf.setdefault(tx, []).append(("DEL", rec["k"], None))
            elif op == "ABORT":
                tx_buf.pop(tx, None)
            elif op == "COMMIT":
                ops = tx_buf.pop(tx, [])
                if lsn > self.checkpoint_lsn:
                    for cop, ck, cv in ops:
                        if cop == "PUT":
                            self.data[ck] = cv
                        else:
                            self.data.pop(ck, None)

        self.wal_lines = valid_lines
        self.next_lsn = last_valid_lsn + 1
""",
    })

    # 25. Buggy Reactive Computation Graph (dynamic deps, diamond glitch-free, cycle & error recovery)
    tasks.append({
        "task_id": "test_hard_25",
        "split": "test_hard",
        "category": "hard_debug",
        "difficulty": "very_hard",
        "entry_point": "ReactiveGraph",
        "prompt": """Debug and fix `ReactiveGraph` in the provided code (fine-grained reactive computation DAG similar to MobX/Signals).

API:
- `set_input(name, val)`: set an input cell; if `val` actually changed (use `!=` or type difference), mark downstream dependents dirty.
- `set_formula(name, fn)`: register a computed cell whose `fn(read)` computes its value by calling `read(dep_name)` for any dynamic dependencies. Must invalidate old cached value and mark downstream dependents dirty.
- `get(name)`: return current value of `name`, recomputing ONLY dirty computed cells lazily (memoized when clean!).
- `eval_count(name)`: total number of times computed cell `name`'s formula function has been invoked.

Reported symptoms:
- Diamond nodes evaluate twice on single input updates (glitches), inactive conditional branches trigger spurious recomputations, and a single cycle or formula exception permanently corrupts the graph (must raise `ValueError("Cycle detected")` on cycles and recover cleanly once fixed; failed formulas must remain dirty while keeping tracked deps).

Return the COMPLETE fixed Python code for `ReactiveGraph`.""",
        "starter_code": """class ReactiveGraph:
    def __init__(self):
        self._inputs = {}
        self._formulas = {}
        self._cache = {}
        self._dirty = set()
        self._deps = {}        # cell -> set of upstream cells it reads
        self._subs = {}        # cell -> set of downstream subscribers
        self._counts = {}
        self._stack = []

    def set_input(self, name: str, val):
        self._formulas.pop(name, None)
        self._inputs[name] = val
        for sub in list(self._subs.get(name, ())):
            self._recompute(sub)

    def set_formula(self, name: str, fn):
        self._inputs.pop(name, None)
        self._formulas[name] = fn
        self._counts.setdefault(name, 0)
        self._dirty.add(name)
        self._recompute(name)

    def _recompute(self, name: str):
        if name not in self._formulas:
            return
        if name in self._stack:
            raise ValueError("Cycle detected")
        self._stack.append(name)
        def read(dep):
            self._deps.setdefault(name, set()).add(dep)
            self._subs.setdefault(dep, set()).add(name)
            return self.get(dep)
        self._counts[name] = self._counts.get(name, 0) + 1
        val = self._formulas[name](read)
        self._stack.pop()
        self._cache[name] = val
        self._dirty.discard(name)
        for sub in list(self._subs.get(name, ())):
            self._recompute(sub)

    def get(self, name: str):
        if name in self._inputs:
            return self._inputs[name]
        if name not in self._formulas:
            raise KeyError(name)
        if name in self._dirty or name not in self._cache:
            self._recompute(name)
        return self._cache[name]

    def eval_count(self, name: str) -> int:
        return self._counts.get(name, 0)
""",
        "public_tests": """g = ReactiveGraph()
g.set_input("a", 2)
g.set_formula("b", lambda r: r("a") * 10)
g.set_formula("c", lambda r: r("a") + 1)
g.set_formula("d", lambda r: r("b") + r("c"))
assert g.get("d") == 23 and g.eval_count("d") == 1
g.set_input("a", 5)
# Lazy + glitch-free: d evaluates ONLY ONCE when read!
assert g.get("d") == 56 and g.eval_count("d") == 2
""",
        "hidden_tests": """# 1. Dynamic conditional dependency unsubscription!
g = ReactiveGraph()
g.set_input("flag", True)
g.set_input("x", 10)
g.set_input("y", 20)
g.set_formula("out", lambda r: r("x") if r("flag") else r("y"))
assert g.get("out") == 10 and g.eval_count("out") == 1
# Changing y while flag=True must NOT recompute out!
g.set_input("y", 25)
assert g.get("out") == 10 and g.eval_count("out") == 1
# Switch branch to False -> now depends on flag & y, NO LONGER on x!
g.set_input("flag", False)
assert g.get("out") == 25 and g.eval_count("out") == 2
g.set_input("x", 999)
assert g.get("out") == 25 and g.eval_count("out") == 2  # x unsubscribed!
g.set_input("y", 30)
assert g.get("out") == 30 and g.eval_count("out") == 3

# 2. Setting input to SAME value does not trigger unnecessary recomputation; batch updates only eval once on get!
g.set_input("y", 30)
assert g.get("out") == 30 and g.eval_count("out") == 3
g.set_input("y", 31)
g.set_input("y", 32)
g.set_input("y", 33)
assert g.eval_count("out") == 3  # still lazy!
assert g.get("out") == 33 and g.eval_count("out") == 4

# 3. Cycle detection & clean recovery after redefining formula!
g2 = ReactiveGraph()
g2.set_formula("p", lambda r: r("q") + 1)
g2.set_formula("q", lambda r: r("p") + 1)
try:
    g2.get("p")
    assert False, "Cycle must raise ValueError"
except ValueError:
    pass
# Break cycle -> must recover cleanly!
g2.set_input("q", 10)
assert g2.get("p") == 11

# 4. Runtime exception inside formula still tracks deps and stays dirty until fixed!
g3 = ReactiveGraph()
g3.set_input("denom", 0)
g3.set_formula("inv", lambda r: 100 // r("denom"))
try:
    g3.get("inv")
    assert False
except ZeroDivisionError:
    pass
g3.set_input("denom", 4)
assert g3.get("inv") == 25
""",
        "gold_solution": """from collections import deque

class ReactiveGraph:
    def __init__(self):
        self._inputs = {}
        self._formulas = {}
        self._cache = {}
        self._dirty = set()
        self._deps = {}
        self._subs = {}
        self._counts = {}
        self._stack = set()

    def _clear_deps(self, name: str):
        for old_dep in self._deps.pop(name, ()):
            subs = self._subs.get(old_dep)
            if subs is not None:
                subs.discard(name)

    def _mark_dirty_downstream(self, root: str):
        q = deque(self._subs.get(root, ()))
        while q:
            cur = q.popleft()
            if cur not in self._dirty:
                self._dirty.add(cur)
                q.extend(self._subs.get(cur, ()))

    def set_input(self, name: str, val):
        was_formula = name in self._formulas
        if was_formula:
            self._formulas.pop(name, None)
            self._clear_deps(name)
            self._cache.pop(name, None)
            self._dirty.discard(name)
        changed = was_formula or (name not in self._inputs) or (self._inputs[name] != val) or (type(self._inputs[name]) is not type(val))
        self._inputs[name] = val
        if changed:
            self._mark_dirty_downstream(name)

    def set_formula(self, name: str, fn):
        self._inputs.pop(name, None)
        self._clear_deps(name)
        self._formulas[name] = fn
        self._counts.setdefault(name, 0)
        self._cache.pop(name, None)
        self._dirty.add(name)
        self._mark_dirty_downstream(name)

    def _recompute(self, name: str):
        if name in self._stack:
            raise ValueError("Cycle detected")
        self._clear_deps(name)
        new_deps = set()
        self._deps[name] = new_deps
        self._stack.add(name)
        try:
            def read(dep):
                new_deps.add(dep)
                self._subs.setdefault(dep, set()).add(name)
                return self.get(dep)
            self._counts[name] = self._counts.get(name, 0) + 1
            val = self._formulas[name](read)
            self._cache[name] = val
            self._dirty.discard(name)
            return val
        except Exception:
            self._cache.pop(name, None)
            self._dirty.add(name)
            raise
        finally:
            self._stack.discard(name)

    def get(self, name: str):
        if name in self._inputs:
            return self._inputs[name]
        if name not in self._formulas:
            raise KeyError(name)
        if name in self._dirty or name not in self._cache:
            return self._recompute(name)
        return self._cache[name]

    def eval_count(self, name: str) -> int:
        return self._counts.get(name, 0)
""",
    })

    return tasks
