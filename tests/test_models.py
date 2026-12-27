import requests

from finharness.models import ChatClient


class _StubResponse:
    def __init__(self, status_code: int, body: dict, text: str = ""):
        self.status_code = status_code
        self._body = body
        self.text = text

    def json(self) -> dict:
        return self._body


def _stub_transport(response: _StubResponse):
    def _transport(method, url, headers, json_body, timeout):
        return response
    return _transport


def test_missing_key_returns_skipped_without_network():
    client = ChatClient("m/x", "x", "https://api.example.com", None, 10)
    out = client.chat("prompt", temperature=0.0, seed=1, max_tokens=100)
    assert out["status"] == "skipped"
    assert out["error"] == "missing_api_key"
    assert out["raw_response"] == ""


def test_stub_transport_ok_record():
    body = {
        "choices": [{"message": {"content": "ans"}}],
        "model": "x-1",
        "usage": {"prompt_tokens": 3, "completion_tokens": 5},
    }
    client = ChatClient(
        "m/x", "x", "https://api.example.com", "secret", 10,
        transport=_stub_transport(_StubResponse(200, body)),
    )
    out = client.chat("prompt", temperature=0.0, seed=1, max_tokens=100)
    assert out["status"] == "ok"
    assert out["raw_response"] == "ans"
    assert out["model_version"] == "x-1"
    assert out["usage"] == {"prompt_tokens": 3, "completion_tokens": 5}
    assert out["error"] is None


def test_http_401_mapped_error():
    client = ChatClient(
        "m/x", "x", "https://api.example.com", "secret", 10,
        transport=_stub_transport(_StubResponse(401, {}, text="unauthorized")),
    )
    out = client.chat("prompt", temperature=0.0, seed=1, max_tokens=100)
    assert out["status"] == "error"
    assert out["error"] == "http_401"


def test_timeout_mapped_error():
    def _raising(method, url, headers, json_body, timeout):
        raise requests.Timeout("slow")

    client = ChatClient("m/x", "x", "https://api.example.com", "secret", 10, transport=_raising)
    out = client.chat("prompt", temperature=0.0, seed=1, max_tokens=100)
    assert out["status"] == "error"
    assert out["error"] == "timeout"
