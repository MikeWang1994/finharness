# -*- coding: utf-8 -*-
"""表述级双裁判（OpenAI 兼容）。

口径见 CONTRACT.md 第 7 节：两个不同来源的裁判模型各自打 0 / 0.5 / 1，
取中位数；裁判原始输出留痕。无 key、调用失败、解析失败都按「该裁判缺席」处理，
绝不默认判对，也绝不记 0 顶替。
"""
from __future__ import annotations

import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional

# 裁判提示词必须包含的硬约束（契约第 3 节铁律 3 / 第 7 节）：
# 改写、同义替换、概括过的引文一律不给分；只按字面与事实一致性打分。
REQUIRED_RULE_LINE = "改写、同义替换、概括过的引文一律不给分；只按字面与事实一致性打分"

_JUDGE_PROMPT = """你是金融评测的表述级裁判。只判断模型答案的结论是否与参考答案在字面与事实上一致。

打分只允许三档：
- 1：结论一致，依据与参考答案相符；
- 0.5：部分一致，存在遗漏或偏差；
- 0：结论不一致、错误或依据不成立。

{rule_line}
不得因为语义等价而放行改写；引文必须逐字，概括、转述、换述都不算命中。
参考答案：{expected}
模型答案：{answer}

只输出一个数字（0 / 0.5 / 1），不要输出解释。"""

_SCORE_RE = re.compile(r"0\.5|1|0")


class JudgeError(Exception):
    """裁判调用或解析失败；上层按「裁判缺席」处理。"""


class JudgePacer:
    """裁判请求节流器（与 runner._Pacer 同口径）。

    免费档常见「1 次 / 45 秒 / 网络」这类配额，裁判调用同样受限；不限速时
    128 条记录会成片 402、被记成「裁判缺席」，看似判分失败。``interval<=0``
    时完全不介入。
    """

    def __init__(self, interval: float = 0.0) -> None:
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


class JudgeClient:
    """OpenAI 兼容裁判客户端。

    ``transport`` 可注入：签名 ``transport(payload: dict) -> dict``，返回
    ``{"content": str}``，便于测试打桩，不发真实网络请求。
    未注入 transport 时走 requests；缺 api_key 直接报 ``missing_api_key``，
    不发起请求。
    """

    def __init__(
        self,
        model: str,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        transport: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None,
        timeout_sec: int = 60,
        pacer: Optional["JudgePacer"] = None,
    ) -> None:
        self.model = model
        self.base_url = base_url
        self.api_key = api_key
        self._transport = transport
        self.timeout_sec = timeout_sec
        self.pacer = pacer

    def build_prompt(self, answer: str, expected_conclusion: str) -> str:
        return _JUDGE_PROMPT.format(
            rule_line=REQUIRED_RULE_LINE,
            expected=expected_conclusion or "（无参考答案）",
            answer=answer or "（空答案）",
        )

    def judge(self, answer: str, expected_conclusion: str) -> Dict[str, Any]:
        """返回 ``{"model", "raw", "score"}``；失败抛 :class:`JudgeError`。"""
        if not self.api_key:
            # 无 key 属于环境缺失，按缺席处理，不记 0 分、不伪造裁判意见。
            raise JudgeError("missing_api_key")
        if self.pacer is not None:
            self.pacer.wait()
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": "你是严格的评测裁判。"},
                {"role": "user", "content": self.build_prompt(answer, expected_conclusion)},
            ],
            "temperature": 0.0,
        }
        if self._transport is not None:
            resp = self._transport(payload)
        else:
            resp = self._http_post(payload)
        raw = str(resp.get("content", "") or "").strip()
        score = _parse_score(raw)
        if score is None:
            raise JudgeError("parse_error")
        return {"model": self.model, "raw": raw, "score": score}

    def _http_post(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        import requests  # 延迟导入：测试打桩路径不依赖网络库

        if not self.base_url:
            raise JudgeError("missing_base_url")
        url = self.base_url.rstrip("/") + "/chat/completions"
        headers = {"Authorization": f"Bearer {self.api_key}"}
        try:
            r = requests.post(url, json=payload, headers=headers, timeout=self.timeout_sec)
            r.raise_for_status()
            data = r.json()
            content = data["choices"][0]["message"]["content"]
            return {"content": content}
        except JudgeError:
            raise
        except Exception as exc:  # noqa: BLE001 - 任何网络异常都按缺席处理
            raise JudgeError(str(exc)[:200]) from exc


def build_judge_models(entries: Optional[List[Any]], min_interval_sec: float = 0.0) -> List["JudgeClient"]:
    """把配置里的 ``judge.phrasing_models`` 转成裁判客户端列表。

    条目可以是字符串（只给模型名）或字典 ``{model, base_url_env, api_key_env}``。
    故意在缺 base_url/api_key 时也返回客户端：真正的缺席由 ``judge()`` 抛
    ``missing_api_key`` 表达，判分器据此记 null 并标 absent，而不是让整批无法判分。

    ``min_interval_sec`` 由所有裁判共享同一个 ``JudgePacer``：免费档按网络限流时，
    多个裁判也要排进同一条队，否则并发仍然会撞配额。
    """
    import os

    pacer = JudgePacer(min_interval_sec) if min_interval_sec else None
    out: List["JudgeClient"] = []
    for entry in entries or []:
        if isinstance(entry, str):
            out.append(JudgeClient(model=entry, pacer=pacer))
            continue
        if not isinstance(entry, dict):
            continue
        model = str(entry.get("model") or entry.get("id") or "")
        base_url = entry.get("base_url") or os.environ.get(str(entry.get("base_url_env") or ""), "")
        api_key = entry.get("api_key") or os.environ.get(str(entry.get("api_key_env") or ""), "")
        out.append(
            JudgeClient(
                model=model,
                base_url=base_url or None,
                api_key=api_key or None,
                timeout_sec=int(entry.get("timeout_sec", 60)),
                pacer=pacer,
            )
        )
    return out


def _parse_score(raw: str) -> Optional[float]:
    """从裁判原始输出里解析 0 / 0.5 / 1；解析不出返回 None（该裁判缺席）。"""
    if not raw:
        return None
    m = _SCORE_RE.search(raw)
    if not m:
        return None
    return float(m.group(0))


def score_phrasing(
    answer: str,
    expected_conclusion: str,
    judge_models: Optional[List[JudgeClient]] = None,
) -> Dict[str, Any]:
    """表述级双裁判汇总。

    返回 ::

        {"phrasing": 0|0.5|1|None, "judges": [...], "single_judge": bool,
         "disagreement": bool, "absent": bool}

    中位数规则：两裁判同值取该值；不同值取较低值并记 ``disagreement=True``；
    只剩一个取其值并记 ``single_judge=True``；都失败 → ``None`` 且 ``absent=True``。
    """
    judges: List[Dict[str, Any]] = []
    if not judge_models:
        # 未配置裁判模型：表述级无法判定，记 null，不得默认判对。
        return {
            "phrasing": None,
            "judges": [],
            "single_judge": False,
            "disagreement": False,
            "absent": True,
        }

    for client in judge_models:
        model = getattr(client, "model", "?")
        try:
            judges.append(client.judge(answer, expected_conclusion))
        except Exception as exc:  # noqa: BLE001 - 单裁判失败不拖垮另一裁判
            judges.append({"model": model, "raw": "", "score": None, "error": str(exc)[:200]})

    scored = [j for j in judges if j.get("score") is not None]
    absent = len(scored) == 0
    single_judge = len(scored) == 1

    if absent:
        phrasing: Optional[float] = None
        disagreement = False
    elif single_judge:
        phrasing = scored[0]["score"]
        disagreement = False
    else:
        vals = [j["score"] for j in scored[:2]]
        if vals[0] == vals[1]:
            phrasing = vals[0]
            disagreement = False
        else:
            # 两裁判不一致：取较低值（从严），并留痕 disagreement 供人工复核。
            phrasing = min(vals)
            disagreement = True

    return {
        "phrasing": phrasing,
        "judges": judges,
        "single_judge": single_judge,
        "disagreement": disagreement,
        "absent": absent,
    }
