"""Experiment execution: config x dataset x group x repeats expansion.

- Incremental JSONL writes; per-task errors never abort the run.
- ``--resume`` skips (model, group, question, repeat) rows already present.
- ``--dry-run`` renders prompts only (``prompts_preview.jsonl``), zero network.
"""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from finharness import config as cfg
from finharness import io_utils
from finharness.models import ChatClient
from finharness.prompts import PROMPT_VERSION, render_prompt


def _split_csv(value: Optional[str]) -> List[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def _select_models(raw: Dict[str, Any], model_filter: List[str]) -> List[Dict[str, Any]]:
    models = raw.get("models", [])
    if not model_filter:
        return models
    wanted = set(model_filter)
    return [m for m in models if m.get("id") in wanted]


def _select_groups(raw: Dict[str, Any], group_filter: List[str]) -> List[str]:
    groups = list(raw.get("groups", []))
    if not group_filter:
        return groups
    wanted = set(group_filter)
    return [g for g in groups if g in wanted]


def _existing_keys(results: List[Dict[str, Any]]) -> set:
    keys = set()
    for row in results:
        keys.add((row.get("model_id"), row.get("group"), row.get("question_id"), row.get("repeat")))
    return keys


class _Pacer:
    """按最小间隔放行请求。

    免费档常见「1 次/45 秒」这类配额，并发再高也没用，必须在**发起时刻**排队。
    这里用一个进程内锁保证任意两次放行之间至少间隔 ``interval`` 秒；``interval<=0``
    时完全不介入，行为与没有节流时一致。
    """

    def __init__(self, interval: float) -> None:
        self.interval = max(0.0, float(interval or 0.0))
        self._lock = threading.Lock()
        self._next_at = 0.0

    def wait(self) -> None:
        if self.interval <= 0:
            return
        with self._lock:
            now = time.monotonic()
            if now < self._next_at:
                time.sleep(self._next_at - now)
                now = time.monotonic()
            self._next_at = now + self.interval


def execute(
    config_raw: Dict[str, Any],
    questions: Dict[str, Dict[str, Any]],
    *,
    run_dir: Optional[Path] = None,
    runs_dir: Path = Path("runs"),
    model_filter: Optional[List[str]] = None,
    group_filter: Optional[List[str]] = None,
    dry_run: bool = False,
    resume: bool = False,
) -> Tuple[Path, Dict[str, Any]]:
    groups = _select_groups(config_raw, _split_csv(",".join(group_filter or [])))
    models = _select_models(config_raw, _split_csv(",".join(model_filter or [])))
    question_list = cfg.filter_questions(questions, config_raw.get("split", "public"))

    if run_dir is None:
        run_dir = io_utils.make_run_dir(runs_dir, str(config_raw.get("run_name", "run")))
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    run_id = run_dir.name

    resolved = cfg.build_resolved(config_raw)
    resolved["run_id"] = run_id
    io_utils.atomic_write_json(run_dir / "config.resolved.json", resolved)

    repeats = int(config_raw.get("repeats", cfg.DEFAULTS["repeats"]))
    temperature = float(config_raw.get("temperature", cfg.DEFAULTS["temperature"]))
    seed = config_raw.get("seed")
    max_tokens = int(config_raw.get("max_tokens", cfg.DEFAULTS["max_tokens"]))
    timeout_sec = int(config_raw.get("timeout_sec", cfg.DEFAULTS["timeout_sec"]))
    concurrency = max(1, int(config_raw.get("concurrency", cfg.DEFAULTS["concurrency"])))
    as_of = str(config_raw.get("as_of", "") or "")
    min_interval_sec = float(config_raw.get("min_interval_sec", cfg.DEFAULTS["min_interval_sec"]) or 0.0)
    pacer = _Pacer(min_interval_sec)

    results_path = run_dir / "results.jsonl"
    preview_path = run_dir / "prompts_preview.jsonl"

    existing: set = set()
    if resume and results_path.exists():
        existing = _existing_keys(io_utils.read_jsonl(results_path))

    # Build clients once per model.
    clients: Dict[str, ChatClient] = {}
    for m in models:
        env = cfg.resolve_model_env(m)
        clients[m["id"]] = ChatClient(
            model_id=m["id"],
            model=m.get("model", ""),
            base_url=env["base_url"],
            api_key=env["api_key"],
            timeout_sec=timeout_sec,
            version_note=m.get("version_note", "") or "",
        )

    # Expand the task list.
    tasks: List[Dict[str, Any]] = []
    for m in models:
        model_id = m["id"]
        for group in groups:
            for q in question_list:
                qid = q["id"]
                qtype = q.get("type", "")
                for repeat in range(1, repeats + 1):
                    if (model_id, group, qid, repeat) in existing:
                        continue
                    tasks.append({
                        "model_id": model_id,
                        "group": group,
                        "question": q,
                        "question_id": qid,
                        "question_type": qtype,
                        "repeat": repeat,
                    })

    lock = threading.Lock()
    stats: Dict[str, Any] = {"total": len(tasks), "ok": 0, "error": 0, "skipped": 0, "dry_run": dry_run}

    def _run_task(task: Dict[str, Any]) -> None:
        prompt, prompt_hash = render_prompt(task["group"], task["question"], as_of)

        if dry_run:
            preview = {
                "model": task["model_id"],
                "group": task["group"],
                "question_id": task["question_id"],
                "question_type": task["question_type"],
                "repeat": task["repeat"],
                "prompt_sha256": prompt_hash,
                "prompt": prompt,
            }
            with lock:
                io_utils.append_jsonl(preview_path, preview)
                stats["ok"] += 1
            return

        client = clients[task["model_id"]]
        pacer.wait()
        try:
            outcome = client.chat(prompt, temperature=temperature, seed=seed, max_tokens=max_tokens)
        except Exception as exc:  # never abort the whole batch
            outcome = {
                "status": "error",
                "error": "runner_exception: {0}".format(str(exc)[:200]),
                "raw_response": "",
                "model_version": "",
                "usage": {"prompt_tokens": 0, "completion_tokens": 0},
                "latency_ms": 0,
            }

        row: Dict[str, Any] = {
            "run_id": run_id,
            "model_id": task["model_id"],
            "model_version": outcome.get("model_version", "") or "",
            "group": task["group"],
            "question_id": task["question_id"],
            "question_type": task["question_type"],
            "repeat": task["repeat"],
            "seed": seed,
            "temperature": temperature,
            "prompt_sha256": prompt_hash,
            "prompt_version": PROMPT_VERSION,
            "called_at": io_utils.utc_now_iso8601(),
            "latency_ms": outcome.get("latency_ms", 0),
            "usage": outcome.get("usage", {"prompt_tokens": 0, "completion_tokens": 0}),
            "status": outcome.get("status", "error"),
            "error": outcome.get("error"),
            "raw_response": outcome.get("raw_response", ""),
        }
        with lock:
            io_utils.append_jsonl(results_path, row)
            stats[row["status"]] = stats.get(row["status"], 0) + 1

    if concurrency > 1 and not dry_run:
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            futures = [pool.submit(_run_task, t) for t in tasks]
            for fut in as_completed(futures):
                fut.result()
    else:
        for task in tasks:
            _run_task(task)

    return run_dir, stats
