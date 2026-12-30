"""One small client for any OpenAI-compatible chat API (OpenAI, vLLM, Ollama, Groq and others).

Agents only need two calls:
  structured()  give me JSON that fits this pydantic schema
  chat()        normal chat with tools (used by the basic agent)
"""

from __future__ import annotations

import json
import os
import random
import re
import threading
import time
from pathlib import Path
from typing import Any, Protocol, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    pass


class LLM(Protocol):
    name: str

    def structured(self, task: str, schema: type[T], system: str, payload: dict[str, Any]) -> T: ...

    def chat(self, messages: list[dict], tools: list[dict]) -> dict: ...


def load_env(path: Path | None = None) -> None:
    """Read KEY=VALUE lines from .env without overriding real environment variables."""
    p = path or Path(".env")
    if p.exists():
        for line in p.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip("'\""))


class OpenAICompatible:
    def __init__(self, base_url: str, model: str, api_key: str = "", temperature: float | None = 0.0, timeout: float = 90):
        self.name, self.model, self.temperature = model, model, temperature
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.http = httpx.Client(timeout=timeout, headers={"Authorization": f"Bearer {api_key}"} if api_key else {})
        self.usage = {"calls": 0, "input_tokens": 0, "output_tokens": 0}
        self._lock = threading.Lock()

    def _post(self, body: dict) -> dict:
        body = {"model": self.model, **body}
        if self.temperature is not None:
            body["temperature"] = self.temperature
        last = ""
        for attempt in range(5):
            try:
                r = self.http.post(self.url, json=body)
            except httpx.TransportError as e:
                last = repr(e)
            else:
                if r.status_code == 200:
                    data = r.json()
                    u = data.get("usage") or {}
                    with self._lock:
                        self.usage["calls"] += 1
                        self.usage["input_tokens"] += u.get("prompt_tokens", 0)
                        self.usage["output_tokens"] += u.get("completion_tokens", 0)
                    return data["choices"][0]["message"]
                last = f"{r.status_code}: {r.text[:300]}"
                if r.status_code not in (408, 409, 429, 500, 502, 503, 504):
                    break
            time.sleep(min(20, 2**attempt) + random.random())
        raise LLMError(last)

    def structured(self, task, schema, system, payload):
        js = schema.model_json_schema()
        messages = [
            {"role": "system", "content": f"{system}\n\nReply with one JSON object that fits this schema and nothing else:\n{json.dumps(js)}"},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ]
        for _ in range(3):
            text = self._post({"messages": messages, "response_format": {"type": "json_object"}}).get("content") or ""
            try:
                return schema.model_validate_json(_json_part(text))
            except ValidationError as e:
                messages += [{"role": "assistant", "content": text or "{}"},
                             {"role": "user", "content": f"That did not fit the schema. Fix it and send only JSON. {str(e)[:600]}"}]
        raise LLMError(f"{task}: no valid JSON after 3 tries")

    def chat(self, messages, tools):
        return self._post({"messages": messages, "tools": tools})


def _json_part(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    start, end = text.find("{"), text.rfind("}")
    return text[start:end + 1] if start >= 0 else "{}"


def from_env(role: str = "AGENT") -> LLM:
    """role is AGENT, MEMBER or JUDGE. Each can use its own model and falls back to AGENT's settings."""
    load_env()

    def get(key: str, default: str = "") -> str:
        return os.getenv(f"{role}_{key}") or os.getenv(f"AGENT_{key}") or default

    base = get("BASE_URL")
    if not base:
        from .offline import OfflineLLM
        return OfflineLLM()
    if not get("MODEL"):
        raise LLMError("Set AGENT_MODEL in .env")
    temp = get("TEMPERATURE", "0")
    return OpenAICompatible(base, get("MODEL"), get("API_KEY"), None if temp == "none" else float(temp))
