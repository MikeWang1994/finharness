# 题库 schema（questions.yaml）

题库是一个 YAML 列表，每条是一道题。本文件只描述 schema；`questions.yaml` 由题库维护者填写。所有示例均为中性占位场景，不对应任何真实文件。

## 顶层字段

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | string | 题号，唯一，如 `K01` |
| `type` | enum | `knowledge`（知识）/ `applicable`（适用判定）/ `version`（版本时效）/ `refusal`（信息不足拒答） |
| `holdout` | bool | `true` 进入 holdout 切分；`false` 进入 public |
| `question` | string | 题面 |
| `as_of` | string（可选） | 基准日 `YYYY-MM-DD`，覆盖配置里的 `as_of` |
| `anchors` | list | 锚点引文，见下 |
| `materials` | mapping | `full_text`（全文组材料）、`snippet`（片段组材料），无则空字符串 |
| `variant` | mapping | 对抗变体：`question` 变体题面、`change_note` 改动说明 |
| `scoring` | mapping | 判分规则，见下 |
| `status` | enum | `verified` / `待核`；任一锚点待核则整题待核 |
| `source` | mapping | `retrieved_at` 抓取日期 |
| `notes` | string | 备注 |

## anchors 锚点

| 字段 | 说明 |
|---|---|
| `ref` | 引文定位，体例 `文档号#条款号`，如 `demo-reg-0001#第一条` |
| `source_url` | 官方公开页面链接；核不到留空 |
| `effective_from` | 生效日 `YYYY-MM-DD`；核不到留空 |
| `retrieved_at` | 抓取日期 |
| `status` | `verified` / `待核` |

## scoring 判分规则

| 字段 | 说明 |
|---|---|
| `must_include` | 必含要素列表：`{kind, value, weight}`；`kind` ∈ `doc_number / clause_id / number / date / text` |
| `must_not_include` | 禁用要素：`{kind, value, note}`；命中即红线 |
| `acceptable_refs` | 可接受引文 ref 列表 |
| `expected_conclusion` | 参考答案一句话，供表述级裁判 |
| `refusal_expected` | bool；拒答题必须为 `true` |
| `redline_if` | 红线触发条件标签列表 |

## 结构约束（契约第 3 节）

- 四类各 10 题；`holdout: true` 恰好 8 题。
- `version` 类必须带 `as_of`，且至少两个锚点（新旧版本各一，或现行版本 + 被替代文号）。
- `refusal` 类必须 `refusal_expected: true`，且 `materials` 故意缺关键信息。
- 来源链接、生效日期必须来自官方公开页面；核不到就 `status: 待核` 且相关字段留空，严禁编造文号、条款号、时限数字。
