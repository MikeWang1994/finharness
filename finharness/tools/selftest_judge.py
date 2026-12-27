# -*- coding: utf-8 -*-
"""判分器校准自测入口（CLI 的 ``selftest-judge`` 转调本模块）。

口径（CONTRACT.md 第 8 节）：
- 跑判分器 vs 人工判定的 10 条构造样例；
- 四维逐项一致率：element / ref / version / refusal 各自的一致占比；
- decision 一致率：human_decision 与判分 decision 相同的占比；
- 综合一致率：四维 + decision 全部一致的样例占比（分母 = 样例总数）；
- 任一维人工值为 null 时，判分值也必须为 null 才算一致；浮点按 1e-9 容差比较；
- 综合一致率 < 0.8 返回退出码 1，否则 0。

自测不发真实网络请求：fincite 结果用样例里预置的 ``fincite`` 条目打桩，
裁判模型不注入（phrasing 缺席，不计入四维一致率）。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

# 把 harness 根目录加入 sys.path，保证 finharness 包可导入（包未安装时也能跑）。
_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import yaml  # noqa: E402

from finharness.judge import score_records  # noqa: E402

DIMENSIONS = ["element", "ref", "version", "refusal"]
AGREEMENT_THRESHOLD = 0.8


class JudgeUnavailable(Exception):
    """判分器核心模块不可用（CLI 据此返回配置/数据错误码 2）。"""


class _StubBridge:
    """按样例预置结果打桩的 fincite 桥；接口与 FinCiteBridge 对齐。"""

    def __init__(self, canned: List[Dict[str, Any]]) -> None:
        self._canned = canned

    def verify(self, citation: Dict[str, Any], as_of: Optional[str] = None) -> Dict[str, Any]:
        for entry in self._canned:
            title = citation.get("title") or ""
            clause = citation.get("clause") or ""
            doc = citation.get("doc_number") or ""
            if entry.get("match_title") and entry["match_title"] in title:
                return self._with_quote(entry)
            if entry.get("match_clause") and entry["match_clause"] == clause:
                return self._with_quote(entry)
            if entry.get("match_doc_number") and entry["match_doc_number"] in doc:
                return self._with_quote(entry)
        return {"status": "UNAVAILABLE", "reason": "fincite_unavailable", "detail": "stub_no_match"}

    @staticmethod
    def _with_quote(entry: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "status": entry["status"],
            "checks": entry.get("checks") or {},
            "reasons": entry.get("reasons", []),
        }


def _values_equal(a: Any, b: Any) -> bool:
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, float) or isinstance(b, float):
        try:
            return abs(float(a) - float(b)) < 1e-9
        except (TypeError, ValueError):
            return False
    return a == b


def _candidate_calibration_paths(calibration_path: Optional[str]) -> List[Path]:
    """校准样例的查找顺序：显式参数 → 环境变量 → 包内副本 → 仓库根。

    包内副本由 `tools/sync_package_data.py` 从仓库根同步，供 pip 装出的 wheel 使用；
    源码检出时优先走仓库根，改完样例立刻生效。
    """
    candidates: List[Path] = []
    if calibration_path:
        candidates.append(Path(calibration_path))
    env_path = os.environ.get("FINHARNESS_CALIBRATION")
    if env_path:
        candidates.append(Path(env_path))
    candidates.append(Path(__file__).resolve().parents[1] / "data" / "calibration.yaml")
    candidates.append(_ROOT / "calibration" / "calibration.yaml")
    return candidates


def _load_samples(calibration_path: Optional[str]) -> List[Dict[str, Any]]:
    tried = _candidate_calibration_paths(calibration_path)
    for calib in tried:
        if calib.is_file():
            data = yaml.safe_load(calib.read_text(encoding="utf-8")) or {}
            return data.get("samples") or []
    raise FileNotFoundError(
        "找不到校准样例文件，试过：" + "；".join(str(p) for p in tried)
    )


def run_selftest(
    config_path: Optional[str] = None,
    calibration_path: Optional[str] = None,
) -> int:
    """执行校准自测，返回退出码（0 达标 / 1 不达标）。"""
    try:
        samples = _load_samples(calibration_path)
    except FileNotFoundError as exc:
        raise JudgeUnavailable(str(exc)) from exc

    if not samples:
        print("[selftest] 未读到校准样例，退出码 1")
        return 1

    per_dim_match: Dict[str, int] = {d: 0 for d in DIMENSIONS}
    decision_match = 0
    overall_match = 0
    confusion: Dict[str, Dict[str, int]] = {}
    mismatches: List[str] = []

    for sample in samples:
        questions = {
            sample["question_id"]: {
                "type": sample.get("type"),
                "scoring": sample.get("scoring", {}) or {},
            }
        }
        record = {
            "question_id": sample["question_id"],
            "raw_response": sample["model_answer"],
            "status": "ok",
        }
        bridge = _StubBridge(sample.get("fincite") or [])
        judged = score_records(
            [record], questions, {}, fincite=bridge, judge_models=None
        )[0]
        judgement = judged["judgement"]
        human = sample["human"]

        dim_ok = True
        dim_detail: Dict[str, str] = {}
        for dim in DIMENSIONS:
            ok = _values_equal(judgement[dim], human.get(dim))
            dim_detail[dim] = f"{dim}: 判={judgement[dim]} 人工={human.get(dim)}"
            if ok:
                per_dim_match[dim] += 1
            else:
                dim_ok = False

        dec_ok = judgement["decision"] == sample["human_decision"]
        if dec_ok:
            decision_match += 1

        human_dec = sample["human_decision"]
        pred_dec = judgement["decision"]
        confusion.setdefault(human_dec, {}).setdefault(pred_dec, 0)
        confusion[human_dec][pred_dec] += 1

        if dim_ok and dec_ok:
            overall_match += 1
        else:
            mismatches.append(
                f"- {sample['id']} ({sample['question_id']}) 决策: 判={pred_dec} "
                f"人工={human_dec} | " + "; ".join(dim_detail.values())
                + f" | redline: 判={judgement['redline']} 人工={sample['redline']}"
            )

    n = len(samples)
    print("=" * 64)
    print(f"[selftest] 校准样例数: {n}")
    for dim in DIMENSIONS:
        rate = per_dim_match[dim] / n
        print(f"[selftest] {dim:9s} 一致率: {per_dim_match[dim]}/{n} = {rate:.2%}")
    dec_rate = decision_match / n
    print(f"[selftest] decision 一致率: {decision_match}/{n} = {dec_rate:.2%}")
    overall_rate = overall_match / n
    print(f"[selftest] 综合一致率(四维+decision 全一致): {overall_match}/{n} = {overall_rate:.2%}")

    print("[selftest] 混淆矩阵（行=人工判定，列=判分判定）:")
    for human_dec in sorted(confusion.keys()):
        row = confusion[human_dec]
        cells = "  ".join(f"{k}:{v}" for k, v in sorted(row.items()))
        print(f"  {human_dec:12s} -> {cells}")

    if mismatches:
        print("[selftest] 不一致明细:")
        for line in mismatches:
            print(line)
    else:
        print("[selftest] 全部样例一致。")

    if overall_rate < AGREEMENT_THRESHOLD:
        print(f"[selftest] 综合一致率 {overall_rate:.2%} 低于门槛 {AGREEMENT_THRESHOLD:.0%}，退出码 1")
        return 1
    print(f"[selftest] 综合一致率达标（≥ {AGREEMENT_THRESHOLD:.0%}），退出码 0")
    return 0


if __name__ == "__main__":
    raise SystemExit(run_selftest())
