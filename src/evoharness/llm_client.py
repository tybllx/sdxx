"""Budgeted OpenAI-compatible LLM client with strict call/token accounting."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import requests


class BudgetExceededError(RuntimeError):
    """Raised when a Harness exceeds its per-task LLM call or token budget."""


@dataclass
class LLMCallRecord:
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    latency_s: float
    temperature: float
    thinking: bool


class RawLLMClient:
    """Thin HTTP client for OpenAI-compatible chat completion APIs."""

    def __init__(
        self,
        base_url: str = "https://api.deepseek.com/v1/chat/completions",
        api_key_env: str = "EVA_LLM_A_API_KEY",
        model_env: str = "EVA_LLM_A_MODEL",
        fallback_model: str = "deepseek-flash",
        request_timeout_s: float = 120.0,
        max_retries: int = 4,
    ) -> None:
        self.base_url = base_url
        self.api_key = os.environ.get(api_key_env, "").strip()
        if not self.api_key:
            raise EnvironmentError(f"Missing API key in environment variable: {api_key_env}")
        self.model = os.environ.get(model_env, fallback_model).strip() or fallback_model
        self.request_timeout_s = request_timeout_s
        self.max_retries = max_retries
        self._session = requests.Session()

    def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.2,
        max_tokens: int = 1800,
        thinking: bool = False,
        reasoning_effort: Optional[str] = None,
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "max_tokens": int(max_tokens),
        }
        if thinking:
            payload["thinking"] = {"type": "enabled"}
            if reasoning_effort:
                payload["reasoning_effort"] = reasoning_effort
        else:
            payload["thinking"] = {"type": "disabled"}
            payload["temperature"] = float(temperature)

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        last_err: Optional[Exception] = None
        for attempt in range(self.max_retries):
            t0 = time.perf_counter()
            try:
                resp = self._session.post(
                    self.base_url,
                    headers=headers,
                    json=payload,
                    timeout=self.request_timeout_s,
                )
                latency = time.perf_counter() - t0
                if resp.status_code == 200:
                    data = resp.json()
                    msg = data["choices"][0]["message"]
                    content = msg.get("content") or ""
                    reasoning = msg.get("reasoning_content") or ""
                    usage = data.get("usage") or {}
                    return {
                        "content": content,
                        "reasoning_content": reasoning,
                        "prompt_tokens": int(usage.get("prompt_tokens", 0)),
                        "completion_tokens": int(usage.get("completion_tokens", 0)),
                        "total_tokens": int(usage.get("total_tokens", 0)),
                        "latency_s": latency,
                    }
                if resp.status_code in (429, 500, 502, 503, 504):
                    wait_s = min(16.0, 1.5 * (2 ** attempt))
                    time.sleep(wait_s)
                    last_err = RuntimeError(f"HTTP {resp.status_code}: {resp.text[:250]}")
                    continue
                raise RuntimeError(f"LLM API error HTTP {resp.status_code}: {resp.text[:400]}")
            except (requests.RequestException, KeyError, ValueError) as exc:
                last_err = exc
                if attempt + 1 < self.max_retries:
                    time.sleep(min(12.0, 1.5 * (2 ** attempt)))
                    continue
                raise RuntimeError(f"LLM API failed after {self.max_retries} attempts: {exc}") from exc
        raise RuntimeError(f"LLM API failed: {last_err}")


class BudgetedLLMClient:
    """
    Solver-facing LLM interface exposed to candidate Harnesses.

    Hard-enforces per-task call and token caps, and locks `thinking` mode so
    a Harness cannot cheat by modifying model reasoning settings.
    """

    def __init__(
        self,
        raw_client: RawLLMClient,
        max_calls: int = 6,
        max_tokens: int = 12000,
        allow_thinking: bool = False,
        reasoning_effort: Optional[str] = None,
    ) -> None:
        self._raw = raw_client
        self._max_calls = int(max_calls)
        self._max_tokens = int(max_tokens)
        self._allow_thinking = bool(allow_thinking)
        self._reasoning_effort = reasoning_effort
        self._records: List[LLMCallRecord] = []

    @property
    def max_calls(self) -> int:
        return self._max_calls

    @property
    def max_tokens(self) -> int:
        return self._max_tokens

    @property
    def calls_used(self) -> int:
        return len(self._records)

    @property
    def total_tokens(self) -> int:
        return sum(r.total_tokens for r in self._records)

    @property
    def prompt_tokens(self) -> int:
        return sum(r.prompt_tokens for r in self._records)

    @property
    def completion_tokens(self) -> int:
        return sum(r.completion_tokens for r in self._records)

    @property
    def total_latency_s(self) -> float:
        return sum(r.latency_s for r in self._records)

    @property
    def remaining_calls(self) -> int:
        return max(0, self._max_calls - self.calls_used)

    @property
    def remaining_tokens(self) -> int:
        return max(0, self._max_tokens - self.total_tokens)

    def generate(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.2,
        max_tokens: int = 1800,
    ) -> str:
        """Invoke the frozen base LLM under strict budget enforcement."""
        if self.calls_used >= self._max_calls:
            raise BudgetExceededError(
                f"LLM call budget exceeded ({self.calls_used}/{self._max_calls})"
            )
        if self.total_tokens >= self._max_tokens:
            raise BudgetExceededError(
                f"LLM token budget exceeded ({self.total_tokens}/{self._max_tokens})"
            )

        # Clamp per-call max_tokens to safe range and remaining budget
        per_call_cap = 8192 if self._allow_thinking else 3200
        safe_max_tokens = max(64, min(int(max_tokens), per_call_cap, self.remaining_tokens))
        safe_temp = max(0.0, min(float(temperature), 1.2))

        # Validate messages format
        clean_messages: List[Dict[str, str]] = []
        for m in messages:
            if not isinstance(m, dict) or "role" not in m or "content" not in m:
                raise ValueError("Each message must be a dict with 'role' and 'content'.")
            role = str(m["role"])
            if role not in ("system", "user", "assistant"):
                role = "user"
            clean_messages.append({"role": role, "content": str(m["content"])})

        res = self._raw.chat(
            messages=clean_messages,
            temperature=safe_temp,
            max_tokens=safe_max_tokens,
            thinking=self._allow_thinking,
            reasoning_effort=self._reasoning_effort,
        )
        self._records.append(
            LLMCallRecord(
                prompt_tokens=res["prompt_tokens"],
                completion_tokens=res["completion_tokens"],
                total_tokens=res["total_tokens"],
                latency_s=res["latency_s"],
                temperature=safe_temp,
                thinking=self._allow_thinking,
            )
        )
        return str(res["content"])

    def summary(self) -> Dict[str, Any]:
        return {
            "calls_used": self.calls_used,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "total_latency_s": round(self.total_latency_s, 3),
        }
