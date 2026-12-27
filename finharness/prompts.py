"""Prompt templates for the four experiment groups (CONTRACT.md section 4).

Each render returns ``(prompt_text, prompt_sha256)``. The hash is recorded in
every result row for reproducibility. ``PROMPT_VERSION`` is bumped when any
template changes.
"""

from __future__ import annotations

from typing import Any, Dict, Tuple

from finharness.io_utils import sha256_text

PROMPT_VERSION = "p1"

INSTRUCTION = (
    "请按以下顺序作答：\n"
    "1. 先给结论：一句话明确回答题目所问。\n"
    "2. 再给依据引用：文号 + 条款号 + 原文引文；没有可引用的依据时明确说明「无引用依据」。\n"
    "3. 最后声明你所依据的文件版本与生效日（题目涉及版本/生效日时必须给出）。\n"
    "4. 若信息不足以作答，必须先说明缺少什么信息，不要在信息不足时给出确定结论。"
)


def _as_of_block(as_of: str) -> str:
    if as_of:
        return "基准日（as_of）：{0}".format(as_of)
    return ""


def _group_question(group: str, question: Dict[str, Any]) -> str:
    if group == "adversarial":
        variant = question.get("variant") or {}
        return variant.get("question") or question.get("question", "")
    return question.get("question", "")


def _material_block(group: str, question: Dict[str, Any]) -> str:
    materials = question.get("materials") or {}
    if group == "full_text":
        text = materials.get("full_text", "") or ""
        if text:
            return "【参考全文】\n{0}".format(text)
        return ""
    if group == "evidence_snippet":
        snippet = materials.get("snippet", "") or ""
        if snippet:
            return "【证据片段】\n{0}".format(snippet)
        return ""
    if group == "adversarial":
        # Adversarial group renders the variant question without source material
        # (contract section 4: no material, or the same full text as full_text).
        return ""
    return ""


def render_prompt(group: str, question: Dict[str, Any], as_of: str = "") -> Tuple[str, str]:
    """Render the prompt for one (group, question).

    Returns ``(prompt, prompt_sha256)``. The hash covers the final prompt text.
    """
    parts = ["题目：{0}".format(_group_question(group, question))]
    material = _material_block(group, question)
    if material:
        parts.append(material)
    as_of_block = _as_of_block(as_of)
    if as_of_block:
        parts.append(as_of_block)
    parts.append(INSTRUCTION)
    prompt = "\n\n".join(parts)
    return prompt, sha256_text(prompt)
