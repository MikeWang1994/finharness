# harness-core 阻塞项与未决事项（仅本人负责部分）

## 已完成

配置/IO/模型接入/提示词/执行器/汇总/报告数据/CLI/容器化/文档/测试均已落地，七条自检通过（见汇报）。

## 阻塞与风险

1. **判分模块为并行方交付，本侧仅延迟导入对接。**
   - `score` / `selftest-judge` 均延迟导入 `finharness.judge` / `finharness.tools.selftest_judge`；导入失败打印 `judge module not available` 并退出码 2。
   - 已用现有 `calibration/calibration.yaml` 套件实测：10/10 一致，退出码 0。
   - 注意：并行方的 `judge_element.py` / `judge.py` 使用 `X | None` 形式的 3.10+ 注解；若严格在 Python 3.9 解释器上导入判分模块会报语法/类型错误。核心链路（init/validate/run/report/doctor）不导入判分模块，3.9 可运行；`requires-python>=3.9` 与判分模块语法的兼容性需并行方确认。

2. **题库 `datasets/questions.yaml` 待题库 owner 交付。**
   - `examples/run.demo.yaml` 当前指向合成夹具 `../tests/fixtures/questions.mini.yaml`（3 题，标注 synthetic），仅用于离线验证链路；正式跑测前需切回 `datasets/questions.yaml`。

3. **`matrix.csv` 列口径与契约第 9 节的偏差。**
   - 契约只写「逐模型逐题型得分矩阵」；本实现矩阵键为 `model_id × group × question_type`，多出 `group` 一列。schema 已记录在 `docs/report_data.md`；若 `report/charts/make_charts.py` 要求严格二维矩阵，需再对齐列口径。

4. **fincite 桥未注入。**
   - 本机 `fincite` 不在 PATH，`doctor` 已提示；无桥时 `ref/version` 记 null，不记 0。真实引文校验依赖并行方的 `fincite_bridge` 与外部 `fincite` 仓库。

5. **Dockerfile 未在本机实测。**
   - 环境内未确认 docker 可用性；Dockerfile 按契约 `python:3.12-slim`、`pip install .`、`ENTRYPOINT ["finharness"]` 编写，`docker run --rm -v $PWD:/w finharness --help` 为目标用法。

6. **selftest runner 路径。**
   - 最终位置为 `finharness/tools/selftest_judge.py`（并行方调整过目录），CLI 从该包延迟导入；`tools/` 顶层目录已不存在。

## 与契约的口径差异（均已落文档）

- `adversarial` 组采用契约第 4 节两种可选实现之一：变体题面 + **无材料**（另一种为与 full_text 同材料）。
- `summary.csv` 的 `called_from / called_to` 取该组 `called_at` 的最小/最大值。
- `score` 退出码 1 的条件：任一记录 `judgement.redline == true`（待人工终判）；无红线则 0。
- 散点表 `scatter_size_vs_score.csv` 的尺寸口径为 `response_chars = len(raw_response)`；`results.jsonl` 不存提示词正文，故未用提示词长度。
