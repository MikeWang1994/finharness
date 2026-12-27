import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable


def _run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [PY, "-m", "finharness", *args],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_init_generates_skeleton(tmp_path: Path):
    out = tmp_path / "run.yaml"
    result = _run("init", "--out", str(out))
    assert result.returncode == 0, result.stderr
    assert out.exists()
    text = out.read_text(encoding="utf-8")
    assert "run_name:" in text
    assert "api_key_env" in text


def test_validate_demo_config():
    result = _run("validate", "--config", "examples/run.demo.yaml")
    assert result.returncode == 0, result.stderr + result.stdout


def test_doctor_exits_zero():
    result = _run("doctor")
    assert result.returncode == 0, result.stderr


def test_validate_bad_config_returns_two(tmp_path: Path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("run_name: t\ngroups: [nope]\nmodels: []\n", encoding="utf-8")
    result = _run("validate", "--config", str(bad))
    assert result.returncode == 2
    assert "config error" in result.stdout + result.stderr


def test_selftest_judge_delegates_with_known_exit_code():
    # Judge module is present: delegation runs; exit code 0 (pass) or 1 (below
    # threshold) are both acceptable for this smoke test.
    result = _run("selftest-judge")
    assert result.returncode in (0, 1)
