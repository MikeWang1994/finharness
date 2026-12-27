# 阻塞项：报告模板与出图脚本（仅本任务范围）

记录时间：2026-12-27

## B1. 本机未安装 matplotlib，PNG 产物暂不可生成

- 现状：`D:\python\python.exe` 环境无 matplotlib（pandas 2.3.3 在，matplotlib 缺失）。
- 影响：`make_charts.py` 自动降级为只写 CSV/Markdown，链路可跑，但 fig1/fig2/fig3 的 PNG 未做过真实渲染验证。
- 处置：脚本已在 `requirements.txt` 声明 `matplotlib>=3.7` 为可选依赖；是否安装由作者决定。安装后需用真实数据复核三张图的排版与图注。

## B2. 无真实跑分数据，出图分支未端到端验证

- 现状：当前没有 API key，`results.jsonl` / `scores.jsonl` / `report_data/*.csv` 均不存在；自检仅用 3 行零分构造数据走通了降级链路。
- 未验证的分支：
  - fig1 在 `box_by_group.csv` 缺失时从 `scores_long.csv` 回算五数概括；
  - fig2 从 `matrix.csv` 跨模型聚合各均值列；
  - fig3 规模列部分为空时的剔除与标注；
  - 真实非零数值下四分位、均值、散点坐标的数值口径。
- 解除条件：首次跑通 `finharness run/score/report` 后，用真实 `report_data/` 复跑 `make_charts.py`，核对产物与模板占位符一一对应。

## B3. `report.py` 实际产出列与任务约定 schema 存在差异，待对齐

- 现状：本任务边界不含 `finharness/`。核对当前 `finharness/report.py`，其实际列与任务约定 schema 的差异如下：

| CSV | 任务约定 schema | 当前 report.py 实际列 |
|---|---|---|
| `scores_long.csv` | 长表 `dim,value` | 宽表 `element,ref,version,refusal,decision,redline,human_review` |
| `matrix.csv` | `model_id,question_type,n,element_mean,...` | `model_id,model_version,group,question_type,element_mean,...,judged_n` |
| `box_by_group.csv` | 五数概括 `n,min,q1,median,q3,max` | 原始判分记录（宽表逐题逐次） |
| `scatter_size_vs_score.csv` | `model_id,param_billion,element_mean,n` | `model_id,group,question_id,response_chars,element,ref,decision`（响应长度，非参数规模） |

- 已做的兼容：`make_charts.py` 同时接受长表与宽表；宽表逐题记录在 fig1 回算五数概括，fig2 按题型聚合，tab1 保留实际存在的列。
- 未解决：fig3 的 `param_billion`（模型参数规模）在当前 `report.py` 输出中不存在，脚本会跳过散点并在 stderr 告警；参数规模元数据需要由 run 配置或模型台账另行 join，或由 `report.py` 补充该列。
- 解除条件：与 `report.py` 负责人确认最终 schema（以任务约定为准还是以实际宽表为准），对齐后去掉脚本里的兼容分支。

## B4. 题库内容未在本任务范围，模板第 3、5、6 节待回填

- 现状：`datasets/questions.yaml` 不在本任务边界；模板中题型典型问法、holdout 题号、错误模式例证题号、失败案例原话摘录均为 `<待填:...>`。
- 解除条件：题库定稿后，按指南第 3 节去主体化要求回填；每条错误模式至少两个题号例证。

## B5. 停止线阈值为设计规则，待作者确认

- 现状：指南中三条停止线阈值（开卷组 12 个模型中 10 个以上 ≥90 分；合法差异误判 >50%；双人盲评一致率 <80%）为设计默认值，尚未与最终校准口径、参评模型数量对齐。
- 解除条件：作者确认阈值后，同步更新 `report_template_guide.md` 与模板方法节。
