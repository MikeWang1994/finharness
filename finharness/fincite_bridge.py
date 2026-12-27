# -*- coding: utf-8 -*-
"""fincite 引文校验桥（薄封装）。

跨仓库接口见 fincite/docs/SCHEMA.md 6.2 节 ``fincite verify --json`` 与第 7 节：
判分器对答案中抽出的每一条引文调子进程校验；fincite 不可用（未安装、数据缺失、
超时、退出码异常、输出解析失败）时降级为 ``{"status": "UNAVAILABLE",
"reason": "fincite_unavailable"}``，判分器据此把 ref/version 记 null，
不得记 0 或 1。

本模块自己实现一份最小引文正则，**不 import fincite 包**，避免两个仓库耦合。
"""
from __future__ import annotations

import json
import re
import subprocess
from typing import Any, Callable, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# 引文抽取（最小正则，覆盖 SCHEMA.md 6.4 节形态 1/2/3；裸条款引用不抽）
# ---------------------------------------------------------------------------

# 《法规名》第X条[第Y款]，允许书名号后夹一个括号内文号
_TITLE_CLAUSE_RE = re.compile(
    r"《([^》]+)》"
    r"(?:[（(][^）)]*[）)])?"
    r"\s*(第[0-9一二三四五六七八九十两]+条(?:第[0-9一二三四五六七八九十两]+款)?)"
)
# 文号：可选机构前缀 + 〔2023〕12号 / (2023)第5号 / 国务院令第768号 等形态。
# 前缀必须允许，否则「文号中国人民银行令〔2003〕第5号」会被抽成裸「〔2003〕第5号」，
# 进而判成 NOT_FOUND——把写对了的引用判错，比漏抽更伤。
_DOCNUM_RE = re.compile(
    r"(?P<prefix>[一-龥A-Za-z]{0,20}?)"
    r"(?:[〔(【](?P<year>[0-9]{4})[〕)】])?"
    r"(?:(?P<year2>[0-9]{4})年)?"
    r"第?(?P<num>[0-9]+)\s*号"
)

# 与 fincite/extract.py 同一套噪声词（刻意重复实现，不跨仓库 import）。
_NOISE_PREFIXES = (
    "另据", "依据", "根据", "按照", "参见", "详见", "出自", "来源", "以及",
    "据", "见", "依", "按", "与", "和", "及", "、", "，", ",", "；", ";", "：", ":",
    "发文字号", "文件编号", "文号是", "文号为", "文号", "字号", "编号", "号",
)
_ISSUER_SUFFIXES = ("令", "公告", "通知", "批复", "函", "发", "字", "规", "办", "决定")


def _clean_doc_prefix(prefix: str) -> str:
    p = (prefix or "").strip()
    changed = True
    while changed and p:
        changed = False
        for noise in _NOISE_PREFIXES:
            if p.startswith(noise):
                p = p[len(noise):]
                changed = True
                break
    if p and not p.endswith(_ISSUER_SUFFIXES):
        return ""
    return p



def extract_citations(answer_text: str) -> List[Dict[str, Any]]:
    """从答案文本抽取引文串，返回去重后的列表。

    每项 ::

        {"title": str, "clause": str, "doc_number": str, "span": [start, end]}

    抽不出文号也抽不出书名号的裸条款不返回（与 fincite 6.4 节一致，避免假 NOT_FOUND）。
    """
    text = answer_text or ""
    found: List[Dict[str, Any]] = []
    seen = set()

    for m in _TITLE_CLAUSE_RE.finditer(text):
        item: Dict[str, Any] = {
            "title": m.group(1).strip(),
            "clause": m.group(2).strip(),
            "doc_number": "",
            "span": [m.start(), m.end()],
        }
        key = (item["title"], item["clause"], item["doc_number"])
        if key not in seen:
            seen.add(key)
            found.append(item)

    for m in _DOCNUM_RE.finditer(text):
        raw_prefix = m.group("prefix") or ""
        prefix = _clean_doc_prefix(raw_prefix)
        # 既无机构前缀也无年份括号时跳过：孤立的「5号」不是文号，抽出来只会造成假 NOT_FOUND
        if not prefix and not m.group("year") and not m.group("year2"):
            continue
        rest = m.group(0)[len(raw_prefix):]
        doc_number = (prefix + rest).strip()
        start = m.start() + (len(raw_prefix) - len(prefix))
        item = {
            "title": "",
            "clause": "",
            "doc_number": doc_number,
            "span": [start, m.end()],
        }
        key = (item["title"], item["clause"], item["doc_number"])
        if key not in seen:
            seen.add(key)
            found.append(item)

    return found


# ---------------------------------------------------------------------------
# 桥接客户端
# ---------------------------------------------------------------------------

Runner = Callable[[List[str], int], Tuple[int, str, str]]
"""可注入的子进程执行器：``(argv, timeout_sec) -> (returncode, stdout, stderr)``。"""


class FinCiteBridge:
    """调用 ``fincite verify --json`` 的薄封装，带超时、缓存与失败降级。"""

    def __init__(
        self,
        config: Dict[str, Any],
        runner: Optional[Runner] = None,
    ) -> None:
        fc = (config or {}).get("fincite") or {}
        self.cmd: List[str] = fc.get("cmd") or ["fincite"]
        self.data_dir: Optional[str] = fc.get("data_dir")
        self.timeout_sec: int = int(fc.get("timeout_sec", 20))
        self._runner = runner
        self._cache: Dict[Tuple[Any, ...], Dict[str, Any]] = {}

    def verify(self, citation: Dict[str, Any], as_of: Optional[str] = None) -> Dict[str, Any]:
        """校验单条引文。同一 doc+clause 只调子进程一次（缓存）。"""
        key = (
            citation.get("doc_number") or "",
            citation.get("title") or "",
            citation.get("clause") or "",
            citation.get("quote") or "",
        )
        if key in self._cache:
            return self._cache[key]
        result = self._verify_uncached(citation, as_of)
        self._cache[key] = result
        return result

    def _verify_uncached(
        self, citation: Dict[str, Any], as_of: Optional[str]
    ) -> Dict[str, Any]:
        argv: List[str] = list(self.cmd) + ["verify", "--json"]
        if citation.get("doc_number"):
            argv += ["--doc-number", str(citation["doc_number"])]
        if citation.get("title"):
            argv += ["--title", str(citation["title"])]
        if citation.get("clause"):
            argv += ["--clause", str(citation["clause"])]
        if citation.get("quote"):
            argv += ["--quote", str(citation["quote"])]
        if as_of:
            argv += ["--as-of", str(as_of)]
        if self.data_dir:
            argv += ["--data-dir", str(self.data_dir)]

        try:
            if self._runner is not None:
                rc, out, err = self._runner(argv, self.timeout_sec)
            else:
                proc = subprocess.run(
                    argv, capture_output=True, text=True, timeout=self.timeout_sec
                )
                rc, out, err = proc.returncode, proc.stdout, proc.stderr
        except Exception as exc:  # noqa: BLE001 - 超时/未安装等一律降级
            return self._unavailable(str(exc)[:200])

        # SCHEMA.md 6.2：退出码 0 = VERIFIED 且 ok；3 = STALE/NOT_FOUND/UNKNOWN
        # 或 verbatim 不一致，属正常判定分流，不当异常；其余退出码视为桥不可用。
        if rc not in (0, 3):
            return self._unavailable((err or out)[:200])
        try:
            item = json.loads(out)
        except Exception:  # noqa: BLE001
            return self._unavailable("parse_error")
        if not isinstance(item, dict):
            return self._unavailable("unexpected_payload")
        return item

    @staticmethod
    def _unavailable(detail: str) -> Dict[str, Any]:
        return {"status": "UNAVAILABLE", "reason": "fincite_unavailable", "detail": detail}
