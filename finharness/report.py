"""Generate report_data/*.csv for the report charts (CONTRACT.md section 5/9).

Four tables:
- scores_long.csv        : one row per judged record, long format
- matrix.csv             : model x group x question_type means
- box_by_group.csv       : per-record dimension scores for box plots
- scatter_size_vs_score.csv : response length vs score

Records without a judgement (skipped / error / unjudged) are excluded from
score-bearing tables. No score is fabricated: missing dimensions stay empty.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Dict, List, Tuple

from finharness.aggregate import _index_scores, _mean, DIMENSION_FIELDS

LONG_COLUMNS = [
    "run_id", "model_id", "model_version", "group", "question_type",
    "question_id", "repeat", "element", "ref", "version", "refusal",
    "decision", "redline", "human_review",
]

MATRIX_COLUMNS = [
    "model_id", "model_version", "group", "question_type", "n",
    "element_mean", "ref_mean", "version_mean", "refusal_mean", "judged_n",
]

BOX_COLUMNS = [
    "group", "question_id", "question_type", "repeat",
    "element", "ref", "version", "refusal", "decision", "redline",
]

SCATTER_COLUMNS = [
    "model_id", "group", "question_id", "response_chars",
    "element", "ref", "decision",
]


def _judged_rows(rows: List[Dict[str, Any]], scores: List[Dict[str, Any]]) -> List[Tuple[Dict[str, Any], Dict[str, Any]]]:
    indexed = _index_scores(scores)
    out: List[Tuple[Dict[str, Any], Dict[str, Any]]] = []
    for row in rows:
        judgement = indexed.get((row.get("model_id"), row.get("group"), row.get("question_id"), row.get("repeat")))
        if judgement:
            out.append((row, judgement))
    return out


def _write_csv(path: Path, columns: List[str], records: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns)
        writer.writeheader()
        for rec in records:
            writer.writerow({col: rec.get(col, "") for col in columns})


def generate_report_data(run_dir: Path) -> Dict[str, Path]:
    run_dir = Path(run_dir)
    rows = _read_jsonl(run_dir / "results.jsonl")
    scores = _read_jsonl(run_dir / "scores.jsonl")
    judged = _judged_rows(rows, scores)

    long_records: List[Dict[str, Any]] = []
    box_records: List[Dict[str, Any]] = []
    scatter_records: List[Dict[str, Any]] = []
    matrix_groups: Dict[Tuple[str, str, str, str], List[Tuple[Dict[str, Any], Dict[str, Any]]]] = {}

    for row, judgement in judged:
        base = {
            "run_id": row.get("run_id", ""),
            "model_id": row.get("model_id", ""),
            "model_version": row.get("model_version", "") or "",
            "group": row.get("group", ""),
            "question_type": row.get("question_type", ""),
            "question_id": row.get("question_id", ""),
            "repeat": row.get("repeat", ""),
            "element": judgement.get("element", ""),
            "ref": judgement.get("ref", ""),
            "version": judgement.get("version", ""),
            "refusal": judgement.get("refusal", ""),
            "decision": judgement.get("decision", "UNJUDGED"),
            "redline": judgement.get("redline", False),
            "human_review": judgement.get("human_review", False),
        }
        long_records.append(base)
        box_records.append({k: base[k] for k in BOX_COLUMNS})
        scatter_records.append({
            "model_id": base["model_id"],
            "group": base["group"],
            "question_id": base["question_id"],
            "response_chars": len(row.get("raw_response") or ""),
            "element": base["element"],
            "ref": base["ref"],
            "decision": base["decision"],
        })
        mkey = (base["model_id"], base["model_version"], base["group"], base["question_type"])
        matrix_groups.setdefault(mkey, []).append((row, judgement))

    matrix_records: List[Dict[str, Any]] = []
    for mkey, items in sorted(matrix_groups.items()):
        model_id, model_version, group, qtype = mkey
        dim_values: Dict[str, List[Any]] = {d: [] for d in DIMENSION_FIELDS}
        for _, judgement in items:
            for dim in DIMENSION_FIELDS:
                dim_values[dim].append(judgement.get(dim))
        matrix_records.append({
            "model_id": model_id,
            "model_version": model_version,
            "group": group,
            "question_type": qtype,
            "n": len(items),
            "element_mean": _mean(dim_values["element"]),
            "ref_mean": _mean(dim_values["ref"]),
            "version_mean": _mean(dim_values["version"]),
            "refusal_mean": _mean(dim_values["refusal"]),
            "judged_n": len(items),
        })

    report_dir = run_dir / "report_data"
    paths = {
        "scores_long": report_dir / "scores_long.csv",
        "matrix": report_dir / "matrix.csv",
        "box_by_group": report_dir / "box_by_group.csv",
        "scatter_size_vs_score": report_dir / "scatter_size_vs_score.csv",
    }
    _write_csv(paths["scores_long"], LONG_COLUMNS, long_records)
    _write_csv(paths["matrix"], MATRIX_COLUMNS, matrix_records)
    _write_csv(paths["box_by_group"], BOX_COLUMNS, box_records)
    _write_csv(paths["scatter_size_vs_score"], SCATTER_COLUMNS, scatter_records)
    return paths


def _read_jsonl(path: Path) -> List[Dict[str, Any]]:
    from finharness.io_utils import read_jsonl

    return read_jsonl(path)
