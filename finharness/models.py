"""OpenAI-compatible chat/completions client.

- Missing API key: returns a ``skipped`` record instead of raising.
- Errors are mapped to the enum in CONTRACT.md section 5:
  ``missing_api_key | http_401 | timeout | parse_error | <raw summary>``.
- The transport is injectable so tests can stub the HTTP layer without network.
"""

from __future__ import annotations

import time
from typing import Any, Callable, Dict, Optional

import requests

# A transport takes (method, url, headers, json_body, timeout) and returns an
# object with ``status_code``, ``json()`` and ``text``.
Transport = Callable[..., Any]


def _zero_usage() -> Dict[str, int]:
    return {"prompt_tokens": 0, "completion_tokens": 0}


class ChatClient:
    def __init__(
        self,
        model_id: str,
        model: str,
        base_url: Optional[str],
        api_key: Optional[str],
        timeout_sec: int,
        version_note: str = "",
        max_retries: int = 2,
        transport: Optional[Transport] = None,
    ) -> None:
        self.model_id = model_id
        self.model = model
        self.base_url = (base_url or "").rstrip("/")
        self.api_key = api_key
        self.timeout_sec = timeout_sec
        self.version_note = version_note or ""
        self.max_retries = max(0, int(max_retries))
        self._transport: Transport = transport or self._default_transport

    @staticmethod
    def _default_transport(method: str, url: str, headers: Dict[str, str], json_body: Dict[str, Any], timeout: int) -> Any:
        return requests.request(method, url, headers=headers, json=json_body, timeout=timeout)

    def _endpoint(self) -> str:
        return "{0}/v1/chat/completions".format(self.base_url)

    def chat(self, prompt: str, temperature: float, seed: Optional[int], max_tokens: int) -> Dict[str, Any]:
        """Call the model. Never raises for expected API/network failures."""
        if not self.api_key:
            return {
                "status": "skipped",
                "error": "missing_api_key",
                "raw_response": "",
                "model_version": "",
                "usage": _zero_usage(),
                "latency_ms": 0,
            }

        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if seed is not None:
            payload["seed"] = seed
        headers = {
            "Authorization": "Bearer {0}".format(self.api_key),
            "Content-Type": "application/json",
        }

        last_error: Optional[str] = None
        started = time.monotonic()
        response: Any = None

        for attempt in range(self.max_retries + 1):
            try:
                response = self._transport(
                    "POST", self._endpoint(), headers, payload, self.timeout_sec
                )
            except requests.Timeout:
                last_error = "timeout"
                response = None
            except requests.RequestException as exc:
                last_error = "request_error: {0}".format(str(exc)[:200])
                response = None
            except Exception as exc:  # pragma: no cover - transport stub safety net
                last_error = "transport_error: {0}".format(str(exc)[:200])
                response = None

            if response is not None:
                status = getattr(response, "status_code", 0)
                if status == 401:
                    last_error = "http_401"
                    break
                if 500 <= status < 600 and attempt < self.max_retries:
                    last_error = "http_{0}".format(status)
                    response = None
                    continue
                if status >= 400:
                    last_error = "http_{0}".format(status)
                    break
                break
            if attempt < self.max_retries:
                continue
            break

        latency_ms = int((time.monotonic() - started) * 1000)

        if response is None or getattr(response, "status_code", 0) >= 400:
            return {
                "status": "error",
                "error": last_error or "unknown_error",
                "raw_response": "" if response is None else getattr(response, "text", "")[:2000],
                "model_version": "",
                "usage": _zero_usage(),
                "latency_ms": latency_ms,
            }

        try:
            body = response.json()
        except ValueError:
            return {
                "status": "error",
                "error": "parse_error",
                "raw_response": getattr(response, "text", "")[:2000],
                "model_version": "",
                "usage": _zero_usage(),
                "latency_ms": latency_ms,
            }

        try:
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            return {
                "status": "error",
                "error": "parse_error",
                "raw_response": str(body)[:2000],
                "model_version": "",
                "usage": _zero_usage(),
                "latency_ms": latency_ms,
            }

        usage_raw = body.get("usage") or {}
        usage = {
            "prompt_tokens": int(usage_raw.get("prompt_tokens", 0) or 0),
            "completion_tokens": int(usage_raw.get("completion_tokens", 0) or 0),
        }
        model_version = body.get("model") or self.version_note or ""

        return {
            "status": "ok",
            "error": None,
            "raw_response": content if isinstance(content, str) else str(content),
            "model_version": model_version,
            "usage": usage,
            "latency_ms": latency_ms,
        }
