"""finharness command line interface (CONTRACT.md section 6).

Subcommands: init, validate, run, score, report, selftest-judge, doctor.
Exit codes: 0 normal; 1 calibration below threshold / redline pending human
review; 2 config or data error; judge module unavailable -> 2.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from finharness import config as cfg
from finharness import io_utils, runner
from finharness.aggregate import write_summary
from finharness.report import generate_report_data

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_CONFIG = 2

SKELETON_YAML = """\
run_name: demo-public-questions
dataset: pkg://questions.yaml  # 包内题库（40 题）；也可写相对/绝对路径指向自己的题库
split: public              # public | holdout | all
groups: [closed_book, full_text, evidence_snippet, adversarial]
repeats: 3
temperature: 0.0
seed: 20261227
as_of: "2026-12-27"        # baseline date for version-type questions
max_tokens: 800
timeout_sec: 120
concurrency: 2
models:
  - id: vendor-a/model-x
    provider: openai_compatible
    model: "model-x"
    base_url_env: VENDOR_A_BASE_URL
    api_key_env: VENDOR_A_API_KEY
    version_note: ""        # server-returned / documented version string only
    price_per_mtok: {input: 0.0, output: 0.0}
fincite:
  cmd: ["fincite"]
  data_dir: "../fincite/data"
  timeout_sec: 20
judge:
  element_weight: 0.5
  phrasing_weight: 0.5
  phrasing_models: []        # empty: phrasing score recorded as null
  max_retries: 2
"""


def _load_config(config_path: str) -> Dict[str, Any]:
    raw = cfg.load_raw_config(config_path)
    cfg.validate_raw_config(raw)
    return raw


def cmd_init(args: argparse.Namespace) -> int:
    out = Path(args.out)
    io_utils.atomic_write_text(out, SKELETON_YAML)
    print("wrote config skeleton: {0}".format(out))
    return EXIT_OK


def cmd_validate(args: argparse.Namespace) -> int:
    raw = _load_config(args.config)
    ds_path = cfg.dataset_path(raw, args.config)
    questions = cfg.load_questions(ds_path)
    print("config OK; groups: {0}; questions loaded: {1}".format(
        ", ".join(raw.get("groups", [])), len(questions)))
    return EXIT_OK


def cmd_run(args: argparse.Namespace) -> int:
    raw = _load_config(args.config)
    ds_path = cfg.dataset_path(raw, args.config)
    questions = cfg.load_questions(ds_path)

    run_dir, stats = runner.execute(
        raw,
        questions,
        run_dir=Path(args.run_dir) if args.run_dir else None,
        runs_dir=Path(args.runs_dir) if args.runs_dir else Path("runs"),
        model_filter=[m.strip() for m in args.models.split(",")] if args.models else None,
        group_filter=[g.strip() for g in args.groups.split(",")] if args.groups else None,
        dry_run=args.dry_run,
        resume=args.resume,
    )

    if args.dry_run:
        print("dry-run: rendered {0} prompts -> {1}".format(stats["total"], run_dir / "prompts_preview.jsonl"))
    else:
        print("run dir: {0}".format(run_dir))
        print("ok={ok} error={error} skipped={skipped} total={total}".format(**stats))
        if stats.get("skipped", 0) > 0:
            print("{0} 条跳过，原因 missing_api_key；配置好 key 后重跑即可".format(stats["skipped"]))
    return EXIT_OK


def cmd_score(args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir)
    results = io_utils.read_jsonl(run_dir / "results.jsonl")
    if not results:
        print("no results.jsonl in {0}".format(run_dir))
        return EXIT_CONFIG

    questions: Dict[str, Dict[str, Any]] = {}
    raw: Dict[str, Any] = {}
    if args.config:
        raw = _load_config(args.config)
        questions = cfg.load_questions(cfg.dataset_path(raw, args.config))

    # Lazy import: judge module is optional in this public package.
    try:
        from finharness.judge import score_records  # type: ignore
        from finharness.fincite_bridge import FinCiteBridge  # type: ignore
    except ImportError:
        print("judge module not available")
        return EXIT_CONFIG

    # 接线：判分器必须能调 fincite 校验引文（跨仓库契约第 7 节）。
    # 桥不可用时异常降级为 UNAVAILABLE，判分器据此把 ref/version 记 null，绝不记 0。
    bridge = FinCiteBridge(raw) if raw else None

    # 表述级双裁判：只有配了 phrasing_models 才启用；没配就记 null（不记 0）。
    judge_models = None
    phrasing = ((raw.get("judge") or {}).get("phrasing_models") or []) if raw else []
    if phrasing:
        try:
            from finharness.judge_llm import build_judge_models  # type: ignore
        except ImportError:
            build_judge_models = None  # type: ignore
        if build_judge_models is not None:
            judge_models = build_judge_models(
                phrasing,
                min_interval_sec=float(((raw.get("judge") or {}).get("min_interval_sec")) or 0.0),
            )

    judged = score_records(results, questions, raw, fincite=bridge, judge_models=judge_models)
    scores_path = run_dir / "scores.jsonl"
    for row in judged:
        io_utils.append_jsonl(scores_path, row)

    redline = sum(1 for r in judged if (r.get("judgement") or {}).get("redline") is True)
    print("scored {0} records; redline pending review: {1}".format(len(judged), redline))
    if redline > 0:
        return EXIT_FAIL
    return EXIT_OK


def cmd_report(args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir)
    results = io_utils.read_jsonl(run_dir / "results.jsonl")
    scores = io_utils.read_jsonl(run_dir / "scores.jsonl")
    summary_path = write_summary(run_dir, results, scores)
    paths = generate_report_data(run_dir)
    print("summary: {0}".format(summary_path))
    for name, path in paths.items():
        print("report_data/{0}: {1}".format(name, path))
    return EXIT_OK


def cmd_selftest(args: argparse.Namespace) -> int:
    # Lazy import: delegate to finharness.tools.selftest_judge; judge optional.
    try:
        from finharness.tools.selftest_judge import JudgeUnavailable, run_selftest
    except ImportError as exc:
        print("判分模块不可用：{0}".format(exc))
        return EXIT_CONFIG
    try:
        return run_selftest(config_path=args.config or None)
    except JudgeUnavailable as exc:
        # 与"模块缺失"分开报：校准样例找不到是可修的路径问题，不是功能坏了。
        print("校准样例不可用：{0}".format(exc))
        return EXIT_CONFIG


def cmd_doctor(args: argparse.Namespace) -> int:
    print("python: {0}".format(sys.version.split()[0]))

    fincite_cmd: List[str] = ["fincite"]
    if args.config:
        try:
            raw = _load_config(args.config)
            fincite_cmd = (raw.get("fincite") or {}).get("cmd", ["fincite"])
        except cfg.ConfigError as exc:
            print("config error: {0}".format(exc))
            return EXIT_CONFIG

    resolved = shutil.which(fincite_cmd[0]) if fincite_cmd else None
    print("fincite: {0}".format("available: {0}".format(resolved) if resolved else "not found on PATH (bridge will record null refs)"))

    if args.config:
        try:
            raw = _load_config(args.config)
            for m in raw.get("models", []):
                key_present = cfg.resolve_env(m.get("api_key_env")) is not None
                print("model {0}: api_key {1}".format(m.get("id"), "present" if key_present else "missing"))
        except cfg.ConfigError as exc:
            print("config error: {0}".format(exc))
            return EXIT_CONFIG
    else:
        print("no --config given; skipping per-model key check")
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="finharness", description="Financial-domain LLM evaluation harness")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="generate a config skeleton")
    p_init.add_argument("--out", required=True)
    p_init.set_defaults(func=cmd_init)

    p_val = sub.add_parser("validate", help="validate config and dataset")
    p_val.add_argument("--config", required=True)
    p_val.set_defaults(func=cmd_validate)

    p_run = sub.add_parser("run", help="execute the experiment batch")
    p_run.add_argument("--config", required=True)
    p_run.add_argument("--models", default="")
    p_run.add_argument("--groups", default="")
    p_run.add_argument("--dry-run", action="store_true")
    p_run.add_argument("--resume", action="store_true")
    p_run.add_argument("--run-dir", default="")
    p_run.add_argument("--runs-dir", default="")
    p_run.set_defaults(func=cmd_run)

    p_score = sub.add_parser("score", help="judge records (requires judge module)")
    p_score.add_argument("--run-dir", required=True)
    p_score.add_argument("--config", default="")
    p_score.add_argument("--calibrate", action="store_true")
    p_score.set_defaults(func=cmd_score)

    p_report = sub.add_parser("report", help="generate summary.csv and report_data/*.csv")
    p_report.add_argument("--run-dir", required=True)
    p_report.set_defaults(func=cmd_report)

    p_self = sub.add_parser("selftest-judge", help="run judge calibration self-test")
    p_self.add_argument("--config", default="")
    p_self.set_defaults(func=cmd_selftest)

    p_doc = sub.add_parser("doctor", help="environment self-check")
    p_doc.add_argument("--config", default="")
    p_doc.set_defaults(func=cmd_doctor)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except cfg.ConfigError as exc:
        print("config error: {0}".format(exc))
        return EXIT_CONFIG
    except FileNotFoundError as exc:
        print("data error: {0}".format(exc))
        return EXIT_CONFIG


if __name__ == "__main__":
    sys.exit(main())
