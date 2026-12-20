"""Shared OpenAI-compatible chat completions client for level-up."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import httpx

from core.config import LLMConfig


class LLMClientError(RuntimeError):
    pass


@dataclass
class LLMResponse:
    content: str
    model: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


def _normalize_base_url(base_url: str) -> str:
    url = base_url.rstrip("/")
    if url.endswith("/v1"):
        return url
    return url + "/v1"


class OpenAICompatClient:
    def __init__(self, config: LLMConfig, http_client: httpx.Client | None = None):
        self.config = config
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(timeout=config.timeout_seconds)

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "OpenAICompatClient":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        return headers

    def _require_base_url(self) -> str:
        if not self.config.base_url or not self.config.base_url.strip():
            raise LLMClientError("No LLM base_url configured")
        return _normalize_base_url(self.config.base_url)

    def resolve_model(self) -> str:
        if self.config.model:
            return self.config.model
        base = self._require_base_url()
        try:
            resp = self._client.get(f"{base}/models", headers=self._headers())
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            raise LLMClientError(f"Could not list models from {base}/models: {exc}") from exc
        try:
            models = resp.json().get("data", [])
        except ValueError as exc:
            raise LLMClientError("Model list response was not valid JSON") from exc
        if not models:
            raise LLMClientError("No models returned by the endpoint")
        return models[0]["id"]

    def chat(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.1,
        max_tokens: int = 1024,
        json_mode: bool = False,
    ) -> LLMResponse:
        base = self._require_base_url()
        payload: dict[str, Any] = {
            "model": self.resolve_model(),
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        try:
            resp = self._client.post(
                f"{base}/chat/completions", json=payload, headers=self._headers()
            )
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            raise LLMClientError(f"Chat request failed: {exc}") from exc
        try:
            data = resp.json()
        except ValueError as exc:
            raise LLMClientError("Chat response was not valid JSON") from exc
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMClientError(f"Unexpected chat response shape: {data}") from exc
        return LLMResponse(content=content, model=data.get("model"), raw=data)

    def health_check(self) -> tuple[bool, str]:
        if not self.config.base_url or not self.config.base_url.strip():
            return False, "No LLM base_url configured"
        base = _normalize_base_url(self.config.base_url)
        try:
            with httpx.Client(timeout=5.0) as client:
                resp = client.get(f"{base}/models", headers=self._headers())
                resp.raise_for_status()
        except httpx.HTTPError as exc:
            return False, f"Endpoint unreachable: {exc}"
        return True, "OK"