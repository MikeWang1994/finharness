# -*- coding: utf-8 -*-
"""节流开关（min_interval_sec）的行为约束。

免费档端点常见「1 次 / 45 秒」这类配额，并发再高也没用；这里的用例锁死三件事：
1. 间隔为 0 时完全不介入（不能给不限流的跑测引入延迟）；
2. 间隔为正时，任意两次放行至少相隔该间隔（用假时钟，不真睡）；
3. 配置校验拒绝负数与布尔值，并且把生效值写进 config.resolved.json。
"""

from __future__ import annotations

import pytest

from finharness import config as cfg
from finharness.runner import _Pacer


class FakeClock:
    """可注入的单调时钟：sleep 只推进时间，不真的等待。"""

    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(round(seconds, 3))
        self.now += seconds


@pytest.fixture()
def fake_clock(monkeypatch):
    clock = FakeClock()
    monkeypatch.setattr("finharness.runner.time.monotonic", clock.monotonic)
    monkeypatch.setattr("finharness.runner.time.sleep", clock.sleep)
    return clock


def test_pacer_zero_interval_does_not_touch_clock(fake_clock):
    pacer = _Pacer(0)
    for _ in range(5):
        pacer.wait()
    assert fake_clock.sleeps == []


def test_pacer_spaces_consecutive_requests(fake_clock):
    pacer = _Pacer(45)
    started = []
    for _ in range(3):
        pacer.wait()
        started.append(fake_clock.now)
    gaps = [round(b - a, 3) for a, b in zip(started, started[1:])]
    assert gaps == [45.0, 45.0]


def test_pacer_does_not_double_wait_when_caller_is_slow(fake_clock):
    """上一次请求本身耗时超过间隔时，下一次不该再额外等。"""
    pacer = _Pacer(45)
    pacer.wait()
    fake_clock.now += 60  # 模拟请求本身的耗时
    pacer.wait()
    assert fake_clock.sleeps == []


def test_config_accepts_and_records_min_interval():
    raw = {
        "run_name": "t",
        "dataset": "datasets/questions.yaml",
        "models": [
            {
                "id": "m",
                "model": "m",
                "base_url_env": "B",
                "api_key_env": "K",
            }
        ],
        "groups": ["closed_book"],
        "min_interval_sec": 48,
    }
    cfg.validate_raw_config(raw)
    assert cfg.build_resolved(raw)["min_interval_sec"] == 48


def test_config_defaults_min_interval_to_zero():
    raw = {
        "run_name": "t",
        "dataset": "datasets/questions.yaml",
        "models": [{"id": "m", "model": "m", "base_url_env": "B", "api_key_env": "K"}],
        "groups": ["closed_book"],
    }
    cfg.validate_raw_config(raw)
    assert cfg.build_resolved(raw)["min_interval_sec"] == 0.0


def test_config_rejects_negative_and_bool_min_interval():
    base = {
        "run_name": "t",
        "dataset": "datasets/questions.yaml",
        "models": [{"id": "m", "model": "m", "base_url_env": "B", "api_key_env": "K"}],
        "groups": ["closed_book"],
    }
    for bad in (-1, True):
        raw = dict(base, min_interval_sec=bad)
        with pytest.raises(cfg.ConfigError):
            cfg.validate_raw_config(raw)
