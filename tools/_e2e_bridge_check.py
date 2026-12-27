# -*- coding: utf-8 -*-
"""链路自检：用一条人工构造的「完美答案」验证 fincite 桥真的接上了。

这条检查不调任何模型，也不产生任何模型分数——它只回答一个问题：
**判分器里的 `ref` 维到底有没有真的去调 fincite？** 如果桥没接上，`ref` 会是 null；
接上了，这条记录的 `ref` 应为 1.0，`fincite` 明细里带官方原文链接。

用法（在任意空目录里跑，需要 `finharness` 与 `fincite` 都已安装）：

    python tools/_e2e_bridge_check.py

会就地生成 `e2e.yaml` 与 `runs/e2e-bridge/`，最后打印四维判定结果。
"""
import json
import subprocess
import sys
from pathlib import Path

import yaml

WORK = Path.cwd()
cfg = {
    "run_name": "e2e-bridge",
    "dataset": "pkg://questions.yaml",  # 用包内题库，不依赖仓库根
    "split": "all",
    "groups": ["closed_book"],
    "repeats": 1,
    "temperature": 0.0,
    "seed": 1,
    "as_of": "2026-12-27",
    "models": [
        {
            "id": "synthetic/handwritten",
            "provider": "openai_compatible",
            "model": "x",
            "base_url_env": "NOPE_BASE",
            "api_key_env": "NOPE_KEY",
            "version_note": "",
            "price_per_mtok": {"input": 0.0, "output": 0.0},
        }
    ],
    "fincite": {"cmd": ["fincite"], "timeout_sec": 30},
    "judge": {"element_weight": 0.5, "phrasing_weight": 0.5, "phrasing_models": [], "max_retries": 1},
}
(WORK / "e2e.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")

# K05 的参考答案：把 must_include 的三项都写进去，并引一条真实存在的条款。
answer = (
    "结论：客户身份资料在业务关系结束后、客户交易信息在交易结束后，应当至少保存十年。\n"
    "依据：《中华人民共和国反洗钱法》第三十四条，原文为「客户身份资料在业务关系结束后、"
    "客户交易信息在交易结束后，应当至少保存十年。」\n"
    "版本：该法自 2025-01-01 起施行，截至 2026-12-27 有效。\n"
    "客户身份资料 十年 第三十四条\n"
)

run_dir = WORK / "runs" / "e2e-bridge"
run_dir.mkdir(parents=True, exist_ok=True)
record = {
    "run_id": "e2e-bridge",
    "model_id": "synthetic/handwritten",
    "model_version": "",
    "group": "closed_book",
    "question_id": "K05",
    "question_type": "knowledge",
    "repeat": 1,
    "status": "ok",
    "error": "",
    "raw_response": answer,
    "prompt_sha256": "0" * 64,
    "prompt_version": "v1",
    "temperature": 0.0,
    "seed": 1,
    "called_at": "2026-12-27T00:00:00Z",
    "usage": {},
}
(run_dir / "results.jsonl").write_text(
    json.dumps(record, ensure_ascii=False) + "\n", encoding="utf-8"
)

rc = subprocess.call(
    ["finharness", "score", "--run-dir", str(run_dir), "--config", str(WORK / "e2e.yaml")]
)
print("score exit:", rc)

line = (run_dir / "scores.jsonl").read_text(encoding="utf-8").splitlines()[0]
j = json.loads(line)["judgement"]
print(json.dumps({k: j.get(k) for k in ("element", "ref", "version", "refusal", "decision", "redline")},
                 ensure_ascii=False))
print("fincite 明细:", json.dumps(j.get("fincite"), ensure_ascii=False)[:600])

sys.exit(0 if j.get("ref") == 1.0 else 1)
