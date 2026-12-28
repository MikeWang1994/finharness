"""Configuration loading, validation and environment resolution.

Validation rules follow docs/CONTRACT.md section 2. Secrets (API keys) are
never written into any resolved artifact: only their presence and the env-var
name are recorded.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

GROUPS = ["closed_book", "full_text", "evidence_snippet", "adversarial"]
SPLITS = ["public", "holdout", "all"]
QUESTION_TYPES = ["knowledge", "applicable", "version", "refusal"]

DEFAULTS: Dict[str, Any] = {
    "split": "public",
    "repeats": 3,
    "temperature": 0.0,
    "as_of": "",
    "max_tokens": 800,
    "timeout_sec": 120,
    "concurrency": 2,
    "min_interval_sec": 0.0,
}


class ConfigError(Exception):
    """Raised when the run config or dataset is invalid (CLI exit code 2)."""


def _err(errors: List[str], msg: str) -> None:
    errors.append(msg)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def load_raw_config(path: os.PathLike) -> Dict[str, Any]:
    p = Path(path)
    if not p.exists():
        raise ConfigError("config file not found: {0}".format(p))
    with p.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ConfigError("config root must be a mapping")
    return raw


def validate_raw_config(raw: Dict[str, Any]) -> None:
    errors: List[str] = []

    for key in ("run_name", "dataset", "models"):
        if key not in raw or raw[key] in (None, ""):
            _err(errors, "missing required field: {0}".format(key))

    groups = raw.get("groups")
    if not isinstance(groups, list) or not groups:
        _err(errors, "groups must be a non-empty list")
    else:
        for g in groups:
            if g not in GROUPS:
                _err(errors, "unknown group: {0!r} (allowed: {1})".format(g, ", ".join(GROUPS)))

    split = raw.get("split", DEFAULTS["split"])
    if split not in SPLITS:
        _err(errors, "unknown split: {0!r} (allowed: {1})".format(split, ", ".join(SPLITS)))

    repeats = raw.get("repeats", DEFAULTS["repeats"])
    if not _is_int(repeats) or repeats < 1:
        _err(errors, "repeats must be an integer >= 1")

    seed = raw.get("seed")
    if seed is not None and not _is_int(seed):
        _err(errors, "seed must be an integer")

    temperature = raw.get("temperature", DEFAULTS["temperature"])
    if not isinstance(temperature, (int, float)) or temperature < 0:
        _err(errors, "temperature must be a number >= 0")

    max_tokens = raw.get("max_tokens", DEFAULTS["max_tokens"])
    if not _is_int(max_tokens) or max_tokens < 1:
        _err(errors, "max_tokens must be an integer >= 1")

    timeout_sec = raw.get("timeout_sec", DEFAULTS["timeout_sec"])
    if not _is_int(timeout_sec) or timeout_sec < 1:
        _err(errors, "timeout_sec must be an integer >= 1")

    concurrency = raw.get("concurrency", DEFAULTS["concurrency"])
    if not _is_int(concurrency) or concurrency < 1:
        _err(errors, "concurrency must be an integer >= 1")

    min_interval = raw.get("min_interval_sec", DEFAULTS["min_interval_sec"])
    if isinstance(min_interval, bool) or not isinstance(min_interval, (int, float)) or min_interval < 0:
        _err(errors, "min_interval_sec must be a number >= 0")

    models = raw.get("models")
    if not isinstance(models, list) or not models:
        _err(errors, "models must be a non-empty list")
    else:
        seen_ids = set()
        for idx, m in enumerate(models):
            prefix = "models[{0}]".format(idx)
            if not isinstance(m, dict):
                _err(errors, "{0} must be a mapping".format(prefix))
                continue
            for key in ("id", "model", "base_url_env", "api_key_env"):
                if not m.get(key):
                    _err(errors, "{0}.{1} is required".format(prefix, key))
            if m.get("provider") and m["provider"] != "openai_compatible":
                _err(errors, "{0}.provider must be openai_compatible".format(prefix))
            mid = m.get("id")
            if mid in seen_ids:
                _err(errors, "duplicate model id: {0}".format(mid))
            seen_ids.add(mid)
            price = m.get("price_per_mtok") or {}
            if not isinstance(price, dict):
                _err(errors, "{0}.price_per_mtok must be a mapping".format(prefix))
            else:
                for side in ("input", "output"):
                    v = price.get(side, 0)
                    if not isinstance(v, (int, float)):
                        _err(errors, "{0}.price_per_mtok.{1} must be a number".format(prefix, side))
            if "param_billion" in m and m["param_billion"] is not None:
                pv = m["param_billion"]
                if isinstance(pv, bool) or not isinstance(pv, (int, float)) or pv <= 0:
                    _err(errors, "{0}.param_billion must be a number > 0 or null".format(prefix))

    judge = raw.get("judge") or {}
    if judge:
        if not isinstance(judge, dict):
            _err(errors, "judge must be a mapping")
        else:
            for w in ("element_weight", "phrasing_weight"):
                v = judge.get(w)
                if v is not None and not isinstance(v, (int, float)):
                    _err(errors, "judge.{0} must be a number".format(w))
            if "phrasing_models" in judge and not isinstance(judge["phrasing_models"], list):
                _err(errors, "judge.phrasing_models must be a list")
            jmin = judge.get("min_interval_sec")
            if jmin is not None and (isinstance(jmin, bool) or not isinstance(jmin, (int, float)) or jmin < 0):
                _err(errors, "judge.min_interval_sec must be a number >= 0")

    if errors:
        raise ConfigError("; ".join(errors))


def resolve_env(name: Optional[str]) -> Optional[str]:
    """Read an environment variable; empty string is treated as missing."""
    if not name:
        return None
    value = os.environ.get(name)
    if value is None or value == "":
        return None
    return value


def resolve_model_env(model: Dict[str, Any]) -> Dict[str, Optional[str]]:
    """Resolve secret/endpoint env vars for one model.

    Returns only in-memory values; callers must not persist the key.
    """
    return {
        "api_key": resolve_env(model.get("api_key_env")),
        "base_url": resolve_env(model.get("base_url_env")),
    }


def _default_model_entry(m: Dict[str, Any]) -> Dict[str, Any]:
    env = resolve_model_env(m)
    price = m.get("price_per_mtok") or {"input": 0.0, "output": 0.0}
    return {
        "id": m.get("id", ""),
        "provider": m.get("provider", "openai_compatible"),
        "model": m.get("model", ""),
        "base_url": _host_only(env["base_url"]),
        "base_url_env": m.get("base_url_env", ""),
        "api_key_env": m.get("api_key_env", ""),
        "key_present": env["api_key"] is not None,
        "version_note": m.get("version_note", "") or "",
        "param_billion": m.get("param_billion"),
        "price_per_mtok": {
            "input": price.get("input", 0),
            "output": price.get("output", 0),
        },
    }


def _host_only(base_url: Optional[str]) -> str:
    from finharness.io_utils import host_of_base_url

    return host_of_base_url(base_url)


def build_resolved(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Build the public resolved config (no secret values)."""
    resolved: Dict[str, Any] = {
        "run_name": raw.get("run_name", ""),
        "dataset": raw.get("dataset", ""),
        "split": raw.get("split", DEFAULTS["split"]),
        "groups": list(raw.get("groups", [])),
        "repeats": raw.get("repeats", DEFAULTS["repeats"]),
        "temperature": raw.get("temperature", DEFAULTS["temperature"]),
        "seed": raw.get("seed"),
        "as_of": raw.get("as_of", DEFAULTS["as_of"]),
        "max_tokens": raw.get("max_tokens", DEFAULTS["max_tokens"]),
        "timeout_sec": raw.get("timeout_sec", DEFAULTS["timeout_sec"]),
        "concurrency": raw.get("concurrency", DEFAULTS["concurrency"]),
        "min_interval_sec": raw.get("min_interval_sec", DEFAULTS["min_interval_sec"]),
        "models": [_default_model_entry(m) for m in raw.get("models", [])],
        "fincite": raw.get("fincite", {"cmd": ["fincite"], "data_dir": "../fincite/data", "timeout_sec": 20}),
        "judge": raw.get("judge", {"element_weight": 0.5, "phrasing_weight": 0.5, "phrasing_models": [], "max_retries": 2}),
    }
    return resolved


def dataset_path(raw: Dict[str, Any], config_path: os.PathLike) -> Path:
    """解析题库路径。

    支持 `pkg://questions.yaml` 写法：指向随 wheel 一起装进来的题库副本，
    这样 pip 装完不用克隆仓库也能跑。相对路径按 config 文件所在目录解析。
    """
    value = str(raw.get("dataset", ""))
    if value.startswith("pkg://"):
        name = value[len("pkg://"):].lstrip("/")
        return Path(__file__).resolve().parent / "data" / name
    p = Path(value)
    if not p.is_absolute():
        p = Path(config_path).parent / p
    return p


def load_questions(path: os.PathLike) -> Dict[str, Dict[str, Any]]:
    p = Path(path)
    if not p.exists():
        raise ConfigError("dataset file not found: {0}".format(p))
    with p.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if data is None:
        data = []
    if not isinstance(data, list):
        raise ConfigError("dataset root must be a list of questions")
    questions: Dict[str, Dict[str, Any]] = {}
    for idx, q in enumerate(data):
        if not isinstance(q, dict):
            raise ConfigError("question[{0}] must be a mapping".format(idx))
        qid = q.get("id")
        if not qid:
            raise ConfigError("question[{0}] has no id".format(idx))
        qtype = q.get("type")
        if qtype not in QUESTION_TYPES:
            raise ConfigError("question {0}: unknown type {1!r}".format(qid, qtype))
        if not isinstance(q.get("question"), str) or not q["question"]:
            raise ConfigError("question {0}: question text is required".format(qid))
        questions[qid] = q
    return questions


def filter_questions(questions: Dict[str, Dict[str, Any]], split: str) -> List[Dict[str, Any]]:
    if split == "holdout":
        return [q for q in questions.values() if q.get("holdout") is True]
    if split == "all":
        return list(questions.values())
    return [q for q in questions.values() if q.get("holdout") is not True]
