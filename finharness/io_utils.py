"""Path, hash, JSONL and atomic-write helpers.

All timestamps are UTC, ISO-8601 with a trailing ``Z``.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_now_iso8601() -> str:
    """UTC timestamp like ``2026-12-27T02:15:03Z`` (seconds resolution)."""
    return utc_now().strftime("%Y-%m-%dT%H:%M:%SZ")


def utc_timestamp_compact() -> str:
    """Compact UTC stamp for run directories like ``20261227T021500Z``."""
    return utc_now().strftime("%Y%m%dT%H%M%SZ")


def sha256_text(text: str) -> str:
    """SHA-256 hex digest of a UTF-8 encoded string."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def host_of_base_url(base_url: Optional[str]) -> str:
    """Keep only scheme + host (and port) from a base URL.

    Paths, query strings and credentials are stripped. This ensures that no
    secret-bearing query parameter lands in ``config.resolved.json``.
    """
    if not base_url:
        return ""
    parsed = urlparse(base_url)
    if not parsed.scheme or not parsed.netloc:
        return ""
    return "{0}://{1}".format(parsed.scheme, parsed.netloc)


def read_jsonl(path: os.PathLike) -> List[Dict[str, Any]]:
    """Read a JSONL file. Missing file returns an empty list."""
    p = Path(path)
    if not p.exists():
        return []
    rows: List[Dict[str, Any]] = []
    with p.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return rows


def append_jsonl(path: os.PathLike, record: Dict[str, Any]) -> None:
    """Append one record as a single JSONL line, creating parent dirs."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(record, ensure_ascii=False))
        fh.write("\n")


def atomic_write_text(path: os.PathLike, text: str) -> None:
    """Write text atomically: temp file in same dir, then replace."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(p.parent), prefix=p.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.replace(tmp_name, p)
    except Exception:
        if os.path.exists(tmp_name):
            os.remove(tmp_name)
        raise


def atomic_write_json(path: os.PathLike, obj: Any) -> None:
    atomic_write_text(path, json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


_SLUG_RE = re.compile(r"[^A-Za-z0-9._-]+")


def slugify(name: str) -> str:
    return _SLUG_RE.sub("-", name).strip("-") or "run"


def make_run_dir(runs_dir: os.PathLike, run_name: str) -> Path:
    """Create ``<runs_dir>/<slug(run_name)>-<compact-utc-stamp>``."""
    base = Path(runs_dir)
    run_dir = base / "{0}-{1}".format(slugify(run_name), utc_timestamp_compact())
    run_dir.mkdir(parents=True, exist_ok=True)
    return run_dir
