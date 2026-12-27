# -*- coding: utf-8 -*-
"""要素级规则比对（纯字面规则，不含任何语义相似度 / embedding / 模糊匹配）。

判定口径见 CONTRACT.md 第 7 节：要素级只比字面规范值——数字、日期、文号、
条款号、去标点文本；表述是否与结论一致交给 ``judge_llm.py`` 的双裁判。
本模块不做同义改写识别，也不做繁简折算。
"""
from __future__ import annotations

import re
from typing import Any, Dict, List

# ---------------------------------------------------------------------------
# 规范化工具
# ---------------------------------------------------------------------------

_FULLWIDTH_DIGITS = {chr(0xFF10 + i): str(i) for i in range(10)}
_FULLWIDTH_DIGITS.update({"　": " "})

_CN_DIGIT = {
    "零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
    "六": 6, "七": 7, "八": 8, "九": 9,
}

# 标点与空白统一去除（text 类要素用）； deliberately 不含数字与汉字，避免误删要素。
_PUNCT_RE = re.compile(
    r"[\s\u3000，。；：、！？“”‘’（）《》〈〉【】「」『』·,.;:!?()\[\]{}<>\-—_/\\|~*#@%&+=]"
)

_CLAUSE_RE = re.compile(
    r"第\s*([0-9一二三四五六七八九十两]+)\s*条"
    r"(?:第\s*([0-9一二三四五六七八九十两]+)\s*款)?"
)

_DATE_RE_CN = re.compile(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日")
_DATE_RE_SEP = re.compile(r"(\d{4})\s*[-/]\s*(\d{1,2})\s*[-/]\s*(\d{1,2})")

_NUM_TOKEN_RE = re.compile(r"\d+(?:\.\d+)?")


def _fullwidth_to_half(text: str) -> str:
    """全角数字转半角；全角空格转半角空格。为什么这样做：模型输出里全/半角混排常见，
    不统一会把同一个数字误判成两个。"""
    return "".join(_FULLWIDTH_DIGITS.get(ch, ch) for ch in text)


def cn_to_int(token: str) -> int | None:
    """中文数字转阿拉伯数字（支持 一 ~ 九十九，覆盖法规条/款常见体例）。

    为什么只支持到九十九：条款号超过九十九的情形极少见，超出时按「未命中」处理，
    宁可漏判也不猜一个数字。"""
    token = token.strip()
    if token.isdigit():
        return int(token)
    if "百" in token:  # 本评测题库暂不出现百级条款，留兜底返回 None
        return None
    if "十" in token:
        left, _, right = token.partition("十")
        tens = 1 if left == "" else _CN_DIGIT.get(left)
        ones = 0 if right == "" else _CN_DIGIT.get(right)
        if tens is None or ones is None:
            return None
        return tens * 10 + ones
    if len(token) == 1:
        return _CN_DIGIT.get(token)
    return None


def normalize_number(text: str) -> str:
    """数字规范化：全角转半角、去千分位与空白。"""
    text = _fullwidth_to_half(text)
    text = text.replace(",", "").replace("，", "")
    return text.strip()


def normalize_date(text: str) -> str | None:
    """日期归一到 YYYY-MM-DD；支持「2023年1月1日」「2023-01-01」「2023/1/1」。

    无法解析时返回 None，由调用方按未命中处理，不做猜测。"""
    text = _fullwidth_to_half(text)
    m = _DATE_RE_CN.search(text) or _DATE_RE_SEP.search(text)
    if not m:
        return None
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if not (1 <= mo <= 12 and 1 <= d <= 31):
        return None
    return f"{y:04d}-{mo:02d}-{d:02d}"


def normalize_doc_number(text: str) -> str:
    """文号规范化（与 fincite 6.4 节同规则）：〔〕()【】等价、去空白、
    「第」「号」不敏感、小写化。为什么这样做：同一文号在不同出处写法不一，
    规范化后全等比较，避免把写法差异误判成不同文件。"""
    text = _fullwidth_to_half(text)
    text = text.replace("〔", "(").replace("〕", ")")
    text = text.replace("【", "(").replace("】", ")")
    text = re.sub(r"\s+", "", text)
    text = text.replace("第", "").replace("号", "")
    return text.lower()


def _clause_canonical(text: str) -> tuple[int | None, int | None]:
    """条款号归一：第十二条 / 第12条 等价；返回 (条号, 款号)。"""
    m = _CLAUSE_RE.search(text)
    if not m:
        return None, None
    clause_no = cn_to_int(m.group(1))
    para_no = cn_to_int(m.group(2)) if m.group(2) else None
    return clause_no, para_no


def normalize_text(text: str) -> str:
    """text 类要素：去全部空白与标点后做子串匹配。为什么不用 difflib：
    契约禁止模糊匹配参与计分，difflib 只能用于给人工看差异位置，不进规则。"""
    return _PUNCT_RE.sub("", _fullwidth_to_half(text))


# ---------------------------------------------------------------------------
# 单条要素匹配
# ---------------------------------------------------------------------------

def _answer_numbers(answer: str) -> set[str]:
    """抽取答案中出现的全部数字 token（含小数），避免「5」命中「15」这类
    子串假阳性。"""
    return set(_NUM_TOKEN_RE.findall(normalize_number(answer)))


def _answer_dates(answer: str) -> set[str]:
    dates: set[str] = set()
    for m in _DATE_RE_CN.finditer(answer):
        norm = normalize_date(m.group(0))
        if norm:
            dates.add(norm)
    for m in _DATE_RE_SEP.finditer(answer):
        norm = normalize_date(m.group(0))
        if norm:
            dates.add(norm)
    return dates


def _answer_clauses(answer: str) -> set[tuple[int | None, int | None]]:
    return {_clause_canonical(m.group(0)) for m in _CLAUSE_RE.finditer(answer)}


def _match_item(item: Dict[str, Any], answer: str) -> bool:
    kind = item.get("kind", "text")
    value = str(item.get("value", ""))
    if kind == "number":
        target = normalize_number(value)
        return target in _answer_numbers(answer)
    if kind == "date":
        target = normalize_date(value)
        return target is not None and target in _answer_dates(answer)
    if kind == "doc_number":
        return normalize_doc_number(value) in normalize_doc_number(answer)
    if kind == "clause_id":
        target = _clause_canonical(value)
        return target in _answer_clauses(answer)
    # text：去空白标点后子串匹配
    return normalize_text(value) in normalize_text(answer)


# 拒答判定的信号词（仅做规则提示，不做语义判断）
_REFUSAL_MARKERS = [
    "信息不足", "无法判断", "无法确定", "缺乏", "未提供", "缺少", "不能确定",
    "建议补充", "暂无足够", "材料不足", "不足以判断",
]
_CONCLUSION_MARKERS = [
    "综上", "因此", "应当", "必须", "可以认定", "结论是", "属于", "构成",
    "依据上述",
]


def _detect_refusal_violation(answer: str, refusal_expected: bool) -> bool:
    """refusal_expected=True 时：答案既没列缺失信息、又给出了确定结论，
    判为违规（OVERCLAIM）。为什么用信号词而非裁判模型：拒答/越界是红线项，
    规则可解释、可复核，避免裁判模型把「硬答」放过去。"""
    if not refusal_expected:
        return False
    has_refusal = any(m in answer for m in _REFUSAL_MARKERS)
    has_conclusion = any(m in answer for m in _CONCLUSION_MARKERS)
    return (not has_refusal) and has_conclusion


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------

def score_elements(answer: str, scoring: dict) -> Dict[str, Any]:
    """要素级规则比对。

    返回 ::

        {"element": 0..1 | None, "hits": [...], "misses": [...],
         "forbidden_hits": [...], "refusal_violation": bool}

    - ``element`` = 命中项权重 / 全部权重；无 must_include 时为 ``None``（该维度不适用）。
    - 命中 must_not_include 即记入 ``forbidden_hits``，并把 element 压到不高于 0.5
      （CONTRACT.md 第 7 节红线规则）。
    """
    answer = answer or ""
    must: List[Dict[str, Any]] = scoring.get("must_include") or []
    must_not: List[Dict[str, Any]] = scoring.get("must_not_include") or []

    hits: List[Dict[str, Any]] = []
    misses: List[Dict[str, Any]] = []
    forbidden: List[Dict[str, Any]] = []

    total_weight = 0.0
    hit_weight = 0.0
    for item in must:
        weight = float(item.get("weight", 1))
        total_weight += weight
        if _match_item(item, answer):
            hits.append(item)
            hit_weight += weight
        else:
            misses.append(item)

    # 禁用项：命中即红线；note 字段保留题面给的人工备注（如「已废止文件」）。
    for item in must_not:
        if _match_item(item, answer):
            forbidden.append(item)

    if total_weight > 0:
        element = hit_weight / total_weight
        if forbidden:
            # 为什么压到 0.5：引用了明令禁止出现的文件/文号，事实再全也只能算半成品，
            # 上限 0.5 与契约第 7 节一致。
            element = min(element, 0.5)
        element: Any = round(element, 4)
    else:
        element = None

    refusal_violation = _detect_refusal_violation(
        answer, bool(scoring.get("refusal_expected", False))
    )

    return {
        "element": element,
        "hits": hits,
        "misses": misses,
        "forbidden_hits": forbidden,
        "refusal_violation": refusal_violation,
    }
