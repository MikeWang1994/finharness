import os
from pathlib import Path

from finharness import config as cfg

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "examples" / "run.demo.yaml"


def test_demo_config_valid_and_resolved_has_no_secret():
    raw = cfg.load_raw_config(DEMO)
    cfg.validate_raw_config(raw)

    assert set(raw["groups"]) <= set(cfg.GROUPS)
    assert isinstance(raw["repeats"], int) and raw["repeats"] >= 1
    assert isinstance(raw["seed"], int)

    resolved = cfg.build_resolved(raw)

    for entry in resolved["models"]:
        assert entry["id"]
        assert entry["base_url_env"]
        assert entry["api_key_env"]
        # The resolved entry must carry the env-var name, never the secret value.
        assert "api_key" not in entry
        # base_url keeps scheme+host only; demo env vars are unset -> empty.
        assert entry["base_url"] == ""
        assert entry["key_present"] is False


def test_missing_env_resolves_to_none(monkeypatch):
    monkeypatch.delenv("VENDOR_A_API_KEY", raising=False)
    assert cfg.resolve_env("VENDOR_A_API_KEY") is None
    monkeypatch.setenv("VENDOR_A_API_KEY", "secret-value")
    assert cfg.resolve_env("VENDOR_A_API_KEY") == "secret-value"


def test_resolved_base_url_strips_path_and_query():
    raw = {
        "run_name": "t",
        "dataset": "x.yaml",
        "groups": ["closed_book"],
        "repeats": 1,
        "seed": 1,
        "models": [{
            "id": "m/x",
            "provider": "openai_compatible",
            "model": "x",
            "base_url_env": "MY_BASE_URL",
            "api_key_env": "MY_KEY",
        }],
    }
    os.environ["MY_BASE_URL"] = "https://api.example.com/v1?token=abc"
    try:
        resolved = cfg.build_resolved(raw)
    finally:
        del os.environ["MY_BASE_URL"]
    assert resolved["models"][0]["base_url"] == "https://api.example.com"
    assert "token=abc" not in str(resolved)
