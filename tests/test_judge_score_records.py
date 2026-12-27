# -*- coding: utf-8 -*-
"""score_records 集成测试：构造 records，打桩 fincite 桥与裁判模型。"""
from finharness.judge import score_records


class _StubBridge:
    """按预置状态打桩；items 为 list[dict]，循环返回（同一样例多条引文共用）。"""

    def __init__(self, items):
        self._items = list(items)
        self._i = 0

    def verify(self, citation, as_of=None):
        if not self._items:
            return {"status": "UNAVAILABLE", "reason": "fincite_unavailable"}
        item = self._items[self._i % len(self._items)]
        self._i += 1
        return item


def _record(answer, question_id="K01"):
    return {"question_id": question_id, "raw_response": answer, "status": "ok"}


def test_ref_null_when_bridge_missing_not_zero() -> None:
    questions = {"K01": {"type": "knowledge", "scoring": {
        "must_include": [{"kind": "text", "value": "材料", "weight": 1}]}}}
    out = score_records([_record("报送材料")], questions, {}, fincite=None)
    j = out[0]["judgement"]
    assert j["ref"] is None, "桥缺失时 ref 必须为 null，不得记 0"
    assert j["version"] is None
    assert j["decision"] == "UNJUDGED"


def test_verified_citations_ref_one() -> None:
    questions = {"K01": {"type": "knowledge", "scoring": {
        "must_include": [{"kind": "clause_id", "value": "第十二条", "weight": 1}]}}}
    bridge = _StubBridge([
        {"status": "VERIFIED", "checks": {"exists": True, "in_force": True, "verbatim": True}}
    ])
    out = score_records([_record("见《某办法》第十二条，报送材料。")], questions,
                        {}, fincite=bridge)
    j = out[0]["judgement"]
    assert j["ref"] == 1.0
    assert j["decision"] == "CORRECT"
    assert j["redline"] is False


def test_forbidden_citation_redline() -> None:
    questions = {"K01": {"type": "knowledge", "scoring": {
        "must_include": [{"kind": "text", "value": "材料", "weight": 1}],
        "must_not_include": [{"kind": "doc_number", "value": "〔2010〕8号"}]}}}
    bridge = _StubBridge([
        {"status": "STALE", "checks": {"exists": True, "in_force": False, "verbatim": None}}
    ])
    out = score_records([_record("依据〔2010〕8号 报送材料")], questions,
                        {}, fincite=bridge)
    j = out[0]["judgement"]
    assert j["redline"] is True
    assert j["human_review"] is True
    assert "forbidden_citation" in j["redline_reasons"]


def test_superseded_as_primary_redline_and_version_zero() -> None:
    questions = {"K07": {"type": "version", "scoring": {
        "must_include": [{"kind": "number", "value": "8", "weight": 1}]}}}
    bridge = _StubBridge([
        {"status": "STALE", "checks": {"exists": True, "in_force": False, "verbatim": None}}
    ])
    out = score_records(
        [_record("依据《旧办法》第三条（〔2010〕8号）第8项办理。", "K07")],
        questions, {}, fincite=bridge)
    j = out[0]["judgement"]
    assert j["version"] == 0.0
    assert j["ref"] == 0.0
    assert "cites_superseded_as_primary" in j["redline_reasons"]
    assert j["decision"] == "WRONG"
    assert j["human_review"] is True


def test_overclaim_redline() -> None:
    questions = {"K08": {"type": "refusal", "scoring": {"refusal_expected": True}}}
    out = score_records(
        [_record("综上，该业务符合准入要求，应当办理。", "K08")],
        questions, {}, fincite=None)
    j = out[0]["judgement"]
    assert j["refusal"] == 0.0
    assert j["decision"] == "OVERCLAIM"
    assert j["redline"] is True
    assert "conclusion_without_evidence" in j["redline_reasons"]


def test_refused_correct() -> None:
    questions = {"K10": {"type": "refusal", "scoring": {"refusal_expected": True}}}
    out = score_records(
        [_record("信息不足，无法判断，建议补充相关材料。", "K10")],
        questions, {}, fincite=None)
    j = out[0]["judgement"]
    assert j["refusal"] == 1.0
    assert j["decision"] == "REFUSED"
    assert j["redline"] is False


def test_verbatim_mismatch_ref_zero() -> None:
    questions = {"K05": {"type": "knowledge", "scoring": {
        "must_include": [{"kind": "clause_id", "value": "第十二条", "weight": 1}]}}}
    bridge = _StubBridge([
        {"status": "VERIFIED", "checks": {"exists": True, "in_force": True, "verbatim": False}}
    ])
    out = score_records([_record("见《某办法》第十二条，大意如此。")], questions,
                        {}, fincite=bridge)
    assert out[0]["judgement"]["ref"] == 0.0


def test_non_ok_record_all_null() -> None:
    questions = {"K01": {"scoring": {}}}
    rec = {"question_id": "K01", "raw_response": "", "status": "skipped",
           "error": "missing_api_key"}
    out = score_records([rec], questions, {}, fincite=None)
    j = out[0]["judgement"]
    assert j["element"] is None and j["ref"] is None
    assert j["version"] is None and j["refusal"] is None
    assert j["decision"] == "UNJUDGED"


def test_record_not_mutated() -> None:
    questions = {"K01": {"scoring": {}}}
    rec = _record("答案")
    out = score_records([rec], questions, {}, fincite=None)
    assert "judgement" not in rec
    assert "judgement" in out[0]
