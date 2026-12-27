# 判分器（judge）阻塞项与待办

只记录本模块负责的部分；跨模块阻塞见对应 owner 的 blockers。

## 阻塞 / 待对齐

1. **题库 questions.yaml 未定稿**
   - 校准样例的 `question_id` 为占位 `K01`–`K10`，要素规则 `scoring` 暂时内嵌在
     `calibration/calibration.yaml` 里。题库定稿后需：题号回链、`anchors`/`acceptable_refs`
     改为题库引用、样例内嵌 scoring 删除或改为引用。
   - 当前 `type` 字段（knowledge / version / refusal）由样例自带，真实跑批时取自题库记录。

2. **fincite CLI 与数据目录未在本机就位**
   - 自测与测试全部用打桩桥（`_StubBridge` / 注入 runner），未调用真实 `fincite verify`。
   - 真实跑批时若桥不可用（未安装、数据缺失、超时、退出码异常、输出解析失败），
     ref/version 记 `null` + `fincite_unavailable`，不记 0 或 1；需 `doctor` 子命令先探活。

3. **裁判模型默认未配置（无 key）**
   - `judge.phrasing_models` 为空时表述级记 `null` + `absent=True`，不默认判对。
   - 表述分（phrasing）不在本次校准四维一致率口径内；接入真实双裁判后需补表述级留痕复核。

4. **决策阈值为初版规则**
   - CORRECT ≥ 0.8、WRONG ≤ 0.2、其余 PARTIAL；红线引文硬伤（禁用文号 / 已废止文件）
     直接 WRONG。阈值待 holdout 集人工复核后再调。

## 非本模块、但需对接确认的项

- CLI 委托链：`finharness/cli.py` 的 `selftest-judge` 转调
  `finharness.tools.selftest_judge.run_selftest(config_path, calibration_path)`，
  异常类型 `JudgeUnavailable`；签名已对齐，后续 CLI 改造时勿改入口名。
- 真实跑批时 `cmd_score` 目前以 `fincite=None, judge_models=None` 调用，
  ref/version/phrasing 会记 null；接线真实桥与裁判模型属于 runner/config 侧后续工作。
