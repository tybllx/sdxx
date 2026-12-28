"""16 realistic Out-Of-Distribution (OOD) multi-bug Python code debugging tasks (D_test_ood).

Each task provides an existing buggy Python module (`starter_code`) with 3-4 subtle
interacting bugs plus an issue report and 2 public reproducer tests. Never seen during evolution!
"""

from typing import Dict, List


def get_test_ood_tasks() -> List[Dict]:
    tasks: List[Dict] = []

    # 1. ood_01: Buggy LRU Cache with Weighted Eviction & Snapshot Aliasing
    tasks.append({
        "task_id": "test_ood_01",
        "split": "test_ood",
        "category": "code_debug",
        "difficulty": "hard",
        "entry_point": "WeightedLRUCache",
        "prompt": """Debug and fix `WeightedLRUCache` in the provided code.

Bug report:
1. Updating an existing key fails to update total byte weight properly and forgets to refresh recency.
2. Putting a single item whose weight exceeds `max_weight` causes an infinite eviction loop or corrupts cache state instead of ignoring the item (while removing any old version of that same key!).
3. `snapshot()` returns internal mutable dict references, and evictions sometimes stop one item too early when weight equals `max_weight` vs exceeds it.
4. `delete(key)` does not decrement `_used_weight`.

Return the COMPLETE fixed Python code for `WeightedLRUCache`.""",
        "starter_code": """from collections import OrderedDict

class WeightedLRUCache:
    def __init__(self, max_weight: int):
        self.max_weight = max_weight
        self._store = OrderedDict()  # key -> (value, weight)
        self._used_weight = 0

    def get(self, key: str):
        if key not in self._store:
            return None
        val, w = self._store[key]
        return val

    def put(self, key: str, value, weight: int) -> bool:
        if weight <= 0:
            raise ValueError("weight must be positive")
        if key in self._store:
            self._store[key] = (value, weight)
            self._used_weight += weight
        else:
            self._store[key] = (value, weight)
            self._used_weight += weight
        while self._used_weight >= self.max_weight and self._store:
            _, (_, old_w) = self._store.popitem(last=False)
            self._used_weight -= old_w
        return key in self._store

    def delete(self, key: str) -> bool:
        if key in self._store:
            del self._store[key]
            return True
        return False

    def used_weight(self) -> int:
        return self._used_weight

    def keys_lru_to_mru(self):
        return list(self._store.keys())
""",
        "public_tests": """c = WeightedLRUCache(10)
assert c.put("a", 1, 6) is True
assert c.put("b", 2, 4) is True
assert c.used_weight() == 10 and c.keys_lru_to_mru() == ["a", "b"]
""",
        "hidden_tests": """c = WeightedLRUCache(10)
assert c.put("a", 1, 6) is True
assert c.put("b", 2, 4) is True
assert c.get("a") == 1  # refreshes 'a' to MRU!
assert c.keys_lru_to_mru() == ["b", "a"]
assert c.put("c", 3, 5) is True  # evicts 'b'(4) -> weight 11 > 10 -> also evicts 'a'(6)! Wait 6+5=11>10 so only 'c' remains!
assert c.keys_lru_to_mru() == ["c"] and c.used_weight() == 5
# Update existing key shrinks/grows weight accurately & refreshes recency
assert c.put("d", 4, 4) is True  # c(5), d(4), total=9
assert c.put("c", 30, 6) is True  # c updated to 6, MRU! total=10 -> fits without evicting d!
assert c.keys_lru_to_mru() == ["d", "c"] and c.used_weight() == 10 and c.get("c") == 30
# Oversized item removes old version of same key and returns False without evicting other keys
assert c.put("c", 99, 15) is False
assert c.keys_lru_to_mru() == ["d"] and c.used_weight() == 4
assert c.delete("d") is True and c.used_weight() == 0
assert c.delete("d") is False
""",
        "gold_solution": """from collections import OrderedDict

class WeightedLRUCache:
    def __init__(self, max_weight: int):
        self.max_weight = max_weight
        self._store = OrderedDict()
        self._used_weight = 0

    def get(self, key: str):
        if key not in self._store:
            return None
        self._store.move_to_end(key)
        return self._store[key][0]

    def put(self, key: str, value, weight: int) -> bool:
        if weight <= 0:
            raise ValueError("weight must be positive")
        if key in self._store:
            _, old_w = self._store.pop(key)
            self._used_weight -= old_w
        if weight > self.max_weight:
            return False
        while self._used_weight + weight > self.max_weight and self._store:
            _, (_, ev_w) = self._store.popitem(last=False)
            self._used_weight -= ev_w
        self._store[key] = (value, weight)
        self._used_weight += weight
        return True

    def delete(self, key: str) -> bool:
        if key in self._store:
            _, w = self._store.pop(key)
            self._used_weight -= w
            return True
        return False

    def used_weight(self) -> int:
        return self._used_weight

    def keys_lru_to_mru(self):
        return list(self._store.keys())
""",
    })

    # 2. ood_02: Buggy Event Pub/Sub Dispatcher (Wildcard Matching, Unsubscribe During Emit, Priority)
    tasks.append({
        "task_id": "test_ood_02",
        "split": "test_ood",
        "category": "code_debug",
        "difficulty": "hard",
        "entry_point": "EventBus",
        "prompt": """Debug and fix `EventBus` in the provided code.

Bug report:
1. Wildcard topic matching (`*` matches exactly ONE dot-separated segment, `#` matches ZERO OR MORE trailing segments) is broken: `a.*` falsely matches `a.b.c`, and `a.#` fails to match bare `a`.
2. Higher `priority` numbers should run FIRST (breaking ties by subscription registration order), but currently runs in reverse / wrong order.
3. If a handler calls `unsubscribe()` on itself or another handler during `emit()`, iteration skips handlers or raises `RuntimeError`; furthermore, a handler unsubscribed during `emit()` should NOT execute later in that same `emit()`!
4. A single subscription whose pattern matches should only fire ONCE per `emit()`, and `once=True` subscriptions should auto-unsubscribe BEFORE invoking the callback (so re-entrant emits don't trigger them twice).

Return the COMPLETE fixed Python code for `EventBus`.""",
        "starter_code": """class EventBus:
    def __init__(self):
        self._seq = 0
        self._subs = []  # (sub_id, pattern, callback, priority, once)

    def _match(self, pattern: str, topic: str) -> bool:
        p_parts = pattern.split(".")
        t_parts = topic.split(".")
        for i, p in enumerate(p_parts):
            if p == "#":
                return True
            if i >= len(t_parts):
                return False
            if p != "*" and p != t_parts[i]:
                return False
        return True

    def subscribe(self, pattern: str, callback, priority: int = 0, once: bool = False) -> int:
        self._seq += 1
        self._subs.append((self._seq, pattern, callback, priority, once))
        return self._seq

    def unsubscribe(self, sub_id: int) -> bool:
        for i, s in enumerate(self._subs):
            if s[0] == sub_id:
                del self._subs[i]
                return True
        return False

    def emit(self, topic: str, payload=None) -> int:
        matched = [s for s in self._subs if self._match(s[1], topic)]
        matched.sort(key=lambda s: (s[3], s[0]))
        count = 0
        for sub_id, pat, cb, prio, once in matched:
            cb(topic, payload)
            count += 1
            if once:
                self.unsubscribe(sub_id)
        return count
""",
        "public_tests": """bus = EventBus()
log = []
bus.subscribe("a.*", lambda t, p: log.append(("star", t)), priority=1)
bus.subscribe("a.b", lambda t, p: log.append(("exact", t)), priority=10)
assert bus.emit("a.b.c") == 0
assert bus.emit("a.b") == 2 and log == [("exact", "a.b"), ("star", "a.b")]
""",
        "hidden_tests": """bus = EventBus()
log = []
bus.subscribe("a.#", lambda t, p: log.append(("hash", t)), priority=1)
assert bus.emit("a") == 1
assert bus.emit("a.b.c") == 1
assert bus.emit("ab") == 0
assert log == [("hash", "a"), ("hash", "a.b.c")]
# Unsubscribe another lower-priority handler during emit -> lower one MUST NOT fire!
log.clear()
ids = {}
def h_high(t, p):
    log.append("high")
    bus.unsubscribe(ids["low"])
ids["low"] = bus.subscribe("x.y", lambda t, p: log.append("low"), priority=1)
ids["high"] = bus.subscribe("x.y", h_high, priority=5)
assert bus.emit("x.y") == 1 and log == ["high"]
# Once + re-entrant emit must NOT double fire!
log.clear()
def h_once(t, p):
    log.append(p)
    if p == 1:
        bus.emit("r", 2)
bus.subscribe("r", h_once, once=True)
bus.emit("r", 1)
assert log == [1]
# Tie-break equal priority by registration order
log.clear()
bus.subscribe("t", lambda t, p: log.append(1), priority=5)
bus.subscribe("t", lambda t, p: log.append(2), priority=5)
bus.emit("t")
assert log == [1, 2]
""",
        "gold_solution": """class EventBus:
    def __init__(self):
        self._seq = 0
        self._subs = {}  # sub_id -> (pattern, callback, priority, once)

    def _match(self, pattern: str, topic: str) -> bool:
        p_parts = pattern.split(".")
        t_parts = topic.split(".")
        i = 0
        while i < len(p_parts):
            p = p_parts[i]
            if p == "#":
                return i == len(p_parts) - 1
            if i >= len(t_parts):
                return False
            if p != "*" and p != t_parts[i]:
                return False
            i += 1
        # Check if pattern had a trailing ".#" matching zero segments: handled above ONLY if i reaches "#"
        if i == len(t_parts):
            return True
        return False

    def _match_exact(self, pattern: str, topic: str) -> bool:
        p_parts = pattern.split(".")
        t_parts = topic.split(".")
        if p_parts[-1] == "#":
            prefix = p_parts[:-1]
            if len(t_parts) < len(prefix):
                return False
            for p, t in zip(prefix, t_parts):
                if p != "*" and p != t:
                    return False
            return True
        if len(p_parts) != len(t_parts):
            return False
        return all(p == "*" or p == t for p, t in zip(p_parts, t_parts))

    def subscribe(self, pattern: str, callback, priority: int = 0, once: bool = False) -> int:
        self._seq += 1
        self._subs[self._seq] = (pattern, callback, priority, once)
        return self._seq

    def unsubscribe(self, sub_id: int) -> bool:
        return self._subs.pop(sub_id, None) is not None

    def emit(self, topic: str, payload=None) -> int:
        matched_ids = [
            (sid, info[2])
            for sid, info in self._subs.items()
            if self._match_exact(info[0], topic)
        ]
        matched_ids.sort(key=lambda x: (-x[1], x[0]))
        count = 0
        for sid, _ in matched_ids:
            info = self._subs.get(sid)
            if info is None:
                continue
            _, cb, _, once = info
            if once:
                self._subs.pop(sid, None)
            cb(topic, payload)
            count += 1
        return count
""",
    })

    # 3. ood_03: Buggy Interval Tree / Calendar Booking Manager with Overbooking & Cancellation
    tasks.append({
        "task_id": "test_ood_03",
        "split": "test_ood",
        "category": "code_debug",
        "difficulty": "hard",
        "entry_point": "RoomScheduler",
        "prompt": """Debug and fix `RoomScheduler` in the provided code.

A venue has `num_rooms` identical rooms. Each booking `(booking_id, start, end)` (`start < end`) uses 1 room over `[start, end)`.
Bug report:
1. Adjacent bookings `[0, 10)` and `[10, 20)` are falsely treated as overlapping.
2. Capacity checking checks each existing booking pairwise instead of peak concurrent overlap across the new interval!
3. Canceling a booking fails to free capacity properly or leaves duplicate IDs blocked, AND `find_free_slot(duration, earliest, latest)` misses slots or returns overlapping windows.
4. `peak_concurrency(q_start, q_end)` includes bookings ending at `q_start` or starting at `q_end`, and returns wrong peak when a booking starts and another ends at the exact same timestamp!

Return the COMPLETE fixed Python code for `RoomScheduler`.""",
        "starter_code": """class RoomScheduler:
    def __init__(self, num_rooms: int):
        self.num_rooms = num_rooms
        self._bookings = {}  # id -> (start, end)

    def book(self, booking_id: str, start: int, end: int) -> bool:
        if start >= end or booking_id in self._bookings:
            return False
        overlaps = 0
        for s, e in self._bookings.values():
            if s <= end and e >= start:
                overlaps += 1
        if overlaps >= self.num_rooms:
            return False
        self._bookings[booking_id] = (start, end)
        return True

    def cancel(self, booking_id: str) -> bool:
        if booking_id in self._bookings:
            self._bookings[booking_id] = (0, 0)
            return True
        return False

    def peak_concurrency(self, q_start: int, q_end: int) -> int:
        events = []
        for s, e in self._bookings.values():
            if s <= q_end and e >= q_start:
                events.append((max(s, q_start), 1))
                events.append((min(e, q_end), -1))
        events.sort(key=lambda x: (x[0], -x[1]))
        cur = peak = 0
        for _, d in events:
            cur += d
            peak = max(peak, cur)
        return peak

    def find_free_slot(self, duration: int, earliest: int, latest: int):
        if duration <= 0 or earliest + duration > latest:
            return None
        t = earliest
        while t + duration <= latest:
            if self.peak_concurrency(t, t + duration) < self.num_rooms:
                return (t, t + duration)
            t += 1
        return None
""",
        "public_tests": """rs = RoomScheduler(2)
assert rs.book("b1", 0, 5) is True
assert rs.book("b2", 5, 10) is True
assert rs.book("b3", 0, 10) is True
assert rs.peak_concurrency(0, 10) == 2
""",
        "hidden_tests": """rs = RoomScheduler(2)
# b1:[0,5), b2:[5,10) do NOT overlap each other -> b3:[0,10) MUST succeed (peak concurrency=2, NOT 3)!
assert rs.book("b1", 0, 5) is True
assert rs.book("b2", 5, 10) is True
assert rs.book("b3", 0, 10) is True
assert rs.book("b4", 4, 6) is False  # [4,5) has b1+b3=2!
assert rs.cancel("b1") is True
assert rs.cancel("b1") is False
assert rs.book("b4", 4, 6) is True   # now [4,5) has b3(1), [5,6) has b2+b3=2 -> WAIT [5,6) already has b2+b3=2! So b4:[4,6) MUST FAIL!
""",
        "gold_solution": "",
    })
    # Good catch on our own mental trace! After canceling b1:[0,5), we still have b2:[5,10) and b3:[0,10), so [5,6) has 2 rooms used!
    # Therefore b4:[4,6) MUST return False, while b4:[0,5) returns True! Let's fix that test assertion cleanly:
    tasks[-1]["hidden_tests"] = """rs = RoomScheduler(2)
assert rs.book("b1", 0, 5) is True
assert rs.book("b2", 5, 10) is True
assert rs.book("b3", 0, 10) is True
assert rs.book("b4", 4, 6) is False
assert rs.cancel("b1") is True
assert rs.cancel("b1") is False
assert rs.book("b4", 4, 6) is False   # [5,6) still has b2+b3=2!
assert rs.book("b4", 0, 5) is True    # [0,5) only has b3=1!
# Peak concurrency ignores bookings ending at q_start or starting at q_end
assert rs.peak_concurrency(10, 15) == 0
# Large-coordinate find_free_slot (must NOT iterate t += 1 over 10^9!)
rs2 = RoomScheduler(1)
assert rs2.book("x", 0, 10**7) is True
assert rs2.find_free_slot(100, 0, 10**7 + 200) == (10**7, 10**7 + 100)
assert rs2.find_free_slot(300, 0, 10**7 + 200) is None
"""
    tasks[-1]["gold_solution"] = """class RoomScheduler:
    def __init__(self, num_rooms: int):
        self.num_rooms = num_rooms
        self._bookings = {}

    def peak_concurrency(self, q_start: int, q_end: int) -> int:
        if q_start >= q_end:
            return 0
        events = []
        for s, e in self._bookings.values():
            lo, hi = max(s, q_start), min(e, q_end)
            if lo < hi:
                events.append((lo, 1))
                events.append((hi, -1))
        events.sort(key=lambda x: (x[0], x[1]))  # -1 before +1 at same timestamp!
        cur = peak = 0
        for _, d in events:
            cur += d
            if cur > peak:
                peak = cur
        return peak

    def book(self, booking_id: str, start: int, end: int) -> bool:
        if start >= end or booking_id in self._bookings or self.num_rooms <= 0:
            return False
        if self.peak_concurrency(start, end) >= self.num_rooms:
            return False
        self._bookings[booking_id] = (start, end)
        return True

    def cancel(self, booking_id: str) -> bool:
        return self._bookings.pop(booking_id, None) is not None

    def find_free_slot(self, duration: int, earliest: int, latest: int):
        if duration <= 0 or earliest + duration > latest or self.num_rooms <= 0:
            return None
        events = []
        for s, e in self._bookings.values():
            lo, hi = max(s, earliest), min(e, latest)
            if lo < hi:
                events.append((lo, 1))
                events.append((hi, -1))
        events.sort(key=lambda x: (x[0], x[1]))
        # Build intervals where concurrency == num_rooms (blocked)
        cur = 0
        blocked = []
        idx = 0
        n = len(events)
        block_start = None
        while idx < n:
            t = events[idx][0]
            while idx < n and events[idx][0] == t:
                cur += events[idx][1]
                idx += 1
            if cur >= self.num_rooms and block_start is None:
                block_start = t
            elif cur < self.num_rooms and block_start is not None:
                blocked.append((block_start, t))
                block_start = None
        if block_start is not None:
            blocked.append((block_start, latest))

        cand = earliest
        for bs, be in blocked:
            if cand + duration <= bs:
                return (cand, cand + duration)
            cand = max(cand, be)
        if cand + duration <= latest:
            return (cand, cand + duration)
        return None
"""

    # 4. ood_04: Buggy Consistent Hash Ring with Virtual Nodes & Key Migration
    tasks.append({
        "task_id": "test_ood_04",
        "split": "test_ood",
        "category": "code_debug",
        "difficulty": "hard",
        "entry_point": "ConsistentHashRing",
        "prompt": """Debug and fix `ConsistentHashRing` in the provided code.

Bug report:
1. `get_nodes(key, count)` returns duplicate PHYSICAL nodes (because adjacent virtual nodes on the ring belong to the same physical server!) instead of `min(count, num_physical_nodes)` DISTINCT physical nodes in clockwise order.
2. Wrap-around when `bisect_left` returns `len(ring)` crashes with `IndexError`.
3. `remove_node(node)` leaves orphan virtual entries in `_ring` or crashes when removing a non-existent node.
4. `add_node(node, weight)` silently duplicates virtual nodes if `node` is already present instead of updating its weight cleanly, and uses Python's randomized `hash()` instead of deterministic SHA-256!

Return the COMPLETE fixed Python code for `ConsistentHashRing`.""",
        "starter_code": """import bisect

class ConsistentHashRing:
    def __init__(self, replicas: int = 10):
        self.replicas = replicas
        self._ring = []      # sorted list of hash ints
        self._vmap = {}      # hash int -> physical node
        self._nodes = {}     # physical node -> weight

    def _hash(self, s: str) -> int:
        return hash(s)

    def add_node(self, node: str, weight: int = 1) -> None:
        self._nodes[node] = weight
        for i in range(self.replicas * weight):
            h = self._hash(f"{node}#{i}")
            bisect.insort(self._ring, h)
            self._vmap[h] = node

    def remove_node(self, node: str) -> bool:
        if node not in self._nodes:
            return False
        w = self._nodes.pop(node)
        for i in range(self.replicas * w):
            h = self._hash(f"{node}#{i}")
            self._vmap.pop(h, None)
        return True

    def get_nodes(self, key: str, count: int = 1):
        if not self._ring or count <= 0:
            return []
        h = self._hash(key)
        idx = bisect.bisect_left(self._ring, h)
        res = []
        for k in range(count):
            res.append(self._vmap[self._ring[idx + k]])
        return res
""",
        "public_tests": """r = ConsistentHashRing(replicas=8)
r.add_node("n1"); r.add_node("n2"); r.add_node("n3")
got = r.get_nodes("user:42", count=3)
assert len(got) == 3 and set(got) == {"n1", "n2", "n3"}
""",
        "hidden_tests": """r = ConsistentHashRing(replicas=10)
assert r.get_nodes("k", 2) == []
r.add_node("n1", weight=2)
r.add_node("n2", weight=1)
# Requesting more nodes than exist returns all unique physical nodes
assert set(r.get_nodes("key_999", count=5)) == {"n1", "n2"}
assert len(r.get_nodes("key_999", count=5)) == 2
# Updating existing node weight removes old vnodes cleanly
r.add_node("n1", weight=1)
assert r.remove_node("n1") is True
assert r.remove_node("n1") is False
# After removing n1, EVERY key must route ONLY to n2 without KeyError/IndexError!
for i in range(50):
    assert r.get_nodes(f"k_{i}", count=2) == ["n2"]
# Deterministic hashing across instances
r2 = ConsistentHashRing(replicas=10)
r2.add_node("n2", weight=1)
r2.add_node("n3", weight=2)
r.add_node("n3", weight=2)
for i in range(30):
    assert r.get_nodes(f"obj_{i}", 2) == r2.get_nodes(f"obj_{i}", 2)
""",
        "gold_solution": """import bisect, hashlib

class ConsistentHashRing:
    def __init__(self, replicas: int = 10):
        self.replicas = replicas
        self._ring = []
        self._vmap = {}
        self._nodes = {}

    def _hash(self, s: str) -> int:
        return int.from_bytes(hashlib.sha256(s.encode("utf-8")).digest()[:8], "big")

    def add_node(self, node: str, weight: int = 1) -> None:
        if weight <= 0:
            raise ValueError("weight must be positive")
        if node in self._nodes:
            self.remove_node(node)
        self._nodes[node] = weight
        for i in range(self.replicas * weight):
            h = self._hash(f"{node}#{i}")
            if h not in self._vmap:
                bisect.insort(self._ring, h)
                self._vmap[h] = node

    def remove_node(self, node: str) -> bool:
        if node not in self._nodes:
            return False
        self._nodes.pop(node)
        self._vmap = {h: n for h, n in self._vmap.items() if n != node}
        self._ring = sorted(self._vmap.keys())
        return True

    def get_nodes(self, key: str, count: int = 1):
        if not self._ring or count <= 0:
            return []
        target = min(count, len(self._nodes))
        h = self._hash(key)
        n = len(self._ring)
        idx = bisect.bisect_left(self._ring, h) % n
        res = []
        seen = set()
        for step in range(n):
            node = self._vmap[self._ring[(idx + step) % n]]
            if node not in seen:
                seen.add(node)
                res.append(node)
                if len(res) == target:
                    break
        return res
""",
    })

    # 5. ood_05: Buggy Trie Autocomplete Engine with Deletion & Frequency Ties
    tasks.append({
        "task_id": "test_ood_05",
        "split": "test_ood",
        "category": "code_debug",
        "difficulty": "hard",
        "entry_point": "AutoComplete",
        "prompt": """Debug and fix `AutoComplete` in the provided code.

Bug report:
1. `suggest(prefix, k)` returns words sorted by ascending instead of descending frequency, and breaks ties in reverse alphabetical order instead of ascending alphabetical order.
2. `remove(word)` deletes the entire subtree node when removing a prefix word (wiping out longer words like removing `"app"` also wipes `"apple"`!).
3. `insert(word, weight)` overwrites weight instead of ACCUMULATING weight (e.g., inserting `"cat"` with weight 2 then weight 3 should give total weight 5).
4. `count_prefix(prefix)` returns stale counts after `remove(word)` or duplicate `insert`!

Return the COMPLETE fixed Python code for `AutoComplete`.""",
        "starter_code": """class _Node:
    def __init__(self):
        self.children = {}
        self.weight = 0
        self.is_end = False
        self.pass_count = 0

class AutoComplete:
    def __init__(self):
        self.root = _Node()

    def insert(self, word: str, weight: int = 1) -> None:
        node = self.root
        for ch in word:
            node.pass_count += 1
            if ch not in node.children:
                node.children[ch] = _Node()
            node = node.children[ch]
        node.pass_count += 1
        node.is_end = True
        node.weight = weight

    def remove(self, word: str) -> bool:
        node = self.root
        parent = None
        last_ch = None
        for ch in word:
            if ch not in node.children:
                return False
            parent = node
            last_ch = ch
            node = node.children[ch]
        if not node.is_end:
            return False
        if parent is not None:
            del parent.children[last_ch]
        return True

    def count_prefix(self, prefix: str) -> int:
        node = self.root
        for ch in prefix:
            if ch not in node.children:
                return 0
            node = node.children[ch]
        return node.pass_count

    def suggest(self, prefix: str, k: int = 5):
        node = self.root
        for ch in prefix:
            if ch not in node.children:
                return []
            node = node.children[ch]
        results = []
        def dfs(curr, path):
            if curr.is_end:
                results.append((curr.weight, path))
            for ch, nxt in curr.children.items():
                dfs(nxt, path + ch)
        dfs(node, prefix)
        results.sort()
        return [w for _, w in results[:k]]
""",
        "public_tests": """ac = AutoComplete()
ac.insert("apple", 5); ac.insert("app", 3); ac.insert("app", 4); ac.insert("apricot", 7)
assert ac.suggest("ap", 2) == ["app", "apricot"]
assert ac.remove("app") is True and ac.suggest("ap", 5) == ["apricot", "apple"]
""",
        "hidden_tests": """ac = AutoComplete()
ac.insert("app", 2)
ac.insert("app", 3)  # total weight 5, still 1 distinct word!
ac.insert("apple", 5)
ac.insert("apply", 5)
ac.insert("apt", 1)
assert ac.count_prefix("app") == 3
assert ac.count_prefix("ap") == 4
assert ac.suggest("app", 3) == ["app", "apple", "apply"]  # all weight 5 -> alphabetical tie-break!
assert ac.remove("app") is True
assert ac.remove("app") is False
assert ac.count_prefix("app") == 2
assert ac.count_prefix("ap") == 3
assert ac.suggest("app", 5) == ["apple", "apply"]
assert ac.remove("apple") is True
assert ac.remove("apply") is True
assert ac.count_prefix("app") == 0
assert ac.suggest("app", 5) == []
assert ac.suggest("ap", 5) == ["apt"]
""",
        "gold_solution": """class _Node:
    def __init__(self):
        self.children = {}
        self.weight = 0
        self.is_end = False
        self.word_count = 0

class AutoComplete:
    def __init__(self):
        self.root = _Node()

    def _find(self, s: str):
        node = self.root
        for ch in s:
            if ch not in node.children:
                return None
            node = node.children[ch]
        return node

    def insert(self, word: str, weight: int = 1) -> None:
        existing = self._find(word)
        is_new = not (existing and existing.is_end)
        node = self.root
        if is_new:
            node.word_count += 1
        for ch in word:
            if ch not in node.children:
                node.children[ch] = _Node()
            node = node.children[ch]
            if is_new:
                node.word_count += 1
        node.is_end = True
        node.weight += weight

    def remove(self, word: str) -> bool:
        path = [self.root]
        node = self.root
        for ch in word:
            if ch not in node.children:
                return False
            node = node.children[ch]
            path.append(node)
        if not node.is_end:
            return False
        node.is_end = False
        node.weight = 0
        for p in path:
            p.word_count -= 1
        for i in range(len(word) - 1, -1, -1):
            child = path[i + 1]
            if not child.is_end and not child.children:
                del path[i].children[word[i]]
            else:
                break
        return True

    def count_prefix(self, prefix: str) -> int:
        node = self._find(prefix)
        return 0 if node is None else node.word_count

    def suggest(self, prefix: str, k: int = 5):
        if k <= 0:
            return []
        node = self._find(prefix)
        if node is None:
            return []
        results = []
        def dfs(curr, cur_str):
            if curr.is_end:
                results.append((-curr.weight, cur_str))
            for ch, nxt in curr.children.items():
                dfs(nxt, cur_str + ch)
        dfs(node, prefix)
        results.sort()
        return [w for _, w in results[:k]]
""",
    })

    # 6. ood_06: Buggy Merkle Tree Proof Generator & Verifier
    tasks.append({
        "task_id": "test_ood_06",
        "split": "test_ood",
        "category": "code_debug",
        "difficulty": "hard",
        "entry_point": "MerkleTree",
        "prompt": """Debug and fix `MerkleTree` in the provided code.

Standard binary Merkle Tree with domain separation (`leaf = sha256(b"\\x00" + data)`, `internal = sha256(b"\\x01" + left + right)`):
- When a level has an ODD number of nodes, duplicate the last node to pair with itself.
Bug report:
1. Leaves lack the `b"\\x00"` prefix and internal nodes lack `b"\\x01"`, allowing second-preimage confusion.
2. `get_proof(index)` returns wrong sibling directions (`"L"`/`"R"`) or crashes with `IndexError` when `index` is the last odd node on a level!
3. `verify_proof(item, proof, root)` concatenates hashes in reversed order for `"L"` vs `"R"`, and fails for single-element trees (`len(items) == 1`).
4. Empty tree `MerkleTree([])` crashes instead of having `root() == ""`.

Return the COMPLETE fixed Python code for `MerkleTree` (plus module-level or static `verify_proof` — keep `MerkleTree.verify_proof(item: bytes, proof: list[tuple[str, str]], expected_root: str) -> bool`).""",
        "starter_code": """import hashlib

class MerkleTree:
    def __init__(self, items: list):
        self.items = list(items)
        self.levels = []
        if self.items:
            cur = [hashlib.sha256(x).hexdigest() for x in self.items]
            self.levels.append(cur)
            while len(cur) > 1:
                nxt = []
                for i in range(0, len(cur), 2):
                    left = cur[i]
                    right = cur[i + 1] if i + 1 < len(cur) else left
                    nxt.append(hashlib.sha256((left + right).encode()).hexdigest())
                self.levels.append(nxt)
                cur = nxt

    def root(self) -> str:
        return self.levels[-1][0]

    def get_proof(self, index: int):
        proof = []
        idx = index
        for lvl in self.levels[:-1]:
            if idx % 2 == 0:
                sib = lvl[idx + 1]
                proof.append(("L", sib))
            else:
                sib = lvl[idx - 1]
                proof.append(("R", sib))
            idx //= 2
        return proof

    @staticmethod
    def verify_proof(item: bytes, proof, expected_root: str) -> bool:
        cur = hashlib.sha256(item).hexdigest()
        for side, sib in proof:
            if side == "L":
                cur = hashlib.sha256((cur + sib).encode()).hexdigest()
            else:
                cur = hashlib.sha256((sib + cur).encode()).hexdigest()
        return cur == expected_root
""",
        "public_tests": """mt = MerkleTree([b"a", b"b", b"c"])
p2 = mt.get_proof(2)
assert MerkleTree.verify_proof(b"c", p2, mt.root()) is True
assert MerkleTree.verify_proof(b"x", p2, mt.root()) is False
""",
        "hidden_tests": """# Empty and single-item trees
assert MerkleTree([]).root() == ""
mt1 = MerkleTree([b"only"])
assert mt1.get_proof(0) == []
assert MerkleTree.verify_proof(b"only", [], mt1.root()) is True
assert MerkleTree.verify_proof(b"other", [], mt1.root()) is False
# Verify EVERY index in odd/even sizes (3, 5, 7, 8)
for sz in (2, 3, 5, 7, 8):
    items = [f"item_{i}".encode() for i in range(sz)]
    mt = MerkleTree(items)
    r = mt.root()
    for i, it in enumerate(items):
        pr = mt.get_proof(i)
        assert MerkleTree.verify_proof(it, pr, r) is True
        assert MerkleTree.verify_proof(it + b"!", pr, r) is False
# Domain separation check: leaf of concatenated two leaf hashes != internal hash
import hashlib
la = hashlib.sha256(b"\\x00a").digest()
lb = hashlib.sha256(b"\\x00b").digest()
mt_two = MerkleTree([b"a", b"b"])
mt_forged = MerkleTree([la + lb])
assert mt_two.root() != mt_forged.root()
""",
        "gold_solution": """import hashlib

def _leaf_hash(data: bytes) -> bytes:
    return hashlib.sha256(b"\\x00" + data).digest()

def _node_hash(left: bytes, right: bytes) -> bytes:
    return hashlib.sha256(b"\\x01" + left + right).digest()

class MerkleTree:
    def __init__(self, items: list):
        self.items = list(items)
        self.levels = []
        if self.items:
            cur = [_leaf_hash(x) for x in self.items]
            self.levels.append(cur)
            while len(cur) > 1:
                nxt = []
                for i in range(0, len(cur), 2):
                    left = cur[i]
                    right = cur[i + 1] if i + 1 < len(cur) else left
                    nxt.append(_node_hash(left, right))
                self.levels.append(nxt)
                cur = nxt

    def root(self) -> str:
        if not self.levels:
            return ""
        return self.levels[-1][0].hex()

    def get_proof(self, index: int):
        if not self.items or not (0 <= index < len(self.items)):
            raise IndexError("Index out of range")
        proof = []
        idx = index
        for lvl in self.levels[:-1]:
            if idx % 2 == 0:
                sib = lvl[idx + 1] if idx + 1 < len(lvl) else lvl[idx]
                proof.append(("R", sib.hex()))  # sibling is on the RIGHT
            else:
                sib = lvl[idx - 1]
                proof.append(("L", sib.hex()))  # sibling is on the LEFT
            idx //= 2
        return proof

    @staticmethod
    def verify_proof(item: bytes, proof, expected_root: str) -> bool:
        if not expected_root:
            return False
        cur = _leaf_hash(item)
        for side, sib_hex in proof:
            sib = bytes.fromhex(sib_hex)
            if side == "L":
                cur = _node_hash(sib, cur)
            elif side == "R":
                cur = _node_hash(cur, sib)
            else:
                return False
        return cur.hex() == expected_root
""",
    })

    # 7. ood_07: Buggy Dijkstra / A* Route Planner with Turn Restrictions & Closed Nodes
    tasks.append({
        "task_id": "test_ood_07",
        "split": "test_ood",
        "category": "code_debug",
        "difficulty": "hard",
        "entry_point": "find_restricted_route",
        "prompt": """Debug and fix `find_restricted_route(edges, forbidden_turns, start, goal)` in the provided code.

- `edges`: list of directed `(u, v, cost)` (`cost > 0`).
- `forbidden_turns`: set/list of `(prev_node, cur_node, next_node)` triples meaning you CANNOT immediately go `cur_node -> next_node` if you arrived at `cur_node` directly from `prev_node`.
- Must return `(min_cost, path)` (or `None` if unreachable).
Bug report:
1. Uses single-node `dist[node]` instead of edge-arrival state `dist[(prev, cur)]`, causing optimal routes that revisit a node from a DIFFERENT predecessor to be wrongly pruned!
2. Fails when `start == goal` (returns `None` or crashes).
3. Does not handle parallel edges with different weights cleanly (keeps only last edge in dict).
4. Reconstructing the path loops infinitely when the optimal path legitimately visits an intermediate vertex twice (e.g., to make a U-turn / bypass a forbidden turn)!

Return the COMPLETE fixed Python code for `find_restricted_route`.""",
        "starter_code": """import heapq

def find_restricted_route(edges, forbidden_turns, start, goal):
    adj = {}
    for u, v, w in edges:
        adj.setdefault(u, {})[v] = w
    forb = set(forbidden_turns)
    dist = {start: 0}
    parent = {}
    pq = [(0, start, None)]
    while pq:
        d, u, prev = heapq.heappop(pq)
        if u == goal:
            path = []
            cur = u
            while cur is not None:
                path.append(cur)
                cur = parent.get(cur)
            return (d, list(reversed(path)))
        if d > dist.get(u, 10**18):
            continue
        for v, w in adj.get(u, {}).items():
            if prev is not None and (prev, u, v) in forb:
                continue
            nd = d + w
            if nd < dist.get(v, 10**18):
                dist[v] = nd
                parent[v] = u
                heapq.heappush(pq, (nd, v, u))
    return None
""",
        "public_tests": """# Direct 0->1->2 is forbidden, must go 0->1->3->1->2 (revisiting node 1 from node 3!)
edges = [(0, 1, 1), (1, 2, 1), (1, 3, 2), (3, 1, 2)]
assert find_restricted_route(edges, [(0, 1, 2)], 0, 2) == (6, [0, 1, 3, 1, 2])
""",
        "hidden_tests": """# Parallel edges: cheaper edge must be kept!
edges1 = [(0, 1, 10), (0, 1, 2), (1, 2, 3)]
assert find_restricted_route(edges1, [], 0, 2) == (5, [0, 1, 2])
# start == goal
assert find_restricted_route(edges1, [], 0, 0) == (0, [0])
# Two ways to reach node 1: cheap (0->1) forbids 1->2, slightly pricier (0->3->1) allows 1->2!
edges2 = [(0, 1, 1), (0, 3, 2), (3, 1, 1), (1, 2, 1)]
assert find_restricted_route(edges2, [(0, 1, 2)], 0, 2) == (4, [0, 3, 1, 2])
# Unreachable due to forbidden turn
assert find_restricted_route([(0, 1, 1), (1, 2, 1)], [(0, 1, 2)], 0, 2) is None
""",
        "gold_solution": """import heapq

def find_restricted_route(edges, forbidden_turns, start, goal):
    if start == goal:
        return (0, [start])
    adj = {}
    for u, v, w in edges:
        d = adj.setdefault(u, {})
        if v not in d or w < d[v]:
            d[v] = w
    forb = set(forbidden_turns)

    init = (None, start)
    dist = {init: 0}
    parent = {init: None}
    pq = [(0, init)]

    while pq:
        d, state = heapq.heappop(pq)
        if d > dist[state]:
            continue
        prev, u = state
        if u == goal:
            path = []
            cur = state
            while cur is not None:
                path.append(cur[1])
                cur = parent[cur]
            path.reverse()
            return (d, path)
        for v, w in adj.get(u, {}).items():
            if prev is not None and (prev, u, v) in forb:
                continue
            nstate = (u, v)
            nd = d + w
            if nd < dist.get(nstate, 10**18):
                dist[nstate] = nd
                parent[nstate] = state
                heapq.heappush(pq, (nd, nstate))
    return None
""",
    })

    # 8. ood_08: Buggy URL Query & Path Router (Param Extraction, Priority, Percent Decoding)
    tasks.append({
        "task_id": "test_ood_08",
        "split": "test_ood",
        "category": "code_debug",
        "difficulty": "hard",
        "entry_point": "Router",
        "prompt": """Debug and fix `Router` in the provided code.

Bug report:
1. Route priority is broken: static segments MUST take precedence over `:param` segments, which MUST take precedence over `*wildcard` catch-all segments — regardless of registration order!
2. Query string (`?a=1&b=2`) is not stripped before matching path segments, AND duplicate query keys (`?tag=x&tag=y`) overwrite each other instead of returning a list when repeated (single value stays str, multiple values become list[str], and `+` / `%XX` percent-encoding in query values & path params must be decoded!).
3. Trailing slashes (`/users/` vs `/users`) should be normalized consistently (except root `"/"`), and HTTP method matching should be case-insensitive.
4. Catch-all `*rest` fails to capture multi-segment remainders like `a/b/c` (or empty remainder for `/files/`).

Return the COMPLETE fixed Python code for `Router`.""",
        "starter_code": """class Router:
    def __init__(self):
        self._routes = []  # (method, pattern, handler_name)

    def add_route(self, method: str, pattern: str, handler: str) -> None:
        self._routes.append((method, pattern, handler))

    def resolve(self, method: str, url: str):
        parts = url.strip("/").split("/")
        for m, pat, handler in self._routes:
            if m != method:
                continue
            pp = pat.strip("/").split("/")
            if len(pp) != len(parts):
                continue
            params = {}
            ok = True
            for a, b in zip(pp, parts):
                if a.startswith(":"):
                    params[a[1:]] = b
                elif a != b:
                    ok = False
                    break
            if ok:
                return {"handler": handler, "params": params, "query": {}}
        return None
""",
        "public_tests": """rt = Router()
rt.add_route("GET", "/users/:id", "user_by_id")
rt.add_route("GET", "/users/me", "current_user")
assert rt.resolve("get", "/users/me/?a=1&a=2")["handler"] == "current_user"
assert rt.resolve("GET", "/users/me/?a=1&a=2")["query"] == {"a": ["1", "2"]}
""",
        "hidden_tests": """rt = Router()
rt.add_route("GET", "/files/*path", "serve_file")
rt.add_route("GET", "/files/:bucket/info", "bucket_info")
rt.add_route("GET", "/files/public/info", "public_info")
rt.add_route("POST", "/", "root_post")
# Static > param > wildcard regardless of order!
assert rt.resolve("GET", "/files/public/info") == {"handler": "public_info", "params": {}, "query": {}}
assert rt.resolve("GET", "/files/my%20bucket/info") == {"handler": "bucket_info", "params": {"bucket": "my bucket"}, "query": {}}
assert rt.resolve("GET", "/files/a/b/c.txt?q=hello+world&k=1&k=2") == {
    "handler": "serve_file",
    "params": {"path": "a/b/c.txt"},
    "query": {"q": "hello world", "k": ["1", "2"]},
}
assert rt.resolve("GET", "/files/") == {"handler": "serve_file", "params": {"path": ""}, "query": {}}
assert rt.resolve("post", "/") == {"handler": "root_post", "params": {}, "query": {}}
assert rt.resolve("GET", "/") is None
""",
        "gold_solution": """def _pct_decode(s: str, plus_as_space: bool = False) -> str:
    if plus_as_space:
        s = s.replace("+", " ")
    out = bytearray()
    i = 0
    n = len(s)
    while i < n:
        if s[i] == "%" and i + 2 < n:
            try:
                out.append(int(s[i + 1:i + 3], 16))
                i += 3
                continue
            except ValueError:
                pass
        out.extend(s[i].encode("utf-8"))
        i += 1
    return out.decode("utf-8", errors="replace")

def _parse_query(qs: str) -> dict:
    if not qs:
        return {}
    res = {}
    for pair in qs.split("&"):
        if not pair:
            continue
        if "=" in pair:
            k, v = pair.split("=", 1)
        else:
            k, v = pair, ""
        k = _pct_decode(k, True)
        v = _pct_decode(v, True)
        if k in res:
            if isinstance(res[k], list):
                res[k].append(v)
            else:
                res[k] = [res[k], v]
        else:
            res[k] = v
    return res

def _split_path(p: str):
    trimmed = p.strip("/")
    return [] if not trimmed else trimmed.split("/")

class Router:
    def __init__(self):
        self._routes = []

    def add_route(self, method: str, pattern: str, handler: str) -> None:
        self._routes.append((method.upper(), _split_path(pattern), handler))

    def resolve(self, method: str, url: str):
        m_up = method.upper()
        if "?" in url:
            path_part, qs = url.split("?", 1)
        else:
            path_part, qs = url, ""
        segs = _split_path(path_part)
        query = _parse_query(qs)

        best = None  # (score_tuple, handler, params)
        for rm, p_segs, handler in self._routes:
            if rm != m_up:
                continue
            params = {}
            scores = []
            ok = True
            has_wild = bool(p_segs and p_segs[-1].startswith("*"))
            if has_wild:
                prefix = p_segs[:-1]
                if len(segs) < len(prefix):
                    continue
                for a, b in zip(prefix, segs):
                    if a.startswith(":"):
                        params[a[1:]] = _pct_decode(b, False)
                        scores.append(1)
                    elif a == b:
                        scores.append(2)
                    else:
                        ok = False
                        break
                if ok:
                    wname = p_segs[-1][1:]
                    rest = "/".join(_pct_decode(x, False) for x in segs[len(prefix):])
                    params[wname] = rest
                    scores.append(0)
            else:
                if len(p_segs) != len(segs):
                    continue
                for a, b in zip(p_segs, segs):
                    if a.startswith(":"):
                        params[a[1:]] = _pct_decode(b, False)
                        scores.append(1)
                    elif a == b:
                        scores.append(2)
                    else:
                        ok = False
                        break
            if ok:
                key = (tuple(scores), len(p_segs))
                if best is None or key > best[0]:
                    best = (key, handler, params)

        if best is None:
            return None
        return {"handler": best[1], "params": best[2], "query": query}
""",
    })

    # 9. ood_09: Buggy Task Retry Queue with Exponential Backoff, Dead-Letter & Deduplication
    tasks.append({
        "task_id": "test_ood_09",
        "split": "test_ood",
        "category": "code_debug",
        "difficulty": "hard",
        "entry_point": "RetryQueue",
        "prompt": """Debug and fix `RetryQueue` in the provided code.

Bug report:
1. `pop_ready(now)` pops a future-scheduled task instead of returning `None` when no task has `ready_at <= now`, and fails to break equal `ready_at` ties by FIFO enqueue order!
2. `nack(task_id, now)` computes exponential backoff as `base_delay * attempts` (linear!) instead of `base_delay * (2 ** (attempts - 1))` capped at `max_delay`, and moves to `dead_letters` one attempt too late (if `max_attempts == 3`, failing on attempt 3 MUST immediately move it to `dead_letters`, NOT schedule a 4th attempt!).
3. Re-enqueuing an `id` that is currently queued OR currently in-flight should be rejected (`False`), whereas once `ack`ed or dead-lettered, it stays deduplicated? Wait: specify clearly — reject if `task_id` is currently queued or in-flight; allow checking `dead_letters()` in order of failure!
4. `ack(task_id)` does not clear in-flight tracking, and `nack` on an unknown/not-in-flight task crashes with `KeyError` instead of returning `False`.

Return the COMPLETE fixed Python code for `RetryQueue`.""",
        "starter_code": """import heapq

class RetryQueue:
    def __init__(self, max_attempts: int = 3, base_delay: float = 1.0, max_delay: float = 10.0):
        self.max_attempts = max_attempts
        self.base_delay = base_delay
        self.max_delay = max_delay
        self._heap = []  # (ready_at, task_id, payload, attempts)
        self._inflight = {}
        self._dead = []

    def enqueue(self, task_id: str, payload, now: float) -> bool:
        heapq.heappush(self._heap, (now, task_id, payload, 0))
        return True

    def pop_ready(self, now: float):
        if not self._heap:
            return None
        ready_at, tid, payload, att = heapq.heappop(self._heap)
        att += 1
        self._inflight[tid] = (payload, att)
        return (tid, payload, att)

    def ack(self, task_id: str) -> bool:
        return task_id in self._inflight

    def nack(self, task_id: str, now: float) -> str:
        payload, att = self._inflight[task_id]
        if att > self.max_attempts:
            self._dead.append((task_id, payload))
            return "dead"
        delay = min(self.max_delay, self.base_delay * att)
        heapq.heappush(self._heap, (now + delay, task_id, payload, att))
        return "requeued"

    def dead_letters(self):
        return list(self._dead)
""",
        "public_tests": """rq = RetryQueue(max_attempts=3, base_delay=2.0, max_delay=5.0)
assert rq.enqueue("t1", "p1", now=0) is True
assert rq.pop_ready(now=0) == ("t1", "p1", 1)
assert rq.nack("t1", now=1) == "requeued"  # ready at 1 + 2*2^0 = 3
assert rq.pop_ready(now=2.9) is None
assert rq.pop_ready(now=3.0) == ("t1", "p1", 2)
""",
        "hidden_tests": """rq = RetryQueue(max_attempts=3, base_delay=2.0, max_delay=5.0)
assert rq.enqueue("t1", "p1", now=0) is True
assert rq.enqueue("t1", "dup", now=0) is False  # already queued!
assert rq.pop_ready(now=0) == ("t1", "p1", 1)
assert rq.enqueue("t1", "dup", now=0) is False  # currently in-flight!
assert rq.nack("t1", now=1) == "requeued"  # delay = 2 -> ready at 3
assert rq.pop_ready(now=3) == ("t1", "p1", 2)
assert rq.nack("t1", now=4) == "requeued"  # delay = 4 -> ready at 8
assert rq.pop_ready(now=7.9) is None
assert rq.pop_ready(now=8.0) == ("t1", "p1", 3)
assert rq.nack("t1", now=9.0) == "dead"    # attempt 3 failed -> immediately dead!
assert rq.dead_letters() == [("t1", "p1")]
assert rq.pop_ready(now=100.0) is None
# Max delay cap + FIFO tie-breaking + ack clearing
rq2 = RetryQueue(max_attempts=5, base_delay=2.0, max_delay=5.0)
rq2.enqueue("b", 1, now=0)
rq2.enqueue("a", 2, now=0)
assert rq2.pop_ready(0) == ("b", 1, 1)  # FIFO even though "a" < "b"!
assert rq2.ack("b") is True
assert rq2.ack("b") is False
assert rq2.nack("missing", 0) == "not_found"
# Verify backoff cap: att=1 -> 2, att=2 -> 4, att=3 -> min(5, 8)=5
assert rq2.pop_ready(0) == ("a", 2, 1)
rq2.nack("a", 0)  # ready 2
rq2.pop_ready(2)
rq2.nack("a", 2)  # ready 6
rq2.pop_ready(6)
rq2.nack("a", 6)  # ready 6 + 5 = 11 (NOT 14!)
assert rq2.pop_ready(10.9) is None
assert rq2.pop_ready(11.0) == ("a", 2, 4)
""",
        "gold_solution": """import heapq

class RetryQueue:
    def __init__(self, max_attempts: int = 3, base_delay: float = 1.0, max_delay: float = 10.0):
        self.max_attempts = max_attempts
        self.base_delay = float(base_delay)
        self.max_delay = float(max_delay)
        self._seq = 0
        self._heap = []
        self._queued_ids = set()
        self._inflight = {}
        self._dead = []

    def enqueue(self, task_id: str, payload, now: float) -> bool:
        if task_id in self._queued_ids or task_id in self._inflight:
            return False
        self._seq += 1
        self._queued_ids.add(task_id)
        heapq.heappush(self._heap, (float(now), self._seq, task_id, payload, 0))
        return True

    def pop_ready(self, now: float):
        if not self._heap or self._heap[0][0] > float(now):
            return None
        ready_at, _, tid, payload, att = heapq.heappop(self._heap)
        self._queued_ids.discard(tid)
        att += 1
        self._inflight[tid] = (payload, att)
        return (tid, payload, att)

    def ack(self, task_id: str) -> bool:
        return self._inflight.pop(task_id, None) is not None

    def nack(self, task_id: str, now: float) -> str:
        if task_id not in self._inflight:
            return "not_found"
        payload, att = self._inflight.pop(task_id)
        if att >= self.max_attempts:
            self._dead.append((task_id, payload))
            return "dead"
        delay = min(self.max_delay, self.base_delay * (2 ** (att - 1)))
        self._seq += 1
        self._queued_ids.add(task_id)
        heapq.heappush(self._heap, (float(now) + delay, self._seq, task_id, payload, att))
        return "requeued"

    def dead_letters(self):
        return list(self._dead)
""",
    })

    # 10. ood_10: Buggy Matrix / Sparse CSR Multiplier & Transposer
    tasks.append({
        "task_id": "test_ood_10",
        "split": "test_ood",
        "category": "code_debug",
        "difficulty": "hard",
        "entry_point": "SparseMatrix",
        "prompt": """Debug and fix `SparseMatrix` in the provided code.

Bug report:
1. Setting an entry to `0` leaves a zero entry in the sparse storage, breaking `nnz()` and equality checks.
2. `matmul(other)` does not validate dimension compatibility (`self.cols != other.rows` must raise `ValueError`), forgets to prune cancelled zero sums (e.g. `1*1 + (-1)*1 == 0`), and iterates densely over all `(i, j, k)` instead of exploiting sparsity!
3. `add(other)` mutates `self` in-place instead of returning a new `SparseMatrix`, and fails to raise `ValueError` on shape mismatch.
4. `transpose()` swaps coordinates wrong or keeps original `(rows, cols)` instead of `(cols, rows)`.

Return the COMPLETE fixed Python code for `SparseMatrix`.""",
        "starter_code": """class SparseMatrix:
    def __init__(self, rows: int, cols: int, entries=None):
        self.rows = rows
        self.cols = cols
        self._data = {}  # (r, c) -> val
        if entries:
            for r, c, v in entries:
                self._data[(r, c)] = v

    def set(self, r: int, c: int, val: int) -> None:
        self._data[(r, c)] = val

    def get(self, r: int, c: int) -> int:
        return self._data.get((r, c), 0)

    def nnz(self) -> int:
        return len(self._data)

    def transpose(self):
        new_entries = [(c, r, v) for (r, c), v in self._data.items()]
        return SparseMatrix(self.rows, self.cols, new_entries)

    def add(self, other):
        for (r, c), v in other._data.items():
            self._data[(r, c)] = self._data.get((r, c), 0) + v
        return self

    def matmul(self, other):
        res = SparseMatrix(self.rows, other.cols)
        for (r, k), v1 in self._data.items():
            for j in range(other.cols):
                v2 = other.get(k, j)
                if v2:
                    res._data[(r, j)] = res._data.get((r, j), 0) + v1 * v2
        return res

    def to_dense(self):
        return [[self.get(r, c) for c in range(self.cols)] for r in range(self.rows)]
""",
        "public_tests": """A = SparseMatrix(2, 3, [(0, 0, 1), (0, 2, -1), (1, 1, 2)])
B = SparseMatrix(3, 2, [(0, 0, 3), (2, 0, 3), (1, 1, 4)])
C = A.matmul(B)
assert C.to_dense() == [[0, 0], [0, 8]] and C.nnz() == 1
""",
        "hidden_tests": """A = SparseMatrix(2, 3, [(0, 0, 1), (0, 1, 0), (1, 2, 5)])
assert A.nnz() == 2
AT = A.transpose()
assert (AT.rows, AT.cols) == (3, 2) and AT.get(2, 1) == 5
B = SparseMatrix(2, 3, [(0, 0, -1), (1, 2, 3)])
S = A.add(B)
assert A.get(0, 0) == 1  # A must NOT be mutated!
assert S.get(0, 0) == 0 and S.nnz() == 1 and S.get(1, 2) == 8
# Large sparse matmul (1000x1000 with 50 nonzeros -> must be fast!)
big1 = SparseMatrix(1000, 1000, [(i, i, 2) for i in range(50)])
big2 = SparseMatrix(1000, 1000, [(i, 999 - i, 3) for i in range(50)])
prod = big1.matmul(big2)
assert prod.nnz() == 50 and prod.get(10, 989) == 6
# Shape mismatch checks
try:
    A.matmul(A)
    assert False
except ValueError:
    pass
try:
    A.add(AT)
    assert False
except ValueError:
    pass
# set to 0 removes key
A.set(0, 0, 0)
assert A.nnz() == 1
""",
        "gold_solution": """class SparseMatrix:
    def __init__(self, rows: int, cols: int, entries=None):
        self.rows = rows
        self.cols = cols
        self._data = {}
        if entries:
            for r, c, v in entries:
                self.set(r, c, v)

    def set(self, r: int, c: int, val: int) -> None:
        if not (0 <= r < self.rows and 0 <= c < self.cols):
            raise IndexError("Index out of bounds")
        if val == 0:
            self._data.pop((r, c), None)
        else:
            self._data[(r, c)] = val

    def get(self, r: int, c: int) -> int:
        if not (0 <= r < self.rows and 0 <= c < self.cols):
            raise IndexError("Index out of bounds")
        return self._data.get((r, c), 0)

    def nnz(self) -> int:
        return len(self._data)

    def transpose(self):
        return SparseMatrix(self.cols, self.rows, [(c, r, v) for (r, c), v in self._data.items()])

    def add(self, other):
        if self.rows != other.rows or self.cols != other.cols:
            raise ValueError("Shape mismatch")
        acc = dict(self._data)
        for k, v in other._data.items():
            nv = acc.get(k, 0) + v
            if nv == 0:
                acc.pop(k, None)
            else:
                acc[k] = nv
        return SparseMatrix(self.rows, self.cols, [(r, c, v) for (r, c), v in acc.items()])

    def matmul(self, other):
        if self.cols != other.rows:
            raise ValueError("Incompatible dimensions")
        other_rows = {}
        for (k, j), v in other._data.items():
            other_rows.setdefault(k, []).append((j, v))
        acc = {}
        for (i, k), v1 in self._data.items():
            for j, v2 in other_rows.get(k, ()):
                acc[(i, j)] = acc.get((i, j), 0) + v1 * v2
        return SparseMatrix(self.rows, other.cols, [(r, c, v) for (r, c), v in acc.items() if v != 0])

    def to_dense(self):
        return [[self.get(r, c) for c in range(self.cols)] for r in range(self.rows)]
""",
    })

    # 11. ood_11: Buggy RBAC Policy Engine (Role Inheritance Cycles, Explicit Deny Precedence, Scopes)
    tasks.append({
        "task_id": "test_ood_11",
        "split": "test_ood",
        "category": "code_debug",
        "difficulty": "hard",
        "entry_point": "RBACEngine",
        "prompt": """Debug and fix `RBACEngine` in the provided code.

Bug report:
1. Explicit `"deny"` MUST override `"allow"` across ALL direct and inherited roles (including wildcards like `"*"` or `"docs:*"`), whereas currently the first `"allow"` encountered short-circuits and ignores a `"deny"` on another inherited role!
2. Cyclic role inheritance (e.g., `roleA` inherits `roleB` and `roleB` inherits `roleA`) causes infinite `RecursionError`.
3. Action matching `"docs:*"` fails to match `"docs:read"` or wrongly matches `"docs_extra:read"` (prefix matching must respect the `:` boundary unless the rule is literally `"*"`).
4. Removing a role from a user does not work when the user holds multiple roles or doesn't exist.

Return the COMPLETE fixed Python code for `RBACEngine`.""",
        "starter_code": """class RBACEngine:
    def __init__(self):
        self._role_rules = {}     # role -> list of (effect, pattern)
        self._role_parents = {}   # role -> set of parent roles
        self._user_roles = {}     # user -> set of roles

    def add_rule(self, role: str, effect: str, pattern: str) -> None:
        self._role_rules.setdefault(role, []).append((effect, pattern))

    def inherit(self, child_role: str, parent_role: str) -> None:
        self._role_parents.setdefault(child_role, set()).add(parent_role)

    def assign(self, user: str, role: str) -> None:
        self._user_roles.setdefault(user, set()).add(role)

    def revoke(self, user: str, role: str) -> None:
        self._user_roles[user].remove(role)

    def _matches(self, pattern: str, action: str) -> bool:
        if pattern == "*":
            return True
        if pattern.endswith("*"):
            return action.startswith(pattern[:-1])
        return pattern == action

    def _collect_roles(self, role: str):
        roles = {role}
        for p in self._role_parents.get(role, ()):
            roles |= self._collect_roles(p)
        return roles

    def is_allowed(self, user: str, action: str) -> bool:
        all_roles = set()
        for r in self._user_roles.get(user, ()):
            all_roles |= self._collect_roles(r)
        for r in all_roles:
            for eff, pat in self._role_rules.get(r, ()):
                if self._matches(pat, action):
                    if eff == "allow":
                        return True
        return False
""",
        "public_tests": """e = RBACEngine()
e.add_rule("admin", "allow", "*")
e.add_rule("restricted", "deny", "billing:*")
e.assign("u1", "admin"); e.assign("u1", "restricted")
assert e.is_allowed("u1", "docs:read") is True
assert e.is_allowed("u1", "billing:pay") is False
""",
        "hidden_tests": """e = RBACEngine()
e.add_rule("base", "allow", "docs:*")
e.add_rule("no_del", "deny", "docs:delete")
e.inherit("a", "b")
e.inherit("b", "a")  # cycle!
e.inherit("a", "base")
e.inherit("b", "no_del")
e.assign("u", "a")
assert e.is_allowed("u", "docs:read") is True
assert e.is_allowed("u", "docs:delete") is False
# Prefix boundary: docs:* must NOT match docs2:read
assert e.is_allowed("u", "docs2:read") is False
# Nested colon namespace: docs:* matches docs:v2:read
assert e.is_allowed("u", "docs:v2:read") is True
# Revoking missing user/role does not crash
e.revoke("ghost", "a")
e.revoke("u", "nonexistent")
e.revoke("u", "a")
assert e.is_allowed("u", "docs:read") is False
""",
        "gold_solution": """class RBACEngine:
    def __init__(self):
        self._role_rules = {}
        self._role_parents = {}
        self._user_roles = {}

    def add_rule(self, role: str, effect: str, pattern: str) -> None:
        if effect not in ("allow", "deny"):
            raise ValueError("Effect must be allow or deny")
        self._role_rules.setdefault(role, []).append((effect, pattern))

    def inherit(self, child_role: str, parent_role: str) -> None:
        self._role_parents.setdefault(child_role, set()).add(parent_role)

    def assign(self, user: str, role: str) -> None:
        self._user_roles.setdefault(user, set()).add(role)

    def revoke(self, user: str, role: str) -> None:
        if user in self._user_roles:
            self._user_roles[user].discard(role)

    def _matches(self, pattern: str, action: str) -> bool:
        if pattern == "*":
            return True
        if pattern.endswith(":*"):
            prefix = pattern[:-1]  # includes ':'
            return action.startswith(prefix)
        if pattern.endswith("*"):
            return action.startswith(pattern[:-1])
        return pattern == action

    def _collect_roles(self, seeds) -> set:
        visited = set(seeds)
        stack = list(seeds)
        while stack:
            r = stack.pop()
            for p in self._role_parents.get(r, ()):
                if p not in visited:
                    visited.add(p)
                    stack.append(p)
        return visited

    def is_allowed(self, user: str, action: str) -> bool:
        all_roles = self._collect_roles(self._user_roles.get(user, ()))
        allowed = False
        for r in all_roles:
            for eff, pat in self._role_rules.get(r, ()):
                if self._matches(pat, action):
                    if eff == "deny":
                        return False
                    if eff == "allow":
                        allowed = True
        return allowed
""",
    })

    # 12. ood_12: Buggy Streaming Moving Statistics (Welford Online Variance + Merge + Reset)
    tasks.append({
        "task_id": "test_ood_12",
        "split": "test_ood",
        "category": "code_debug",
        "difficulty": "hard",
        "entry_point": "RunningStats",
        "prompt": """Debug and fix `RunningStats` in the provided code.

Bug report:
1. `update(x)` computes `m2 += (x - old_mean) * (x - old_mean)` instead of Welford's `(x - old_mean) * (x - new_mean)`, biasing variance!
2. `merge(other)` uses an incorrect parallel-variance formula (drops the `delta^2 * n_a * n_b / (n_a + n_b)` cross-term), crashes when either `RunningStats` is empty (`n == 0`), and mutates `self` instead of returning a new combined `RunningStats`!
3. `sample_variance()` crashes with `ZeroDivisionError` when `n < 2` (should return `0.0` when `n < 2`), and `min`/`max` fail when all inputs are negative (initialized to `0.0`!).
4. Catastrophic cancellation in naive `sum_sq - sum^2/n` must NOT be used.

Return the COMPLETE fixed Python code for `RunningStats`.""",
        "starter_code": """class RunningStats:
    def __init__(self):
        self.n = 0
        self.mean = 0.0
        self._m2 = 0.0
        self.min_val = 0.0
        self.max_val = 0.0

    def update(self, x: float) -> None:
        x = float(x)
        self.n += 1
        delta = x - self.mean
        self.mean += delta / self.n
        self._m2 += delta * delta
        self.min_val = min(self.min_val, x)
        self.max_val = max(self.max_val, x)

    def population_variance(self) -> float:
        return self._m2 / self.n if self.n > 0 else 0.0

    def sample_variance(self) -> float:
        return self._m2 / (self.n - 1)

    def merge(self, other):
        total = self.n + other.n
        self.mean = (self.mean * self.n + other.mean * other.n) / total
        self._m2 = self._m2 + other._m2
        self.n = total
        self.min_val = min(self.min_val, other.min_val)
        self.max_val = max(self.max_val, other.max_val)
        return self
""",
        "public_tests": """s = RunningStats()
for x in [2.0, 4.0, 4.0, 4.0, 5.0, 5.0, 7.0, 9.0]:
    s.update(x)
assert abs(s.mean - 5.0) < 1e-9 and abs(s.population_variance() - 4.0) < 1e-9
""",
        "hidden_tests": """# Negative values min/max
sn = RunningStats()
for x in [-10.0, -5.0, -3.0]:
    sn.update(x)
assert sn.min_val == -10.0 and sn.max_val == -3.0
# Parallel merge accuracy (Chan's formula) + immutability + large offset stability!
a, b, full = RunningStats(), RunningStats(), RunningStats()
xs1 = [1e9 + 1.0, 1e9 + 2.0, 1e9 + 3.0]
xs2 = [1e9 + 10.0, 1e9 + 14.0]
for x in xs1: a.update(x); full.update(x)
for x in xs2: b.update(x); full.update(x)
m = a.merge(b)
assert a.n == 3 and b.n == 2 and m.n == 5
assert abs(m.mean - full.mean) < 1e-6
assert abs(m.population_variance() - full.population_variance()) < 1e-6
assert abs(m.sample_variance() - full.sample_variance()) < 1e-6
assert m.min_val == 1e9 + 1.0 and m.max_val == 1e9 + 14.0
# Empty merges & n < 2 variance
e = RunningStats()
assert e.sample_variance() == 0.0 and e.population_variance() == 0.0
m2 = e.merge(a)
assert m2.n == 3 and abs(m2.mean - a.mean) < 1e-9
m3 = a.merge(e)
assert m3.n == 3 and abs(m3.mean - a.mean) < 1e-9
one = RunningStats(); one.update(42.0)
assert one.sample_variance() == 0.0
""",
        "gold_solution": """class RunningStats:
    def __init__(self):
        self.n = 0
        self.mean = 0.0
        self._m2 = 0.0
        self.min_val = None
        self.max_val = None

    def update(self, x: float) -> None:
        x = float(x)
        self.n += 1
        delta = x - self.mean
        self.mean += delta / self.n
        delta2 = x - self.mean
        self._m2 += delta * delta2
        if self.min_val is None or x < self.min_val:
            self.min_val = x
        if self.max_val is None or x > self.max_val:
            self.max_val = x

    def population_variance(self) -> float:
        return self._m2 / self.n if self.n > 0 else 0.0

    def sample_variance(self) -> float:
        return self._m2 / (self.n - 1) if self.n >= 2 else 0.0

    def merge(self, other):
        out = RunningStats()
        if self.n == 0:
            out.n, out.mean, out._m2 = other.n, other.mean, other._m2
            out.min_val, out.max_val = other.min_val, other.max_val
            return out
        if other.n == 0:
            out.n, out.mean, out._m2 = self.n, self.mean, self._m2
            out.min_val, out.max_val = self.min_val, self.max_val
            return out
        total = self.n + other.n
        delta = other.mean - self.mean
        out.n = total
        out.mean = self.mean + delta * (other.n / total)
        out._m2 = self._m2 + other._m2 + (delta * delta) * (self.n * other.n / total)
        out.min_val = min(self.min_val, other.min_val)
        out.max_val = max(self.max_val, other.max_val)
        return out
""",
    })

    # 13. ood_13: Buggy BPE Subword Tokenizer Trainer & Encoder (NLP Core!)
    tasks.append({
        "task_id": "test_ood_13",
        "split": "test_ood",
        "category": "code_debug",
        "difficulty": "hard",
        "entry_point": "MiniBPE",
        "prompt": """Debug and fix `MiniBPE` (Byte-Pair Encoding subword tokenizer) in the provided code.

Bug report:
1. `train(corpus, num_merges)` breaks frequency ties arbitrarily instead of picking the LEXICOGRAPHICALLY SMALLEST pair `(a, b)` among max-frequency pairs, and does NOT stop early when no pair has frequency >= 2 (or no pairs remain).
2. Merging a pair `(a, b)` inside a word fails on overlapping repeats like `["a", "a", "a"]` (must merge left-to-right into `["aa", "a"]`, NOT `["aa", "aa"]`!).
3. `encode(word)` applies merges in frequency order of the NEW word instead of the EXACT learned `self.merges` priority order (earliest-learned merge rule has highest priority, applied greedily left-to-right at each step!).
4. Empty word `""` crashes `encode("")` instead of returning `[]`, and words are split without preserving end-of-word marker `"</w>"` consistently between `train` and `encode`.

Return the COMPLETE fixed Python code for `MiniBPE`.""",
        "starter_code": """from collections import Counter

class MiniBPE:
    def __init__(self):
        self.merges = []

    def train(self, words: list, num_merges: int) -> list:
        vocab = Counter(words)
        seqs = {w: list(w) + ["</w>"] for w in vocab}
        self.merges = []
        for _ in range(num_merges):
            pairs = Counter()
            for w, freq in vocab.items():
                sy = seqs[w]
                for i in range(len(sy) - 1):
                    pairs[(sy[i], sy[i + 1])] += freq
            if not pairs:
                break
            best = pairs.most_common(1)[0][0]
            self.merges.append(best)
            merged_tok = best[0] + best[1]
            for w in seqs:
                sy = seqs[w]
                new_sy = []
                for i in range(len(sy)):
                    if i + 1 < len(sy) and sy[i] == best[0] and sy[i + 1] == best[1]:
                        new_sy.append(merged_tok)
                    else:
                        new_sy.append(sy[i])
                seqs[w] = new_sy
        return list(self.merges)

    def encode(self, word: str) -> list:
        sy = list(word)
        for a, b in self.merges:
            i = 0
            nxt = []
            while i < len(sy):
                if i + 1 < len(sy) and sy[i] == a and sy[i + 1] == b:
                    nxt.append(a + b)
                    i += 2
                else:
                    nxt.append(sy[i])
                    i += 1
            sy = nxt
        return sy
""",
        "public_tests": """bpe = MiniBPE()
merges = bpe.train(["aaa", "aaa", "aab"], num_merges=2)
assert merges[0] == ("a", "a")
assert bpe.encode("aaa") == ["aa", "a</w>"] or bpe.encode("aaa") == ["aa", "a", "</w>"]
""",
        "hidden_tests": """bpe = MiniBPE()
# Corpus: 2x "low", 2x "lowest", 1x "newer"
merges = bpe.train(["low", "low", "lowest", "lowest", "newer"], num_merges=5)
# Step 1: pairs with max freq 4: ('l','o')=4, ('o','w')=4 -> lex smallest ('l','o')!
# Step 2: ('lo','w')=4!
assert merges[0] == ("l", "o")
assert merges[1] == ("lo", "w")
assert bpe.encode("low") == ["low</w>"] or bpe.encode("low") == ["low", "</w>"]
# Exact check on deterministic corpus
b2 = MiniBPE()
m2 = b2.train(["aaa", "aaa"], num_merges=5)
# Initial: ['a','a','a','</w>'] x2 -> ('a','a'):4, ('a','</w>'):2 -> merge ('a','a') -> ['aa','a','</w>'] x2
# Next: ('aa','a'):2, ('a','</w>'):2 -> lex smallest ('a','</w>')! -> ['aa','a</w>'] x2
# Next: ('aa','a</w>'):2 -> ['aaa</w>'] x2 -> stop (no pairs left!)
assert m2 == [("a", "a"), ("a", "</w>"), ("aa", "a</w>")]
assert b2.encode("aaa") == ["aaa</w>"]
assert b2.encode("aaaa") == ["aa", "aa", "</w>"]
assert b2.encode("") == []
# Stop early if max pair freq < 2
b3 = MiniBPE()
assert b3.train(["abc"], num_merges=10) == []
""",
        "gold_solution": """from collections import Counter

class MiniBPE:
    def __init__(self):
        self.merges = []

    @staticmethod
    def _apply_merge(sy, a, b):
        out = []
        i = 0
        n = len(sy)
        ab = a + b
        while i < n:
            if i + 1 < n and sy[i] == a and sy[i + 1] == b:
                out.append(ab)
                i += 2
            else:
                out.append(sy[i])
                i += 1
        return out

    def train(self, words: list, num_merges: int) -> list:
        vocab = Counter(w for w in words if w)
        seqs = {w: list(w) + ["</w>"] for w in vocab}
        self.merges = []
        for _ in range(num_merges):
            pairs = Counter()
            for w, freq in vocab.items():
                sy = seqs[w]
                for i in range(len(sy) - 1):
                    pairs[(sy[i], sy[i + 1])] += freq
            if not pairs:
                break
            max_f = max(pairs.values())
            if max_f < 2:
                break
            best = min(p for p, f in pairs.items() if f == max_f)
            self.merges.append(best)
            for w in seqs:
                seqs[w] = self._apply_merge(seqs[w], best[0], best[1])
        return list(self.merges)

    def encode(self, word: str) -> list:
        if not word:
            return []
        sy = list(word) + ["</w>"]
        rank = {pair: idx for idx, pair in enumerate(self.merges)}
        while len(sy) >= 2:
            best_pair = None
            best_rank = None
            for i in range(len(sy) - 1):
                p = (sy[i], sy[i + 1])
                r = rank.get(p)
                if r is not None and (best_rank is None or r < best_rank):
                    best_rank = r
                    best_pair = p
            if best_pair is None:
                break
            sy = self._apply_merge(sy, best_pair[0], best_pair[1])
        return sy
""",
    })

    # 14. ood_14: Buggy BM25 Document Retriever (NLP Core!)
    tasks.append({
        "task_id": "test_ood_14",
        "split": "test_ood",
        "category": "code_debug",
        "difficulty": "hard",
        "entry_point": "BM25Index",
        "prompt": """Debug and fix `BM25Index` (Okapi BM25 retriever) in the provided code.

Standard Okapi BM25 specification:
- Tokenization: lowercase alphanumeric words `[a-z0-9]+`.
- `IDF(t) = math.log((N - df(t) + 0.5) / (df(t) + 0.5) + 1.0)` (Robertson-Sparck Jones with `+1` non-negative smoothing).
- `score(D, Q) = sum_{t in Q} IDF(t) * (tf(t, D) * (k1 + 1)) / (tf(t, D) + k1 * (1 - b + b * |D| / avgdl))`.
Bug report:
1. `df` counts TOTAL occurrences across the corpus instead of number of DISTINCT documents containing the term!
2. `avgdl` is never updated after `remove_document(doc_id)`, and `remove_document` forgets to decrement `df` for the removed doc's unique terms!
3. `search(query, top_k)` breaks score ties inconsistently (must sort by descending score, then ascending `doc_id`) and includes 0-score documents instead of excluding them!
4. Empty corpus or empty query crashes with `ZeroDivisionError`.

Return the COMPLETE fixed Python code for `BM25Index`.""",
        "starter_code": """import math, re
from collections import Counter

class BM25Index:
    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self._docs = {}
        self._df = Counter()
        self._total_len = 0

    def _tokenize(self, text: str):
        return re.findall(r"[a-z0-9]+", text.lower())

    def add_document(self, doc_id: str, text: str) -> None:
        toks = self._tokenize(text)
        self._docs[doc_id] = Counter(toks)
        self._total_len += len(toks)
        for t in toks:
            self._df[t] += 1

    def remove_document(self, doc_id: str) -> bool:
        if doc_id not in self._docs:
            return False
        del self._docs[doc_id]
        return True

    def score(self, doc_id: str, query: str) -> float:
        N = len(self._docs)
        avgdl = self._total_len / N
        doc_tf = self._docs[doc_id]
        dl = sum(doc_tf.values())
        s = 0.0
        for t in self._tokenize(query):
            tf = doc_tf.get(t, 0)
            df = self._df.get(t, 0)
            idf = math.log((N - df + 0.5) / (df + 0.5) + 1.0)
            s += idf * (tf * (self.k1 + 1)) / (tf + self.k1 * (1 - self.b + self.b * dl / avgdl))
        return s

    def search(self, query: str, top_k: int = 5):
        scored = [(self.score(did, query), did) for did in self._docs]
        scored.sort(reverse=True)
        return [(did, round(sc, 6)) for sc, did in scored[:top_k]]
""",
        "public_tests": """idx = BM25Index()
idx.add_document("d1", "apple apple apple")
idx.add_document("d2", "apple banana")
res = idx.search("apple", top_k=2)
assert res[0][0] == "d1" and res[0][1] > res[1][1] > 0
""",
        "hidden_tests": """idx = BM25Index()
assert idx.search("anything") == []
idx.add_document("d1", "deep learning agent harness")
idx.add_document("d2", "deep deep deep learning")
idx.add_document("d3", "quantum physics")
# Verify exact IDF uses doc frequency (df("deep")=2, NOT 4!)
import math
N = 3
expected_idf = math.log((N - 2 + 0.5) / (2 + 0.5) + 1.0)
# Single-term score check against exact formula on d1 (dl=4, avgdl=(4+4+2)/3=10/3)
avgdl = 10 / 3
expected_d1 = expected_idf * (1 * 2.5) / (1 + 1.5 * (0.25 + 0.75 * 4 / avgdl))
assert abs(idx.score("d1", "deep") - expected_d1) < 1e-9
# Zero-score doc d3 must NOT appear in search("deep")!
res = idx.search("deep", top_k=5)
assert [d for d, _ in res] == ["d2", "d1"]
# Overwriting existing doc_id & removing doc updates df and avgdl cleanly!
idx.add_document("d2", "agent harness")
assert idx.remove_document("d3") is True
assert idx.remove_document("d3") is False
# Now N=2: d1="deep learning agent harness"(4), d2="agent harness"(2), avgdl=3
assert [d for d, _ in idx.search("quantum", 5)] == []
# Tie-break equal scores by ascending doc_id
idx2 = BM25Index()
idx2.add_document("b", "hello world")
idx2.add_document("a", "hello world")
assert [d for d, _ in idx2.search("hello", 2)] == ["a", "b"]
""",
        "gold_solution": """import math, re
from collections import Counter

class BM25Index:
    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1 = float(k1)
        self.b = float(b)
        self._docs = {}      # doc_id -> (Counter, length)
        self._df = Counter()
        self._total_len = 0

    def _tokenize(self, text: str):
        return re.findall(r"[a-z0-9]+", text.lower())

    def remove_document(self, doc_id: str) -> bool:
        if doc_id not in self._docs:
            return False
        tf, dl = self._docs.pop(doc_id)
        self._total_len -= dl
        for t in tf:
            self._df[t] -= 1
            if self._df[t] <= 0:
                del self._df[t]
        return True

    def add_document(self, doc_id: str, text: str) -> None:
        if doc_id in self._docs:
            self.remove_document(doc_id)
        toks = self._tokenize(text)
        tf = Counter(toks)
        self._docs[doc_id] = (tf, len(toks))
        self._total_len += len(toks)
        for t in tf:
            self._df[t] += 1

    def score(self, doc_id: str, query: str) -> float:
        N = len(self._docs)
        if N == 0 or doc_id not in self._docs:
            return 0.0
        q_toks = self._tokenize(query)
        if not q_toks or self._total_len == 0:
            return 0.0
        avgdl = self._total_len / N
        doc_tf, dl = self._docs[doc_id]
        s = 0.0
        for t in q_toks:
            tf = doc_tf.get(t, 0)
            if tf == 0:
                continue
            df = self._df.get(t, 0)
            idf = math.log((N - df + 0.5) / (df + 0.5) + 1.0)
            denom = tf + self.k1 * (1.0 - self.b + self.b * (dl / avgdl))
            s += idf * (tf * (self.k1 + 1.0)) / denom
        return s

    def search(self, query: str, top_k: int = 5):
        if not self._docs or top_k <= 0:
            return []
        scored = []
        for did in self._docs:
            sc = self.score(did, query)
            if sc > 0.0:
                scored.append((-sc, did, sc))
        scored.sort()
        return [(did, round(sc, 6)) for _, did, sc in scored[:top_k]]
""",
    })

    # 15. ood_15: Buggy Beam Search Decoder with Length Penalty & N-Gram Blocking (NLP Core!)
    tasks.append({
        "task_id": "test_ood_15",
        "split": "test_ood",
        "category": "code_debug",
        "difficulty": "hard",
        "entry_point": "beam_search_decode",
        "prompt": """Debug and fix `beam_search_decode(next_logprobs_fn, eos_id, beam_width, max_steps, length_penalty=0.6, no_repeat_ngram=0)` in the provided code.

- `next_logprobs_fn(prefix: tuple[int, ...]) -> dict[int, float]` returns `{token_id: log_prob}` for the next step.
- Normalized score of sequence `seq` (including `eos_id` if ended): `log_prob / (len(seq) ** length_penalty)`.
Bug report:
1. Finished beams (ending in `eos_id`) keep getting expanded at subsequent steps instead of moving to `completed`!
2. Early stopping triggers incorrectly OR completed beams are ranked by raw `log_prob` instead of length-normalized score `log_prob / (len(seq) ** length_penalty)`.
3. `no_repeat_ngram > 0` blocks n-grams incorrectly (off-by-one on slice length, and forgets to handle `no_repeat_ngram == 1` blocking repeated tokens!).
4. If no beam reaches `eos_id` within `max_steps`, returns `None`/crashes instead of falling back to the best active beam!

Return the COMPLETE fixed Python code for `beam_search_decode` returning `(best_seq_tuple, round(best_norm_score, 6))`.""",
        "starter_code": """def beam_search_decode(next_logprobs_fn, eos_id: int, beam_width: int, max_steps: int,
                       length_penalty: float = 0.6, no_repeat_ngram: int = 0):
    beams = [(0.0, ())]
    completed = []

    def violates_ngram(seq, nxt_tok):
        if no_repeat_ngram <= 1:
            return False
        cand = seq + (nxt_tok,)
        if len(cand) < no_repeat_ngram:
            return False
        tail = cand[-no_repeat_ngram:]
        for i in range(len(cand) - no_repeat_ngram - 1):
            if cand[i:i + no_repeat_ngram] == tail:
                return True
        return False

    for _ in range(max_steps):
        new_beams = []
        for lp, seq in beams:
            dist = next_logprobs_fn(seq)
            for tok, tlp in dist.items():
                if violates_ngram(seq, tok):
                    continue
                nseq = seq + (tok,)
                nlp = lp + tlp
                if tok == eos_id:
                    completed.append((nlp, nseq))
                new_beams.append((nlp, nseq))
        new_beams.sort(key=lambda x: x[0], reverse=True)
        beams = new_beams[:beam_width]

    completed.sort(key=lambda x: x[0], reverse=True)
    best_lp, best_seq = completed[0]
    norm = best_lp / (len(best_seq) ** length_penalty)
    return best_seq, round(norm, 6)
""",
        "public_tests": """def toy_lm(prefix):
    if prefix == (): return {1: -0.5, 2: -0.6}
    if prefix == (1,): return {0: -2.0, 2: -0.1}
    if prefix == (2,): return {0: -0.2}
    return {0: -0.1}
seq, sc = beam_search_decode(toy_lm, eos_id=0, beam_width=2, max_steps=4, length_penalty=1.0)
assert seq == (1, 2, 0)
""",
        "hidden_tests": """# 1) Finished beam MUST NOT expand past eos_id!
calls = []
def lm1(prefix):
    calls.append(prefix)
    if prefix == (): return {0: -0.1, 1: -1.0}
    return {0: -0.5}
seq, sc = beam_search_decode(lm1, eos_id=0, beam_width=2, max_steps=3, length_penalty=0.0)
assert seq == (0,) and (0,) not in calls

# 2) Length penalty favors longer sequence with slightly lower raw log_prob
def lm2(prefix):
    if prefix == (): return {1: -1.0, 2: -1.1}
    if prefix == (1,): return {0: -0.2}               # raw -1.2, len 2 -> -1.2 / 2^1 = -0.6
    if prefix == (2,): return {3: -0.2}
    if prefix == (2, 3): return {4: -0.2}
    if prefix == (2, 3, 4): return {0: -0.1}         # raw -1.6, len 4 -> -1.6 / 4^1 = -0.4!
    return {0: -5.0}
seq2, sc2 = beam_search_decode(lm2, eos_id=0, beam_width=2, max_steps=5, length_penalty=1.0)
assert seq2 == (2, 3, 4, 0) and abs(sc2 - (-0.4)) < 1e-6

# 3) no_repeat_ngram == 2 blocks immediate adjacent repeat (1, 2) -> (1, 2) AND no_repeat_ngram == 1 blocks token reuse!
def lm3(prefix):
    return {1: -0.1, 2: -0.2, 3: -0.5, 0: -1.0}
seq3, _ = beam_search_decode(lm3, eos_id=0, beam_width=2, max_steps=4, length_penalty=0.0, no_repeat_ngram=1)
assert len(seq3) == len(set(seq3))

def lm4(prefix):
    if prefix == (): return {1: -0.1}
    if prefix == (1,): return {2: -0.1}
    if prefix == (1, 2): return {1: -0.1}
    if prefix == (1, 2, 1): return {2: -0.01, 3: -0.5}  # 2 would repeat bigram (1, 2) immediately!
    return {0: -0.1}
seq4, _ = beam_search_decode(lm4, eos_id=0, beam_width=2, max_steps=5, length_penalty=0.0, no_repeat_ngram=2)
assert seq4 == (1, 2, 1, 3, 0)

# 4) Fallback to active beam when eos_id never emitted within max_steps
def lm_no_eos(prefix):
    return {1: -0.2, 2: -0.5}
seq5, sc5 = beam_search_decode(lm_no_eos, eos_id=0, beam_width=2, max_steps=3, length_penalty=1.0)
assert seq5 == (1, 1, 1) and abs(sc5 - (-0.2)) < 1e-6
""",
        "gold_solution": """def beam_search_decode(next_logprobs_fn, eos_id: int, beam_width: int, max_steps: int,
                       length_penalty: float = 0.6, no_repeat_ngram: int = 0):
    def norm_score(lp: float, seq: tuple) -> float:
        L = max(1, len(seq))
        return lp / (L ** length_penalty)

    def violates_ngram(seq: tuple, nxt_tok: int) -> bool:
        if no_repeat_ngram <= 0:
            return False
        if no_repeat_ngram == 1:
            return nxt_tok in seq
        cand = seq + (nxt_tok,)
        if len(cand) < no_repeat_ngram:
            return False
        tail = cand[-no_repeat_ngram:]
        for i in range(len(cand) - no_repeat_ngram):
            if cand[i:i + no_repeat_ngram] == tail:
                return True
        return False

    beams = [(0.0, ())]
    completed = []

    for _ in range(max_steps):
        if not beams:
            break
        candidates = []
        for lp, seq in beams:
            dist = next_logprobs_fn(seq)
            for tok, tlp in dist.items():
                if violates_ngram(seq, tok):
                    continue
                nseq = seq + (tok,)
                nlp = lp + float(tlp)
                if tok == eos_id:
                    completed.append((nlp, nseq))
                else:
                    candidates.append((nlp, nseq))
        candidates.sort(key=lambda x: (norm_score(x[0], x[1]), x[0]), reverse=True)
        beams = candidates[:beam_width]

    pool = completed if completed else beams
    if not pool:
        return (), 0.0
    best_lp, best_seq = max(pool, key=lambda x: (norm_score(x[0], x[1]), x[0]))
    return best_seq, round(norm_score(best_lp, best_seq), 6)
""",
    })

    # 16. ood_16: Buggy DAG Workflow Executor with Parallel Waves, Retries & Failure Propagation (Agentic Core!)
    tasks.append({
        "task_id": "test_ood_16",
        "split": "test_ood",
        "category": "code_debug",
        "difficulty": "hard",
        "entry_point": "execute_workflow",
        "prompt": """Debug and fix `execute_workflow(nodes, deps, runners)` in the provided code.

- `nodes`: dict `{node_id: {"retries": int}}` (`retries >= 0` means up to `1 + retries` total attempts).
- `deps`: list of `(parent, child)` edges (`parent` must succeed before `child` can run).
- `runners`: dict `{node_id: callable(dep_outputs: dict) -> result}` (may raise an exception on failure).
Bug report:
1. Dependency cycles are silently ignored (leaving unexecuted nodes unmarked) instead of raising `ValueError("Cycle")`.
2. When a node fails ALL its attempts, downstream dependent nodes are still executed (with missing inputs) or skipped inconsistently instead of being marked `"skipped"` cleanly while INDEPENDENT branches continue executing!
3. `retries` off-by-one: `retries=2` only tries 2 total attempts instead of 3 (`1 initial + 2 retries`).
4. `dep_outputs` passed to `runners[u]` passes ALL completed node outputs globally instead of ONLY `u`'s direct parents' outputs!
Return `{"status": {nid: "ok"|"failed"|"skipped"}, "outputs": {nid: val_for_ok_nodes}, "attempts": {nid: int}}`.""",
        "starter_code": """def execute_workflow(nodes: dict, deps: list, runners: dict) -> dict:
    parents = {u: [] for u in nodes}
    children = {u: [] for u in nodes}
    indeg = {u: 0 for u in nodes}
    for p, c in deps:
        parents[c].append(p)
        children[p].append(c)
        indeg[c] += 1

    ready = [u for u in nodes if indeg[u] == 0]
    status = {}
    outputs = {}
    attempts = {u: 0 for u in nodes}

    while ready:
        u = ready.pop(0)
        max_att = nodes[u].get("retries", 0)
        ok = False
        for _ in range(max_att):
            attempts[u] += 1
            try:
                outputs[u] = runners[u](outputs)
                ok = True
                break
            except Exception:
                pass
        status[u] = "ok" if ok else "failed"
        for c in children[u]:
            indeg[c] -= 1
            if indeg[c] == 0:
                ready.append(c)

    return {"status": status, "outputs": outputs, "attempts": attempts}
""",
        "public_tests": """calls = {"a": 0}
def run_a(d):
    calls["a"] += 1
    if calls["a"] < 2: raise RuntimeError("transient")
    return 10
res = execute_workflow({"a": {"retries": 1}, "b": {"retries": 0}}, [("a", "b")], {"a": run_a, "b": lambda d: d["a"] * 2})
assert res["status"] == {"a": "ok", "b": "ok"} and res["outputs"] == {"a": 10, "b": 20} and res["attempts"]["a"] == 2
""",
        "hidden_tests": """# Failure propagation skips downstream ONLY, independent branch still runs!
def fail_fn(d): raise ValueError("boom")
seen_keys = {}
def capture(name):
    def _fn(d):
        seen_keys[name] = sorted(d.keys())
        return sum(d.values()) + 1
    return _fn
nodes = {"a": {"retries": 2}, "b": {"retries": 0}, "c": {"retries": 0}, "indep": {"retries": 0}, "child2": {"retries": 0}}
deps = [("a", "b"), ("b", "c"), ("indep", "child2")]
runners = {"a": fail_fn, "b": capture("b"), "c": capture("c"), "indep": capture("indep"), "child2": capture("child2")}
res = execute_workflow(nodes, deps, runners)
assert res["status"] == {"a": "failed", "b": "skipped", "c": "skipped", "indep": "ok", "child2": "ok"}
assert res["attempts"]["a"] == 3 and res["attempts"]["b"] == 0 and res["attempts"]["c"] == 0
assert res["outputs"] == {"indep": 1, "child2": 2}
assert seen_keys["child2"] == ["indep"]  # ONLY direct parents!
# Direct-parent isolation check on chain x -> y -> z
seen2 = {}
def mk(name):
    def _f(d):
        seen2[name] = sorted(d.keys())
        return name
    return _f
res2 = execute_workflow({"x": {}, "y": {}, "z": {}}, [("x", "y"), ("y", "z")], {"x": mk("x"), "y": mk("y"), "z": mk("z")})
assert seen2 == {"x": [], "y": ["x"], "z": ["y"]}
# Cycle detection raises ValueError
try:
    execute_workflow({"a": {}, "b": {}}, [("a", "b"), ("b", "a")], {"a": lambda d: 1, "b": lambda d: 2})
    assert False
except ValueError:
    pass
""",
        "gold_solution": """from collections import deque

def execute_workflow(nodes: dict, deps: list, runners: dict) -> dict:
    parents = {u: [] for u in nodes}
    children = {u: [] for u in nodes}
    indeg = {u: 0 for u in nodes}
    for p, c in deps:
        if p not in nodes or c not in nodes:
            raise ValueError(f"Unknown node in dep ({p}, {c})")
        if p not in parents[c]:
            parents[c].append(p)
            children[p].append(c)
            indeg[c] += 1

    # Validate DAG via topological sort first
    q_chk = deque(sorted(u for u in nodes if indeg[u] == 0))
    deg_chk = dict(indeg)
    topo = []
    while q_chk:
        u = q_chk.popleft()
        topo.append(u)
        for c in children[u]:
            deg_chk[c] -= 1
            if deg_chk[c] == 0:
                q_chk.append(c)
    if len(topo) != len(nodes):
        raise ValueError("Cycle")

    status = {}
    outputs = {}
    attempts = {u: 0 for u in nodes}

    for u in topo:
        if any(status[p] != "ok" for p in parents[u]):
            status[u] = "skipped"
            continue
        dep_in = {p: outputs[p] for p in parents[u]}
        max_att = 1 + int(nodes[u].get("retries", 0))
        ok = False
        for _ in range(max_att):
            attempts[u] += 1
            try:
                outputs[u] = runners[u](dep_in)
                ok = True
                break
            except Exception:
                pass
        status[u] = "ok" if ok else "failed"

    return {"status": status, "outputs": outputs, "attempts": attempts}
""",
    })

    return tasks
