# report_data/*.csv schema

`finharness report` 在 `<run-dir>/report_data/` 下生成四张表，供 `report/charts/make_charts.py` 出图。
未判分（skipped / error / 无 judgement）的记录不进入任何带分数的表；维度取不到值时留空，**不用 0 顶替**。表内不出现任何伪造跑分。

## scores_long.csv

长表，每条已判分记录一行。

| 列 | 说明 |
|---|---|
| `run_id` | 运行目录名 |
| `model_id` | 模型配置 id |
| `model_version` | 服务端返回/配置写明的版本串，拿不到为空 |
| `group` | 实验组 |
| `question_type` | 题型 |
| `question_id` | 题号 |
| `repeat` | 重复序号 |
| `element` | 要素级 0–1 或空 |
| `ref` | 引文级 0–1 或空 |
| `version` | 时效级 0–1 或空 |
| `refusal` | 拒答级 0–1 或空 |
| `decision` | `CORRECT / PARTIAL / WRONG / REFUSED / OVERCLAIM / UNJUDGED` |
| `redline` | `true / false` |
| `human_review` | `true / false` |

## matrix.csv

模型 × 组 × 题型 的均值矩阵。

| 列 | 说明 |
|---|---|
| `model_id`, `model_version`, `group`, `question_type` | 分组键 |
| `element_mean`, `ref_mean`, `version_mean`, `refusal_mean` | 该组非空维度值的均值；无有效值留空 |
| `judged_n` | 已判分记录数 |

## box_by_group.csv

供箱线图使用的逐条记录。

| 列 | 说明 |
|---|---|
| `group`, `question_id`, `question_type`, `repeat` | 定位键 |
| `element`, `ref`, `version`, `refusal` | 四维值或空 |
| `decision`, `redline` | 判定结论与红线标记 |

## scatter_size_vs_score.csv

模型参数规模 vs 得分散点。**每个 `model_id` 一行**（跨 group / question_type 聚合）。

| 列 | 说明 |
|---|---|
| `model_id`, `model_version` | 定位键 |
| `param_billion` | 参数规模（十亿），取自 `config.resolved.json` 的模型条目；未知留空，**不得猜填** |
| `n` | 参与聚合的已判分记录数 |
| `element_mean` | 要素级均值；全为 null 时留空 |
| `ref_mean` | 引文级均值；全为 null 时留空 |
| `response_chars_mean` | `raw_response` 平均字符数；**不是**参数规模，仅当 `param_billion` 全空时供 fig3 降级使用，图内必须标注口径 |
