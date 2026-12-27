"""Generate report_data/*.csv for the report charts (CONTRACT.md section 5/9).

Four tables:
- scores_long.csv        : one row per judged record, long format
- matrix.csv             : model x group x question_type means
- box_by_group.csv       : per-record dimension scores for box plots
- scatter_size_vs_score.csv : one row per model: parameter size (from config) vs mean score

Records without a judgement (skipped / error / unjudged) are excluded from
score-bearing tables. No score is fabricated: missing dimensions stay empty.
"""

from __future__ import annotations

import csv
import json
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
    "model_id", "model_version", "param_billion", "n",
    "element_mean", "ref_mean", "response_chars_mean",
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
    param_by_model = _param_map(run_dir)

    long_records: List[Dict[str, Any]] = []
    box_records: List[Dict[str, Any]] = []
    scatter_groups: Dict[str, Dict[str, Any]] = {}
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
        bucket = scatter_groups.setdefault(base["model_id"], {
            "model_id": base["model_id"],
            "model_version": base["model_version"],
            "param_billion": param_by_model.get(base["model_id"]),
            "element": [],
            "ref": [],
            "chars": [],
        })
        bucket["element"].append(judgement.get("element"))
        bucket["ref"].append(judgement.get("ref"))
        bucket["chars"].append(len(row.get("raw_response") or ""))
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

    scatter_records: List[Dict[str, Any]] = []
    for mid in sorted(scatter_groups):
        bucket = scatter_groups[mid]
        n = len(bucket["element"])
        chars = bucket["chars"]
        scatter_records.append({
            "model_id": mid,
            "model_version": bucket["model_version"],
            "param_billion": "" if bucket["param_billion"] is None else bucket["param_billion"],
            "n": n,
            "element_mean": _mean(bucket["element"]),
            "ref_mean": _mean(bucket["ref"]),
            "response_chars_mean": "{0:.1f}".format(sum(chars) / len(chars)) if chars else "",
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


def _param_map(run_dir: Path) -> Dict[str, Any]:
    """model_id -> param_billion, read from config.resolved.json.

    Missing file, missing field or non-numeric value all yield None: the chart
    falls back to response length and must say so, never invent a size.
    """
    path = run_dir / "config.resolved.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    out: Dict[str, Any] = {}
    for m in data.get("models") or []:
        if not isinstance(m, dict) or not m.get("id"):
            continue
        pv = m.get("param_billion")
        if isinstance(pv, bool) or not isinstance(pv, (int, float)) or pv <= 0:
            pv = None
        out[str(m["id"])] = pv
    return out


def _read_jsonl(path: Path) -> List[Dict[str, Any]]:
    from finharness.io_utils import read_jsonl

    return read_jsonl(path)
