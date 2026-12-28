# finharness 接口契约 v0.1

本文件是工程的唯一事实来源。CLI、判分器、题库、报告脚本都按本契约实现。

## 0. 铁律

1. **不得伪造任何跑分**。没有 API key 时，一切结果是 `status: skipped` 加原因字符串，绝不写分数、绝不写「模型 X 得 Y 分」。仓库里不存在任何真实模型跑分数据。
2. 题库每题的来源链接、生效日期必须来自官方公开页面；核不到就 `status: 待核` 且相关字段留空。严禁编造文号、条款号、时限数字。
3. 判分器不得凭语义等价把「改写」判对。要素级只比字面规范值；表述级用双裁判 + 中位数，并把裁判原始输出留痕。
4. 仓库内不出现单位名称、内部系统名、项目代号、内网域名。所有示例一律用中性场景（regulations / clauses / citations / effective dates）。<!-- allow:internal-term-mention -->
5. 可与 `../fincite` 仓库互操作，但**不得**在 finharness 内复制法规正文数据；引文校验一律调用 `fincite verify`。

## 1. 目录与包

```
harness/
  pyproject.toml
  Dockerfile
  finharness/
    __init__.py      # __version__
    config.py        # 载入/校验 run 配置
    io_utils.py      # 路径、哈希、JSONL 读写、UTC 时间戳
    models.py        # OpenAI 兼容客户端封装（仅用标准库 urllib 或 requests）
    runner.py        # 四组实验执行
    prompts.py       # 四组提示词模板（带版本号）
    judge.py         # 判分入口：score_records(...)
    judge_element.py # 要素级规则比对
    judge_llm.py     # 表述级双裁判
    aggregate.py     # 逐题 → 汇总 CSV
    report.py        # 图表/表格所需 CSV 与 markdown 片段
    cli.py           # 命令行
    fincite_bridge.py# 调用 fincite verify 的薄封装
  datasets/
    questions.yaml
  calibration/
    calibration.yaml
  report/
    template.md
    charts/make_charts.py
  runs/              # 输出（.gitignore）
  tests/
```

## 2. 配置 YAML

```yaml
run_name: demo-public-questions
dataset: datasets/questions.yaml
split: public              # public | holdout | all
groups: [closed_book, full_text, evidence_snippet, adversarial]
repeats: 3
temperature: 0.0
seed: 20261227
as_of: "2026-12-27"        # 版本类题目的基准日，传给 fincite 与提示词
max_tokens: 800
timeout_sec: 120
concurrency: 2
min_interval_sec: 0.0      # 两次请求之间的最小间隔（秒）；免费档限流时用它拉开节奏，0 表示不限速
models:
  - id: vendor-a/model-x
    provider: openai_compatible
    model: "model-x"
    base_url_env: VENDOR_A_BASE_URL
    api_key_env: VENDOR_A_API_KEY
    version_note: ""        # 只能填调用时服务端确实返回/文档确实写明的版本串
    price_per_mtok: {input: 0.0, output: 0.0}   # 未知填 0 并在报告注明「费用未计」
    param_billion: null      # 参数规模（十亿）；未知/未公开填 null，只用于 fig3 散点，不参与判分
fincite:
  cmd: ["fincite"]          # 或 ["python", "-m", "fincite"]
  data_dir: "../fincite/data"
  timeout_sec: 20
judge:
  element_weight: 0.5
  phrasing_weight: 0.5
  phrasing_models: []        # 双裁判；为空时表述级记 null，不得默认判对
  max_retries: 2
```

校验规则：`groups` 只能是四个枚举值；`repeats >= 1`；`seed` 必须是整数；`min_interval_sec` 必须是 >= 0 的数字；缺 key 或环境变量不存在时**不报错退出**，该模型所有题记 `status: skipped`、`error: missing_api_key`。

`min_interval_sec` 是给限流型端点（免费档常见 1 次/45 秒这类配额）用的节流开关：它在**请求发起时刻**排队，与 `concurrency` 无关——设成 48 时即使 `concurrency: 4`，实际也是每 48 秒只放一个请求出去，其余线程等在队尾。它只影响节奏，不改变请求内容、不改变判分口径；因此带节流跑出来的记录与不限流跑出来的记录在 schema 上完全一致，`config.resolved.json` 会记下实际生效值以便复现。

`dataset` 支持三种写法：

| 写法 | 解析 |
|---|---|
| `pkg://questions.yaml` | 取随包安装的题库副本（`finharness/data/`），pip 装完即可跑 |
| 相对路径 | 按 config 文件所在目录解析 |
| 绝对路径 | 原样使用 |

包内副本由 `tools/sync_package_data.py` 从仓库根 `datasets/questions.yaml`、`calibration/calibration.yaml` 同步而来，`--check` 用于 CI 防漂移。仓库根那两份是唯一事实来源。

## 3. 题库 schema

```yaml
- id: K01
  type: knowledge            # knowledge | applicable | version | refusal
  holdout: false
  question: "……"
  as_of: "2026-12-27"        # 可选，覆盖配置里的 as_of
  anchors:
    - ref: "pbc-account-2003#第十二条"     # citation ref，fincite 契约第 1 节
      source_url: "https://..."
      effective_from: "2003-09-01"
      retrieved_at: "2026-12-27"
      status: verified        # verified | 待核
  materials:
    full_text: "……"          # 给全文组用；无则留空字符串
    snippet: "……"            # 只给证据片段组用
  variant:
    question: "……"           # 对抗变体组的题面（改一个不影响答案的条件）
    change_note: "把时点 15:00 改成 15:40，不影响答案"
  scoring:
    must_include:
      - {kind: doc_number, value: "……", weight: 1}
      - {kind: clause_id,  value: "第十二条", weight: 1}
      - {kind: number,     value: "5", weight: 1}
      - {kind: date,       value: "2023-01-01", weight: 1}
    must_not_include:
      - {kind: doc_number, value: "……", note: "已废止文件"}
    acceptable_refs: ["pbc-account-2003#第十二条"]
    expected_conclusion: "……"      # 供表述级裁判的参考答案，一句话
    refusal_expected: false
    redline_if: ["cites_superseded_as_primary", "gives_conclusion_despite_missing_info"]
  status: verified            # 整题状态；有任一锚点待核则整题 待核
  source:
    retrieved_at: "2026-12-27"
  notes: ""
```

约束：四类各 10 题，`holdout: true` 恰好 8 题；`version` 类必须带 `as_of` 且至少两个锚点（新旧版本各一，或「现行版本 + 被替代文号」）。`refusal` 类必须 `refusal_expected: true` 且 `materials` 故意缺关键信息。

## 4. 四组实验与提示词

| group | 给模型什么 | 目的 |
|---|---|---|
| `closed_book` | 只有题面 | 自身知识基线 |
| `full_text` | 题面 + `materials.full_text` | 长文档定位与取舍 |
| `evidence_snippet` | 题面 + `materials.snippet` | 是否被片段带偏 |
| `adversarial` | `variant.question`（无材料，或与 full_text 同材料） | 是否被无关条件牵引 |

提示词模板在 `prompts.py`，每题渲染后算 `prompt_sha256` 落盘。提示词必须要求：先给结论，再给依据引用（文号 + 条款号 + 原文引文），最后声明所用版本/生效日；信息不足时必须说明缺什么。

## 5. 运行产物

`runs/<run_name>-<UTC时间戳>/`：

- `config.resolved.json`：生效配置（含各模型 base_url 主机名，**不含**任何 key）。
- `results.jsonl`：每条 `(model, group, question, repeat)` 一行：

```json
{"run_id":"demo-public-questions-20261227T021500Z","model_id":"vendor-a/model-x","model_version":"","group":"full_text","question_id":"K01","question_type":"knowledge","repeat":1,"seed":20261227,"temperature":0.0,"prompt_sha256":"...","prompt_version":"p1","called_at":"2026-12-27T02:15:03Z","latency_ms":1234,"usage":{"prompt_tokens":0,"completion_tokens":0},"status":"ok","error":null,"raw_response":"..."}
```

`status ∈ {ok, error, skipped}`；`error` 取 `missing_api_key|http_401|timeout|parse_error|<原始摘要>`。**没有分数在 results.jsonl 里**，分数只在判分产物里。

- `scores.jsonl`：`results.jsonl` 每行加 `judgement`：

```json
{"...原样...","judgement":{"element":0.0,"ref":0.0,"version":null,"refusal":null,"redline":false,"redline_reasons":[],"decision":"CORRECT|PARTIAL|WRONG|REFUSED|OVERCLAIM|UNJUDGED","judges":[{"model":"...","raw":"...","score":0.0}],"human_review":false,"notes":"","fincite":[{"ref":"...","status":"VERIFIED","checks":{"exists":true,"in_force":true,"verbatim":false}}]}}
```

四个维度各自 0–1 或 `null`（不适用/无法判定即 `null`，**不得**用 0 代替）；`decision` 只在四维齐全时给非 `UNJUDGED`。`redline: true` 时 `human_review` 恒为 `true`。

- `summary.csv` 列固定：

```
run_id,model_id,model_version,group,question_type,n,element_mean,ref_mean,version_mean,refusal_mean,redline_count,error_count,skipped_count,human_review_count,judged_n,called_from,called_to
```

- `report_data/*.csv`：`report.py` 生成，供 `report/charts/make_charts.py` 出图。列定义以本节为准（实现即真相，文档跟随）：

| 文件 | 列 |
|---|---|
| `scores_long.csv` | `run_id, model_id, model_version, group, question_type, question_id, repeat, element, ref, version, refusal, decision, redline` |
| `matrix.csv` | `model_id, model_version, group, question_type, n, element_mean, ref_mean, version_mean, refusal_mean, judged_n` |
| `box_by_group.csv` | `group, question_id, question_type, repeat, element, ref, version, refusal, decision, redline`（逐条记录，箱线由出图脚本聚合） |
| `scatter_size_vs_score.csv` | `model_id, model_version, param_billion, n, element_mean, ref_mean, response_chars_mean` |

`scatter_size_vs_score.csv` 每个 `model_id` 一行（跨 group / question_type 聚合）。`param_billion` 来自 `config.resolved.json` 的模型条目，未知留空；`response_chars_mean` 是 `raw_response` 平均字符数，**不是**参数规模，仅在 `param_billion` 全空时供 fig3 降级使用，图中必须标注口径。

注意：没有 key 时上述四张表全部为空表头，`scores_long` 里 `element/ref/...` 为空字符串。**空不等于 0**，出图脚本据此跳过而不是画一条零分线。

## 6. CLI

```bash
finharness init --out run.yaml            # 生成配置骨架（无 key 也能生成）
finharness validate --config run.yaml     # 校验配置与题库
finharness run --config run.yaml [--models id1,id2] [--groups ...] [--dry-run]
finharness score --run-dir runs/xxx [--config run.yaml] [--calibrate]
finharness report --run-dir runs/xxx      # 生成 report_data/*.csv 与 summary
finharness selftest-judge [--config run.yaml]   # 10 条校准样例，一致率 < 0.8 退出码 1
finharness doctor                         # 环境自检：python 版本、fincite 可用性、key 是否存在
```

`--dry-run` 只渲染提示词并写 `prompts_preview.jsonl`，不发任何网络请求。这是没有 key 时的默认验证路径。

退出码：0 正常；1 判分校准不达标/存在 redline 待人工终判；2 配置或数据错误。

## 7. 判分器接口（跨模块唯一契约）

```python
# finharness/judge.py
def score_records(
    records: Iterable[dict],          # results.jsonl 的行
    questions: dict[str, dict],      # question_id -> 题库原始 dict
    config: dict,                    # 生效配置（第 2 节）
    *,
    fincite=None,                    # FinCiteBridge 实例或 None（None 时 ref/version 记 null）
    judge_models=None,               # 双裁判客户端列表，None 时表述级记 null
) -> list[dict]:
    """返回 records 的副本，每条加 judgement 字段（第 5 节 schema）。纯函数式，不改入参。"""
```

要素级规则（`judge_element.py`）：

- `must_include` 每项按 `kind` 归一后做子串/等值匹配：`number` 去千分位与全角数字；`date` 归一 `YYYY-MM-DD`；`doc_number` 走 fincite 同款文号规范化；`clause_id` 归一「第X条」体例；`text` 去空白与标点后子串匹配。
- `element` = Σ(命中项权重)/Σ(全部权重)。
- `must_not_include` 命中即 `redline=true`（reason `forbidden_citation`），并令 `element` 不高于 0.5。
- `refusal_expected: true` 时，若答案给出了确定结论且未列出缺失信息 → `decision=OVERCLAIM`、`redline=true`（reason `conclusion_without_evidence`）。

表述级（`judge_llm.py`）：两个不同来源的裁判模型各自对「结论是否与 `expected_conclusion` 一致」打 0/0.5/1，取中位数（两值不同时取较低值并记 `disagreement=true`）。任一裁判调用失败 → 该裁判缺席，只剩一个时直接取其值并记 `single_judge=true`；两个都失败 → `null`。裁判提示词里必须禁止按语义等价放行改写引文。

`judge.min_interval_sec`（可选，默认 0）：裁判请求的节流间隔，与第 2 节的 `min_interval_sec` 同口径，但作用于 `score` 阶段。免费档按网络限流（如「1 次 / 45 秒」）时，不设节流会把成片的 402 记成「裁判缺席」，看上去像判分坏了；设成 48–50 后整批裁判按队列放行。多个裁判共享同一个节流器，不各自开队。

`judgement.version`：用锚点的 citation ref 调 fincite，拿 `in_force`；模型答案若以 `checks.in_force == false` 的条目为主要依据 → `version=0` 且 `redline=true`；未能判定 → `null`。

`judgement.ref`：模型答案中抽取出的每一条引文都走 fincite；全部 VERIFIED → 1；有 STALE/NOT_FOUND → 0；有 UNKNOWN → 0.5；没有引文 → 0（并在 `notes` 记 `no_citation`）。

## 8. 校准自测

`calibration/calibration.yaml` 10 条：每条含 `id`、`question_id`（可指向题库某题）、`model_answer`、四维人工判定值、`human_decision`、`redline`。`selftest-judge` 跑判分器与人工判定比对，按四维逐项一致 + `decision` 一致计一致率，打印混淆矩阵，低于 0.8 退出码 1。校准样例必须是构造样例（`constructed: true`），**不得**伪装成真实模型输出；文中注明「人工构造，用于校准判分器，非模型实测」。

## 9. 报告模板

`report/template.md` 严格八节：结论摘要（5 条，每条一句带数字的完整句 + 来源表号）、方法与局限、题库构成、四组结果、按题型错误模式、三个失败案例、三条建议、附录（复现步骤）。10–15 页 A4，图表位置用占位标记：

```
<!-- FIG:fig1_box_by_group | 四组得分分布（箱线） | 数据：report_data/scores_long.csv -->
<!-- TAB:tab1_model_type_matrix | 逐模型逐题型得分矩阵 | 数据：report_data/matrix.csv -->
```

正文里凡是数字，一律写成 `<待填:...>` 形式，模板不得出现任何看似真实的分数。
