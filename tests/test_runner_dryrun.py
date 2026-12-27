import json
from pathlib import Path

from finharness import config as cfg
from finharness import io_utils, runner

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "examples" / "run.demo.yaml"
FIXTURE = ROOT / "tests" / "fixtures" / "questions.mini.yaml"


def _load():
    raw = cfg.load_raw_config(DEMO)
    cfg.validate_raw_config(raw)
    questions = cfg.load_questions(FIXTURE)
    return raw, questions


def test_dry_run_renders_prompts_offline(tmp_path):
    raw, questions = _load()
    run_dir, stats = runner.execute(raw, questions, runs_dir=tmp_path, dry_run=True)

    preview = io_utils.read_jsonl(run_dir / "prompts_preview.jsonl")
    # 2 models x 4 groups x 3 questions x 1 repeat
    assert stats["total"] == 24
    assert len(preview) == 24

    for row in preview:
        assert {"model", "group", "question_id", "prompt_sha256", "prompt"} <= set(row)
        assert len(row["prompt_sha256"]) == 64
        assert row["prompt"]

    # Dry run must not produce a results file.
    assert not (run_dir / "results.jsonl").exists()


def test_dry_run_preview_first_row_shape(tmp_path):
    raw, questions = _load()
    run_dir, _ = runner.execute(raw, questions, runs_dir=tmp_path, dry_run=True)
    preview = io_utils.read_jsonl(run_dir / "prompts_preview.jsonl")
    first = preview[0]
    assert first["group"] in cfg.GROUPS
    assert first["question_id"]
    json.dumps(first, ensure_ascii=False)  # serializable
