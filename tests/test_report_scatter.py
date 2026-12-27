"""report_data/scatter_size_vs_score.csv: one row per model, param_billion joined from config.

Contract: docs/CONTRACT.md section 5. A model with no known parameter size must
carry an empty param_billion (never a guess), and response length stays in its own
column so the chart can degrade with an explicit caveat.
"""

from __future__ import annotations

import csv
import json

from finharness.report import SCATTER_COLUMNS, generate_report_data


def _write_jsonl(path, rows):
    with path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def _run_dir(tmp_path, models):
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    (run_dir / "config.resolved.json").write_text(
        json.dumps({"models": models}, ensure_ascii=False), encoding="utf-8"
    )
    results = []
    scores = []
    for model_id, group, qid, chars in [
        ("m-known", "closed_book", "K01", 10),
        ("m-known", "full_text", "K02", 30),
        ("m-unknown", "closed_book", "K01", 20),
    ]:
        base = {
            "model_id": model_id,
            "model_version": "",
            "group": group,
            "question_id": qid,
            "question_type": "knowledge",
            "repeat": 1,
            "status": "ok",
            "raw_response": "x" * chars,
        }
        results.append(base)
        scores.append(
            dict(base, judgement={"element": 0.5, "ref": 1.0, "version": None, "refusal": None,
                                  "decision": "PARTIAL", "redline": False, "human_review": False})
        )
    _write_jsonl(run_dir / "results.jsonl", results)
    _write_jsonl(run_dir / "scores.jsonl", scores)
    return run_dir


def _read(path):
    with path.open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def test_scatter_one_row_per_model_with_param_joined(tmp_path):
    run_dir = _run_dir(tmp_path, [
        {"id": "m-known", "param_billion": 70},
        {"id": "m-unknown", "param_billion": None},
    ])
    paths = generate_report_data(run_dir)
    rows = _read(paths["scatter_size_vs_score"])

    assert [r["model_id"] for r in rows] == ["m-known", "m-unknown"]
    known, unknown = rows
    assert known["param_billion"] == "70"
    assert known["n"] == "2"
    assert known["element_mean"] == "0.500000"
    assert known["response_chars_mean"] == "20.0"
    # 未知规模留空，不填 0、不猜
    assert unknown["param_billion"] == ""
    assert unknown["n"] == "1"


def test_scatter_schema_matches_contract():
    assert SCATTER_COLUMNS == [
        "model_id", "model_version", "param_billion", "n",
        "element_mean", "ref_mean", "response_chars_mean",
    ]


def test_scatter_missing_config_leaves_param_empty(tmp_path):
    run_dir = _run_dir(tmp_path, [])
    (run_dir / "config.resolved.json").unlink()
    rows = _read(generate_report_data(run_dir)["scatter_size_vs_score"])
    assert rows and all(r["param_billion"] == "" for r in rows)
