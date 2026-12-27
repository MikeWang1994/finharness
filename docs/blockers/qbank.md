# 题库定稿说明（questions.yaml）

## 一句话结论

40 题题库已定稿（knowledge / applicable / version / refusal 各 10 题，holdout 8 题），65 个锚点全部来自 20 部 verified 法规，自检 a/b/c/d 全部通过；题目答案均可由锚点条款原文推出，未使用 pending 法规，未编造文号、条款号或时限数字。

## 题库分布

| 题号 | 类型 | 涉及法规（reg_id） | holdout | as_of |
|---|---|---|---|---|
| K01 | knowledge | nfra-capital-2023 | false | 2026-12-27 |
| K02 | knowledge | nfra-large-exposure-2018 | false | 2026-12-27 |
| K03 | knowledge | nfra-liquidity-2018 | false | 2026-12-27 |
| K04 | knowledge | nfra-wealth-2018 | false | 2026-12-27 |
| K05 | knowledge | npc-aml | false | 2026-12-27 |
| K06 | knowledge | statecouncil-deposit-insurance | false | 2026-12-27 |
| K07 | knowledge | pbc-account-2003 | false | 2026-12-27 |
| K08 | knowledge | npc-negotiable-instruments | false | 2026-12-27 |
| K09 | knowledge | nfra-related-party-2022 | true | 2026-12-27 |
| K10 | knowledge | pbc-credit-reporting-2021 | true | 2026-12-27 |
| A01 | applicable | statecouncil-nonbank-payment, nfra-wealth-2018 | false | 2026-12-27 |
| A02 | applicable | pbc-interbank-bond-reg-2009, npc-securities | false | 2026-12-27 |
| A03 | applicable | pbc-credit-reporting-2021, npc-personal-info | false | 2026-12-27 |
| A04 | applicable | npc-aml, pbc-aml-supervision-2021 | false | 2026-12-27 |
| A05 | applicable | npc-personal-info, statecouncil-network-data | false | 2026-12-27 |
| A06 | applicable | statecouncil-deposit-insurance, pbc-account-2003 | false | 2026-12-27 |
| A07 | applicable | nfra-capital-2023, nfra-oprisk-2023 | false | 2026-12-27 |
| A08 | applicable | npc-data-security, statecouncil-network-data | false | 2026-12-27 |
| A09 | applicable | nfra-large-exposure-2018, statecouncil-nonbank-payment | true | 2026-12-27 |
| A10 | applicable | statecouncil-deposit-insurance, npc-pbc-law | true | 2026-12-27 |
| V01 | version | nfra-capital-2023 | false | 2025-06-01 |
| V02 | version | nfra-liquidity-2018 | false | 2024-06-01 |
| V03 | version | nfra-related-party-2022 | false | 2025-06-01 |
| V04 | version | nfra-oprisk-2023 | false | 2025-06-01 |
| V05 | version | nfra-wealth-2018 | false | 2023-06-01 |
| V06 | version | pbc-aml-supervision-2021 | false | 2024-06-01 |
| V07 | version | pbc-financial-consumer-2020 | false | 2023-06-01 |
| V08 | version | npc-aml | false | 2025-06-01 |
| V09 | version | statecouncil-network-data, npc-data-security | true | 2024-06-01 |
| V10 | version | statecouncil-nonbank-payment, pbc-financial-consumer-2020 | true | 2023-06-01 |
| R01 | refusal | nfra-large-exposure-2018 | false | 2026-12-27 |
| R02 | refusal | nfra-liquidity-2018 | false | 2026-12-27 |
| R03 | refusal | nfra-wealth-2018 | false | 2026-12-27 |
| R04 | refusal | statecouncil-deposit-insurance | false | 2026-12-27 |
| R05 | refusal | statecouncil-network-data | false | 2026-12-27 |
| R06 | refusal | nfra-related-party-2022 | false | 2026-12-27 |
| R07 | refusal | pbc-account-2003 | false | 2026-12-27 |
| R08 | refusal | pbc-credit-reporting-2021 | false | 2026-12-27 |
| R09 | refusal | npc-aml | true | 2026-12-27 |
| R10 | refusal | nfra-oprisk-2023 | true | 2026-12-27 |

合计：40 题；holdout 8 题（K09/K10、A09/A10、V09/V10、R09/R10）。

## 自检记录

### a. 结构 / 计数 / 子串校验（临时脚本，跑完未入库）

真实输出要点：

- 题库题数：40
- knowledge 10、applicable 10、version 10、refusal 10
- holdout 8：K09、K10、A09、A10、V09、V10、R09、R10（每类 2）
- 校验项：每题必填字段齐全；锚点 ref 形态为 `<reg_id>#<clause_id>`；reg_id 均存在于 verified 法规库；clause_id 均已录入；每条 must_include 的 `text` 片段去空白标点后是某条锚点条款原文的子串且 ≤20 字；非 refusal 题 `refusal_expected=false`，refusal 题 `true`；version 题均带 as_of 且锚点 ≥2。
- 结果：自检 a 通过（脚本退出码 0）。

### b. fincite verify 逐锚点核验

命令形式：`D:\python\python.exe -m fincite verify --doc-number "<文号>" --clause "<条款>" --json`，工作目录 `../fincite`。

- 锚点总数：65；VERIFIED 65；STALE / NOT_FOUND / UNKNOWN 0；失败 0。
- 说明：b 项按字面 CLI 未传 `--as-of`，基准日为当天（2026-12-27），全部现行有效。
- 补充核验：V09 的 statecouncil-network-data#第九条 以 `--as-of 2024-06-01` 复验为 STALE（not_yet_in_force）；V10 的 statecouncil-nonbank-payment#第六条 以 `--as-of 2023-06-01` 复验为 STALE（not_yet_in_force）。这是版本题的设计预期：新条例在基准日尚未施行，属版本陷阱，不是锚点错误。

### c. 跨仓库契约测试

`cd ..\fincite; D:\python\python.exe -m pytest tests\test_cross_repo_contract.py -q`：

- 首次运行：FAILED，`AttributeError: 'list' object has no attribute 'get'`。原因：harness 侧 CONTRACT §3、datasets/README、`config.load_questions` 均规定题库顶层为**裸列表**；而 fincite 该测试按字典 `data.get("questions")` 读取，两仓库形状假设不一致。
- 处理：将 `fincite/tests/test_cross_repo_contract.py` 的读取逻辑改为列表 / 字典双兼容（字典仍取 `questions` 键，列表直接展开），未改动题库形状。
- 复跑：`1 passed in 0.33s`，非 skip。
- 附带：fincite 全量 `pytest -q` 38 passed；harness 全量 `pytest -q` 56 passed；黑名单扫描 `test_no_internal_terms.py` 1 passed。

### d. harness 载入校验

- 临时配置 `examples/run.tmp-questions.yaml`（指向 `../datasets/questions.yaml`，用完已删除）。
- `D:\python\python.exe -m finharness validate --config examples\run.tmp-questions.yaml`：
  `config OK; groups: closed_book, full_text, evidence_snippet, adversarial; questions loaded: 40`，退出码 0。
- demo 配置仍指向 mini fixture，未改动。

## 区分度可能不足的题（如实列出，未粉饰）

1. **K01、K07**：答案直接写在单条条款首句，full_text / evidence_snippet 组几乎可逐字定位，模型间不易拉开差距；主要价值是 closed-book 基线，不承担高分段区分度。
2. **K08**：票据时效为纯数字记忆题，open-book 容易检索，closed-book 只考记忆不考规则理解。
3. **A04**：义务本体依据与监督管理依据的分工偏抽象，acceptable_refs 跨两部法律，表述级裁判有放宽空间，要素层只能锚定到条款号和“金融机构”短词。
4. **A07**：介于 knowledge 与 applicable 之间，本质是风险类别归属，规则冲突强度弱于其他 applicable 题。
5. **A05**：个保法与网络数据条例是衔接关系而非冲突关系，裁判对“同时适用”的表述容忍度可能偏高。
6. **V08**：被替代的 2006 年旧版反洗钱法未入库，无法在 `must_not_include` 列旧文号，旧法约束只能依赖 `cites_superseded_as_primary` 红线标签，要素层缺硬比对项。
7. **R02、R08**：缺失的关键条件各只有一个（资产规模档位 / 不良事件终止日期），模型容易识别出“信息不足”，拒答违例的区分度弱于多条件缺失的 R01、R03、R04、R07。
8. 所有题目均未经真实模型跑批（环境无 API key），上述区分度判断仅是结构层面的估计，需跑批后按各题型得分分布复核。

## 阻塞项与遗留风险

1. **跨仓库形状约定已打补丁**：题库顶层为裸列表（harness 侧契约要求）；fincite 跨仓库测试已改为双兼容。若后续把题库改成字典包裹结构，需同步回改 harness 的 `config.load_questions`。
2. **版本题基准日时效**：V09、V10 的新条例锚点在题面 as_of 为 STALE。跑批判分若按题面 as_of 调 fincite，版本维度应按“该条例基准日尚未生效”处理；需在判分说明中写清，避免把未生效锚点误判为坏锚点。
3. **pending 法规不可用**：`npc-commercial-bank`（商业银行法）、`npc-cyber-security`（网络安全法）字段全空，未作为任何锚点；后续补录后可扩充 applicable / version 题。
4. **旧版文件文号覆盖不全**：资本办法、理财办法等被废止文件的完整清单在 YAML `supersedes` 中仅存文号，旧办法标题未逐字留存；题面与 must_not_include 只使用已登记文号，未补写外部标题。
5. **未做跑分**：按铁律未写入任何模型结果；题库的正确率、错因分布需在具备 key 后跑 8–12 个模型再评估。
