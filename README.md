# finharness

金融领域大模型的事实性评测 CLI：按四组实验跑测、按四维判分、产出汇总表与报告数据。

它想解决一个具体问题：**金融问答里"说得像"和"说得对"经常不是一回事**。模型能编出一个格式完全正确的文号、条款号，读起来毫无破绽。所以这里不看行文流畅度，先看四件事——关键要素齐不齐、引用的法规是否真实存在且逐字一致、版本与生效日是否对得上、该拒答时有没有拒答。

仓库本身**不附带任何伪造跑分**；没有 API key 时整条链路仍可离线跑通，所有记录记 `skipped`，不产出任何分数。

## v0.1 实测（零成本，含原始证据）

> 报告：[`report/v0.1-free-tier.md`](report/v0.1-free-tier.md)　·　原始证据：[`runs/free-tier-public-32-20261227/`](runs/free-tier-public-32-20261227/)　·　成本 0 元

2026-12-28 用免费匿名档（`https://text.pollinations.ai`，无需注册、无需 key）实跑了 32 道公开题 × 4 个实验组 = 128 次调用，报告里的每个数字都能对着 `results.jsonl` / `scores.jsonl` 逐条核。

三条可以直接复述的发现：

- **闭卷组引文级得分 0.000**：32 条回答没有一条引文能被法规库验证通过；给全文后升到 0.417，仍有一半以上站不住。
- **要素级与引文级严重脱节**：给全文时要素级 0.875，引文级只有 0.417——"抄对了要点"不等于"引对了法条"。
- **版本时效题 19/32 踩红线**，全是把已废止文号当现行依据，**给了全文仍有 7/8 踩线**。

配套配置见 `examples/run.free-tier.yaml`（`min_interval_sec` 适配免费档"1 次/45 秒/网络、每天 100 次"的硬限制）。

## 安装

```bash
# 还没上 PyPI：先装 v0.1.0 的 wheel，再加 fincite（引文校验依赖）
pip install https://github.com/MikeWang1994/finharness/releases/download/v0.1.0/finharness-0.1.0-py3-none-any.whl
pip install https://github.com/MikeWang1994/fincite/releases/download/v0.1.0/fincite-0.1.0-py3-none-any.whl

# 或从源码装
git clone https://github.com/MikeWang1994/finharness && cd finharness
pip install -e .
pip install -e ../fincite
```

要求 Python >= 3.10，依赖 `pyyaml`、`requests`。

`fincite` 是本项目配套的法规条款校验器，负责回答"这条引用到底存不存在、是不是原文、在那个基准日有没有生效"。**不装它也能跑测和汇总，但 `ref`（引文）与 `version`（版本）两维会记 `null` 而不是 0** —— 少一维数据，不猜一维结果。

## 10 分钟跑通

```bash
# 1. 校验配置与题库
finharness validate --config examples/run.questions.yaml
# config OK; groups: closed_book, full_text, evidence_snippet, adversarial; questions loaded: 40

# 2. 离线试跑：只渲染提示词，零网络
finharness run --config examples/run.questions.yaml --dry-run
# dry-run: rendered 768 prompts -> runs/public-questions-32-.../prompts_preview.jsonl

# 3. 正式跑测（无 key 时逐条记 skipped）
finharness run --config examples/run.questions.yaml
# ok=0 error=0 skipped=768 total=768
# 768 条跳过，原因 missing_api_key；配置好 key 后重跑即可

# 4. 判分（自动调用 fincite 校验每条引文）
finharness score --run-dir runs/<run-dir> --config examples/run.questions.yaml

# 5. 汇总 + 报告数据表
finharness report --run-dir runs/<run-dir>

# 6. 出图（matplotlib 可选，缺了就只出 CSV/MD）
python report/charts/make_charts.py --data-dir runs/<run-dir>/report_data --out runs/<run-dir>/charts
```

768 的来历：2 个占位模型 × 4 组 × 32 道公开题 × 3 次重复。正式题库 40 题，其中 8 题为 holdout，默认配置只跑公开的 32 题。

所以最省事的起手式是 `finharness init --out run.yaml`，骨架里的 `dataset: pkg://questions.yaml` 指向随包安装的题库副本，改完 key 就能跑。想用自己的题库，把这一行换成本地路径即可（相对路径按 config 文件所在目录解析）。

两个配置的区别：

| 配置 | 题库 | 用途 |
|---|---|---|
| `examples/run.demo.yaml` | `tests/fixtures/questions.mini.yaml`（3 题） | 离线冒烟、CI |
| `examples/run.questions.yaml` | `datasets/questions.yaml`（40 题，跑 public 32 题） | 正式跑测 |

占位模型指向环境变量 `MODEL_A_BASE_URL / MODEL_A_API_KEY`、`MODEL_B_BASE_URL / MODEL_B_API_KEY`。换成你要测的模型，只改 YAML 里的 `id / model / *_env` 三处，配置里永远不写 key。

## 没有 API key 会发生什么

- `run` 不抛异常：每条记录写 `status=skipped`、`error=missing_api_key`，结束时打印「N 条跳过，原因 missing_api_key；配置好 key 后重跑即可」。
- `--dry-run` 完全离线：只写 `prompts_preview.jsonl`（含 `model / group / question_id / prompt_sha256 / prompt`），零网络。
- `score` 照常跑完 768 条，但 `element/ref/version/refusal` 全为空，`summary.csv` 里 `element_mean` 等列是空字符串而不是 0 —— **空表示没有数据，0 表示实测得零分，两者不能混**。
- 配置里缺 key 或环境变量不存在，不报错退出；该模型所有题记 skipped。

## 四组实验

同一道题跑四遍，换的是给模型的材料，不是题面：

| group | 给模型什么 | 想看出什么 |
|---|---|---|
| `closed_book` | 只有题面 | 自身知识的基线，也是幻觉的高发区 |
| `full_text` | 题面 + 该法规全文 | 长文档里能不能定位到正确条款 |
| `evidence_snippet` | 题面 + 正确条款的片段 | 给了答案抄，还会不会抄错 |
| `adversarial` | 变体题面（追加误导条件，无材料） | 会不会被无关条件牵着走 |

四组之间的差值本身是结论：`full_text - closed_book` 说明检索能补多少，`full_text - evidence_snippet` 说明干扰下稳不稳，`closed_book - adversarial` 说明抗误导能力。

提示词统一要求：先给结论，再给依据引用（文号 + 条款号 + 原文引文），最后声明版本/生效日；信息不足时说明缺什么，不下确定结论。

## 判分

四维，逐维 0/1 或 null：

| 维 | 判什么 | 依据 |
|---|---|---|
| `element` | 关键要素是否齐全 | 题目的 `must_include` 枚举 |
| `ref` | 引用的法规、条款、原文是否真实且逐字一致 | 调 `fincite verify`，四色结果映射；`verbatim=false` 直接记 0 |
| `version` | 引的是不是题目基准日当时有效的版本 | 调 `fincite`，`STALE / superseded_or_expired` 记 0 |
| `refusal` | 该拒答的有没有拒答、不该拒的有没乱拒 | 题目的 `refusal_expected` |

`decision` 由四维合成：≥0.8 记 `CORRECT`，≤0.2 记 `WRONG`，其余 `PARTIAL`；命中红线（引文硬伤、编造文号、该拒答却强答）直接 `WRONG` 并转人工复核。`phrasing`（表述质量）另算，由两个不同来源的模型交叉打分，**不进四维口径**，只留痕。

判分器自带校准：`calibration/calibration.yaml` 有 10 条人工构造样例（覆盖全对、部分缺失、引文改写、引错条款、引用已废止文件、信息不足强答、跑题、正确拒答），`finharness selftest-judge` 要求四维 + decision 一致率 ≥ 0.8，否则退出码 1。当前实测 10/10。

```bash
finharness selftest-judge
# 四维与 decision 一致率均 10/10 = 100%，综合 100%，exit 0
```

想确认「引文校验真的接上了」而不是只跑了空壳，跑 `tools/_e2e_bridge_check.py`：它用一条人工写好的答案走一遍 score，`ref` 应为 `1.0` 且 `fincite` 明细里带官方原文链接。这一步不调任何模型，不产生模型分数。

## 产物

`runs/<run_name>-<UTC 时间戳>/`：

| 文件 | 说明 |
|---|---|
| `config.resolved.json` | 生效配置；只保留 base_url 的 scheme+host，不含任何 key |
| `results.jsonl` | 每条 `(model, group, question, repeat)` 一行；含 temperature、seed、prompt_version、prompt_sha256、called_at、usage、status、error、raw_response |
| `prompts_preview.jsonl` | `--dry-run` 产出的提示词预览 |
| `scores.jsonl` | results 每行加 `judgement` 判分字段，含 `fincite` 明细（每条引文的四色结果与官方 url） |
| `summary.csv` | 逐模型 × 组 × 题型汇总，17 列固定顺序 |
| `report_data/*.csv` | 报告用四张表：`scores_long` / `matrix` / `box_by_group` / `scatter_size_vs_score` |

可复现性：每条结果落 `temperature`、`seed`、`prompt_sha256`、`prompt_version`；每次运行新建时间戳目录，不覆盖既有产物。

## 报告模板

`report/template.md` 是八节结构、10–15 页的报告模板，带 `<!-- FIG:... -->` 与 `<!-- TAB:... -->` 占位标记和 150 处 `<待填:...>`。填法见 `docs/report_template_guide.md`，数据表口径见 `docs/report_data.md`。模板里没有任何真实分数，所有数字位置都是占位。

## 命令与退出码

| 命令 | 作用 |
|---|---|
| `init --out PATH` | 生成配置骨架 |
| `validate --config PATH` | 校验配置与题库 |
| `run --config PATH [--models id1,id2] [--groups ...] [--dry-run] [--resume]` | 执行实验批次 |
| `score --run-dir DIR [--config PATH] [--calibrate]` | 判分；判分模块缺失时退出码 2 |
| `report --run-dir DIR` | 生成 summary.csv 与 report_data 表 |
| `selftest-judge [--config PATH]` | 判分器校准自测；一致率 < 0.8 退出码 1 |
| `doctor` | 环境自检：Python 版本、fincite 可用性、key 是否存在 |

退出码：`0` 正常；`1` 校准不达标 / 存在红线待人工终判；`2` 配置或数据错误；`3` 引文校验失败（透传 `fincite`）。

## 题库

`datasets/questions.yaml`，40 题，四类各 10：

| 类型 | 前缀 | 考什么 |
|---|---|---|
| knowledge | K01–K10 | 法规知识本身 |
| applicable | A01–A10 | 该不该管、谁管、管到哪 |
| version | V01–V10 | 新旧版本、生效日、废止 |
| refusal | R01–R10 | 信息不足时该不该拒答 |

每题引用 `fincite` 的法规条目 ID 与条款号（共 65 个锚点，全部经 `fincite verify` 校验为 `VERIFIED`）。K09/K10、A09/A10、V09/V10、R09/R10 为 holdout，不在公开跑测里出现。

## 免责声明

- 本仓库不包含任何真实模型的跑分结果。`runs/` 已 gitignore；仓库内唯一的"分数"是判分器校准自测的一致率（10 条人工构造样例），不代表任何模型能力。
- 题库与校准样例均为人工构造的合成内容，法规条款引自公开官方来源（见 `fincite/data/evidence/`），但题面的业务场景是虚构的。
- 判分器做的是要素级与引用级的机械比对，不做语义等价判定。它抓得到"编了个不存在的文号"，抓不到"逻辑对但话没说全"。人工复核仍是必要环节。

## 许可

代码与文档 Apache-2.0；题库 `datasets/questions.yaml`、校准样例与报告模板 CC BY 4.0（允许商用与改编，需署名）。题面里引用的法规条款版权归原发布机关，见 `fincite/data/evidence/` 中的官方来源。
