# BLOCKERS

本文件记录 `finharness` v0.1.0 交付时**已知未解决**的问题与**故意保留**的限制。分片原始记录在 `docs/blockers/`，此处是合并后的正式版。

记录日期：2026-12-27。

---

## 一、v0.1 已有一次真实跑批（2026-12-28），但缺口必须照实说

2026-12-28 用**零成本免费匿名档**（`https://text.pollinations.ai`，无需注册、无需 key）真跑了一次：32 道公开题 × 4 组 = 128 次调用，`runs/free-tier-public-32-20261227/` 已随仓库发布，报告见 `report/v0.1-free-tier.md`。数字是真的，不是占位。

但下面五件事没做到，报告第 2.4 节与第 8.4 节已逐条写明：

| 缺口 | 具体状态 | 解除条件 |
|---|---|---|
| 样本量 | 128 次（计划 768 次）。免费档硬限制：**1 次 / 45 秒 / 网络、100 次/天/网络**，第 101 次起被 `http_402` 拦断 | 换正式免费 key（魔搭 / 智谱 GLM-Flash / OpenRouter），或隔天 `--resume` 接力 |
| 对抗组 | 缺 12 条（全部 `http_402`），组内 n=20 而其他组 n=32 | 配额恢复后 `run --resume` 自动补齐 |
| 表述级 phrasing | 128 次裁判调用未执行，`scores.jsonl` 里该维为 `null`（**不是 0**），判分器标 `phrasing_absent` | 裁判需换用不受同网络配额的来源 |
| 单模型 | 只测 1 个模型，无法回答"谁更强"；且模型由免费网关路由决定（实际为 `accounts/fireworks/models/nemotron-lightning-3p5-30b-a3b`），不是我们选的 | 至少再接入 1 个来源不同的模型 |
| 红线终判 | 21 条红线未做人工终判；其中 V02 已确认是**判分器假阳性**（模型正确说明旧办法废止，因引用了含旧文号的"同时废止"条款原文被 `must_not_include` 字面命中） | 逐条人工复核，并改判分规则区分"引用废止条款"与"以废止文件为依据" |

判分器本身仍是准的：`selftest-judge` 10/10；链路仍是通的：`run → score → report → make_charts.py` 全跑通，且这次产出的是真数据（116 条有效记录、四张表、三张 PNG）。

## 二、出图脚本

2026-12-27 已装 matplotlib 3.11.2（Python 3.12.5）并用**合成夹具**跑通了三条出图分支；夹具放在 `%TEMP%`，未入库、未进任何交付物，其中的数字不是任何模型的实测结果。

| 项 | 状态 |
|---|---|
| matplotlib | 已装（3.11.2）。缺 matplotlib 时仍自动降级只出 CSV/MD、退出码 0——这条降级路径保持不变。 |
| 中文字形 | 脚本启动时按候选列表探测 CJK 字体（Microsoft YaHei / SimHei / Noto Sans CJK SC 等），本机命中 Microsoft YaHei，标题中文正常；找不到字体时告警而不静默出方框图。 |
| fig1（分组箱线） | 合成夹具下已渲染 PNG；`box_by_group.csv` 是逐条记录而非五数概括，脚本在缺 `q1/median` 时从 `scores_long.csv` 回算，该分支同批验证通过。 |
| fig2（模型×题型矩阵） | 合成夹具下已渲染 PNG，含 `n` 列。 |
| fig3（规模 vs 得分） | **数据源已补**：契约第 5 节新增 `scatter_size_vs_score.csv` 的 `param_billion` 与 `response_chars_mean` 两列，一模型一行；`param_billion` 取自配置的模型条目（新增字段，未知填 null）。两条分支都渲染过：有规模时画"参数规模 vs 得分"，全空时退化为"响应长度 vs 得分"并在标题与脚注标注"非参数规模"。 |
| tab1（模型×题型表） | 已能出，空数据时只出表头。 |

剩余待办：真实跑测后复跑 `make_charts.py`，核对每张图与模板占位符一一对应——合成夹具只能证明管线通，证明不了图上的数是真分数。

## 三、判分器：四处与契约的刻意偏差（不是 bug，别改回去）

契约 `docs/CONTRACT.md` 是唯一事实来源。以下四处是实现时不得不选边的点，已在代码注释标注：

1. **`selftest_judge` 的实现位置** —— 实际在 `finharness/tools/selftest_judge.py`（CLI 真正导入的地方），顶层 `tools/` 只留兼容 shim。
2. **`version` 维只对 `type == version` 的题判分** —— 其他题型记 null。知识题、适用题不涉及版本判断，硬给一个分数是噪声。
3. **`ref` 维在四色之外追加一条** —— `verbatim = false` 时直接记 0，即使法规和条款都存在。引对了条但改了字，在合规场景里等于没引对。
4. **`decision` 阈值** —— ≥0.8 记 `CORRECT`，≤0.2 记 `WRONG`，其余 `PARTIAL`；命中红线（引文硬伤、编造文号、该拒答却强答）直接 `WRONG` 并转人工复核。这套阈值是初版规则，未经 holdout 集人工复核调优。

另有：`no_data_loaded` 是契约外新增的 reason（数据目录为空时判 `UNKNOWN` 而非 `NOT_FOUND`）；`bare_clauses` 是契约外新增的 summary 字段。

## 四、题库：区分度偏弱的 8 道题

40 题已定稿，65 个锚点全部 `VERIFIED`，答案均可由锚点条款原文推出，未使用两部待核法规，未编造任何文号 / 条款号 / 时限。但**区分度没有经过真实模型检验**（无 key），以下几道在人工审读时已看出偏弱：

| 题号 | 问题 |
|---|---|
| K01 / K07 / K08 | 答案过于直接，快照式记忆就能答对，拉不开差距 |
| A04 / A07 / A05 | 规则冲突强度弱，裁判放宽一点就能算对 |
| V08 | 旧版反洗钱法未入库，缺文号硬比对，只能靠"版本说明"判 |
| R02 / R08 | 只缺单一条件，拒答与强答的差距不够明显 |

解除条件：首次真实跑批后看每题的通过率分布，通过率 >0.95 或 <0.05 的题替换掉。这是题库迭代的正常动作，不是缺陷。

**V09 / V10 有特殊处理要求**：这两题的锚点在题面 `as_of`（2024-06-01 / 2023-06-01）当时**尚未生效**，`fincite` 对它们的判定是 `STALE / not_yet_in_force`。这是版本陷阱题的设计意图，不是锚点错误。跑批判分时按"基准日尚未施行"处理，不要把 STALE 当成 `ref` 维的失败。

## 五、未实跑项

| 项 | 状态 |
|---|---|
| `.github/workflows/ci.yml` | **已实跑**：2026-12-27 首次推送后，GitHub Actions 在 `24af74c` / `fdaa2dc` / `04a8271` 三次提交上全部 `success`（含 pytest 双版本、包内数据同步、判分校准门、wheel-only 冒烟、离线 smoke、黑名单）。 |
| `Dockerfile` | **已实跑**：本机无 docker，改为在 GitHub Actions 上真构建真运行（`docker build` → `--help` → `selftest-judge`），run `52120983334` 的 `docker` job 为 `success`。 |
| 打包与 wheel-only 安装 | 已验证（2026-12-27，Windows / Python 3.12.5）：`python -m build --wheel` → 干净 venv 只装 wheel + fincite wheel → `selftest-judge` 10/10、`init` → `validate` 载入 40 题、`run --dry-run` 渲染 384 prompts（1 模型 × 4 组 × 32 题 × 3 次）。 |
| Python 3.9 | 未实测。判分模块用了 3.10+ 的类型注解，故 `requires-python = ">=3.10"`，CI 矩阵为 3.10 / 3.12。不声称支持 3.9。 |
| `examples/demo_*.txt` 之类的示例输入 | 逐条与当前 22 部数据的匹配度未复核。`examples/run.questions.yaml` 指向的正式题库已逐锚点核验。 |

### 实测记录（2026-12-27）

| 命令 | 结果 |
|---|---|
| `pytest tests -q` | 56 passed |
| `finharness selftest-judge` | 四维 + decision 一致率 10/10 = 100%，exit 0；混淆矩阵 CORRECT 2 / PARTIAL 3 / WRONG 3 / OVERCLAIM 1 / REFUSED 1 |
| `finharness validate --config examples/run.questions.yaml` | `questions loaded: 40`，exit 0 |
| `finharness run --config examples/run.questions.yaml --dry-run` | 渲染 768 prompts（2 模型 × 4 组 × 32 题 × 3 次） |
| `finharness run`（无 key） | `ok=0 error=0 skipped=768`，打印"768 条跳过，原因 missing_api_key" |
| `finharness score` → `report` → `make_charts.py` | 768 条、0 红线、exit 0；summary.csv 17 列、report_data 四表、图表降级为 CSV/MD |
| `tools/_e2e_bridge_check.py`（干净 venv，仅装 wheel） | K05 手工答案：`element 1.0 / ref 1.0 / version null / refusal null / decision CORRECT`，`fincite` 明细 `VERIFIED` 并带官方 url —— 跨仓库桥真的通了 |

## 六、需要仓库所有者拍板的四件事

1. **发布账号与仓库名** —— 仓库地址已定为 `github.com/MikeWang1994/finharness`。PyPI / Hugging Face / awesome 清单 / MCP 目录仍未提交，需要对应账号的 token。
2. ~~是否安装 matplotlib 以出真实 PNG~~ —— 已装（3.11.2），三条出图分支已在合成夹具上验证；真实数据待首次跑测。
3. **`fincite` 不可用时 `ref/version` 保持 `null` 还是允许部分判分** —— 当前保持 null（契约口径）。若改成部分判分，`summary.csv` 的 `judged_n` 语义会变，需同步改契约。
4. **`data/` 是否搬进包内成为唯一位置** —— 当前保留仓库根 `data/` + 发布前复制（`tools/prepare_package_data.py`）。两种方案都能用，混着会出双份数据。

## 六之二、发布状态与推送方式（2026-12-27）

- 已发布：`https://github.com/MikeWang1994/finharness`（公开仓库，topics 已设，首版 release `v0.1.0`）。
- **推送方式不是 `git push`**：这台机器上 `github.com:443` 被重置（`git push` 直接 `Connection was reset`），而 `api.github.com` 可用。所以历史是用 GitHub REST Git Data API 逐 blob/tree/commit 推上去的。后果是**远端各提交的 sha 与本地不同**（内容、作者、提交信息一致，只是对象重算）。下次在有直连网络的机器上更新时，建议重新 `git clone` 一份作为工作副本，不要试图在本地这份上直接 `git push`。
- **2026-12-28 更正**：`github.com:443` 恢复了。当天 `git ls-remote` 与 `git push` 均成功（`git push` 直接推 `main`，远端补齐 `d1a8c4e..` 之后的提交）。所以日常更新按正常 `git push` 走，上面那条只作为"网络再次被重置时"的兜底方案。
- 仍未发布：PyPI、Hugging Face、awesome 清单、MCP 目录、Show HN——都需要另外的账号或 token。本机 `pypi.org` 可达但无凭据；`huggingface.co` 连接被重置（curl 000），即便有 token 也需换网络。
- **walk-around**：v0.1.0 的两个 wheel 已挂到各自 release 资产上，`pip install <asset url>` 可直接装；已用干净 venv 只装两个 wheel 验证：`fincite validate --deep` 0 错误、`finharness selftest-judge` 全一致、`init` + `validate` 载入 40 题。

## 七、接口衔接的已知细节
- `score` 从配置读 `fincite.cmd` 与 `fincite.data_dir` 构造桥，从 `judge.phrasing_models` 构造双裁判。缺 key 不报错，由 `judge()` 抛 `missing_api_key` 并记缺席 —— 表述分记 null，不默认判对。
- `fincite_bridge.py` 与 `fincite/extract.py` **刻意各写一份文号抽取逻辑、不跨仓库 import**，避免安装顺序耦合。改一处必须同时改另一处，`fincite/tests/test_extract_noise.py` 锁死了噪声前缀的 7 种形态。
- 题库顶层形态：`docs/CONTRACT.md` 规定是裸列表，`fincite` 侧的跨仓库测试已改为列表/字典双兼容。新增消费者请按裸列表写。
- `examples/run.demo.yaml` 指向 3 题合成夹具，**测试依赖它，勿改指向**。正式跑测用 `examples/run.questions.yaml`。
- 包内数据：`finharness/data/calibration.yaml` 与 `questions.yaml` 是从仓库根 `calibration/`、`datasets/` 同步的副本，由 `tools/sync_package_data.py` 维护，`--check` 在 CI 里防漂移。改仓库根那两份之后**必须重跑同步脚本**，否则 wheel 里还是旧数据而本地测试全绿 —— 这类"本地对、装出来错"的偏差只有 `--check` 抓得到。
- 配置里 `dataset: pkg://questions.yaml` 指向包内题库副本，`finharness init` 生成的骨架默认用它，pip 装完不克隆仓库也能跑。
