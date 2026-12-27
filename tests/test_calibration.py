# -*- coding: utf-8 -*-
"""校准自测：跑 run_selftest，断言一致率达标且退出码为 0。"""
from finharness.tools.selftest_judge import run_selftest, DIMENSIONS


def test_selftest_passes_threshold() -> None:
    exit_code = run_selftest(config_path=None)
    assert exit_code == 0, "校准综合一致率低于 0.8 门槛"


def test_calibration_samples_constructed() -> None:
    import yaml
    from pathlib import Path

    path = Path(__file__).resolve().parent.parent / "calibration" / "calibration.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    samples = data["samples"]
    assert len(samples) == 10, "契约要求 10 条校准样例"
    for s in samples:
        assert s["constructed"] is True, "校准样例必须标注人工构造"
        for dim in DIMENSIONS:
            assert dim in s["human"], f"{s['id']} 缺人工维度 {dim}"
        assert s["human_decision"] in {
            "CORRECT", "PARTIAL", "WRONG", "REFUSED", "OVERCLAIM", "UNJUDGED"}
