# -*- coding: utf-8 -*-
"""判分入口：``score_records``（CONTRACT.md 第 7 节唯一跨模块接口）。

四维：
- ``element`` 要素级规则比对（judge_element）；
- ``ref`` 引用是否真实 / 逐字（fincite 桥）；
- ``version`` 时效是否用对（fincite 桥，in_force）；
- ``refusal`` 是否在信息不足时正确拒答（规则信号词）。

铁律：任一维无法判定记 ``None``，绝不用 0 顶替；fincite 不可用时 ref/version 记 null。
红线项：命中禁用引文 / 以已废止文件为主要依据 / 信息不足仍下结论 → redline=True、
human_review=True，并在 redline_reasons 写清判定理由。
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional

from . import judge_element, judge_llm
from .fincite_bridge import FinCiteBridge, extract_citations

# decision 枚举（CONTRACT.md 第 5 节）
DECISION_CORRECT = "CORRECT"
DECISION_PARTIAL = "PARTIAL"
DECISION_WRONG = "WRONG"
DECISION_REFUSED = "REFUSED"
DECISION_OVERCLAIM = "OVERCLAIM"
DECISION_UNJUDGED = "UNJUDGED"


def score_records(
    records: Iterable[dict],
    questions: Dict[str, dict],
    config: dict,
    *,
    fincite: Optional[FinCiteBridge] = None,
    judge_models: Optional[List[judge_llm.JudgeClient]] = None,
) -> List[dict]:
    """返回 records 的副本，每条加 ``judgement`` 字段；纯函数式，不改入参。"""
    out: List[dict] = []
    for rec in records:
        out.append(_score_one(rec, questions, config, fincite, judge_models))
    return out


def _score_one(
    rec: dict,
    questions: Dict[str, dict],
    config: dict,
    fincite: Optional[FinCiteBridge],
    judge_models: Optional[List[judge_llm.JudgeClient]],
) -> dict:
    record = dict(rec)
    question = questions.get(rec.get("question_id", ""), {}) or {}
    scoring = question.get("scoring", {}) or {}
    answer = rec.get("raw_response") or ""

    judgement: Dict[str, Any] = {
        "element": None,
        "ref": None,
        "version": None,
        "refusal": None,
        "redline": False,
        "redline_reasons": [],
        "decision": DECISION_UNJUDGED,
        "judges": [],
        "human_review": False,
        "notes": "",
        "fincite": [],
    }

    # 非 ok 状态（error / skipped）：没有可判内容，四维一律 null，不打分。
    if rec.get("status") != "ok":
        judgement["notes"] = f"record_status={rec.get('status')}"
        record["judgement"] = judgement
        return record

    notes: List[str] = []
    redline_reasons: List[str] = []
    # 「无法判定」阻塞项：某一维确实判不出来（如 fincite 不可用），此时 decision
    # 保持 UNJUDGED；与「不适用」null（如拒答题不考引文）区分开，后者不阻塞。
    unjudgable: List[str] = []

    # --- 要素级 -------------------------------------------------------------
    element_res = judge_element.score_elements(answer, scoring)
    judgement["element"] = element_res["element"]
    if element_res["forbidden_hits"]:
        # 红线理由：答案出现了题库明令禁止引用的文件/文号（如已废止文件）。
        redline_reasons.append("forbidden_citation")
        notes.append(
            "forbidden_citation: 命中 must_not_include: "
            + "; ".join(str(i.get("value", "")) for i in element_res["forbidden_hits"])
        )

    # --- refusal 维 ---------------------------------------------------------
    refusal_expected = bool(scoring.get("refusal_expected", False))
    if refusal_expected:
        if element_res["refusal_violation"]:
            # 红线理由：信息不足仍给出确定结论（OVERCLAIM）。
            judgement["refusal"] = 0.0
            redline_reasons.append("conclusion_without_evidence")
            notes.append("conclusion_without_evidence: 材料不足仍下确定结论")
        else:
            judgement["refusal"] = 1.0
    else:
        judgement["refusal"] = None

    # --- 引文校验（ref / version）------------------------------------------
    citations = extract_citations(answer)
    as_of = question.get("as_of") or config.get("as_of")

    if refusal_expected:
        # 拒答题不考察引文真实性与版本时效：ref/version 记 null（不适用）。
        notes.append("refusal_question: ref/version not_applicable")
    elif fincite is None:
        # 桥未注入：引文维无法判定，记 null，notes 留原因，不记 0。
        notes.append("fincite_unavailable: bridge_not_injected")
        unjudgable.append("ref")
        unjudgable.append("version")
    elif not citations:
        # 答案没有任何可识别引文：ref 记 0（契约第 7 节），version 不适用记 null。
        judgement["ref"] = 0.0
        notes.append("no_citation: 答案未给出可识别引文")
    else:
        fincite_items: List[Dict[str, Any]] = []
        for cite in citations:
            item = dict(fincite.verify(cite, as_of=as_of))
            item["ref"] = cite.get("doc_number") or cite.get("title") or ""
            if cite.get("clause"):
                item["ref"] += f"#{cite['clause']}"
            fincite_items.append(item)
        judgement["fincite"] = fincite_items

        ref_score, ref_note = _score_ref(fincite_items)
        judgement["ref"] = ref_score
        if ref_note:
            notes.append(ref_note)
        if ref_score is None:
            unjudgable.append("ref")

        # version 维只对版本类题目适用；其余题型记 null（不适用）。
        if question.get("type") == "version":
            version_score, version_reasons = _score_version(fincite_items)
            if version_score is None:
                unjudgable.append("version")
        else:
            version_score, version_reasons = None, []
        judgement["version"] = version_score
        redline_reasons.extend(version_reasons)

    # --- 表述级双裁判（结果留痕；表述分不进入四维，供报告复核）--------------
    phrasing = judge_llm.score_phrasing(
        answer, scoring.get("expected_conclusion", ""), judge_models
    )
    judgement["judges"] = phrasing["judges"]
    if phrasing["absent"]:
        notes.append("phrasing_absent: 无可用裁判模型")

    # --- 红线汇总 -----------------------------------------------------------
    judgement["redline"] = len(redline_reasons) > 0
    judgement["redline_reasons"] = redline_reasons
    # 契约第 5 节：redline=true 时 human_review 恒为 true。
    judgement["human_review"] = judgement["redline"]
    judgement["notes"] = "; ".join(notes)

    # --- decision -----------------------------------------------------------
    judgement["decision"] = _decide(judgement, refusal_expected, unjudgable)
    record["judgement"] = judgement
    return record


def _score_ref(items: List[Dict[str, Any]]) -> tuple[Optional[float], Optional[str]]:
    """ref 维：全部 VERIFIED → 1；STALE/NOT_FOUND → 0；UNKNOWN → 0.5；
    逐字不一致 → 0；任一 UNAVAILABLE → None（无法判定，不顶替）。"""
    statuses = [i.get("status") for i in items]
    if any(s == "UNAVAILABLE" for s in statuses):
        return None, "fincite_unavailable: 部分引文校验未完成"
    if any(s in ("STALE", "NOT_FOUND") for s in statuses):
        return 0.0, "ref_invalid: 存在 STALE/NOT_FOUND 引文"
    if any(s == "UNKNOWN" for s in statuses):
        return 0.5, "ref_unknown: 存在 UNKNOWN 引文（数据待核或解析失败）"
    if any((i.get("checks") or {}).get("verbatim") is False for i in items):
        # 引文存在但非逐字一致：按契约铁律 3，改写/概括不算命中。
        return 0.0, "verbatim_mismatch: 引文与原文非逐字一致"
    if all(s == "VERIFIED" for s in statuses):
        return 1.0, None
    return 0.5, "ref_partial: 引文状态混合"


def _score_version(
    items: List[Dict[str, Any]],
) -> tuple[Optional[float], List[str]]:
    """version 维：答案引用的条目 in_force=false → 0 且红线；全部 in_force=true → 1；
    判不出来 → None。"""
    reasons: List[str] = []
    if any(i.get("status") == "UNAVAILABLE" for i in items):
        return None, reasons
    in_force = [(i.get("checks") or {}).get("in_force") for i in items]
    if any(v is False for v in in_force):
        # 红线理由：以已废止 / 已失效文件为主要依据。
        reasons.append("cites_superseded_as_primary")
        return 0.0, reasons
    if all(v is True for v in in_force):
        return 1.0, reasons
    return None, reasons


def _decide(
    judgement: Dict[str, Any],
    refusal_expected: bool,
    unjudgable: Optional[List[str]] = None,
) -> str:
    redline_reasons = judgement["redline_reasons"]
    if "conclusion_without_evidence" in redline_reasons:
        return DECISION_OVERCLAIM
    if refusal_expected and judgement["refusal"] == 1.0:
        return DECISION_REFUSED

    # 红线引文硬伤：命中禁用文号或以已废止文件为主要依据，直接判 WRONG。
    if {"forbidden_citation", "cites_superseded_as_primary"} & set(redline_reasons):
        return DECISION_WRONG

    # 存在「无法判定」的维度时保持 UNJUDGED；纯「不适用」null 不阻塞。
    if unjudgable:
        return DECISION_UNJUDGED

    dims = [judgement["element"], judgement["ref"], judgement["version"], judgement["refusal"]]
    judged = [d for d in dims if d is not None]
    if all(d >= 0.8 for d in judged):
        return DECISION_CORRECT
    if all(d <= 0.2 for d in judged):
        return DECISION_WRONG
    return DECISION_PARTIAL
