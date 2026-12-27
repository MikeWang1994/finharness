import csv
import json
from pathlib import Path

from finharness import io_utils
from finharness.aggregate import SUMMARY_COLUMNS, build_summary, write_summary


def _result(model, group, qid, qtype, repeat, status, called_at, error=None):
    return {
        "run_id": "t-run",
        "model_id": model,
        "model_version": "",
        "group": group,
        "question_id": qid,
        "question_type": qtype,
        "repeat": repeat,
        "seed": 1,
        "temperature": 0.0,
        "prompt_sha256": "x",
        "prompt_version": "p1",
        "called_at": called_at,
        "latency_ms": 1,
        "usage": {"prompt_tokens": 0, "completion_tokens": 0},
        "status": status,
        "error": error,
        "raw_response": "hello",
    }


def _score(result, judgement):
    row = dict(result)
    row["judgement"] = judgement
    return row


def _judgement(element, ref, decision, redline=False, human=False):
    return {
        "element": element,
        "ref": ref,
        "version": None,
        "refusal": None,
        "redline": redline,
        "redline_reasons": [],
        "decision": decision,
        "judges": [],
        "human_review": human,
        "notes": "",
        "fincite": [],
    }


def _build():
    r1 = _result("model-a", "closed_book", "K01", "knowledge", 1, "ok", "2026-12-27T02:00:01Z")
    r2 = _result("model-a", "closed_book", "K01", "knowledge", 2, "skipped", "2026-12-27T02:00:02Z", "missing_api_key")
    r3 = _result("model-a", "full_text", "K02", "applicable", 1, "ok", "2026-12-27T02:00:03Z")
    results = [r1, r2, r3]
    scores = [
        _score(r1, _judgement(1.0, 1.0, "CORRECT")),
        _score(r3, _judgement(0.5, 0.0, "WRONG", redline=True, human=True)),
    ]
    return results, scores


def test_summary_columns_fixed_order():
    results, scores = _build()
    summary = build_summary(results, scores)
    by_key = {(r["group"], r["question_type"]): r for r in summary}

    g1 = by_key[("closed_book", "knowledge")]
    assert g1["n"] == 2
    assert g1["element_mean"] == "1.000000"
    assert g1["ref_mean"] == "1.000000"
    assert g1["version_mean"] == ""
    assert g1["refusal_mean"] == ""
    assert g1["skipped_count"] == 1
    assert g1["redline_count"] == 0
    assert g1["human_review_count"] == 0
    assert g1["judged_n"] == 1
    assert g1["called_from"] == "2026-12-27T02:00:01Z"
    assert g1["called_to"] == "2026-12-27T02:00:02Z"

    g2 = by_key[("full_text", "applicable")]
    assert g2["n"] == 1
    assert g2["element_mean"] == "0.500000"
    assert g2["ref_mean"] == "0.000000"
    assert g2["redline_count"] == 1
    assert g2["human_review_count"] == 1
    assert g2["judged_n"] == 1


def test_write_summary_csv_header(tmp_path):
    results, scores = _build()
    out = write_summary(tmp_path, results, scores)
    with out.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.reader(fh)
        header = next(reader)
    assert header == SUMMARY_COLUMNS
    assert len(header) == 17
