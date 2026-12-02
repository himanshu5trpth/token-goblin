"""Small text-only REST adapters. Transport retries and redirects are disabled."""

import os
import re
import time
from pathlib import Path

import httpx

from .store import Store

URLS = {
    "hf": "https://router.huggingface.co/v1/chat/completions",
    "openai": "https://api.openai.com/v1/chat/completions",
    "anthropic": "https://api.anthropic.com/v1/messages",
}
KEY_ENV = {"hf": "HF_TOKEN", "openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}


def read_key(provider: str, key_file: str | None = None) -> str:
    key = os.environ.get(KEY_ENV[provider], "").strip()
    if not key:
        path = Path(key_file or "HF-API.txt")
        if provider != "hf" and key_file is None:
            raise ValueError(f"Set {KEY_ENV[provider]} or supply --key-file.")
        if not path.is_file():
            raise ValueError(f"Set {KEY_ENV[provider]} or supply --key-file.")
        contents = path.read_text(encoding="utf-8-sig").strip()
        matches = re.findall(r"hf_[A-Za-z0-9]+", contents) if provider == "hf" else []
        key = matches[0] if len(matches) == 1 else contents
    if not key or any(ch.isspace() for ch in key):
        raise ValueError("The key file must contain one API key.")
    return key


def normalize(provider: str, data: dict) -> dict:
    if not isinstance(data, dict):
        raise ValueError("Provider response must be an object")
    usage = data.get("usage") or {}
    if not isinstance(usage, dict):
        raise ValueError("Provider usage must be an object")
    if provider == "anthropic":
        text = "".join(item.get("text", "") for item in data.get("content", []) if item.get("type") == "text")
        input_count = usage.get("input_tokens")
        if input_count is not None:
            input_count += usage.get("cache_creation_input_tokens", 0) + usage.get("cache_read_input_tokens", 0)
        output_count = usage.get("output_tokens")
        reason = data.get("stop_reason")
        complete = reason in {"end_turn", "stop_sequence"}
    else:
        choice = (data.get("choices") or [{}])[0]
        text = choice.get("message", {}).get("content") or ""
        input_count, output_count = usage.get("prompt_tokens"), usage.get("completion_tokens")
        reason = choice.get("finish_reason")
        complete = reason == "stop" and not choice.get("message", {}).get("refusal")
    # Preserve all native categories for inspection, including cache/reasoning usage.
    return {"text": text, "input_tokens": input_count, "output_tokens": output_count,
            "usage": usage, "finish_reason": reason, "complete": complete, "error": None,
            "response_model": data.get("model")}


class Provider:
    def __init__(self, name: str, model: str, store: Store, key: str,
                 client: httpx.Client | None = None, max_tokens: int = 256):
        if name not in URLS:
            raise ValueError(f"Unknown provider {name}")
        self.name, self.model, self.store = name, model, store
        self.key, self.max_tokens = key, max_tokens
        self.client = client or httpx.Client(timeout=90, follow_redirects=False,
                                            transport=httpx.HTTPTransport(retries=0))

    def close(self):
        self.client.close()

    def call(self, prompt: str, attempt: int) -> dict:
        headers = {"Authorization": f"Bearer {self.key}"}
        payload = {"model": self.model, "messages": [{"role": "user", "content": prompt}],
                   "temperature": 0, "stream": False}
        if self.name == "anthropic":
            headers = {"x-api-key": self.key, "anthropic-version": "2023-06-01"}
            payload["max_tokens"] = self.max_tokens
        elif self.name == "openai":
            payload["max_completion_tokens"] = self.max_tokens
        else:
            payload["max_tokens"] = self.max_tokens
        self.store.claim(attempt, self.name, self.model)
        started = time.perf_counter()
        try:
            response = self.client.post(URLS[self.name], headers=headers, json=payload)
            if response.status_code != 200:
                # Provider error bodies can echo request data. Keep status only.
                result = {"error": f"HTTP {response.status_code}", "complete": False,
                          "text": "", "input_tokens": None, "output_tokens": None, "usage": {}}
            else:
                result = normalize(self.name, response.json())
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            result = {"error": type(error).__name__, "complete": False, "text": "",
                      "input_tokens": None, "output_tokens": None, "usage": {}}
        result["latency_ms"] = round((time.perf_counter() - started) * 1000, 2)
        self.store.finish(attempt, "error" if result["error"] else "finished")
        return result
