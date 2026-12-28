"""AlgoDebug-Hard Multi-Bug Debugging Part 1 (test_hard_16 .. test_hard_20).

Realistic SWE-style debugging: clean behavioral specifications + production symptom reports
WITHOUT line-level spoilers or `# Bug:` hints in starter_code.
"""

from typing import Dict, List


def get_hard_debug_part1() -> List[Dict]:
    tasks: List[Dict] = []

    # 16. Buggy B-Tree Map
    tasks.append({
        "task_id": "test_hard_16",
        "split": "test_hard",
        "category": "hard_debug",
        "difficulty": "very_hard",
        "entry_point": "BTreeMap",
        "prompt": """Debug and fix `BTreeMap` in the provided code (in-memory B-Tree of minimum degree `t >= 2`).

Specification:
- `put(key, val)`: insert `(key, val)`, or overwrite `val` in-place if `key` already exists anywhere in the tree (leaf or internal node) without creating duplicates.
- `get(key)`: return associated value or `None` if absent.
- `delete(key) -> bool`: remove `key` maintaining all B-Tree invariants (every non-root node has at least `t-1` keys; root collapses to its only child if empty and non-leaf); return `True` if removed, `False` if absent.
- `range_query(lo, hi) -> list[tuple]`: return all `(key, val)` pairs with `lo <= key <= hi` in strictly ascending key order (`[]` if `lo > hi`).

Reported symptoms:
- Under mixed insert/update/delete workloads, range scans return duplicate keys, missing subtrees, or raise `IndexError`, and deleting down to small trees leaves corrupted structure.

Return the COMPLETE fixed Python code for `BTreeMap` (including helper node class).""",
        "starter_code": """class _BNode:
    def __init__(self, leaf: bool = True):
        self.leaf = leaf
        self.keys = []
        self.vals = []
        self.children = []

class BTreeMap:
    def __init__(self, t: int = 2):
        if t < 2:
            raise ValueError("t must be >= 2")
        self.t = t
        self.root = _BNode(leaf=True)

    def get(self, key):
        node = self.root
        while True:
            i = 0
            while i < len(node.keys) and key > node.keys[i]:
                i += 1
            if i < len(node.keys) and node.keys[i] == key:
                return node.vals[i]
            if node.leaf:
                return None
            node = node.children[i]

    def _split_child(self, parent: _BNode, i: int):
        t = self.t
        y = parent.children[i]
        z = _BNode(leaf=y.leaf)
        mid_k = y.keys[t - 1]
        mid_v = y.vals[t - 1]
        z.keys = y.keys[t:]
        z.vals = y.vals[t:]
        y.keys = y.keys[:t - 1]
        y.vals = y.vals[:t - 1]
        if not y.leaf:
            z.children = y.children[t + 1:]
            y.children = y.children[:t]
        parent.keys.insert(i, mid_k)
        parent.vals.insert(i, mid_v)
        parent.children.insert(i + 1, z)

    def put(self, key, val):
        r = self.root
        if len(r.keys) == 2 * self.t - 1:
            s = _BNode(leaf=False)
            s.children.append(r)
            self._split_child(s, 0)
            self.root = s
        self._insert_non_full(self.root, key, val)

    def _insert_non_full(self, node: _BNode, key, val):
        i = len(node.keys) - 1
        if node.leaf:
            while i >= 0 and key < node.keys[i]:
                i -= 1
            if i >= 0 and node.keys[i] == key:
                node.vals[i] = val
                return
            node.keys.insert(i + 1, key)
            node.vals.insert(i + 1, val)
        else:
            while i >= 0 and key < node.keys[i]:
                i -= 1
            i += 1
            if len(node.children[i].keys) == 2 * self.t - 1:
                self._split_child(node, i)
                if key > node.keys[i]:
                    i += 1
            self._insert_non_full(node.children[i], key, val)

    def delete(self, key) -> bool:
        if self.get(key) is None:
            return False
        self._delete(self.root, key)
        return True

    def _delete(self, node: _BNode, key):
        t = self.t
        idx = 0
        while idx < len(node.keys) and node.keys[idx] < key:
            idx += 1
        if idx < len(node.keys) and node.keys[idx] == key:
            if node.leaf:
                node.keys.pop(idx)
                node.vals.pop(idx)
            else:
                if len(node.children[idx].keys) >= t:
                    cur = node.children[idx]
                    while not cur.leaf:
                        cur = cur.children[-1]
                    pk, pv = cur.keys[-1], cur.vals[-1]
                    node.keys[idx], node.vals[idx] = pk, pv
                    self._delete(node.children[idx], pk)
                elif len(node.children[idx + 1].keys) >= t:
                    cur = node.children[idx + 1]
                    while not cur.leaf:
                        cur = cur.children[0]
                    sk, sv = cur.keys[0], cur.vals[0]
                    node.keys[idx], node.vals[idx] = sk, sv
                    self._delete(node.children[idx + 1], sk)
                else:
                    self._merge(node, idx)
                    self._delete(node.children[idx], key)
        else:
            if node.leaf:
                return
            flag = (idx == len(node.keys))
            if len(node.children[idx].keys) < t:
                self._fill(node, idx)
            if flag and idx > len(node.keys):
                self._delete(node.children[idx - 1], key)
            else:
                self._delete(node.children[idx], key)

    def _fill(self, node: _BNode, idx: int):
        if idx > 0 and len(node.children[idx - 1].keys) >= self.t:
            self._borrow_from_prev(node, idx)
        elif idx < len(node.keys) and len(node.children[idx + 1].keys) >= self.t:
            self._borrow_from_next(node, idx)
        else:
            if idx < len(node.keys):
                self._merge(node, idx)
            else:
                self._merge(node, idx - 1)

    def _borrow_from_prev(self, node: _BNode, idx: int):
        child = node.children[idx]
        sib = node.children[idx - 1]
        child.keys.insert(0, node.keys[idx - 1])
        child.vals.insert(0, node.vals[idx - 1])
        node.keys[idx - 1] = sib.keys.pop()
        node.vals[idx - 1] = sib.vals.pop()
        if not child.leaf:
            child.children.append(sib.children.pop())

    def _borrow_from_next(self, node: _BNode, idx: int):
        child = node.children[idx]
        sib = node.children[idx + 1]
        child.keys.append(node.keys[idx])
        child.vals.append(node.vals[idx])
        node.keys[idx] = sib.keys.pop(0)
        node.vals[idx] = sib.vals.pop(0)
        if not child.leaf:
            child.children.insert(0, sib.children.pop(0))

    def _merge(self, node: _BNode, idx: int):
        child = node.children[idx]
        sib = node.children.pop(idx + 1)
        child.keys.append(node.keys.pop(idx))
        child.vals.append(node.vals.pop(idx))
        child.keys.extend(sib.keys)
        child.vals.extend(sib.vals)
        if not child.leaf:
            child.children.extend(sib.children)

    def range_query(self, lo, hi):
        out = []
        def dfs(node: _BNode):
            for i, k in enumerate(node.keys):
                if not node.leaf and k > lo:
                    dfs(node.children[i])
                if lo <= k <= hi:
                    out.append((k, node.vals[i]))
                if k >= hi:
                    return
            if not node.leaf:
                dfs(node.children[-1])
        dfs(self.root)
        return out
""",
        "public_tests": """bt = BTreeMap(t=2)
for k in range(1, 15):
    bt.put(k, k * 10)
bt.put(8, 888)
assert bt.get(8) == 888
assert bt.range_query(7, 10) == [(7, 70), (8, 888), (9, 90), (10, 100)]
assert bt.delete(8) is True and bt.get(8) is None
""",
        "hidden_tests": """bt = BTreeMap(t=2)
ref = {}
for k in [50, 20, 80, 10, 30, 60, 90, 5, 15, 25, 35, 55, 65, 85, 95, 1, 7, 12, 18, 22, 28, 33, 40, 45, 70, 75, 88, 99]:
    bt.put(k, f"v{k}")
    ref[k] = f"v{k}"
# Allow storing falsy values like 0 or "" and verify delete works on falsy values too!
bt.put(20, 0)
ref[20] = 0
bt.put(50, "")
ref[50] = ""
for k in list(ref.keys()):
    if k not in (20, 50):
        bt.put(k, f"u{k}")
        ref[k] = f"u{k}"
assert bt.range_query(0, 100) == sorted(ref.items())
assert bt.range_query(22, 75) == [(k, v) for k, v in sorted(ref.items()) if 22 <= k <= 75]
assert bt.range_query(20, 20) == [(20, 0)]

del_order = [50, 20, 80, 10, 30, 60, 90, 5, 15, 25, 35, 55, 65, 85, 95, 1, 7, 12, 18, 22, 28, 33, 40, 45]
for k in del_order:
    assert bt.delete(k) is True, f"Failed deleting {k}"
    del ref[k]
    assert bt.get(k) is None
    assert bt.range_query(0, 100) == sorted(ref.items())

assert bt.delete(999) is False
for k in range(1, 35):
    bt.put(k, k)
    ref[k] = k
assert bt.range_query(1, 100) == sorted(ref.items())
assert bt.range_query(30, 10) == []
""",
        "gold_solution": """class _BNode:
    def __init__(self, leaf: bool = True):
        self.leaf = leaf
        self.keys = []
        self.vals = []
        self.children = []

class BTreeMap:
    def __init__(self, t: int = 2):
        if t < 2:
            raise ValueError("t must be >= 2")
        self.t = t
        self.root = _BNode(leaf=True)

    def _find_node(self, key):
        node = self.root
        while True:
            i = 0
            while i < len(node.keys) and key > node.keys[i]:
                i += 1
            if i < len(node.keys) and node.keys[i] == key:
                return node, i
            if node.leaf:
                return None, -1
            node = node.children[i]

    def get(self, key):
        node, i = self._find_node(key)
        return None if node is None else node.vals[i]

    def _split_child(self, parent: _BNode, i: int):
        t = self.t
        y = parent.children[i]
        z = _BNode(leaf=y.leaf)
        mid_k = y.keys[t - 1]
        mid_v = y.vals[t - 1]
        z.keys = y.keys[t:]
        z.vals = y.vals[t:]
        y.keys = y.keys[:t - 1]
        y.vals = y.vals[:t - 1]
        if not y.leaf:
            z.children = y.children[t:]
            y.children = y.children[:t]
        parent.keys.insert(i, mid_k)
        parent.vals.insert(i, mid_v)
        parent.children.insert(i + 1, z)

    def put(self, key, val):
        existing, idx = self._find_node(key)
        if existing is not None:
            existing.vals[idx] = val
            return
        r = self.root
        if len(r.keys) == 2 * self.t - 1:
            s = _BNode(leaf=False)
            s.children.append(r)
            self._split_child(s, 0)
            self.root = s
        self._insert_non_full(self.root, key, val)

    def _insert_non_full(self, node: _BNode, key, val):
        i = len(node.keys) - 1
        if node.leaf:
            while i >= 0 and key < node.keys[i]:
                i -= 1
            node.keys.insert(i + 1, key)
            node.vals.insert(i + 1, val)
        else:
            while i >= 0 and key < node.keys[i]:
                i -= 1
            i += 1
            if len(node.children[i].keys) == 2 * self.t - 1:
                self._split_child(node, i)
                if key > node.keys[i]:
                    i += 1
            self._insert_non_full(node.children[i], key, val)

    def delete(self, key) -> bool:
        existing, _ = self._find_node(key)
        if existing is None:
            return False
        self._delete(self.root, key)
        if len(self.root.keys) == 0 and not self.root.leaf:
            self.root = self.root.children[0]
        return True

    def _delete(self, node: _BNode, key):
        t = self.t
        idx = 0
        while idx < len(node.keys) and node.keys[idx] < key:
            idx += 1
        if idx < len(node.keys) and node.keys[idx] == key:
            if node.leaf:
                node.keys.pop(idx)
                node.vals.pop(idx)
            else:
                if len(node.children[idx].keys) >= t:
                    cur = node.children[idx]
                    while not cur.leaf:
                        cur = cur.children[-1]
                    pk, pv = cur.keys[-1], cur.vals[-1]
                    node.keys[idx], node.vals[idx] = pk, pv
                    self._delete(node.children[idx], pk)
                elif len(node.children[idx + 1].keys) >= t:
                    cur = node.children[idx + 1]
                    while not cur.leaf:
                        cur = cur.children[0]
                    sk, sv = cur.keys[0], cur.vals[0]
                    node.keys[idx], node.vals[idx] = sk, sv
                    self._delete(node.children[idx + 1], sk)
                else:
                    self._merge(node, idx)
                    self._delete(node.children[idx], key)
        else:
            if node.leaf:
                return
            flag = (idx == len(node.keys))
            if len(node.children[idx].keys) < t:
                self._fill(node, idx)
            if flag and idx > len(node.keys):
                self._delete(node.children[idx - 1], key)
            else:
                self._delete(node.children[idx], key)

    def _fill(self, node: _BNode, idx: int):
        if idx > 0 and len(node.children[idx - 1].keys) >= self.t:
            self._borrow_from_prev(node, idx)
        elif idx < len(node.keys) and len(node.children[idx + 1].keys) >= self.t:
            self._borrow_from_next(node, idx)
        else:
            if idx < len(node.keys):
                self._merge(node, idx)
            else:
                self._merge(node, idx - 1)

    def _borrow_from_prev(self, node: _BNode, idx: int):
        child = node.children[idx]
        sib = node.children[idx - 1]
        child.keys.insert(0, node.keys[idx - 1])
        child.vals.insert(0, node.vals[idx - 1])
        node.keys[idx - 1] = sib.keys.pop()
        node.vals[idx - 1] = sib.vals.pop()
        if not child.leaf:
            child.children.insert(0, sib.children.pop())

    def _borrow_from_next(self, node: _BNode, idx: int):
        child = node.children[idx]
        sib = node.children[idx + 1]
        child.keys.append(node.keys[idx])
        child.vals.append(node.vals[idx])
        node.keys[idx] = sib.keys.pop(0)
        node.vals[idx] = sib.vals.pop(0)
        if not child.leaf:
            child.children.append(sib.children.pop(0))

    def _merge(self, node: _BNode, idx: int):
        child = node.children[idx]
        sib = node.children.pop(idx + 1)
        child.keys.append(node.keys.pop(idx))
        child.vals.append(node.vals.pop(idx))
        child.keys.extend(sib.keys)
        child.vals.extend(sib.vals)
        if not child.leaf:
            child.children.extend(sib.children)

    def range_query(self, lo, hi):
        if lo > hi:
            return []
        out = []
        def dfs(node: _BNode):
            for i, k in enumerate(node.keys):
                if not node.leaf and k >= lo:
                    dfs(node.children[i])
                if lo <= k <= hi:
                    out.append((k, node.vals[i]))
                if k > hi:
                    return
            if not node.leaf and (not node.keys or node.keys[-1] <= hi):
                dfs(node.children[-1])
        dfs(self.root)
        return out
""",
    })

    # 17. Buggy Raft Consensus State Machine
    tasks.append({
        "task_id": "test_hard_17",
        "split": "test_hard",
        "category": "hard_debug",
        "difficulty": "very_hard",
        "entry_point": "RaftNode",
        "prompt": """Debug and fix `RaftNode` in the provided code so that it strictly obeys the Raft consensus paper (Ongaro & Ousterhout, 2014) for leader election, log replication, term stepping-down, and commit advancement.

Model conventions:
- `self.log` is 1-indexed with sentinel `(0, None)` at index 0; each entry is `(term, command)`.
- `receive_request_vote(term, candidate_id, last_log_index, last_log_term) -> {"term": int, "vote_granted": bool}`
- `receive_append_entries(term, leader_id, prev_log_index, prev_log_term, entries, leader_commit) -> {"term": int, "success": bool, "match_index": int}`
- `handle_append_response(peer, term, success, match_index)`

Reported symptoms:
- Split-brain / safety violations occur under out-of-order RPCs, term changes, stale heartbeats, and leader re-elections across terms.

Return the COMPLETE fixed Python code for `RaftNode`.""",
        "starter_code": """class RaftNode:
    def __init__(self, node_id: str, peers: list):
        self.node_id = node_id
        self.peers = list(peers)
        self.cluster_size = len(self.peers) + 1
        self.current_term = 0
        self.voted_for = None
        self.role = "FOLLOWER"
        self.log = [(0, None)]
        self.commit_index = 0
        self.next_index = {p: 1 for p in self.peers}
        self.match_index = {p: 0 for p in self.peers}

    def last_log_index(self) -> int:
        return len(self.log) - 1

    def last_log_term(self) -> int:
        return self.log[-1][0]

    def become_leader(self, term: int):
        self.current_term = term
        self.role = "LEADER"
        nxt = self.last_log_index() + 1
        self.next_index = {p: nxt for p in self.peers}
        self.match_index = {p: 0 for p in self.peers}

    def client_append(self, command) -> int:
        if self.role != "LEADER":
            raise RuntimeError("Not leader")
        self.log.append((self.current_term, command))
        return self.last_log_index()

    def receive_request_vote(self, term: int, candidate_id: str, last_log_index: int, last_log_term: int) -> dict:
        if term < self.current_term:
            return {"term": self.current_term, "vote_granted": False}
        if term > self.current_term:
            self.current_term = term
        up_to_date = (last_log_index >= self.last_log_index()) and (last_log_term >= self.last_log_term())
        if (self.voted_for is None or self.voted_for == candidate_id) and up_to_date:
            self.voted_for = candidate_id
            return {"term": self.current_term, "vote_granted": True}
        return {"term": self.current_term, "vote_granted": False}

    def receive_append_entries(
        self,
        term: int,
        leader_id: str,
        prev_log_index: int,
        prev_log_term: int,
        entries: list,
        leader_commit: int,
    ) -> dict:
        if term < self.current_term:
            return {"term": self.current_term, "success": False, "match_index": 0}
        if term > self.current_term:
            self.current_term = term
        self.role = "FOLLOWER"
        if prev_log_index > self.last_log_index() or self.log[prev_log_index][0] != prev_log_term:
            return {"term": self.current_term, "success": False, "match_index": 0}
        self.log = self.log[:prev_log_index + 1] + list(entries)
        if leader_commit > self.commit_index:
            self.commit_index = min(leader_commit, self.last_log_index())
        return {"term": self.current_term, "success": True, "match_index": self.last_log_index()}

    def handle_append_response(self, peer: str, term: int, success: bool, match_index: int):
        if term > self.current_term:
            self.current_term = term
            return
        if self.role != "LEADER":
            return
        if success:
            self.match_index[peer] = match_index
            self.next_index[peer] = match_index + 1
            for n in range(self.last_log_index(), self.commit_index, -1):
                replicated = 1 + sum(1 for p in self.peers if self.match_index[p] >= n)
                if replicated > self.cluster_size // 2:
                    self.commit_index = n
                    break
        else:
            self.next_index[peer] = max(1, self.next_index[peer] - 1)
""",
        "public_tests": """n = RaftNode("n1", ["n2", "n3"])
n.log.extend([(1, "a"), (1, "b"), (1, "c")])
resp = n.receive_request_vote(term=2, candidate_id="n2", last_log_index=1, last_log_term=2)
assert resp == {"term": 2, "vote_granted": True}

f = RaftNode("f1", ["n1", "n2"])
f.receive_append_entries(1, "n1", 0, 0, [(1, "x"), (1, "y")], 0)
res_stale = f.receive_append_entries(1, "n1", 0, 0, [(1, "x")], 0)
assert res_stale["success"] is True and len(f.log) == 3 and f.log[2] == (1, "y")
""",
        "hidden_tests": """n = RaftNode("n1", ["n2", "n3"])
assert n.receive_request_vote(1, "n2", 0, 0)["vote_granted"] is True
assert n.receive_request_vote(1, "n3", 0, 0)["vote_granted"] is False
assert n.receive_request_vote(2, "n3", 0, 0)["vote_granted"] is True
n.become_leader(3)
n.handle_append_response("n2", term=5, success=False, match_index=0)
assert n.role == "FOLLOWER" and n.current_term == 5 and n.voted_for is None

e = RaftNode("e1", ["e2", "e3"])
e.log.append((3, "cmd"))
assert e.receive_request_vote(4, "e2", last_log_index=10, last_log_term=2)["vote_granted"] is False
assert e.receive_request_vote(4, "e2", last_log_index=1, last_log_term=3)["vote_granted"] is True

f = RaftNode("f1", ["a", "b"])
f.receive_append_entries(1, "a", 0, 0, [(1, "a"), (1, "b"), (1, "c")], 0)
r1 = f.receive_append_entries(1, "a", 0, 0, [(1, "a")], leader_commit=5)
assert r1["success"] is True and f.commit_index == 1 and len(f.log) == 4 and r1["match_index"] == 1
r2 = f.receive_append_entries(2, "b", 1, 1, [(2, "B2")], leader_commit=2)
assert r2["success"] is True and f.log == [(0, None), (1, "a"), (2, "B2")] and f.commit_index == 2
# Reject negative prev_log_index cleanly
assert f.receive_append_entries(2, "b", -1, 0, [], 0)["success"] is False

ld = RaftNode("L", ["p1", "p2", "p3", "p4"])
ld.log.extend([(1, "c1"), (2, "c2")])
ld.become_leader(4)
ld.handle_append_response("p1", term=4, success=True, match_index=2)
ld.handle_append_response("p2", term=4, success=True, match_index=2)
assert ld.commit_index == 0
idx3 = ld.client_append("c3")
assert idx3 == 3
ld.handle_append_response("p1", term=4, success=True, match_index=3)
ld.handle_append_response("p2", term=4, success=True, match_index=3)
assert ld.commit_index == 3
# Out-of-order response from old term or lower match_index must be ignored/clamped
ld.handle_append_response("p1", term=4, success=True, match_index=1)
assert ld.match_index["p1"] == 3 and ld.next_index["p1"] == 4
ld.handle_append_response("p3", term=2, success=False, match_index=0)
assert ld.next_index["p3"] == 3
""",
        "gold_solution": """class RaftNode:
    def __init__(self, node_id: str, peers: list):
        self.node_id = node_id
        self.peers = list(peers)
        self.cluster_size = len(self.peers) + 1
        self.current_term = 0
        self.voted_for = None
        self.role = "FOLLOWER"
        self.log = [(0, None)]
        self.commit_index = 0
        self.next_index = {p: 1 for p in self.peers}
        self.match_index = {p: 0 for p in self.peers}

    def last_log_index(self) -> int:
        return len(self.log) - 1

    def last_log_term(self) -> int:
        return self.log[-1][0]

    def _step_down(self, new_term: int):
        self.current_term = new_term
        self.role = "FOLLOWER"
        self.voted_for = None

    def become_leader(self, term: int):
        if term > self.current_term:
            self.current_term = term
            self.voted_for = None
        self.role = "LEADER"
        nxt = self.last_log_index() + 1
        self.next_index = {p: nxt for p in self.peers}
        self.match_index = {p: 0 for p in self.peers}

    def client_append(self, command) -> int:
        if self.role != "LEADER":
            raise RuntimeError("Not leader")
        self.log.append((self.current_term, command))
        return self.last_log_index()

    def receive_request_vote(self, term: int, candidate_id: str, last_log_index: int, last_log_term: int) -> dict:
        if term < self.current_term:
            return {"term": self.current_term, "vote_granted": False}
        if term > self.current_term:
            self._step_down(term)
        my_term = self.last_log_term()
        my_idx = self.last_log_index()
        up_to_date = (last_log_term > my_term) or (last_log_term == my_term and last_log_index >= my_idx)
        if (self.voted_for is None or self.voted_for == candidate_id) and up_to_date:
            self.voted_for = candidate_id
            return {"term": self.current_term, "vote_granted": True}
        return {"term": self.current_term, "vote_granted": False}

    def receive_append_entries(
        self,
        term: int,
        leader_id: str,
        prev_log_index: int,
        prev_log_term: int,
        entries: list,
        leader_commit: int,
    ) -> dict:
        if term < self.current_term:
            return {"term": self.current_term, "success": False, "match_index": 0}
        if term > self.current_term:
            self._step_down(term)
        else:
            self.role = "FOLLOWER"

        if prev_log_index < 0 or prev_log_index > self.last_log_index() or self.log[prev_log_index][0] != prev_log_term:
            return {"term": self.current_term, "success": False, "match_index": 0}

        for offset, entry in enumerate(entries):
            pos = prev_log_index + 1 + offset
            if pos < len(self.log):
                if self.log[pos][0] != entry[0]:
                    self.log = self.log[:pos]
                    self.log.extend(entries[offset:])
                    break
            else:
                self.log.extend(entries[offset:])
                break
        last_new_index = prev_log_index + len(entries)
        if leader_commit > self.commit_index:
            self.commit_index = max(self.commit_index, min(leader_commit, last_new_index))
        return {"term": self.current_term, "success": True, "match_index": last_new_index}

    def handle_append_response(self, peer: str, term: int, success: bool, match_index: int):
        if term > self.current_term:
            self._step_down(term)
            return
        if term < self.current_term or self.role != "LEADER":
            return
        if success:
            if match_index > self.match_index[peer]:
                self.match_index[peer] = match_index
            self.next_index[peer] = max(self.next_index[peer], self.match_index[peer] + 1)
            for n in range(self.last_log_index(), self.commit_index, -1):
                if self.log[n][0] != self.current_term:
                    continue
                replicated = 1 + sum(1 for p in self.peers if self.match_index[p] >= n)
                if replicated > self.cluster_size // 2:
                    self.commit_index = n
                    break
        else:
            self.next_index[peer] = max(1, self.next_index[peer] - 1)
""",
    })

    # 18. Buggy Limit Order Book (now with self-trade prevention / duplicate ID / price-time / FOK / empty levels)
    tasks.append({
        "task_id": "test_hard_18",
        "split": "test_hard",
        "category": "hard_debug",
        "difficulty": "very_hard",
        "entry_point": "LimitOrderBook",
        "prompt": """Debug and fix `LimitOrderBook` in the provided code (continuous price-time priority exchange matching engine).

Exchange rules:
- `submit(order_id, side, price, qty, tif="LIMIT") -> list[tuple]`:
  - `side` in `{"BUY", "SELL"}`, `tif` in `{"LIMIT", "IOC", "FOK"}`, `qty > 0`, `price > 0`, and `order_id` must not duplicate an active resting order (raise `ValueError`).
  - Matches crossing resting orders in strict price-time priority (best price first, FIFO within price).
  - Trade tuple is `(taker_id, maker_id, exec_price, fill_qty)` where `exec_price` is the **resting** maker order's price!
  - `FOK` (Fill-Or-Kill) is strictly atomic: either fill 100% of `qty` immediately across crossing levels or execute 0 trades with zero mutation to the resting book.
  - `IOC` fills as much as possible immediately and cancels any unfilled remainder.
  - `LIMIT` rests any unfilled remainder at `price`.
- `modify_qty(order_id, new_qty) -> bool`:
  - If `order_id` not active return `False`.
  - If `new_qty <= 0`, cancel the order and return `True`.
  - Decreasing `qty` preserves FIFO queue priority; increasing `qty` loses time priority (moves to tail of its price level).
- `cancel(order_id) -> bool`, `best_bid() -> int | None`, `best_ask() -> int | None`, `depth(side) -> list[tuple[int, int]]`.

Reported symptoms:
- Production audit found wrong execution prices, broken queue ordering after quantity amendments, stale top-of-book quotes, and partial liquidity drain on rejected FOK orders.

Return the COMPLETE fixed Python code for `LimitOrderBook`.""",
        "starter_code": """from collections import deque

class LimitOrderBook:
    def __init__(self):
        self.bids = {}
        self.asks = {}
        self.orders = {}

    def best_bid(self):
        return max(self.bids.keys()) if self.bids else None

    def best_ask(self):
        return min(self.asks.keys()) if self.asks else None

    def submit(self, order_id: str, side: str, price: int, qty: int, tif: str = "LIMIT") -> list:
        if qty <= 0 or side not in ("BUY", "SELL") or tif not in ("LIMIT", "IOC", "FOK"):
            raise ValueError("Invalid order")
        trades = []
        rem = qty
        opp = self.asks if side == "BUY" else self.bids

        while rem > 0 and opp:
            best_p = min(opp.keys()) if side == "BUY" else max(opp.keys())
            if (side == "BUY" and best_p > price) or (side == "SELL" and best_p < price):
                break
            level = opp[best_p]
            while rem > 0 and level:
                resting = level[0]
                fill = min(rem, resting["qty"])
                trades.append((order_id, resting["id"], price, fill))
                rem -= fill
                resting["qty"] -= fill
                if resting["qty"] == 0:
                    level.popleft()
                    del self.orders[resting["id"]]
            if not level:
                break

        if tif == "FOK" and rem > 0:
            return []

        if tif == "LIMIT" and rem > 0:
            book = self.bids if side == "BUY" else self.asks
            od = {"id": order_id, "side": side, "price": price, "qty": rem}
            book.setdefault(price, deque()).append(od)
            self.orders[order_id] = od
        return trades

    def cancel(self, order_id: str) -> bool:
        od = self.orders.pop(order_id, None)
        if od is None:
            return False
        book = self.bids if od["side"] == "BUY" else self.asks
        level = book[od["price"]]
        for i, item in enumerate(level):
            if item["id"] == order_id:
                del level[i]
                break
        return True

    def modify_qty(self, order_id: str, new_qty: int) -> bool:
        if order_id not in self.orders:
            return False
        if new_qty <= 0:
            return self.cancel(order_id)
        self.orders[order_id]["qty"] = new_qty
        return True

    def depth(self, side: str) -> list:
        book = self.bids if side == "BUY" else self.asks
        prices = sorted(book.keys(), reverse=(side == "BUY"))
        return [(p, sum(o["qty"] for o in book[p])) for p in prices if book[p]]
""",
        "public_tests": """ob = LimitOrderBook()
ob.submit("s1", "SELL", 100, 10)
ob.submit("s2", "SELL", 102, 5)
assert ob.submit("b_fok", "BUY", 102, 20, tif="FOK") == []
assert ob.depth("SELL") == [(100, 10), (102, 5)]
assert ob.submit("b1", "BUY", 105, 10, tif="IOC") == [("b1", "s1", 100, 10)]
assert ob.best_ask() == 102
""",
        "hidden_tests": """ob = LimitOrderBook()
ob.submit("a1", "SELL", 100, 10)
ob.submit("a2", "SELL", 100, 10)
ob.submit("a3", "SELL", 100, 10)
# Duplicate active order_id & non-positive price validation
for bad in [
    lambda: ob.submit("a1", "SELL", 100, 5),
    lambda: ob.submit("x", "BUY", 0, 5),
    lambda: ob.submit("x", "BUY", -10, 5),
]:
    try:
        bad()
        assert False, "Invalid order should raise ValueError"
    except ValueError:
        pass

assert ob.modify_qty("a1", 6) is True
assert ob.modify_qty("a2", 12) is True
trades = ob.submit("b1", "BUY", 100, 14, tif="LIMIT")
assert trades == [("b1", "a1", 100, 6), ("b1", "a3", 100, 8)]
assert ob.depth("SELL") == [(100, 14)]

ob.submit("a4", "SELL", 101, 5)
trades2 = ob.submit("b2", "BUY", 101, 19, tif="FOK")
assert trades2 == [("b2", "a3", 100, 2), ("b2", "a2", 100, 12), ("b2", "a4", 101, 5)]
assert ob.best_ask() is None and ob.depth("SELL") == []

ob.submit("bid1", "BUY", 99, 4)
ob.submit("bid2", "BUY", 98, 5)
t3 = ob.submit("s_ioc", "SELL", 99, 10, tif="IOC")
assert t3 == [("s_ioc", "bid1", 99, 4)]
assert ob.best_bid() == 98 and ob.best_ask() is None
assert ob.modify_qty("bid2", 0) is True
assert ob.best_bid() is None
assert ob.cancel("missing") is False
""",
        "gold_solution": """from collections import deque

class LimitOrderBook:
    def __init__(self):
        self.bids = {}
        self.asks = {}
        self.orders = {}

    def best_bid(self):
        return max(self.bids.keys()) if self.bids else None

    def best_ask(self):
        return min(self.asks.keys()) if self.asks else None

    def _can_fill_all(self, side: str, price: int, qty: int) -> bool:
        opp = self.asks if side == "BUY" else self.bids
        avail = 0
        for p, level in opp.items():
            if (side == "BUY" and p <= price) or (side == "SELL" and p >= price):
                avail += sum(o["qty"] for o in level)
                if avail >= qty:
                    return True
        return False

    def submit(self, order_id: str, side: str, price: int, qty: int, tif: str = "LIMIT") -> list:
        if qty <= 0 or price <= 0 or side not in ("BUY", "SELL") or tif not in ("LIMIT", "IOC", "FOK"):
            raise ValueError("Invalid order")
        if order_id in self.orders:
            raise ValueError(f"Duplicate active order_id: {order_id}")
        if tif == "FOK" and not self._can_fill_all(side, price, qty):
            return []

        trades = []
        rem = qty
        opp = self.asks if side == "BUY" else self.bids

        while rem > 0 and opp:
            best_p = min(opp.keys()) if side == "BUY" else max(opp.keys())
            if (side == "BUY" and best_p > price) or (side == "SELL" and best_p < price):
                break
            level = opp[best_p]
            while rem > 0 and level:
                resting = level[0]
                fill = min(rem, resting["qty"])
                trades.append((order_id, resting["id"], resting["price"], fill))
                rem -= fill
                resting["qty"] -= fill
                if resting["qty"] == 0:
                    level.popleft()
                    del self.orders[resting["id"]]
            if not level:
                del opp[best_p]

        if tif == "LIMIT" and rem > 0:
            book = self.bids if side == "BUY" else self.asks
            od = {"id": order_id, "side": side, "price": price, "qty": rem}
            book.setdefault(price, deque()).append(od)
            self.orders[order_id] = od
        return trades

    def cancel(self, order_id: str) -> bool:
        od = self.orders.pop(order_id, None)
        if od is None:
            return False
        book = self.bids if od["side"] == "BUY" else self.asks
        level = book[od["price"]]
        for i, item in enumerate(level):
            if item["id"] == order_id:
                del level[i]
                break
        if not level:
            del book[od["price"]]
        return True

    def modify_qty(self, order_id: str, new_qty: int) -> bool:
        od = self.orders.get(order_id)
        if od is None:
            return False
        if new_qty <= 0:
            return self.cancel(order_id)
        old_qty = od["qty"]
        od["qty"] = new_qty
        if new_qty > old_qty:
            book = self.bids if od["side"] == "BUY" else self.asks
            level = book[od["price"]]
            for i, item in enumerate(level):
                if item["id"] == order_id:
                    del level[i]
                    break
            level.append(od)
        return True

    def depth(self, side: str) -> list:
        book = self.bids if side == "BUY" else self.asks
        prices = sorted(book.keys(), reverse=(side == "BUY"))
        return [(p, sum(o["qty"] for o in book[p])) for p in prices if book[p]]
""",
    })

    # 19. Buggy Streaming Incremental HTTP/1.1 Parser
    tasks.append({
        "task_id": "test_hard_19",
        "split": "test_hard",
        "category": "hard_debug",
        "difficulty": "very_hard",
        "entry_point": "HTTPChunkedParser",
        "prompt": """Debug and fix `HTTPChunkedParser` in the provided code (streaming incremental HTTP/1.1 request parser following RFC 7230).

Specification:
- `feed(data: bytes) -> list[dict]` accepts arbitrary byte chunks (including 1-byte increments or multi-request pipelined buffers) and returns all newly completed requests in order.
- Each request dict: `{"method": str, "path": str, "version": str, "headers": dict[str, str], "body": bytes}`, with lowercased header keys and stripped values.
- Must support `Content-Length` bodies, `Transfer-Encoding: chunked` (with chunk extensions `;...` and optional trailer headers merged into `headers`), and bodyless requests.
- Follow RFC 7230 framing & security rules: `Transfer-Encoding: chunked` takes precedence over `Content-Length`; duplicate identical `Content-Length` is allowed, while conflicting duplicate `Content-Length`, invalid/negative lengths, malformed chunk sizes, or missing chunk `\\r\\n` delimiters must raise `ValueError`.

Reported symptoms:
- Pipelined requests stall or drop data, chunked streams with extensions/trailers crash, and malformed framing headers pass silently.

Return the COMPLETE fixed Python code for `HTTPChunkedParser`.""",
        "starter_code": """class HTTPChunkedParser:
    def __init__(self):
        self._buf = bytearray()
        self._state = "HEADERS"
        self._req = None
        self._body_len = 0
        self._chunk_rem = 0
        self._chunks = []

    def feed(self, data: bytes) -> list:
        self._buf.extend(data)
        done = []
        if self._state == "HEADERS":
            idx = self._buf.find(b"\\r\\n\\r\\n")
            if idx == -1:
                return done
            raw_head = bytes(self._buf[:idx]).decode("latin-1")
            del self._buf[:idx + 4]
            lines = raw_head.split("\\r\\n")
            parts = lines[0].split(" ")
            if len(parts) != 3:
                raise ValueError("Invalid request line")
            method, path, version = parts
            headers = {}
            for line in lines[1:]:
                if ":" not in line:
                    raise ValueError("Invalid header")
                k, v = line.split(":", 1)
                headers[k.strip().lower()] = v.strip()
            self._req = {"method": method, "path": path, "version": version, "headers": headers, "body": b""}
            if headers.get("transfer-encoding", "").lower() == "chunked":
                self._state = "CHUNK_SIZE"
                self._chunks = []
            elif "content-length" in headers:
                self._body_len = int(headers["content-length"])
                self._state = "BODY"
            else:
                done.append(self._req)
                self._req = None
                return done

        if self._state == "BODY":
            if len(self._buf) >= self._body_len:
                self._req["body"] = bytes(self._buf[:self._body_len])
                del self._buf[:self._body_len]
                done.append(self._req)
                self._req = None
                self._state = "HEADERS"

        if self._state == "CHUNK_SIZE":
            idx = self._buf.find(b"\\r\\n")
            if idx != -1:
                line = bytes(self._buf[:idx]).decode("latin-1")
                del self._buf[:idx + 2]
                size = int(line, 16)
                if size == 0:
                    self._req["body"] = b"".join(self._chunks)
                    done.append(self._req)
                    self._req = None
                    self._state = "HEADERS"
                else:
                    self._chunk_rem = size
                    self._state = "CHUNK_DATA"

        if self._state == "CHUNK_DATA":
            if len(self._buf) >= self._chunk_rem + 2:
                self._chunks.append(bytes(self._buf[:self._chunk_rem]))
                del self._buf[:self._chunk_rem + 2]
                self._state = "CHUNK_SIZE"
        return done
""",
        "public_tests": """p = HTTPChunkedParser()
raw = (
    b"POST /up HTTP/1.1\\r\\nHost: x\\r\\nTransfer-Encoding: chunked\\r\\n\\r\\n"
    b"5;ext=1\\r\\nHello\\r\\n6\\r\\n World\\r\\n0\\r\\nX-Tag: ok\\r\\n\\r\\n"
)
out = []
for i in range(len(raw)):
    out.extend(p.feed(raw[i:i+1]))
assert len(out) == 1 and out[0]["body"] == b"Hello World" and out[0]["headers"]["x-tag"] == "ok"
""",
        "hidden_tests": """stream = (
    b"GET /a HTTP/1.1\\r\\nHost: h\\r\\n\\r\\n"
    b"POST /b HTTP/1.1\\r\\nContent-Length: 4\\r\\nContent-Length: 4\\r\\n\\r\\nabcd"
    b"POST /c HTTP/1.1\\r\\nTransfer-Encoding: chunked\\r\\n\\r\\n"
    b"3;foo=bar;baz\\r\\nfoo\\r\\n0;last\\r\\n\\r\\n"
    b"POST /d HTTP/1.1\\r\\nTransfer-Encoding: gzip, chunked\\r\\nContent-Length: 999\\r\\n\\r\\n"
    b"2\\r\\nhi\\r\\n0\\r\\nTrailer-One: v1\\r\\nTrailer-Two: v2\\r\\n\\r\\n"
)
p1 = HTTPChunkedParser()
res_all = p1.feed(stream)
assert len(res_all) == 4
assert [r["path"] for r in res_all] == ["/a", "/b", "/c", "/d"]
assert [r["body"] for r in res_all] == [b"", b"abcd", b"foo", b"hi"]
assert res_all[3]["headers"]["trailer-one"] == "v1" and res_all[3]["headers"]["trailer-two"] == "v2"

p2 = HTTPChunkedParser()
res_3 = []
for i in range(0, len(stream), 3):
    res_3.extend(p2.feed(stream[i:i+3]))
assert res_3 == res_all

# Conflicting duplicate Content-Length even when Transfer-Encoding is absent; plus bad chunk & framing
for bad in [
    b"POST /x HTTP/1.1\\r\\nContent-Length: 4\\r\\nContent-Length: 5\\r\\n\\r\\nabcde",
    b"POST /x HTTP/1.1\\r\\nContent-Length: -1\\r\\n\\r\\n",
    b"POST /x HTTP/1.1\\r\\nContent-Length: abc\\r\\n\\r\\n",
    b"POST /x HTTP/1.1\\r\\nTransfer-Encoding: chunked\\r\\n\\r\\nZZ\\r\\n",
    b"POST /x HTTP/1.1\\r\\nTransfer-Encoding: chunked\\r\\n\\r\\n-2\\r\\nab\\r\\n",
    b"POST /x HTTP/1.1\\r\\nTransfer-Encoding: chunked\\r\\n\\r\\n2\\r\\nabXX",
]:
    px = HTTPChunkedParser()
    try:
        px.feed(bad)
        assert False, f"Should reject: {bad!r}"
    except ValueError:
        pass
""",
        "gold_solution": """class HTTPChunkedParser:
    def __init__(self):
        self._buf = bytearray()
        self._state = "HEADERS"
        self._req = None
        self._body_len = 0
        self._chunk_rem = 0
        self._chunks = []

    def feed(self, data: bytes) -> list:
        self._buf.extend(data)
        done = []
        while True:
            if self._state == "HEADERS":
                idx = self._buf.find(b"\\r\\n\\r\\n")
                if idx == -1:
                    break
                raw_head = bytes(self._buf[:idx]).decode("latin-1")
                del self._buf[:idx + 4]
                lines = raw_head.split("\\r\\n")
                parts = lines[0].split(" ")
                if len(parts) != 3:
                    raise ValueError("Invalid request line")
                method, path, version = parts
                headers = {}
                cl_vals = []
                for line in lines[1:]:
                    if ":" not in line:
                        raise ValueError("Invalid header")
                    k, v = line.split(":", 1)
                    kl = k.strip().lower()
                    vs = v.strip()
                    if kl == "content-length":
                        cl_vals.append(vs)
                    headers[kl] = vs

                if len(cl_vals) > 1 and len(set(cl_vals)) > 1:
                    raise ValueError("Conflicting Content-Length headers")

                self._req = {"method": method, "path": path, "version": version, "headers": headers, "body": b""}
                te = headers.get("transfer-encoding", "").lower()
                if "chunked" in [x.strip() for x in te.split(",") if x.strip()]:
                    self._state = "CHUNK_SIZE"
                    self._chunks = []
                elif cl_vals:
                    cl_str = cl_vals[0]
                    if not cl_str.isdigit():
                        raise ValueError("Invalid Content-Length")
                    self._body_len = int(cl_str)
                    self._state = "BODY"
                else:
                    done.append(self._req)
                    self._req = None

            elif self._state == "BODY":
                if len(self._buf) < self._body_len:
                    break
                self._req["body"] = bytes(self._buf[:self._body_len])
                del self._buf[:self._body_len]
                done.append(self._req)
                self._req = None
                self._state = "HEADERS"

            elif self._state == "CHUNK_SIZE":
                idx = self._buf.find(b"\\r\\n")
                if idx == -1:
                    break
                line = bytes(self._buf[:idx]).decode("latin-1")
                del self._buf[:idx + 2]
                size_str = line.split(";", 1)[0].strip()
                if not size_str or size_str.startswith(("+", "-")):
                    raise ValueError("Invalid chunk size")
                try:
                    size = int(size_str, 16)
                except ValueError as exc:
                    raise ValueError("Invalid chunk size") from exc
                if size < 0:
                    raise ValueError("Negative chunk size")
                if size == 0:
                    self._state = "TRAILERS"
                else:
                    self._chunk_rem = size
                    self._state = "CHUNK_DATA"

            elif self._state == "CHUNK_DATA":
                if len(self._buf) < self._chunk_rem + 2:
                    break
                if self._buf[self._chunk_rem:self._chunk_rem + 2] != b"\\r\\n":
                    raise ValueError("Missing CRLF after chunk data")
                self._chunks.append(bytes(self._buf[:self._chunk_rem]))
                del self._buf[:self._chunk_rem + 2]
                self._state = "CHUNK_SIZE"

            elif self._state == "TRAILERS":
                if self._buf.startswith(b"\\r\\n"):
                    del self._buf[:2]
                    self._req["body"] = b"".join(self._chunks)
                    done.append(self._req)
                    self._req = None
                    self._state = "HEADERS"
                else:
                    idx = self._buf.find(b"\\r\\n\\r\\n")
                    if idx == -1:
                        break
                    raw_tr = bytes(self._buf[:idx]).decode("latin-1")
                    del self._buf[:idx + 4]
                    for line in raw_tr.split("\\r\\n"):
                        if ":" not in line:
                            raise ValueError("Invalid trailer header")
                        k, v = line.split(":", 1)
                        self._req["headers"][k.strip().lower()] = v.strip()
                    self._req["body"] = b"".join(self._chunks)
                    done.append(self._req)
                    self._req = None
                    self._state = "HEADERS"
        return done
""",
    })

    # 20. Buggy Hierarchical Multi-Tenant Token-Bucket Limiter
    tasks.append({
        "task_id": "test_hard_20",
        "split": "test_hard",
        "category": "hard_debug",
        "difficulty": "very_hard",
        "entry_point": "HierarchicalLimiter",
        "prompt": """Debug and fix `HierarchicalLimiter` in the provided code (hierarchical tree token-bucket rate limiter).

Specification:
- Each tenant has `(rate, capacity, parent, init_ts)` and starts full (`tokens = capacity`).
- `allow(tenant, cost, now) -> bool`: atomically consumes `cost` tokens from `tenant` AND every ancestor up to root (if ANY node lacks tokens, consume ZERO tokens from ALL nodes and return `False`). Raise `ValueError` for `cost < 0`; `cost == 0` always succeeds for a valid tenant.
- `retry_after(tenant, cost, now) -> float`: minimum seconds until `allow(tenant, cost, now + dt)` would succeed, rounded to 6 decimal places (`0.0` if allowed immediately; `float("inf")` if impossible due to capacity limit or zero rate).
- `remaining(tenant, now) -> float`: current available tokens for `tenant` rounded to 6 decimal places.
- Clock skew safety: timestamps earlier than a node's last update must never drain tokens or rewind `last_ts`. Handle tiny floating-point rounding (`1e-9` tolerance).

Reported symptoms:
- Denied child requests leak parent quota, `retry_after` underestimates wait times or crashes with `ZeroDivisionError`, and out-of-order timestamps corrupt balances.

Return the COMPLETE fixed Python code for `HierarchicalLimiter`.""",
        "starter_code": """class HierarchicalLimiter:
    def __init__(self):
        self.nodes = {}

    def add_tenant(self, name: str, rate: float, capacity: float, parent: str = None, init_ts: float = 0.0):
        if parent is not None and parent not in self.nodes:
            raise KeyError(f"Unknown parent: {parent}")
        if rate < 0 or capacity < 0:
            raise ValueError("rate and capacity must be non-negative")
        self.nodes[name] = {
            "rate": float(rate),
            "capacity": float(capacity),
            "tokens": float(capacity),
            "last_ts": float(init_ts),
            "parent": parent,
        }

    def _chain(self, tenant: str) -> list:
        if tenant not in self.nodes:
            raise KeyError(f"Unknown tenant: {tenant}")
        path = []
        cur = tenant
        while cur is not None:
            path.append(cur)
            cur = self.nodes[cur]["parent"]
        return path

    def _refill(self, name: str, now: float):
        nd = self.nodes[name]
        dt = now - nd["last_ts"]
        nd["tokens"] = min(nd["capacity"], nd["tokens"] + dt * nd["rate"])
        nd["last_ts"] = now

    def allow(self, tenant: str, cost: float, now: float) -> bool:
        path = self._chain(tenant)
        for name in reversed(path):
            self._refill(name, now)
            if self.nodes[name]["tokens"] < cost:
                return False
            self.nodes[name]["tokens"] -= cost
        return True

    def retry_after(self, tenant: str, cost: float, now: float) -> float:
        self._refill(tenant, now)
        nd = self.nodes[tenant]
        deficit = cost - nd["tokens"]
        if deficit <= 0:
            return 0.0
        return round(deficit / nd["rate"], 6)

    def remaining(self, tenant: str, now: float) -> float:
        self._refill(tenant, now)
        return round(self.nodes[tenant]["tokens"], 6)
""",
        "public_tests": """lim = HierarchicalLimiter()
lim.add_tenant("root", rate=2.0, capacity=10.0, init_ts=0.0)
lim.add_tenant("a", rate=1.0, capacity=4.0, parent="root", init_ts=0.0)
assert lim.allow("a", 6.0, now=0.0) is False
assert lim.remaining("root", now=0.0) == 10.0
assert lim.retry_after("a", 6.0, now=0.0) == float("inf")
""",
        "hidden_tests": """lim = HierarchicalLimiter()
lim.add_tenant("org", rate=2.0, capacity=10.0, init_ts=0.0)
lim.add_tenant("team", rate=5.0, capacity=10.0, parent="org", init_ts=0.0)
lim.add_tenant("u1", rate=10.0, capacity=8.0, parent="team", init_ts=0.0)
lim.add_tenant("u2", rate=10.0, capacity=8.0, parent="team", init_ts=0.0)

assert lim.allow("u1", 8.0, now=0.0) is True
assert lim.remaining("org", 0.0) == 2.0 and lim.remaining("u1", 0.0) == 0.0

assert lim.allow("u2", 5.0, now=0.0) is False
assert lim.remaining("u2", 0.0) == 8.0 and lim.remaining("team", 0.0) == 2.0 and lim.remaining("org", 0.0) == 2.0
assert lim.retry_after("u2", 5.0, now=0.0) == 1.5

# Backward clock skew must NOT drain tokens or move last_ts backwards!
assert lim.remaining("org", now=-5.0) == 2.0
# Floating-point accumulation test: 0.1 + 0.2 == 0.30000000000000004
assert lim.allow("u2", 5.0, now=1.5) is True
assert lim.remaining("org", 1.5) == 0.0

lim.add_tenant("frozen", rate=0.0, capacity=3.0, parent="org", init_ts=1.5)
assert lim.allow("frozen", 3.0, now=3.0) is True
assert lim.allow("frozen", 1.0, now=10.0) is False
assert lim.retry_after("frozen", 1.0, now=10.0) == float("inf")

# Float precision edge: 3 * (1/3) = 1.0
lim.add_tenant("fp", rate=1.0 / 3.0, capacity=1.0, init_ts=0.0)
assert lim.allow("fp", 1.0, now=0.0) is True
assert lim.allow("fp", 0.3, now=0.9) is True

assert lim.allow("frozen", 0.0, now=10.0) is True
assert lim.retry_after("frozen", 0.0, now=10.0) == 0.0
try:
    lim.allow("u1", -1.0, now=10.0)
    assert False
except ValueError:
    pass
""",
        "gold_solution": """class HierarchicalLimiter:
    _EPS = 1e-9

    def __init__(self):
        self.nodes = {}

    def add_tenant(self, name: str, rate: float, capacity: float, parent: str = None, init_ts: float = 0.0):
        if parent is not None and parent not in self.nodes:
            raise KeyError(f"Unknown parent: {parent}")
        if rate < 0 or capacity < 0:
            raise ValueError("rate and capacity must be non-negative")
        self.nodes[name] = {
            "rate": float(rate),
            "capacity": float(capacity),
            "tokens": float(capacity),
            "last_ts": float(init_ts),
            "parent": parent,
        }

    def _chain(self, tenant: str) -> list:
        if tenant not in self.nodes:
            raise KeyError(f"Unknown tenant: {tenant}")
        path = []
        cur = tenant
        while cur is not None:
            path.append(cur)
            cur = self.nodes[cur]["parent"]
        return path

    def _refill(self, name: str, now: float):
        nd = self.nodes[name]
        if now > nd["last_ts"]:
            dt = now - nd["last_ts"]
            nd["tokens"] = min(nd["capacity"], nd["tokens"] + dt * nd["rate"])
            nd["last_ts"] = float(now)

    def allow(self, tenant: str, cost: float, now: float) -> bool:
        if cost < 0:
            raise ValueError("cost must be non-negative")
        path = self._chain(tenant)
        for name in path:
            self._refill(name, now)
        if cost == 0:
            return True
        for name in path:
            if self.nodes[name]["tokens"] + self._EPS < cost:
                return False
        for name in path:
            self.nodes[name]["tokens"] = max(0.0, self.nodes[name]["tokens"] - cost)
        return True

    def retry_after(self, tenant: str, cost: float, now: float) -> float:
        if cost < 0:
            raise ValueError("cost must be non-negative")
        path = self._chain(tenant)
        for name in path:
            self._refill(name, now)
        if cost == 0:
            return 0.0
        max_wait = 0.0
        for name in path:
            nd = self.nodes[name]
            if cost > nd["capacity"] + self._EPS:
                return float("inf")
            deficit = cost - nd["tokens"]
            if deficit > self._EPS:
                if nd["rate"] <= 0.0:
                    return float("inf")
                wait = deficit / nd["rate"]
                if wait > max_wait:
                    max_wait = wait
        return round(max_wait, 6)

    def remaining(self, tenant: str, now: float) -> float:
        if tenant not in self.nodes:
            raise KeyError(f"Unknown tenant: {tenant}")
        self._refill(tenant, now)
        return round(self.nodes[tenant]["tokens"], 6)
""",
    })

    return tasks
