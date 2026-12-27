from pathlib import Path

from finharness import config as cfg
from finharness import io_utils, runner

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "examples" / "run.demo.yaml"
FIXTURE = ROOT / "tests" / "fixtures" / "questions.mini.yaml"

ENV_VARS = ["VENDOR_A_API_KEY", "VENDOR_B_API_KEY", "VENDOR_A_BASE_URL", "VENDOR_B_BASE_URL"]


def test_run_without_key_records_skipped(tmp_path, monkeypatch):
    for var in ENV_VARS:
        monkeypatch.delenv(var, raising=False)

    raw = cfg.load_raw_config(DEMO)
    cfg.validate_raw_config(raw)
    questions = cfg.load_questions(FIXTURE)

    run_dir, stats = runner.execute(raw, questions, runs_dir=tmp_path)
    rows = io_utils.read_jsonl(run_dir / "results.jsonl")

    assert len(rows) == 24
    assert stats["skipped"] == 24
    for row in rows:
        assert row["status"] == "skipped"
        assert row["error"] == "missing_api_key"
        assert row["raw_response"] == ""
        assert row["model_version"] == ""
        assert row["prompt_version"] == "p1"
        assert len(row["prompt_sha256"]) == 64
        assert row["called_at"].endswith("Z")
        assert row["seed"] == 20261227
        assert row["temperature"] == 0.0


def test_resolved_config_has_no_key(tmp_path, monkeypatch):
    for var in ENV_VARS:
        monkeypatch.delenv(var, raising=False)
    raw = cfg.load_raw_config(DEMO)
    questions = cfg.load_questions(FIXTURE)
    run_dir, _ = runner.execute(raw, questions, runs_dir=tmp_path)
    import json
    resolved = json.loads((run_dir / "config.resolved.json").read_text(encoding="utf-8"))
    text = json.dumps(resolved, ensure_ascii=False)
    assert "secret" not in text
    for entry in resolved["models"]:
        assert entry["key_present"] is False
