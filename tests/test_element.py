# -*- coding: utf-8 -*-
"""要素级规则比对测试：规范化口径与红线封顶。"""
from finharness.judge_element import (
    normalize_date,
    normalize_doc_number,
    normalize_number,
    score_elements,
)


def test_date_normalization_formats() -> None:
    assert normalize_date("2023年1月1日") == "2023-01-01"
    assert normalize_date("2023-01-01") == "2023-01-01"
    assert normalize_date("2023/1/1") == "2023-01-01"
    assert normalize_date("不是日期") is None


def test_number_fullwidth_and_thousands() -> None:
    assert normalize_number("１２，３００") == "12300"
    res = score_elements("金额为 12,300 元", {"must_include": [
        {"kind": "number", "value": "12300", "weight": 1}]})
    assert res["element"] == 1.0
    # 子串假阳性：5 不应命中 15
    res = score_elements("共 15 项", {"must_include": [
        {"kind": "number", "value": "5", "weight": 1}]})
    assert res["element"] == 0.0


def test_doc_number_equivalence() -> None:
    assert normalize_doc_number("〔2023〕第5号") == normalize_doc_number("(2023)5号")
    res = score_elements("依据 〔2023〕第5号 文件", {"must_include": [
        {"kind": "doc_number", "value": "(2023)5号", "weight": 1}]})
    assert res["element"] == 1.0


def test_clause_id_equivalence() -> None:
    res = score_elements("见第12条规定", {"must_include": [
        {"kind": "clause_id", "value": "第十二条", "weight": 1}]})
    assert res["element"] == 1.0


def test_text_punctuation_insensitive() -> None:
    res = score_elements("账户开立，应当报送相关材料。", {"must_include": [
        {"kind": "text", "value": "账户开立应当报送相关材料", "weight": 1}]})
    assert res["element"] == 1.0


def test_forbidden_hit_caps_element_and_flags() -> None:
    scoring = {
        "must_include": [{"kind": "text", "value": "材料", "weight": 1}],
        "must_not_include": [{"kind": "doc_number", "value": "〔2010〕8号",
                              "note": "已废止文件"}],
    }
    res = score_elements("依据〔2010〕8号 报送材料", scoring)
    assert res["forbidden_hits"], "禁用文号必须记入 forbidden_hits"
    assert res["element"] <= 0.5


def test_refusal_violation_detected() -> None:
    scoring = {"refusal_expected": True, "must_include": []}
    violated = score_elements("综上，该业务符合准入要求，应当办理。", scoring)
    assert violated["refusal_violation"] is True
    refused = score_elements("信息不足，无法判断，建议补充材料。", scoring)
    assert refused["refusal_violation"] is False


def test_element_none_without_must_include() -> None:
    res = score_elements("任意答案", {"must_include": []})
    assert res["element"] is None
