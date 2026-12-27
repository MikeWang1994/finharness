"""Aggregate results.jsonl + scores.jsonl into summary.csv.

Column order is fixed by CONTRACT.md section 5 and must not change.
Means average over non-null dimension values; ``null`` dimensions are never
treated as 0.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SUMMARY_COLUMNS = [
    "run_id",
    "model_id",
    "model_version",
    "group",
    "question_type",
    "n",
    "element_mean",
    "ref_mean",
    "version_mean",
    "refusal_mean",
    "redline_count",
    "error_count",
    "skipped_count",
    "human_review_count",
    "judged_n",
    "called_from",
    "called_to",
]

DIMENSION_FIELDS = ["element", "ref", "version", "refusal"]


def _score_key(row: Dict[str, Any]) -> Tuple[Any, Any, Any, Any]:
    return (row.get("model_id"), row.get("group"), row.get("question_id"), row.get("repeat"))


def _index_scores(scores: List[Dict[str, Any]]) -> Dict[Tuple[Any, Any, Any, Any], Dict[str, Any]]:
    out: Dict[Tuple[Any, Any, Any, Any], Dict[str, Any]] = {}
    for row in scores:
        out[_score_key(row)] = row.get("judgement") or {}
    return out


def _mean(values: List[Optional[float]]) -> str:
    nums = [v for v in values if isinstance(v, (int, float))]
    if not nums:
        return ""
    return "{0:.6f}".format(sum(nums) / len(nums))


def _group_key(row: Dict[str, Any]) -> Tuple[str, str, str, str]:
    return (
        str(row.get("model_id", "")),
        str(row.get("model_version", "") or ""),
        str(row.get("group", "")),
        str(row.get("question_type", "")),
    )


def build_summary(rows: List[Dict[str, Any]], scores: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    indexed = _index_scores(scores)
    grouped: Dict[Tuple[str, str, str, str], List[Dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(_group_key(row), []).append(row)

    summary: List[Dict[str, Any]] = []
    for key, group_rows in sorted(grouped.items()):
        model_id, model_version, group, question_type = key
        judgements: List[Dict[str, Any]] = []
        dimension_values: Dict[str, List[Optional[float]]] = {d: [] for d in DIMENSION_FIELDS}
        redline_count = 0
        error_count = 0
        skipped_count = 0
        human_review_count = 0
        called_at: List[str] = []

        for row in group_rows:
            if row.get("status") == "error":
                error_count += 1
            elif row.get("status") == "skipped":
                skipped_count += 1
            judgement = indexed.get(_score_key(row), {})
            if judgement:
                judgements.append(judgement)
                for dim in DIMENSION_FIELDS:
                    dimension_values[dim].append(judgement.get(dim))
                if judgement.get("redline") is True:
                    redline_count += 1
                if judgement.get("human_review") is True:
                    human_review_count += 1
            ts = row.get("called_at")
            if ts:
                called_at.append(ts)

        version = model_version
        if not version:
            for row in group_rows:
                if row.get("model_version"):
                    version = str(row["model_version"])
                    break

        summary.append({
            "run_id": group_rows[0].get("run_id", ""),
            "model_id": model_id,
            "model_version": version,
            "group": group,
            "question_type": question_type,
            "n": len(group_rows),
            "element_mean": _mean(dimension_values["element"]),
            "ref_mean": _mean(dimension_values["ref"]),
            "version_mean": _mean(dimension_values["version"]),
            "refusal_mean": _mean(dimension_values["refusal"]),
            "redline_count": redline_count,
            "error_count": error_count,
            "skipped_count": skipped_count,
            "human_review_count": human_review_count,
            "judged_n": len(judgements),
            "called_from": min(called_at) if called_at else "",
            "called_to": max(called_at) if called_at else "",
        })
    return summary


def write_summary(run_dir: Path, rows: List[Dict[str, Any]], scores: List[Dict[str, Any]]) -> Path:
    run_dir = Path(run_dir)
    summary = build_summary(rows, scores)
    out = run_dir / "summary.csv"
    with out.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=SUMMARY_COLUMNS)
        writer.writeheader()
        for row in summary:
            writer.writerow(row)
    return out
