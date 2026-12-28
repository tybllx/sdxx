"""AlgoDebug-Hard Multi-Bug Debugging Part 3 (test_hard_26 .. test_hard_30)."""

from typing import Dict, List


def get_hard_debug_part3() -> List[Dict]:
    tasks: List[Dict] = []

    # 26. Buggy Coalescing Heap Memory Allocator
    tasks.append({
        "task_id": "test_hard_26",
        "split": "test_hard",
        "category": "hard_debug",
        "difficulty": "very_hard",
        "entry_point": "HeapAllocator",
        "prompt": """Debug and fix `HeapAllocator` in the provided code (first-fit coalescing heap allocator over a contiguous `bytearray` of size `total_size`).

API & Specification:
- `malloc(size: int) -> int | None`: allocate `size` (`> 0`) bytes using lowest-address first-fit, splitting any excess into a free block; return offset or `None` if OOM. Raise `ValueError` if `size <= 0`.
- `free(ptr: int)`: free the allocated block starting at exact offset `ptr`, maximally coalescing with all adjacent free blocks; raise `ValueError` on invalid or already-freed pointers.
- `realloc(ptr: int, new_size: int) -> int | None`: raise `ValueError` if invalid `ptr` or `new_size <= 0`. Keep `ptr` if unchanged; shrink in-place coalescing any split remainder with an adjacent free block; when growing, expand in-place into an adjacent right free block if sufficient, otherwise allocate first-fit, copy existing payload bytes, and free old block (on OOM return `None` leaving the old allocation and payload completely untouched!).
- `write(ptr, data)` / `read(ptr, length) -> bytes`: enforce valid allocated pointer and strict block-size bounds (raise `ValueError` on overflow or negative length).
- `free_blocks() -> list[tuple[int, int]]`: sorted list of `(offset, size)` of free blocks.

Reported symptoms:
- Fragmentation grows despite adjacent frees, `realloc` loses payload data or corrupts memory on OOM, double-frees corrupt metadata, and out-of-bounds reads/writes go undetected.

Return the COMPLETE fixed Python code for `HeapAllocator`.""",
        "starter_code": """class HeapAllocator:
    def __init__(self, total_size: int):
        if total_size <= 0:
            raise ValueError("total_size must be positive")
        self.total_size = total_size
        self.mem = bytearray(total_size)
        # Blocks sorted by offset: [offset, size, is_free]
        self.blocks = [[0, total_size, True]]

    def _find_block_idx(self, ptr: int) -> int:
        for i, (off, sz, is_free) in enumerate(self.blocks):
            if off == ptr and not is_free:
                return i
        return -1

    def malloc(self, size: int):
        if size <= 0:
            raise ValueError("size must be positive")
        for i, (off, sz, is_free) in enumerate(self.blocks):
            if is_free and sz >= size:
                self.blocks[i] = [off, size, False]
                if sz > size:
                    self.blocks.insert(i + 1, [off + size, sz - size, True])
                return off
        return None

    def free(self, ptr: int):
        idx = self._find_block_idx(ptr)
        if idx == -1:
            return
        self.blocks[idx][2] = True
        if idx + 1 < len(self.blocks) and self.blocks[idx + 1][2]:
            self.blocks[idx][1] += self.blocks[idx + 1][1]
            self.blocks.pop(idx + 1)
        elif idx > 0 and self.blocks[idx - 1][2]:
            self.blocks[idx - 1][1] += self.blocks[idx][1]
            self.blocks.pop(idx)

    def realloc(self, ptr: int, new_size: int):
        idx = self._find_block_idx(ptr)
        if idx == -1 or new_size <= 0:
            raise ValueError("Invalid realloc")
        off, old_sz, _ = self.blocks[idx]
        if new_size == old_sz:
            return ptr
        if new_size < old_sz:
            self.blocks[idx][1] = new_size
            self.blocks.insert(idx + 1, [off + new_size, old_sz - new_size, True])
            return ptr
        self.free(ptr)
        return self.malloc(new_size)

    def write(self, ptr: int, data: bytes):
        idx = self._find_block_idx(ptr)
        if idx == -1:
            raise ValueError("Invalid pointer")
        self.mem[ptr:ptr + len(data)] = data

    def read(self, ptr: int, length: int) -> bytes:
        idx = self._find_block_idx(ptr)
        if idx == -1:
            raise ValueError("Invalid pointer")
        return bytes(self.mem[ptr:ptr + length])

    def free_blocks(self) -> list:
        return [(off, sz) for off, sz, is_free in self.blocks if is_free]
""",
        "public_tests": """h = HeapAllocator(100)
p1 = h.malloc(20)
p2 = h.malloc(30)
p3 = h.malloc(20)
h.free(p1)
h.free(p3)
h.free(p2)  # 3-way coalesce: [0,20) + [20,50) + [50,100) -> [(0, 100)]!
assert h.free_blocks() == [(0, 100)]
""",
        "hidden_tests": """h = HeapAllocator(64)
a = h.malloc(16)
b = h.malloc(16)
c = h.malloc(16)
h.write(a, b"HELLO_WORLD_1234")
h.write(b, b"BBBBBBBBBBBBBBBB")
h.write(c, b"CCCCCCCCCCCCCCCC")

# Double free & invalid pointer must raise ValueError
h.free(c)
try:
    h.free(c)
    assert False, "Double free must raise ValueError"
except ValueError:
    pass

# Shrink b from 16 -> 8 MUST coalesce remainder [24,32) with right free block [32,64) -> [(24, 40)]!
assert h.realloc(b, 8) == b
assert h.free_blocks() == [(24, 40)]
assert h.read(b, 8) == b"BBBBBBBB"

# Grow b in-place from 8 -> 20 using adjacent free block [24,64) -> free becomes [(36, 28)]
assert h.realloc(b, 20) == b
assert h.free_blocks() == [(36, 28)]
assert h.read(b, 8) == b"BBBBBBBB"

# Grow a (at 0, size 16, blocked by b at 16) to 24 -> must relocate to 36, copy 16 bytes, free [0,16)!
a2 = h.realloc(a, 24)
assert a2 == 36
assert h.read(a2, 16) == b"HELLO_WORLD_1234"
assert h.free_blocks() == [(0, 16), (60, 4)]

# OOM realloc MUST return None and leave block & payload intact!
assert h.realloc(a2, 50) is None
assert h.read(a2, 16) == b"HELLO_WORLD_1234"
assert h.free_blocks() == [(0, 16), (60, 4)]

# Bounds check on write/read
try:
    h.write(a2, b"x" * 25)
    assert False, "Write overflow must raise ValueError"
except ValueError:
    pass
try:
    h.read(a2, 25)
    assert False, "Read overflow must raise ValueError"
except ValueError:
    pass

# Grow in-place exact fit consuming entire right free block (24 + 4 = 28)
assert h.realloc(a2, 28) == 36
assert h.free_blocks() == [(0, 16)]
""",
        "gold_solution": """class HeapAllocator:
    def __init__(self, total_size: int):
        if total_size <= 0:
            raise ValueError("total_size must be positive")
        self.total_size = total_size
        self.mem = bytearray(total_size)
        self.blocks = [[0, total_size, True]]

    def _find_block_idx(self, ptr: int) -> int:
        for i, (off, sz, is_free) in enumerate(self.blocks):
            if off == ptr and not is_free:
                return i
        return -1

    def _coalesce_at(self, idx: int):
        if idx + 1 < len(self.blocks) and self.blocks[idx][2] and self.blocks[idx + 1][2]:
            self.blocks[idx][1] += self.blocks[idx + 1][1]
            self.blocks.pop(idx + 1)
        if idx > 0 and self.blocks[idx][2] and self.blocks[idx - 1][2]:
            self.blocks[idx - 1][1] += self.blocks[idx][1]
            self.blocks.pop(idx)

    def malloc(self, size: int):
        if size <= 0:
            raise ValueError("size must be positive")
        for i, (off, sz, is_free) in enumerate(self.blocks):
            if is_free and sz >= size:
                self.blocks[i] = [off, size, False]
                if sz > size:
                    self.blocks.insert(i + 1, [off + size, sz - size, True])
                return off
        return None

    def free(self, ptr: int):
        idx = self._find_block_idx(ptr)
        if idx == -1:
            raise ValueError(f"Invalid or already freed pointer: {ptr}")
        self.blocks[idx][2] = True
        self._coalesce_at(idx)

    def realloc(self, ptr: int, new_size: int):
        idx = self._find_block_idx(ptr)
        if idx == -1 or new_size <= 0:
            raise ValueError("Invalid realloc")
        off, old_sz, _ = self.blocks[idx]
        if new_size == old_sz:
            return ptr
        if new_size < old_sz:
            rem = old_sz - new_size
            self.blocks[idx][1] = new_size
            self.blocks.insert(idx + 1, [off + new_size, rem, True])
            self._coalesce_at(idx + 1)
            return ptr

        # Try grow in-place into adjacent right free block
        if idx + 1 < len(self.blocks) and self.blocks[idx + 1][2]:
            r_off, r_sz, _ = self.blocks[idx + 1]
            if old_sz + r_sz >= new_size:
                extra = new_size - old_sz
                self.blocks[idx][1] = new_size
                if r_sz == extra:
                    self.blocks.pop(idx + 1)
                else:
                    self.blocks[idx + 1][0] = r_off + extra
                    self.blocks[idx + 1][1] = r_sz - extra
                return ptr

        # Relocate safely: allocate first so OOM leaves original untouched!
        old_data = bytes(self.mem[off:off + old_sz])
        new_ptr = self.malloc(new_size)
        if new_ptr is None:
            return None
        self.mem[new_ptr:new_ptr + old_sz] = old_data
        self.free(ptr)
        return new_ptr

    def write(self, ptr: int, data: bytes):
        idx = self._find_block_idx(ptr)
        if idx == -1:
            raise ValueError("Invalid pointer")
        sz = self.blocks[idx][1]
        if len(data) > sz:
            raise ValueError("Write exceeds block size")
        self.mem[ptr:ptr + len(data)] = data

    def read(self, ptr: int, length: int) -> bytes:
        idx = self._find_block_idx(ptr)
        if idx == -1:
            raise ValueError("Invalid pointer")
        sz = self.blocks[idx][1]
        if length < 0 or length > sz:
            raise ValueError("Read exceeds block size")
        return bytes(self.mem[ptr:ptr + length])

    def free_blocks(self) -> list:
        return [(off, sz) for off, sz, is_free in self.blocks if is_free]
""",
    })

    # 27. Buggy RFC 6902 JSON Patch + RFC 6901 JSON Pointer Atomic Engine
    tasks.append({
        "task_id": "test_hard_27",
        "split": "test_hard",
        "category": "hard_debug",
        "difficulty": "very_hard",
        "entry_point": "apply_json_patch",
        "prompt": """Debug and fix `apply_json_patch(doc, ops: list[dict])` in the provided code to strictly conform to RFC 6902 (JSON Patch) and RFC 6901 (JSON Pointer).

Specification:
- Operations: `add`, `remove`, `replace`, `move`, `copy`, `test`.
- Must be strictly atomic & side-effect-free on the caller's `doc` (return a new patched document; on any invalid operation or failed `test`, raise `ValueError` leaving `doc` completely untouched, and prevent shared mutable aliasing across `copy`/`add`).
- Follow RFC 6901 pointer decoding (`~0`, `~1`, root pointer `""`, strict array index syntax without leading zeros, `"-"` only for appending in `add`), RFC 6902 JSON equality (booleans distinct from numbers), and RFC 6902 §4.4 `move` constraints.

Reported symptoms:
- Failed patches leave input documents mutated, escaped keys containing `~01` resolve to the wrong path, `copy` shares mutable references, and non-compliant array indices or `test` comparisons slip through.

Return the COMPLETE fixed Python code for `apply_json_patch` (and its helpers).""",
        "starter_code": """def _decode_pointer(ptr: str) -> list:
    if ptr == "":
        return []
    if not ptr.startswith("/"):
        raise ValueError(f"Invalid JSON Pointer: {ptr}")
    return [tok.replace("~0", "~").replace("~1", "/") for tok in ptr[1:].split("/")]

def _parse_index(tok: str, length: int, allow_end: bool = False) -> int:
    if tok == "-" and allow_end:
        return length
    idx = int(tok)
    if idx < 0 or (idx > length if allow_end else idx >= length):
        raise ValueError(f"Index out of bounds: {tok}")
    return idx

def _resolve_parent(root, tokens: list):
    cur = root
    for tok in tokens[:-1]:
        if isinstance(cur, dict):
            if tok not in cur:
                raise ValueError(f"Missing key: {tok}")
            cur = cur[tok]
        elif isinstance(cur, list):
            cur = cur[_parse_index(tok, len(cur))]
        else:
            raise ValueError("Cannot traverse scalar")
    return cur, tokens[-1]

def _get_val(root, tokens: list):
    if not tokens:
        return root
    parent, key = _resolve_parent(root, tokens)
    if isinstance(parent, dict):
        if key not in parent:
            raise ValueError(f"Missing key: {key}")
        return parent[key]
    if isinstance(parent, list):
        return parent[_parse_index(key, len(parent))]
    raise ValueError("Cannot index scalar")

def apply_json_patch(doc, ops: list):
    cur = doc
    for op in ops:
        kind = op["op"]
        toks = _decode_pointer(op["path"])
        if kind == "add":
            parent, key = _resolve_parent(cur, toks)
            if isinstance(parent, dict):
                parent[key] = op["value"]
            elif isinstance(parent, list):
                parent.insert(_parse_index(key, len(parent), allow_end=True), op["value"])
        elif kind == "remove":
            parent, key = _resolve_parent(cur, toks)
            if isinstance(parent, dict):
                del parent[key]
            elif isinstance(parent, list):
                parent.pop(_parse_index(key, len(parent)))
        elif kind == "replace":
            parent, key = _resolve_parent(cur, toks)
            if isinstance(parent, dict):
                if key not in parent:
                    raise ValueError("Missing key")
                parent[key] = op["value"]
            elif isinstance(parent, list):
                parent[_parse_index(key, len(parent))] = op["value"]
        elif kind == "copy":
            val = _get_val(cur, _decode_pointer(op["from"]))
            parent, key = _resolve_parent(cur, toks)
            if isinstance(parent, dict):
                parent[key] = val
            elif isinstance(parent, list):
                parent.insert(_parse_index(key, len(parent), allow_end=True), val)
        elif kind == "move":
            ftoks = _decode_pointer(op["from"])
            val = _get_val(cur, ftoks)
            fp, fk = _resolve_parent(cur, ftoks)
            if isinstance(fp, dict):
                del fp[fk]
            else:
                fp.pop(_parse_index(fk, len(fp)))
            parent, key = _resolve_parent(cur, toks)
            if isinstance(parent, dict):
                parent[key] = val
            else:
                parent.insert(_parse_index(key, len(parent), allow_end=True), val)
        elif kind == "test":
            if _get_val(cur, toks) != op["value"]:
                raise ValueError("Test failed")
        else:
            raise ValueError(f"Unknown op: {kind}")
    return cur
""",
        "public_tests": """# ~01 must decode to literal '~1', NOT '/'!
doc = {"~1": "tilde_one", "/": "slash", "arr": [10, 20]}
patched = apply_json_patch(doc, [
    {"op": "test", "path": "/~01", "value": "tilde_one"},
    {"op": "add", "path": "/arr/-", "value": 30},
])
assert patched["arr"] == [10, 20, 30]
assert doc["arr"] == [10, 20]  # original untouched!
""",
        "hidden_tests": """# 1. Atomicity on failed test + JSON strict bool != int!
orig = {"flag": True, "nested": {"x": [1, 2]}}
try:
    apply_json_patch(orig, [
        {"op": "replace", "path": "/nested/x/0", "value": 99},
        {"op": "test", "path": "/flag", "value": 1},  # True != 1 in JSON!
    ])
    assert False, "JSON test must treat True != 1"
except ValueError:
    pass
assert orig == {"flag": True, "nested": {"x": [1, 2]}}

# 2. Deep copy isolation on 'copy' op!
d2 = {"a": {"k": [1]}, "b": {}}
r2 = apply_json_patch(d2, [
    {"op": "copy", "from": "/a", "path": "/b/c"},
    {"op": "add", "path": "/b/c/k/-", "value": 2},
])
assert r2["a"]["k"] == [1] and r2["b"]["c"]["k"] == [1, 2]

# 3. Leading-zero array index & '-' on replace/remove MUST fail!
for bad_op in [
    {"op": "replace", "path": "/arr/01", "value": 5},
    {"op": "remove", "path": "/arr/-"},
    {"op": "replace", "path": "/arr/-", "value": 5},
    {"op": "remove", "path": "/missing_key"},
]:
    try:
        apply_json_patch({"arr": [1, 2, 3]}, [bad_op])
        assert False, f"Should fail: {bad_op}"
    except ValueError:
        pass

# 4. Move into own proper descendant MUST fail; move to self is valid no-op!
try:
    apply_json_patch({"a": {"b": 1}}, [{"op": "move", "from": "/a", "path": "/a/c"}])
    assert False, "Move into descendant must raise ValueError"
except ValueError:
    pass
assert apply_json_patch({"a": {"b": 1}}, [{"op": "move", "from": "/a", "path": "/a"}]) == {"a": {"b": 1}}

# 5. Root pointer '' replace / add / test + ~0 / ~1 combo
d5 = {"a/b": {"m~n": [1, False]}}
r5 = apply_json_patch(d5, [
    {"op": "test", "path": "/a~1b/m~0n/1", "value": False},
    {"op": "replace", "path": "", "value": {"replaced": True}},
    {"op": "test", "path": "", "value": {"replaced": True}},
])
assert r5 == {"replaced": True}
""",
        "gold_solution": """import copy

def _decode_pointer(ptr: str) -> list:
    if ptr == "":
        return []
    if not ptr.startswith("/"):
        raise ValueError(f"Invalid JSON Pointer: {ptr}")
    return [tok.replace("~1", "/").replace("~0", "~") for tok in ptr[1:].split("/")]

def _parse_index(tok: str, length: int, allow_end: bool = False) -> int:
    if tok == "-":
        if allow_end:
            return length
        raise ValueError("'-' not allowed here")
    if not tok.isdigit() or (len(tok) > 1 and tok[0] == "0"):
        raise ValueError(f"Invalid array index: {tok}")
    idx = int(tok)
    if allow_end:
        if idx < 0 or idx > length:
            raise ValueError(f"Index out of bounds: {tok}")
    else:
        if idx < 0 or idx >= length:
            raise ValueError(f"Index out of bounds: {tok}")
    return idx

def _json_equal(a, b) -> bool:
    if type(a) is bool or type(b) is bool:
        return type(a) is type(b) and a == b
    if isinstance(a, dict) and isinstance(b, dict):
        if a.keys() != b.keys():
            return False
        return all(_json_equal(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return False
        return all(_json_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    return type(a) is type(b) and a == b

def _resolve_parent(root, tokens: list):
    cur = root
    for tok in tokens[:-1]:
        if isinstance(cur, dict):
            if tok not in cur:
                raise ValueError(f"Missing key: {tok}")
            cur = cur[tok]
        elif isinstance(cur, list):
            cur = cur[_parse_index(tok, len(cur), allow_end=False)]
        else:
            raise ValueError("Cannot traverse scalar")
    return cur, tokens[-1]

def _get_val(root, tokens: list):
    if not tokens:
        return root
    parent, key = _resolve_parent(root, tokens)
    if isinstance(parent, dict):
        if key not in parent:
            raise ValueError(f"Missing key: {key}")
        return parent[key]
    if isinstance(parent, list):
        return parent[_parse_index(key, len(parent), allow_end=False)]
    raise ValueError("Cannot index scalar")

def _add_at(root, tokens: list, val):
    v = copy.deepcopy(val)
    if not tokens:
        return v
    parent, key = _resolve_parent(root, tokens)
    if isinstance(parent, dict):
        parent[key] = v
    elif isinstance(parent, list):
        parent.insert(_parse_index(key, len(parent), allow_end=True), v)
    else:
        raise ValueError("Cannot add to scalar")
    return root

def _remove_at(root, tokens: list):
    if not tokens:
        raise ValueError("Cannot remove root")
    parent, key = _resolve_parent(root, tokens)
    if isinstance(parent, dict):
        if key not in parent:
            raise ValueError(f"Missing key: {key}")
        return parent.pop(key)
    if isinstance(parent, list):
        return parent.pop(_parse_index(key, len(parent), allow_end=False))
    raise ValueError("Cannot remove from scalar")

def apply_json_patch(doc, ops: list):
    cur = copy.deepcopy(doc)
    for op in ops:
        kind = op.get("op")
        if "path" not in op:
            raise ValueError("Missing path")
        toks = _decode_pointer(op["path"])
        if kind == "add":
            if "value" not in op:
                raise ValueError("Missing value")
            cur = _add_at(cur, toks, op["value"])
        elif kind == "remove":
            _remove_at(cur, toks)
        elif kind == "replace":
            if "value" not in op:
                raise ValueError("Missing value")
            if not toks:
                cur = copy.deepcopy(op["value"])
            else:
                parent, key = _resolve_parent(cur, toks)
                if isinstance(parent, dict):
                    if key not in parent:
                        raise ValueError(f"Missing key: {key}")
                    parent[key] = copy.deepcopy(op["value"])
                elif isinstance(parent, list):
                    parent[_parse_index(key, len(parent), allow_end=False)] = copy.deepcopy(op["value"])
                else:
                    raise ValueError("Cannot replace on scalar")
        elif kind == "copy":
            if "from" not in op:
                raise ValueError("Missing from")
            val = _get_val(cur, _decode_pointer(op["from"]))
            cur = _add_at(cur, toks, val)
        elif kind == "move":
            if "from" not in op:
                raise ValueError("Missing from")
            ftoks = _decode_pointer(op["from"])
            if len(toks) > len(ftoks) and toks[:len(ftoks)] == ftoks:
                raise ValueError("Cannot move a location into its own child")
            if ftoks == toks:
                _get_val(cur, ftoks)  # validate existence
            else:
                val = _remove_at(cur, ftoks)
                cur = _add_at(cur, toks, val)
        elif kind == "test":
            if "value" not in op:
                raise ValueError("Missing value")
            actual = _get_val(cur, toks)
            if not _json_equal(actual, op["value"]):
                raise ValueError("Test failed")
        else:
            raise ValueError(f"Unknown op: {kind}")
    return cur
""",
    })

    # 28. Buggy Rope Text Editor with Undo/Redo History
    tasks.append({
        "task_id": "test_hard_28",
        "split": "test_hard",
        "category": "hard_debug",
        "difficulty": "very_hard",
        "entry_point": "RopeEditor",
        "prompt": """Debug and fix `RopeEditor` in the provided code (binary-tree Rope text editor with undo/redo history).

Specification:
- `insert(pos, s)` (`0 <= pos <= len(self)`): inserts string `s`; raises `IndexError` out of bounds; empty `s == ""` is a true no-op (does not push undo history or clear redo).
- `delete(start, end)` (`0 <= start <= end <= len(self)`): deletes half-open range `[start, end)`; raises `IndexError` out of bounds; `start == end` is a true no-op.
- `slice(start, end) -> str` and `char_at(idx) -> str`: exact substring/character retrieval with `IndexError` on invalid bounds.
- `undo() -> bool` and `redo() -> bool`: return `True` if state changed else `False`; any new non-empty mutating edit clears redo history.

Reported symptoms:
- Multi-edit sessions corrupt substrings/deletions across tree splits, no-op edits pollute undo history, and redoing after a fresh edit restores stale branches.

Return the COMPLETE fixed Python code for `RopeEditor` (including helper node class).""",
        "starter_code": """class _RopeNode:
    def __init__(self, text: str = None, left=None, right=None):
        self.text = text
        self.left = left
        self.right = right
        if text is not None:
            self.weight = len(text)
            self.total = len(text)
        else:
            self.weight = left.total if left else 0
            self.total = self.weight + (right.total if right else 0)

    @property
    def is_leaf(self) -> bool:
        return self.text is not None

def _concat(a, b):
    if a is None or a.total == 0:
        return b
    if b is None or b.total == 0:
        return a
    return _RopeNode(left=a, right=b)

def _split(node, idx: int):
    if node is None:
        return None, None
    if node.is_leaf:
        l = _RopeNode(node.text[:idx]) if idx > 0 else None
        r = _RopeNode(node.text[idx:]) if idx < len(node.text) else None
        return l, r
    if idx < node.weight:
        ll, lr = _split(node.left, idx)
        return ll, _concat(lr, node.right)
    else:
        rl, rr = _split(node.right, idx)
        return _concat(node.left, rl), rr

class RopeEditor:
    def __init__(self, initial: str = ""):
        self.root = _RopeNode(initial) if initial else None
        self._undo = []
        self._redo = []

    def __len__(self) -> int:
        return self.root.total if self.root else 0

    def text(self) -> str:
        parts = []
        def walk(n):
            if n is None:
                return
            if n.is_leaf:
                parts.append(n.text)
            else:
                walk(n.left)
                walk(n.right)
        walk(self.root)
        return "".join(parts)

    def char_at(self, idx: int) -> str:
        if idx < 0 or idx >= len(self):
            raise IndexError(idx)
        n = self.root
        while not n.is_leaf:
            if idx < n.weight:
                n = n.left
            else:
                idx -= n.weight
                n = n.right
        return n.text[idx]

    def slice(self, start: int, end: int) -> str:
        if start < 0 or end > len(self) or start > end:
            raise IndexError((start, end))
        _, mid_r = _split(self.root, start)
        mid, _ = _split(mid_r, end)
        parts = []
        def walk(n):
            if n is None: return
            if n.is_leaf: parts.append(n.text)
            else: walk(n.left); walk(n.right)
        walk(mid)
        return "".join(parts)

    def insert(self, pos: int, s: str):
        if pos < 0 or pos > len(self):
            raise IndexError(pos)
        self._undo.append(self.root)
        l, r = _split(self.root, pos)
        self.root = _concat(_concat(l, _RopeNode(s)), r)

    def delete(self, start: int, end: int):
        if start < 0 or end > len(self) or start > end:
            raise IndexError((start, end))
        self._undo.append(self.root)
        l, mr = _split(self.root, start)
        _, r = _split(mr, end - start + 1)
        self.root = _concat(l, r)

    def undo(self) -> bool:
        if not self._undo:
            return False
        self._redo.append(self.root)
        self.root = self._undo.pop()
        return True

    def redo(self) -> bool:
        if not self._redo:
            return False
        self._undo.append(self.root)
        self.root = self._redo.pop()
        return True
""",
        "public_tests": """ed = RopeEditor("Hello World")
ed.insert(5, ", Brave")
assert ed.text() == "Hello, Brave World"
assert ed.slice(7, 12) == "Brave"
ed.delete(5, 12)
assert ed.text() == "Hello World"
""",
        "hidden_tests": """ed = RopeEditor("")
assert len(ed) == 0 and ed.text() == "" and ed.slice(0, 0) == ""
# Build multi-leaf rope via interleaved inserts & deletes, mirror with plain Python string!
ref = ""
ops = [
    ("ins", 0, "abcdef"),
    ("ins", 3, "12345"),
    ("ins", 11, "XYZ"),
    ("ins", 0, ">>>"),
    ("del", 2, 7),
    ("ins", 4, "---"),
    ("del", 0, 3),
    ("del", 8, 12),
]
history = [ref]
for kind, a, b in ops:
    if kind == "ins":
        ed.insert(a, b)
        ref = ref[:a] + b + ref[a:]
    else:
        ed.delete(a, b)
        ref = ref[:a] + ref[b:]
    history.append(ref)
    assert ed.text() == ref and len(ed) == len(ref)
    for i in range(len(ref)):
        assert ed.char_at(i) == ref[i]
    if len(ref) >= 4:
        assert ed.slice(1, len(ref) - 1) == ref[1:len(ref) - 1]

# No-op edits must NOT push to undo stack or clear redo!
ed.insert(2, "")
ed.delete(2, 2)
assert ed.undo() is True and ed.text() == history[-2]
assert ed.undo() is True and ed.text() == history[-3]
assert ed.redo() is True and ed.text() == history[-2]
# New real edit after undo MUST clear redo stack!
ed.insert(0, "NEW:")
assert ed.redo() is False
assert ed.text() == "NEW:" + history[-2]
assert ed.undo() is True and ed.text() == history[-2]

# Delete entire document & verify bounds errors
ed.delete(0, len(ed))
assert ed.text() == "" and len(ed) == 0
for bad in [lambda: ed.insert(1, "x"), lambda: ed.delete(0, 1), lambda: ed.char_at(0), lambda: ed.slice(-1, 0)]:
    try:
        bad()
        assert False
    except IndexError:
        pass
""",
        "gold_solution": """class _RopeNode:
    def __init__(self, text: str = None, left=None, right=None):
        self.text = text
        self.left = left
        self.right = right
        if text is not None:
            self.weight = len(text)
            self.total = len(text)
        else:
            self.weight = left.total if left else 0
            self.total = self.weight + (right.total if right else 0)

    @property
    def is_leaf(self) -> bool:
        return self.text is not None

def _concat(a, b):
    if a is None or a.total == 0:
        return b
    if b is None or b.total == 0:
        return a
    return _RopeNode(left=a, right=b)

def _split(node, idx: int):
    if node is None:
        return None, None
    if idx <= 0:
        return None, node
    if idx >= node.total:
        return node, None
    if node.is_leaf:
        return _RopeNode(node.text[:idx]), _RopeNode(node.text[idx:])
    if idx < node.weight:
        ll, lr = _split(node.left, idx)
        return ll, _concat(lr, node.right)
    if idx == node.weight:
        return node.left, node.right
    rl, rr = _split(node.right, idx - node.weight)
    return _concat(node.left, rl), rr

def _collect(node) -> str:
    if node is None:
        return ""
    parts = []
    stack = [node]
    while stack:
        n = stack.pop()
        if n is None:
            continue
        if n.is_leaf:
            parts.append(n.text)
        else:
            stack.append(n.right)
            stack.append(n.left)
    return "".join(parts)

class RopeEditor:
    def __init__(self, initial: str = ""):
        self.root = _RopeNode(initial) if initial else None
        self._undo = []
        self._redo = []

    def __len__(self) -> int:
        return self.root.total if self.root else 0

    def text(self) -> str:
        return _collect(self.root)

    def char_at(self, idx: int) -> str:
        if idx < 0 or idx >= len(self):
            raise IndexError(idx)
        n = self.root
        while not n.is_leaf:
            if idx < n.weight:
                n = n.left
            else:
                idx -= n.weight
                n = n.right
        return n.text[idx]

    def slice(self, start: int, end: int) -> str:
        if start < 0 or end > len(self) or start > end:
            raise IndexError((start, end))
        if start == end:
            return ""
        _, mid_r = _split(self.root, start)
        mid, _ = _split(mid_r, end - start)
        return _collect(mid)

    def insert(self, pos: int, s: str):
        if pos < 0 or pos > len(self):
            raise IndexError(pos)
        if not s:
            return
        self._undo.append(self.root)
        self._redo.clear()
        l, r = _split(self.root, pos)
        self.root = _concat(_concat(l, _RopeNode(s)), r)

    def delete(self, start: int, end: int):
        if start < 0 or end > len(self) or start > end:
            raise IndexError((start, end))
        if start == end:
            return
        self._undo.append(self.root)
        self._redo.clear()
        l, mr = _split(self.root, start)
        _, r = _split(mr, end - start)
        self.root = _concat(l, r)

    def undo(self) -> bool:
        if not self._undo:
            return False
        self._redo.append(self.root)
        self.root = self._undo.pop()
        return True

    def redo(self) -> bool:
        if not self._redo:
            return False
        self._undo.append(self.root)
        self.root = self._redo.pop()
        return True
""",
    })

    # 29. Buggy Content-Hashed Incremental Build System (Early Cutoff, Diamond, Cycles, Failure Safety)
    tasks.append({
        "task_id": "test_hard_29",
        "split": "test_hard",
        "category": "hard_debug",
        "difficulty": "very_hard",
        "entry_point": "IncrementalBuilder",
        "prompt": """Debug and fix `IncrementalBuilder` in the provided code (content-hashed incremental DAG build engine with early cutoff).

Specification:
- `set_source(name, content)`: register/update a leaf source artifact.
- `add_rule(target, deps, build_fn)`: register/update a derived target whose `build_fn(dep_outputs: dict[str, str]) -> str` computes its artifact.
- `build(target) -> str`: builds/returns `target`, evaluating shared diamond ancestors at most once per `build()` call, skipping downstream rebuilds when an upstream rebuild produces an identical content hash (early cutoff), raising `KeyError` for unknown targets/deps, raising `ValueError("Dependency cycle")` on cycles without corrupting subsequent acyclic builds, and never caching failed builds.
- `build_count(target) -> int`: total number of times `target`'s `build_fn` executed.

Reported symptoms:
- Multi-hop edits fail to propagate, comment-only upstream changes needlessly trigger full downstream rebuilds, and a single cycle or build exception bricks subsequent builds.

Return the COMPLETE fixed Python code for `IncrementalBuilder`.""",
        "starter_code": """import hashlib

def _sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

class IncrementalBuilder:
    def __init__(self):
        self.sources = {}
        self.rules = {}      # target -> (deps, fn)
        self.outputs = {}    # target -> str
        self.dirty = set()
        self.counts = {}
        self._visiting = set()

    def set_source(self, name: str, content: str):
        self.sources[name] = content
        for tgt, (deps, _) in self.rules.items():
            if name in deps:
                self.dirty.add(tgt)

    def add_rule(self, target: str, deps: list, build_fn):
        self.rules[target] = (list(deps), build_fn)
        self.counts.setdefault(target, 0)
        self.dirty.add(target)

    def build(self, target: str) -> str:
        if target in self.sources:
            return self.sources[target]
        if target not in self.rules:
            raise KeyError(target)
        if target in self._visiting:
            raise ValueError("Dependency cycle")
        self._visiting.add(target)
        deps, fn = self.rules[target]
        dep_vals = {d: self.build(d) for d in deps}
        if target in self.dirty or target not in self.outputs:
            self.counts[target] = self.counts.get(target, 0) + 1
            self.outputs[target] = fn(dep_vals)
            self.dirty.discard(target)
        self._visiting.remove(target)
        return self.outputs[target]

    def build_count(self, target: str) -> int:
        return self.counts.get(target, 0)
""",
        "public_tests": """b = IncrementalBuilder()
b.set_source("src.c", "int x = 1; // comment A")
# Strip comments so comment-only edits keep B's output identical -> early cutoff!
b.add_rule("prep", ["src.c"], lambda d: d["src.c"].split("//")[0].strip())
b.add_rule("bin", ["prep"], lambda d: f"BIN({d['prep']})")
assert b.build("bin") == "BIN(int x = 1;)"
assert b.build_count("prep") == 1 and b.build_count("bin") == 1

# Comment-only edit: prep MUST rebuild, but its output is unchanged -> bin MUST NOT rebuild!
b.set_source("src.c", "int x = 1; // comment B")
assert b.build("bin") == "BIN(int x = 1;)"
assert b.build_count("prep") == 2 and b.build_count("bin") == 1
""",
        "hidden_tests": """# 1. Real semantic edit propagates transitively through 3 hops (src -> prep -> obj -> bin)!
b = IncrementalBuilder()
b.set_source("src", "v1 # note1")
b.add_rule("prep", ["src"], lambda d: d["src"].split("#")[0].strip())
b.add_rule("obj", ["prep"], lambda d: f"O:{d['prep']}")
b.add_rule("bin", ["obj"], lambda d: f"B:{d['obj']}")
assert b.build("bin") == "B:O:v1"
assert (b.build_count("prep"), b.build_count("obj"), b.build_count("bin")) == (1, 1, 1)

# Comment-only change -> early cutoff stops at prep!
b.set_source("src", "v1 # note2")
assert b.build("bin") == "B:O:v1"
assert (b.build_count("prep"), b.build_count("obj"), b.build_count("bin")) == (2, 1, 1)

# Code change -> propagates ALL the way to bin!
b.set_source("src", "v2 # note2")
assert b.build("bin") == "B:O:v2"
assert (b.build_count("prep"), b.build_count("obj"), b.build_count("bin")) == (3, 2, 2)

# Re-building again with no changes runs 0 builds!
assert b.build("bin") == "B:O:v2"
assert (b.build_count("prep"), b.build_count("obj"), b.build_count("bin")) == (3, 2, 2)

# 2. Diamond graph builds shared base ONCE per build!
d = IncrementalBuilder()
d.set_source("x", "5")
d.add_rule("a", ["x"], lambda m: str(int(m["x"]) * 2))
d.add_rule("b", ["a"], lambda m: str(int(m["a"]) + 1))
d.add_rule("c", ["a"], lambda m: str(int(m["a"]) + 2))
d.add_rule("top", ["b", "c"], lambda m: f"{m['b']}+{m['c']}")
assert d.build("top") == "11+12" and d.build_count("a") == 1
d.set_source("x", "6")
assert d.build("top") == "13+14" and d.build_count("a") == 2

# 3. Cycle detection cleans visiting stack properly!
c = IncrementalBuilder()
c.add_rule("p", ["q"], lambda m: m["q"])
c.add_rule("q", ["p"], lambda m: m["p"])
c.set_source("ok_src", "hi")
c.add_rule("ok", ["ok_src"], lambda m: m["ok_src"].upper())
try:
    c.build("p")
    assert False, "Cycle must raise ValueError"
except ValueError:
    pass
# After cycle error, normal target AND fixed rule must work cleanly!
assert c.build("ok") == "HI"
c.add_rule("q", ["ok_src"], lambda m: m["ok_src"] + "!")
assert c.build("p") == "hi!"

# 4. Failed build does NOT poison cache
f = IncrementalBuilder()
f.set_source("n", "0")
f.add_rule("inv", ["n"], lambda m: str(10 // int(m["n"])))
try:
    f.build("inv")
    assert False
except ZeroDivisionError:
    pass
assert f.build_count("inv") == 1
# Still broken if built again with same n=0 -> MUST re-execute and fail, not return stale cache!
try:
    f.build("inv")
    assert False
except ZeroDivisionError:
    pass
assert f.build_count("inv") == 2
f.set_source("n", "2")
assert f.build("inv") == "5" and f.build_count("inv") == 3
""",
        "gold_solution": """import hashlib

def _sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

class IncrementalBuilder:
    def __init__(self):
        self.sources = {}
        self.rules = {}          # target -> (deps, fn)
        self.outputs = {}        # target -> (output_str, output_hash)
        self.last_dep_hashes = {}  # target -> tuple of (dep_name, dep_hash)
        self.counts = {}
        self._visiting = set()

    def set_source(self, name: str, content: str):
        self.sources[name] = content

    def add_rule(self, target: str, deps: list, build_fn):
        self.rules[target] = (list(deps), build_fn)
        self.counts.setdefault(target, 0)
        # Rule changed -> invalidate recorded dep hashes so target re-verifies/rebuilds
        self.last_dep_hashes.pop(target, None)

    def _build_with_hash(self, target: str, memo_run: dict):
        if target in memo_run:
            return memo_run[target]
        if target in self.sources:
            val = self.sources[target]
            res = (val, _sha(val))
            memo_run[target] = res
            return res
        if target not in self.rules:
            raise KeyError(target)
        if target in self._visiting:
            raise ValueError("Dependency cycle")
        self._visiting.add(target)
        try:
            deps, fn = self.rules[target]
            dep_vals = {}
            cur_dep_hashes = []
            for d in deps:
                dval, dhash = self._build_with_hash(d, memo_run)
                dep_vals[d] = dval
                cur_dep_hashes.append((d, dhash))
            sig = tuple(cur_dep_hashes)
            if target in self.outputs and self.last_dep_hashes.get(target) == sig:
                res = self.outputs[target]
            else:
                self.counts[target] = self.counts.get(target, 0) + 1
                out_str = fn(dep_vals)
                res = (out_str, _sha(out_str))
                self.outputs[target] = res
                self.last_dep_hashes[target] = sig
            memo_run[target] = res
            return res
        finally:
            self._visiting.discard(target)

    def build(self, target: str) -> str:
        memo_run = {}
        val, _ = self._build_with_hash(target, memo_run)
        return val

    def build_count(self, target: str) -> int:
        return self.counts.get(target, 0)
""",
    })

    # 30. Buggy Thompson NFA + Subset-Construction DFA Regex Compiler
    tasks.append({
        "task_id": "test_hard_30",
        "split": "test_hard",
        "category": "hard_debug",
        "difficulty": "very_hard",
        "entry_point": "RegexDFACompiler",
        "prompt": """Debug and fix `RegexDFACompiler` in the provided code (Thompson NFA + subset-construction DFA full-string matcher WITHOUT using Python's `re` module).

Specification:
- Supports literals, wildcard `.` (any single character, including characters not appearing elsewhere in the pattern), escaped metacharacters (`\\.`, `\\*`, `\\+`, `\\?`, `\\|`, `\\(`, `\\)`, `\\\\`), grouping `(...)`, alternation `|`, concatenation, postfix quantifiers `*`, `+`, `?`, empty pattern `""`, and empty alternation branches (`a|`, `(|y)`).
- Standard regex operator precedence: postfix (`*`, `+`, `?`) > concatenation > alternation (`|`).
- `match(text: str) -> bool` returns `True` iff `pattern` matches the entire string `text`.

Reported symptoms:
- Complex patterns with adjacent groups, nested quantifiers, empty branches, alternation precedence, or wildcards fail with wrong matches or `IndexError`.

Return the COMPLETE fixed Python code for `RegexDFACompiler`.""",
        "starter_code": """class RegexDFACompiler:
    def __init__(self, pattern: str):
        self.pattern = pattern
        self._next_state = 0
        self.nfa_eps = {}    # state -> set of states
        self.nfa_trans = {}  # state -> list of (symbol_or_ANY, target_state)
        self.start, self.accept = self._build_nfa(pattern)
        self.dfa_start, self.dfa_accept, self.dfa_trans, self.dfa_default = self._build_dfa()

    def _new_state(self) -> int:
        s = self._next_state
        self._next_state += 1
        self.nfa_eps[s] = set()
        self.nfa_trans[s] = []
        return s

    def _tokenize(self, pat: str) -> list:
        toks = []
        i = 0
        while i < len(pat):
            ch = pat[i]
            if ch == "\\\\" and i + 1 < len(pat):
                toks.append(("LIT", pat[i + 1]))
                i += 2
            elif ch == ".":
                toks.append(("ANY", None))
                i += 1
            elif ch in "|*+?()":
                toks.append(("OP", ch))
                i += 1
            else:
                toks.append(("LIT", ch))
                i += 1
        return toks

    def _add_concat(self, toks: list) -> list:
        out = []
        for i, tok in enumerate(toks):
            out.append(tok)
            if i + 1 < len(toks):
                nxt = toks[i + 1]
                if tok[0] in ("LIT", "ANY") and nxt[0] in ("LIT", "ANY"):
                    out.append(("OP", "."))
        return out

    def _to_postfix(self, toks: list) -> list:
        prec = {"|": 1, ".": 1, "*": 3, "+": 3, "?": 3}
        out = []
        ops = []
        for t in toks:
            if t[0] in ("LIT", "ANY"):
                out.append(t)
            elif t == ("OP", "("):
                ops.append(t)
            elif t == ("OP", ")"):
                while ops and ops[-1] != ("OP", "("):
                    out.append(ops.pop())
                ops.pop()
            else:
                while ops and ops[-1] != ("OP", "(") and prec[ops[-1][1]] >= prec[t[1]]:
                    out.append(ops.pop())
                ops.append(t)
        while ops:
            out.append(ops.pop())
        return out

    def _build_nfa(self, pat: str):
        toks = self._add_concat(self._tokenize(pat))
        pf = self._to_postfix(toks)
        stack = []
        for t in pf:
            if t[0] == "LIT":
                s, e = self._new_state(), self._new_state()
                self.nfa_trans[s].append((t[1], e))
                stack.append((s, e))
            elif t[0] == "ANY":
                s, e = self._new_state(), self._new_state()
                self.nfa_trans[s].append(("__ANY__", e))
                stack.append((s, e))
            elif t == ("OP", "."):
                s2, e2 = stack.pop()
                s1, e1 = stack.pop()
                self.nfa_eps[e1].add(s2)
                stack.append((s1, e2))
            elif t == ("OP", "|"):
                s2, e2 = stack.pop()
                s1, e1 = stack.pop()
                s, e = self._new_state(), self._new_state()
                self.nfa_eps[s].update([s1, s2])
                self.nfa_eps[e1].add(e)
                self.nfa_eps[e2].add(e)
                stack.append((s, e))
            elif t == ("OP", "*"):
                s1, e1 = stack.pop()
                s, e = self._new_state(), self._new_state()
                self.nfa_eps[s].update([s1, e])
                self.nfa_eps[e1].update([s1, e])
                stack.append((s, e))
            elif t == ("OP", "+"):
                s1, e1 = stack.pop()
                s, e = self._new_state(), self._new_state()
                self.nfa_eps[s].add(s1)
                self.nfa_eps[e1].update([s1, e])
                stack.append((s, e))
            elif t == ("OP", "?"):
                s1, e1 = stack.pop()
                s, e = self._new_state(), self._new_state()
                self.nfa_eps[s].update([s1, e])
                self.nfa_eps[e1].add(e)
                stack.append((s, e))
        return stack.pop()

    def _epsilon_closure(self, states) -> frozenset:
        res = set(states)
        for s in list(states):
            res.update(self.nfa_eps[s])
        return frozenset(res)

    def _build_dfa(self):
        start_set = self._epsilon_closure({self.start})
        dfa_trans = {}
        dfa_default = {}
        dfa_accept = set()
        queue = [start_set]
        seen = {start_set}
        while queue:
            cur = queue.pop(0)
            if self.accept in cur:
                dfa_accept.add(cur)
            dfa_trans[cur] = {}
            syms = set()
            for s in cur:
                for sym, _ in self.nfa_trans[s]:
                    if sym != "__ANY__":
                        syms.add(sym)
            for sym in syms:
                nxt = set()
                for s in cur:
                    for tsym, tgt in self.nfa_trans[s]:
                        if tsym == sym or tsym == "__ANY__":
                            nxt.add(tgt)
                if nxt:
                    nc = self._epsilon_closure(nxt)
                    dfa_trans[cur][sym] = nc
                    if nc not in seen:
                        seen.add(nc)
                        queue.append(nc)
            dfa_default[cur] = None
        return start_set, dfa_accept, dfa_trans, dfa_default

    def match(self, text: str) -> bool:
        cur = self.dfa_start
        for ch in text:
            if ch in self.dfa_trans[cur]:
                cur = self.dfa_trans[cur][ch]
            elif self.dfa_default[cur] is not None:
                cur = self.dfa_default[cur]
            else:
                return False
        return cur in self.dfa_accept
""",
        "public_tests": """r1 = RegexDFACompiler("(a|b)+(c|d)?")
assert r1.match("abbc") is True and r1.match("a") is True and r1.match("c") is False
r2 = RegexDFACompiler(r"a\\.b.c")
assert r2.match("a.bZc") is True and r2.match("aXbZc") is False
""",
        "hidden_tests": """# 1. Precedence: ab|cd means (ab)|(cd), NOT a(b|c)d!
r1 = RegexDFACompiler("ab|cd")
assert r1.match("ab") is True and r1.match("cd") is True
assert r1.match("abd") is False and r1.match("acd") is False

# 2. Nested/chained epsilon closures: (a*)*, a?b?c?, ((a|b)*)*c
r2 = RegexDFACompiler("((a*)*b?)+c")
assert r2.match("c") is True and r2.match("aaabac") is True and r2.match("aaab") is False
r3 = RegexDFACompiler("a?b?c?")
assert r3.match("") is True and r3.match("ac") is True and r3.match("abc") is True and r3.match("ba") is False

# 3. Empty pattern & empty alternation branches!
r_empty = RegexDFACompiler("")
assert r_empty.match("") is True and r_empty.match("a") is False
r_alt_empty = RegexDFACompiler("a|")
assert r_alt_empty.match("") is True and r_alt_empty.match("a") is True and r_alt_empty.match("b") is False
r_grp_empty = RegexDFACompiler("x(|y)z")
assert r_grp_empty.match("xz") is True and r_grp_empty.match("xyz") is True and r_grp_empty.match("xyyz") is False

# 4. Wildcard '.' matches unseen characters AND explicit chars simultaneously!
r_wild = RegexDFACompiler("a.*b|a.c")
assert r_wild.match("a123XYZb") is True and r_wild.match("a@c") is True
assert r_wild.match("ab") is True and r_wild.match("ac") is False and r_wild.match("aXYc") is False

# 5. Escaped metacharacters: \\*, \\+, \\?, \\(, \\), \\|, \\\\
r_esc = RegexDFACompiler(r"\\(a\\+b\\)\\*\\\\\\|c\\?")
assert r_esc.match("(a+b)*\\|c?") is True
assert r_esc.match("a+b") is False

# 6. Adjacent parenthesized groups & post-quantifier concatenation
r_adj = RegexDFACompiler("(a|b)(c|d)e*f+(g|h)")
assert r_adj.match("acffg") is True and r_adj.match("bdeeefh") is True and r_adj.match("aceg") is False
""",
        "gold_solution": r"""class RegexDFACompiler:
    _ANY = object()

    def __init__(self, pattern: str):
        self.pattern = pattern
        self._next_state = 0
        self.nfa_eps = {}
        self.nfa_trans = {}
        self.start, self.accept = self._build_nfa(pattern)
        self.dfa_start, self.dfa_accept, self.dfa_trans, self.dfa_default = self._build_dfa()

    def _new_state(self) -> int:
        s = self._next_state
        self._next_state += 1
        self.nfa_eps[s] = set()
        self.nfa_trans[s] = []
        return s

    def _tokenize(self, pat: str) -> list:
        toks = []
        i = 0
        while i < len(pat):
            ch = pat[i]
            if ch == "\\" and i + 1 < len(pat):
                toks.append(("LIT", pat[i + 1]))
                i += 2
            elif ch == ".":
                toks.append(("ANY", None))
                i += 1
            elif ch in "|*+?()":
                toks.append(("OP", ch))
                i += 1
            else:
                toks.append(("LIT", ch))
                i += 1
        return toks

    def _parse_and_build(self, toks: list):
        pos = [0]
        n = len(toks)

        def eps_frag():
            s, e = self._new_state(), self._new_state()
            self.nfa_eps[s].add(e)
            return (s, e)

        def parse_alt():
            branches = [parse_concat()]
            while pos[0] < n and toks[pos[0]] == ("OP", "|"):
                pos[0] += 1
                branches.append(parse_concat())
            if len(branches) == 1:
                return branches[0]
            s, e = self._new_state(), self._new_state()
            for bs, be in branches:
                self.nfa_eps[s].add(bs)
                self.nfa_eps[be].add(e)
            return (s, e)

        def parse_concat():
            frags = []
            while pos[0] < n and toks[pos[0]] not in (("OP", "|"), ("OP", ")")):
                frags.append(parse_quant())
            if not frags:
                return eps_frag()
            s, e = frags[0]
            for ns, ne in frags[1:]:
                self.nfa_eps[e].add(ns)
                e = ne
            return (s, e)

        def parse_quant():
            frag = parse_atom()
            while pos[0] < n and toks[pos[0]][0] == "OP" and toks[pos[0]][1] in "*+?":
                q = toks[pos[0]][1]
                pos[0] += 1
                s1, e1 = frag
                s, e = self._new_state(), self._new_state()
                if q == "*":
                    self.nfa_eps[s].update([s1, e])
                    self.nfa_eps[e1].update([s1, e])
                elif q == "+":
                    self.nfa_eps[s].add(s1)
                    self.nfa_eps[e1].update([s1, e])
                else:
                    self.nfa_eps[s].update([s1, e])
                    self.nfa_eps[e1].add(e)
                frag = (s, e)
            return frag

        def parse_atom():
            t = toks[pos[0]]
            if t == ("OP", "("):
                pos[0] += 1
                inner = parse_alt()
                if pos[0] >= n or toks[pos[0]] != ("OP", ")"):
                    raise ValueError("Unclosed '('")
                pos[0] += 1
                return inner
            if t[0] == "LIT":
                pos[0] += 1
                s, e = self._new_state(), self._new_state()
                self.nfa_trans[s].append((t[1], e))
                return (s, e)
            if t[0] == "ANY":
                pos[0] += 1
                s, e = self._new_state(), self._new_state()
                self.nfa_trans[s].append((self._ANY, e))
                return (s, e)
            raise ValueError(f"Unexpected token: {t}")

        res = parse_alt()
        if pos[0] != n:
            raise ValueError("Trailing tokens")
        return res

    def _build_nfa(self, pat: str):
        toks = self._tokenize(pat)
        return self._parse_and_build(toks)

    def _epsilon_closure(self, states) -> frozenset:
        res = set(states)
        stack = list(states)
        while stack:
            s = stack.pop()
            for nxt in self.nfa_eps[s]:
                if nxt not in res:
                    res.add(nxt)
                    stack.append(nxt)
        return frozenset(res)

    def _build_dfa(self):
        start_set = self._epsilon_closure({self.start})
        dfa_trans = {}
        dfa_default = {}
        dfa_accept = set()
        queue = [start_set]
        seen = {start_set}
        while queue:
            cur = queue.pop(0)
            if self.accept in cur:
                dfa_accept.add(cur)
            dfa_trans[cur] = {}
            syms = set()
            any_targets = set()
            for s in cur:
                for sym, tgt in self.nfa_trans[s]:
                    if sym is self._ANY:
                        any_targets.add(tgt)
                    else:
                        syms.add(sym)

            if any_targets:
                def_state = self._epsilon_closure(any_targets)
                dfa_default[cur] = def_state
                if def_state not in seen:
                    seen.add(def_state)
                    queue.append(def_state)
            else:
                dfa_default[cur] = None

            for sym in syms:
                nxt = set(any_targets)
                for s in cur:
                    for tsym, tgt in self.nfa_trans[s]:
                        if tsym == sym:
                            nxt.add(tgt)
                if nxt:
                    nc = self._epsilon_closure(nxt)
                    dfa_trans[cur][sym] = nc
                    if nc not in seen:
                        seen.add(nc)
                        queue.append(nc)
        return start_set, dfa_accept, dfa_trans, dfa_default

    def match(self, text: str) -> bool:
        cur = self.dfa_start
        for ch in text:
            tmap = self.dfa_trans[cur]
            if ch in tmap:
                cur = tmap[ch]
            elif self.dfa_default[cur] is not None:
                cur = self.dfa_default[cur]
            else:
                return False
        return cur in self.dfa_accept
""",
    })

    return tasks
