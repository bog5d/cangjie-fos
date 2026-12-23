# CLEAR-07 证据索引（DD-V1 自动组包专项 · 2026-12-23）

> 事件 ID：`bog5d/cangjie-gm#CLEAR-07@2026-12-23`
> 基线 SHA：`f6c57e514ac1d117c8ff2559156c747a4a1ff1cb`（= 远端 `master` head）
> 候选 SHA：`e94130a90080366460b04f0c18eb79eec6dd0c1d`（`feat/CLEAR-07`，**未推送、未合并**）
> ★ 本目录内**不含**真实机构名/客户名、材料文件名、本机绝对路径（门禁：`tools/check_evidence_leaks.py`，结果 PASS）。

| 文件 | 内容 | 对应一级分母 |
|---|---|---|
| `inventory.md` | 存量资产逐项 A/B/C/D/E 裁定（57/57 行，含远端链接/SHA/祖先关系/等价性证据） | 1（10 分） |
| `inheritance.md` | 继承矩阵（资产→被谁继承→等价性证据→处置）＋ 实际 diff SHA-256 ＋ 增删行数 ＋ 真实交付缺口清单 | 2（15 分） |
| `exam-report.md` | **真实历史标准答案 × 授权材料**的自动组包对照考试：准确率/漏选/错选/耗时四项指标 ＋ 人工干预证据 ＋ 失分归因 ＋ 复跑命令 | 目标项 ①②③④ |
| `exam/per_item_redacted.json` | 83 条目逐条明细（判定/命中/漏选/错选/Gold 解析状态；脱敏） | 逐条可复核 |
| `exam/per_item_redacted_r2-entity-registered.json` | 同上（对照口径：追加权威主体名单后复跑） | 对照 |
| `tests/README.md` | 真实测试执行记录（命令/完整输出/退出码/计数）＋ **唯一红灯的逐项归因**（含 git plumbing 复算证据与最小解法） | 3（20 分） |
| `tests/pytest_full.log` | 全量 pytest stdout（脱敏副本，文件头带原文 SHA-256） | 3 |
| `tests/g1_pytest.xml` | JUnit XML（机器可解析计数；脱敏副本） | 3 |
| `security-gates.md` | 仓库自带安全门禁逐条执行记录（凭据/平台自检/六态探针/单写者/台账一致性/路径泄漏）＋ 仓库安全类回归测试读数 | 3 |
| `api_facts.json` | GitHub API 蒸馏事实（PR/Issue 状态/SHA/计数/链接；**不含正文**）＋ 原始返回的逐件 SHA-256 | 1、2 |
| `inheritance_data.json` | 逐文件 blob 指纹比对原始数据（每个资产每个文件的状态） | 2 |
| `tools/build_real_contrast_exam.py` | 对照考试构建器（**复用既有产品能力**：只做铺材料/出考卷/抽 Gold/调既有 CLI） | 目标项 |
| `tools/inheritance_matrix.py` | 继承矩阵取证脚本（逐文件 blob 指纹） | 2 |
| `tools/check_evidence_leaks.py` | 公开证据路径/凭据/敏感词泄漏门禁 | 3 |
| `tools/redact_paths.py` | 证据脱敏器（只做路径占位替换，原文留仓外） | 3 |

## 七项固定一级分母 · 本席自评（PASS/FAIL/UNKNOWN 分开报）

| # | 分母 | 自评 | 依据 | 关键限制 |
|---|---|---|---|---|
| 1 | 存量盘点 10 | **PASS** | `inventory.md`（57/57 行） | 判定 D 的 7 项需后续授权动作 |
| 2 | 继承与能力 15 | **PASS** | `inheritance.md`（两次 merge，432/433 ＋ 8/8 逐位相同，零删除） | 无 |
| 3 | 真实测试与安全 20 | **部分（PASS 判定待司仓裁）** | `tests/README.md`（2272 用例实跑，2271 通过，1 红灯已逐项归因）＋ `security-gates.md` | 红灯属**被继承资产 PR#87 的交付物内部不一致**；重算会掉一道 PASS ⇒ 未改证据 |
| 4 | 独立验收 15 | **UNKNOWN（已提交 Dot，回执未到）** | 提交链接见 §「提交 Dot 验收」 | 本席**不签 PASS** |
| 5 | 正式合并 15 | **UNKNOWN** | 本轮派工**禁止合并 PR** | 需 Dot 验收 ＋ 仓库授权 |
| 6 | 部署/正式发布 10 | **UNKNOWN** | 依赖 4/5 | 未进发行线 |
| 7 | 真实业务使用及复测 15 | **部分** | `exam-report.md`（真实授权材料 132 件 + 历史人工交付包 Gold 的对照考试实跑，RULE_ONLY，0 分也出分） | Owner/团队经正常入口的真人使用**未取证**（禁止打扰 Owner） |

★ **未做**：未合并任何 PR、未 push、未改 CI/门禁/阈值/评分口径、未改生产·名册·台账、未删证据、未自签独立 PASS、未新增费用、未联系 Owner。
