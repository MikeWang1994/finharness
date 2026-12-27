# -*- coding: utf-8 -*-
"""表述级双裁判测试：打桩 transport，不发真实网络请求。"""
from finharness.judge_llm import JudgeClient, REQUIRED_RULE_LINE, score_phrasing


def _stub_client(content: str, model: str = "judge-a", api_key: str = "k") -> JudgeClient:
    def transport(payload):
        return {"content": content}

    return JudgeClient(model=model, base_url="http://x", api_key=api_key, transport=transport)


def test_prompt_contains_required_rule_line() -> None:
    client = _stub_client("1")
    prompt = client.build_prompt("答案", "参考答案")
    assert REQUIRED_RULE_LINE in prompt
    assert "改写" in prompt and "逐字" in prompt


def test_two_judges_agree() -> None:
    res = score_phrasing("答案", "参考", [_stub_client("1", "a"), _stub_client("1", "b")])
    assert res["phrasing"] == 1.0
    assert res["disagreement"] is False
    assert res["single_judge"] is False
    assert res["absent"] is False


def test_two_judges_disagree_take_lower() -> None:
    res = score_phrasing("答案", "参考", [_stub_client("1", "a"), _stub_client("0", "b")])
    assert res["phrasing"] == 0.0
    assert res["disagreement"] is True


def test_single_judge() -> None:
    res = score_phrasing("答案", "参考", [_stub_client("0.5", "a")])
    assert res["phrasing"] == 0.5
    assert res["single_judge"] is True
    assert res["absent"] is False


def test_both_absent_returns_null() -> None:
    # 无裁判模型配置 → phrasing 记 null，不得默认判对。
    res = score_phrasing("答案", "参考", None)
    assert res["phrasing"] is None
    assert res["absent"] is True
    assert res["judges"] == []


def test_missing_api_key_absent_not_zero() -> None:
    client = JudgeClient(model="a", base_url="http://x", api_key=None)
    res = score_phrasing("答案", "参考", [client])
    assert res["phrasing"] is None
    assert res["absent"] is True
    assert res["judges"][0]["score"] is None


def test_parse_failure_counts_absent() -> None:
    client = _stub_client("无法判断", model="a")
    res = score_phrasing("答案", "参考", [client])
    assert res["phrasing"] is None
    assert res["absent"] is True
