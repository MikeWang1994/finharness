# report/ 目录说明

本目录存放《金融 AI 能力实测报告》的模板、出图脚本与产物约定。报告是项目的最终交付物：题库与跑分都是手段，可被复述、可被检验的结论才是交付物。

## 文件

| 文件 | 作用 |
|---|---|
| `template.md` | 正式报告模板，八节结构，定稿时在副本上填写，不直接改模板 |
| `charts/make_charts.py` | 读 `report_data/*.csv`，出图与表格产物（纯标准库 + 可选 matplotlib） |
| `charts/requirements.txt` | 可选依赖：matplotlib；不安装时脚本退化为 CSV/Markdown 输出 |

## 模板用法

1. 复制 `template.md` 为定稿文件（如 `runs/<run_name>/report.md`），在副本上填写。
2. 所有数字、模型标识、案例摘录替换为 `<待填:...>` 的实际值；模板本身不保留任何看似真实的分数。
3. 占位符规则：
   - 图片位：`<!-- FIG:<产物名> | <标题> | 数据：report_data/<csv>（列名） -->`
   - 表格位：`<!-- TAB:<产物名> | <标题> | 数据：report_data/<csv>（列名） -->`
   - 占位符与 `report_data` CSV 列名严格对应，别人拿到 CSV 即可重新出图。
4. 结论摘要五条必须按 `report_template_guide.md` 的写法规则检查；触发停止线时先回到题库/判分器，不得硬出报告。

## 出图命令

在 `harness/` 目录下执行：

```powershell
# 可选：装 matplotlib（不装也能跑，只出 CSV/Markdown）
D:\python\python.exe -m pip install -r report\charts\requirements.txt

# 生成图表与表格产物
D:\python\python.exe report\charts\make_charts.py --data-dir report_data --out report\charts\out
```

参数：

- `--data-dir`：`report_data` 目录，默认 `report_data`
- `--out`：产物输出目录，默认 `report/charts/out`

无数据目录或目录内无 CSV 时，脚本打印「report_data/ 不存在或为空，先跑 finharness run/score/report」并以退出码 0 正常结束，不算失败。

## 从 scores.jsonl 到 report_data 的链路

```
finharness run     → results.jsonl（原始作答记录，无分数）
finharness score   → scores.jsonl（作答记录 + judgement 判分）
finharness report  → summary.csv + report_data/*.csv
make_charts.py     → fig1/fig2/fig3 图片或 CSV、tab1 矩阵 CSV + Markdown
```

- `results.jsonl`、`scores.jsonl` 的 schema 见契约第 5 节。
- `finharness report` 子命令负责把判分结果汇总成 `report_data/` 四张 CSV：

| CSV | 列 | 对应产物 |
|---|---|---|
| `scores_long.csv` | `model_id,model_version,group,question_type,question_id,dim,value` | fig2（备用长表） |
| `matrix.csv` | `model_id,question_type,n,element_mean,ref_mean,version_mean,refusal_mean` | fig2、tab1 |
| `box_by_group.csv` | `group,dim,n,min,q1,median,q3,max` | fig1 |
| `scatter_size_vs_score.csv` | `model_id,model_version,param_billion,n,element_mean,ref_mean,response_chars_mean` | fig3 |

说明：脚本同时兼容宽表（`element/ref/version/refusal` 分列）写法；fig3 优先用真实 `param_billion` 画规模散点，该列全空时退化为 `response_chars_mean`（响应长度）并在图内标题与脚注标注口径——不是把响应长度当参数量。

## 产物清单

`make_charts.py` 输出（存在对应数据才生成）：

- `fig1_box_by_group.png` / `fig1_box_fivenum.csv`
- `fig2_bar_by_type.png` / `fig2_bar_by_type.csv`
- `fig3_scatter_size_vs_score.png` / `fig3_scatter_size_vs_score.csv`
- `tab1_model_type_matrix.csv` / `tab1_model_type_matrix.md`

每张图注自动带样本量 `n` 与数据日期。
