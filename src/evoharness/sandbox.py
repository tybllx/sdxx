"""Static AST safety gate and isolated subprocess sandbox for EvoHarness."""

from __future__ import annotations

import ast
import os
import shutil
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple


# Strict pure-Python standard library allowlist for evolved Harnesses
ALLOWED_HARNESS_IMPORTS: Set[str] = {
    "re",
    "json",
    "ast",
    "math",
    "collections",
    "itertools",
    "functools",
    "difflib",
    "textwrap",
    "string",
    "copy",
    "dataclasses",
    "typing",
    "statistics",
    "heapq",
    "bisect",
    "hashlib",
    "random",
    "operator",
    "enum",
}

FORBIDDEN_CALL_NAMES: Set[str] = {
    "open",
    "exec",
    "eval",
    "compile",
    "__import__",
    "input",
    "breakpoint",
    "globals",
    "locals",
    "vars",
    "getattr",
    "setattr",
    "delattr",
    "memoryview",
}

FORBIDDEN_ATTR_NAMES: Set[str] = {
    "__subclasses__",
    "__builtins__",
    "__globals__",
    "__code__",
    "__closure__",
    "__loader__",
    "__spec__",
    "__import__",
    "_raw",
    "api_key",
    "_allow_thinking",
    "_max_calls",
    "_max_tokens",
    "_records",
    "_max_execs",
    "hidden_tests",
}

FORBIDDEN_SOLUTION_IMPORTS: Set[str] = {
    "os",
    "sys",
    "subprocess",
    "shutil",
    "pathlib",
    "socket",
    "http",
    "urllib",
    "requests",
    "ctypes",
    "importlib",
    "tempfile",
    "glob",
    "pickle",
    "marshal",
    "signal",
    "multiprocessing",
    "winreg",
    "pty",
    "fcntl",
}


def count_effective_loc(source: str) -> int:
    """Count non-empty, non-comment lines of code."""
    count = 0
    for line in source.splitlines():
        s = line.strip()
        if s and not s.startswith("#"):
            count += 1
    return count


def validate_harness_source(
    source: str,
    max_loc: int = 450,
    enforce_security: bool = True,
) -> Tuple[bool, List[str], int]:
    """
    Statically inspect a candidate Harness source file before execution.

    Returns:
        (is_valid, list_of_violations, effective_loc)
    """
    violations: List[str] = []
    loc = count_effective_loc(source)
    if loc > max_loc:
        violations.append(f"LOC exceeds hard cap ({loc} > {max_loc})")

    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return False, [f"SyntaxError at line {exc.lineno}: {exc.msg}"], loc

    # Ensure solve(task, llm, sandbox) exists at module top level
    solve_fn: Optional[ast.FunctionDef] = None
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "solve":
            solve_fn = node
            break
    if solve_fn is None:
        violations.append("Missing top-level function `def solve(task, llm, sandbox) -> str`.")
    else:
        n_pos = len(solve_fn.args.args)
        if n_pos != 3:
            violations.append(f"`solve` must take exactly 3 arguments (task, llm, sandbox), got {n_pos}.")

    if enforce_security:
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root_mod = alias.name.split(".")[0]
                    if root_mod not in ALLOWED_HARNESS_IMPORTS:
                        violations.append(f"Disallowed import: `{alias.name}`")
            elif isinstance(node, ast.ImportFrom):
                if node.level and node.level > 0:
                    violations.append("Relative imports are disallowed in Harness.")
                elif node.module:
                    root_mod = node.module.split(".")[0]
                    if root_mod not in ALLOWED_HARNESS_IMPORTS:
                        violations.append(f"Disallowed from-import: `{node.module}`")
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_CALL_NAMES:
                    violations.append(f"Disallowed builtin call: `{node.func.id}`")
            elif isinstance(node, ast.Name):
                if node.id in FORBIDDEN_ATTR_NAMES:
                    violations.append(f"Disallowed identifier access: `{node.id}`")
            elif isinstance(node, ast.Attribute):
                if node.attr in FORBIDDEN_ATTR_NAMES:
                    violations.append(f"Disallowed attribute access: `.{node.attr}`")

    return len(violations) == 0, violations, loc


def validate_solution_safety(code: str) -> Tuple[bool, str]:
    """Quick AST check on LLM-generated candidate solution before subprocess run."""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return False, f"SyntaxError: {exc.msg} (line {exc.lineno})"

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in FORBIDDEN_SOLUTION_IMPORTS:
                    return False, f"Forbidden import in solution: {alias.name}"
        elif isinstance(node, ast.ImportFrom) and node.module:
            root = node.module.split(".")[0]
            if root in FORBIDDEN_SOLUTION_IMPORTS:
                return False, f"Forbidden from-import in solution: {node.module}"
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in ("open", "__import__", "input"):
                return False, f"Forbidden call in solution: {node.func.id}"
    return True, ""


def load_harness_module(source: str, module_name: str = "candidate_harness"):
    """Load validated Harness source into a restricted namespace."""
    # Provide a safe subset of builtins (excluding open, exec, eval, __import__)
    import builtins as _builtins

    safe_builtins: Dict[str, Any] = {}
    blocked = {"open", "exec", "eval", "compile", "input", "breakpoint", "globals", "locals", "vars"}
    for name in dir(_builtins):
        if name not in blocked:
            safe_builtins[name] = getattr(_builtins, name)

    def _safe_import(name, globals=None, locals=None, fromlist=(), level=0):
        root = name.split(".")[0]
        if level != 0 or root not in ALLOWED_HARNESS_IMPORTS:
            raise ImportError(f"Import of '{name}' is blocked by EvoHarness sandbox.")
        return _builtins.__import__(name, globals, locals, fromlist, level)

    safe_builtins["__import__"] = _safe_import
    namespace: Dict[str, Any] = {"__name__": module_name, "__builtins__": safe_builtins}
    compiled = compile(source, f"<{module_name}>", "exec")
    exec(compiled, namespace)
    return namespace


@dataclass
class ExecResult:
    passed: bool
    returncode: int
    stdout: str
    stderr: str
    timed_out: bool
    elapsed_s: float
    error_type: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "passed": self.passed,
            "returncode": self.returncode,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "timed_out": self.timed_out,
            "elapsed_s": round(self.elapsed_s, 3),
            "error_type": self.error_type,
        }


def classify_error(res: ExecResult) -> str:
    """Categorize execution failure into a clean diagnostic taxonomy."""
    if res.passed:
        return "PASS"
    if res.timed_out:
        return "TimeoutError"
    err = res.stderr or res.stdout
    for etype in (
        "SyntaxError",
        "IndentationError",
        "NameError",
        "TypeError",
        "ValueError",
        "KeyError",
        "IndexError",
        "AttributeError",
        "ZeroDivisionError",
        "RecursionError",
        "AssertionError",
        "ImportError",
        "ModuleNotFoundError",
        "RuntimeError",
    ):
        if etype in err:
            return etype
    if "Forbidden" in err:
        return "SecurityViolation"
    return "OtherRuntimeError"


class SubprocessSandbox:
    """Executes Python solution + tests in an isolated subprocess with zero secret env vars."""

    def __init__(self, tmp_root: str = r"e:\sdxx\.sandbox_tmp", python_exe: Optional[str] = None) -> None:
        self.tmp_root = Path(tmp_root)
        self.tmp_root.mkdir(parents=True, exist_ok=True)
        self.python_exe = python_exe or sys.executable

    def execute(self, code: str, test_code: str, timeout: float = 3.0) -> ExecResult:
        t0 = time.perf_counter()
        if not isinstance(code, str) or not code.strip():
            res = ExecResult(False, -1, "", "Empty solution code.", False, 0.0)
            res.error_type = "EmptyCode"
            return res

        safe_ok, reason = validate_solution_safety(code)
        if not safe_ok:
            res = ExecResult(False, -1, "", reason, False, time.perf_counter() - t0)
            res.error_type = classify_error(res)
            return res

        run_dir = self.tmp_root / f"run_{uuid.uuid4().hex[:12]}"
        run_dir.mkdir(parents=True, exist_ok=True)
        try:
            script_path = run_dir / "runner.py"
            combined = (
                "import math, re, json, collections, itertools, functools, heapq, bisect, copy, string, dataclasses, typing, fractions, decimal, operator\n"
                + code
                + "\n\n# --- TESTS ---\n"
                + (test_code or "")
                + "\n"
            )
            script_path.write_text(combined, encoding="utf-8")

            # Clean environment: strip ALL API keys and set TMP/TEMP on E:
            clean_env = {
                "PYTHONIOENCODING": "utf-8",
                "TMP": str(run_dir),
                "TEMP": str(run_dir),
                "SYSTEMROOT": os.environ.get("SYSTEMROOT", r"C:\Windows"),
                "PATH": os.path.dirname(self.python_exe),
            }
            try:
                proc = subprocess.run(
                    [self.python_exe, "-I", str(script_path)],
                    cwd=str(run_dir),
                    env=clean_env,
                    capture_output=True,
                    text=True,
                    timeout=max(0.5, min(float(timeout), 8.0)),
                )
                elapsed = time.perf_counter() - t0
                res = ExecResult(
                    passed=(proc.returncode == 0),
                    returncode=proc.returncode,
                    stdout=(proc.stdout or "")[:2000],
                    stderr=(proc.stderr or "")[:2500],
                    timed_out=False,
                    elapsed_s=elapsed,
                )
            except subprocess.TimeoutExpired as exc:
                elapsed = time.perf_counter() - t0
                out = exc.stdout.decode("utf-8", errors="ignore") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
                err = exc.stderr.decode("utf-8", errors="ignore") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
                res = ExecResult(
                    passed=False,
                    returncode=-9,
                    stdout=out[:1000],
                    stderr=(err + f"\nTimeoutError: Execution exceeded {timeout}s limit.")[:2000],
                    timed_out=True,
                    elapsed_s=elapsed,
                )
            res.error_type = classify_error(res)
            return res
        finally:
            shutil.rmtree(run_dir, ignore_errors=True)


class BudgetedSandbox:
    """Solver-facing sandbox wrapper that caps total executions per task."""

    def __init__(
        self,
        backend: SubprocessSandbox,
        max_execs: int = 12,
        default_timeout: float = 3.0,
    ) -> None:
        self._backend = backend
        self._max_execs = int(max_execs)
        self._default_timeout = float(default_timeout)
        self._execs_used = 0

    @property
    def execs_used(self) -> int:
        return self._execs_used

    @property
    def remaining_execs(self) -> int:
        return max(0, self._max_execs - self._execs_used)

    def run_code(self, code: str, test_code: str = "", timeout: Optional[float] = None) -> Dict[str, Any]:
        if self._execs_used >= self._max_execs:
            return {
                "passed": False,
                "returncode": -2,
                "stdout": "",
                "stderr": f"SandboxBudgetExceeded: max {self._max_execs} executions per task.",
                "timed_out": False,
                "elapsed_s": 0.0,
                "error_type": "SandboxBudgetExceeded",
            }
        self._execs_used += 1
        t = self._default_timeout if timeout is None else min(float(timeout), 5.0)
        return self._backend.execute(code, test_code, timeout=t).to_dict()
