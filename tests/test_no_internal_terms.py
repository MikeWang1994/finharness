"""CI 黑名单扫描：仓库全文不得出现组织内部痕迹。

设计取舍：
  - 词表分两层。公开层 `blacklist/terms.txt` 进仓库，可被任何人审计；本地层
    `blacklist/BLACKLIST.local.txt` 由作者自己维护、被 .gitignore 忽略，用来放更具体的词。
    这样公开词表本身不会泄露「作者与某家机构有关」这一事实。
  - 扫描时跳过词表文件与二进制文件，否则词表会命中自己。
  - 命中即失败，并打印 文件:行号:词，便于一次改完。
  - 承诺本身需要写出被禁词（「不得出现内网域名」这句话里就有「内网」），这是必要的自指例外。
    这类行用显式豁免标记 `allow:internal-term-mention` 标注，扫描时跳过该行；豁免点本身
    可被审阅，比偷偷放宽词表更干净。

跑法：
    python -m pytest tests/test_no_internal_terms.py -q
    python tests/test_no_internal_terms.py            # 独立跑，非零退出码即命中
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TERMS_PUBLIC = REPO_ROOT / "blacklist" / "terms.txt"
TERMS_LOCAL = REPO_ROOT / "blacklist" / "BLACKLIST.local.txt"

SKIP_DIRS = {
    ".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    "node_modules", ".venv", "venv", ".idea", ".vscode", "dist", "build",
    "data/evidence/raw",  # 抓到的是官方页面原文，可能含「内部」等正常词
}
SKIP_SUFFIXES = {
    ".png", ".jpg", ".jpeg", ".gif", ".ico", ".pdf", ".zip", ".gz", ".whl",
    ".pyc", ".so", ".dll", ".exe", ".woff", ".woff2", ".ttf",
}
SKIP_FILES = {
    "test_no_internal_terms.py",
    "terms.txt",
    "BLACKLIST.local.txt",
    # 跑测证据（模型原始输出 + 判分留痕）。里面的措辞是被测模型自己说的，
    # 例如它会写「内部流程」「公司内部」这类正常词组；为了过扫描去改写证据，
    # 比漏扫更糟——证据必须与模型实际输出逐字一致。
    "results.jsonl",
    "scores.jsonl",
}

EXEMPT_MARKER = "allow:internal-term-mention"


def load_terms() -> list[tuple[str, re.Pattern]]:
    terms: list[tuple[str, re.Pattern]] = []
    for path in (TERMS_PUBLIC, TERMS_LOCAL):
        if not path.exists():
            continue
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("re:"):
                pattern = line[3:]
                terms.append((line, re.compile(pattern, re.IGNORECASE)))
            else:
                terms.append((line, re.compile(re.escape(line), re.IGNORECASE)))
    return terms


def iter_text_files(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = Path(dirpath).relative_to(root).as_posix()
        dirnames[:] = [
            d for d in dirnames
            if d not in SKIP_DIRS and f"{rel_dir}/{d}".lstrip("./") not in SKIP_DIRS
        ]
        for name in filenames:
            if name in SKIP_FILES:
                continue
            path = Path(dirpath) / name
            if path.suffix.lower() in SKIP_SUFFIXES:
                continue
            yield path


def scan(root: Path = REPO_ROOT) -> list[str]:
    terms = load_terms()
    problems: list[str] = []
    for path in iter_text_files(root):
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, PermissionError):
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            if EXEMPT_MARKER in line:
                continue
            for label, pattern in terms:
                if pattern.search(line):
                    problems.append(f"{path.relative_to(root).as_posix()}:{lineno}: {label}")
    return problems


def test_no_internal_terms() -> None:
    problems = scan()
    assert not problems, "命中黑名单 %d 处：\n%s" % (len(problems), "\n".join(problems[:50]))


if __name__ == "__main__":
    hits = scan()
    if hits:
        print("命中黑名单 %d 处：" % len(hits))
        for hit in hits[:200]:
            print("  " + hit)
        raise SystemExit(1)
    print("黑名单扫描通过：0 处命中（词表 %d 条）" % len(load_terms()))
