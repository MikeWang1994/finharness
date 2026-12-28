# -*- coding: utf-8 -*-
"""判分阶段节流（judge.min_interval_sec）的行为约束。

免费档按网络限流时，裁判请求不限速会成片 402、被记成「裁判缺席」，看起来
像判分器坏了。这里的用例锁死两件事：间隔为 0 时完全不介入；间隔为正时多个
裁判共享同一条队，任意两次放行至少相隔该间隔（用假时钟，不真睡）。
"""

from __future__ import annotations

import pytest

from finharness import config as cfg
from finharness.judge_llm import JudgeClient, JudgePacer


class FakeClock:
    def __init__(self) -> None:
        self.now = 500.0
        self.sleeps = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(round(seconds, 3))
        self.now += seconds


@pytest.fixture()
def fake_clock(monkeypatch):
    clock = FakeClock()
    monkeypatch.setattr("finharness.judge_llm.time.monotonic", clock.monotonic)
    monkeypatch.setattr("finharness.judge_llm.time.sleep", clock.sleep)
    return clock


def _client(pacer=None):
    """一个不会真的发网络的裁判：transport 直接返回合法分数。"""
    return JudgeClient(
        model="stub",
        api_key="dummy",
        base_url="https://example.invalid",
        transport=lambda payload: {"content": "1"},
        pacer=pacer,
    )


def test_pacer_disabled_by_default(fake_clock):
    client = _client()
    for _ in range(3):
        assert client.judge("答案", "参考")["score"] == 1.0
    assert fake_clock.sleeps == []


def test_pacer_delays_only_judge_calls(fake_clock):
    """节流只影响发请求的时刻：第一次不睡，后续每次至少等满间隔。"""
    pacer = JudgePacer(50)
    client = _client(pacer)
    client.judge("答案", "参考")
    client.judge("答案", "参考")
    assert fake_clock.sleeps == [50.0]


def test_two_judges_share_one_queue(fake_clock):
    """双裁判共用一个 JudgePacer 时，跨裁判也要排队。"""
    pacer = JudgePacer(50)
    a = _client(pacer)
    b = _client(pacer)
    a.judge("答案", "参考")
    b.judge("答案", "参考")
    assert fake_clock.sleeps == [50.0]


def test_config_accepts_judge_min_interval_and_rejects_negative():
    base = {
        "run_name": "t",
        "dataset": "datasets/questions.yaml",
        "models": [{"id": "m", "model": "m", "base_url_env": "B", "api_key_env": "K"}],
        "groups": ["closed_book"],
    }
    cfg.validate_raw_config(dict(base, judge={"min_interval_sec": 50}))
    for bad in (-1, True, "fast"):
        with pytest.raises(cfg.ConfigError):
            cfg.validate_raw_config(dict(base, judge={"min_interval_sec": bad}))
