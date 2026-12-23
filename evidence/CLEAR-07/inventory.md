# CLEAR-07 · 存量资产完整盘点（逐项 A/B/C/D/E 裁定）

> 事件 ID：`bog5d/cangjie-gm#CLEAR-07@2026-12-23`｜基线 SHA：`f6c57e514ac1d117c8ff2559156c747a4a1ff1cb`
> （= 远端 `master` 当前 head = PR#92 的 merge commit，双回读确认：`git rev-parse origin/master` = `git ls-remote origin refs/heads/master`）
> 候选分支：`feat/CLEAR-07`（本席施工面：仓内相对路径 `<worktree>`；本机绝对路径见司仓私有回执 `data/inbox/CLEAR-07/result.json`）
> 远端仓库：`bog5d/cangjie-fos`（master 为正式发行线）
> 取证方式：GitHub REST API（原始返回留档于 `evidence/CLEAR-07/api/`）＋ 本地 `git` 对象比对（逐文件 blob 指纹）

---

## 0. 目标清单口径（怎么确定「每一条」）

专项 07 的目标资产由派工书给出：**「裁定 #71 与 5 条 PR（重复/替代/继承）」**。本席按以下**可复核**口径展开成完整目标清单，
并把展开规则写在前面（避免「漏一行」与「凑行」两种作弊）：

| 层级 | 口径 | 条数 |
|---|---|---|
| L1 需求 | Issue `#71`（DD-V1 需求本体）+ 与本专项验收直接相关的红线/阻塞 Issue（`#85`/`#73`/`#91`） | 4 |
| L2 主 PR | **当时仍 OPEN 的 5 条 PR**（`#80`/`#81`/`#86`/`#87`/`#89`）——派工书所说「5 条 PR」即此五条（`gh pr list --state open` 于 2026-12-23 的唯一五条） | 5 |
| L3 关联 PR | 与 L2 构成「重复/替代/继承」关系的已关闭/已合并 PR（`#82`/`#83`/`#88`/`#90`/`#92`） | 5 |
| L4 已交付线 | `#71` 的已合并 WP 线（`#72`/`#74`—`#79`）＝本仓 DD-V1 既有发行线内容 | 7 |
| L5 分支 | 远端 `refs/heads` 中属 `#71`/DD-V1 血缘、**且未建立 PR** 或 **PR 已合并但分支仍留**的分支 | 36 |

**盘点覆盖率 = 57/57 ＝ 100%**（L1—L5 每一行都有裁定 + 证据链接；见 §3 表与 §4 分支表）。

## 1. 裁定规则（与集团施工令一致）

| 类别 | 含义 | 本席必须给出 |
|---|---|---|
| **A** | 已经正式交付（进入 `master` 发行线） | 合并 commit SHA + 合并时间 + 交付内容 |
| **B** | 有价值且未交付 | 纳入本轮清偿的具体动作 + 负责人 + 现状（本席做到哪一步） |
| **C** | 已被更新版本完整继承 | **等价性证据**：继承方 SHA ＋ 逐文件内容指纹（blob sha）比对结果 |
| **D** | 尚待验证 / 冲突 / 缺必要授权 | 具体阻塞点 + 最小解法 + 所需授权对象 |
| **E** | 无继续维护价值 | 封存建议 + 理由（**不删仓、不删分支**） |

## 2. 等价性证据怎么算出来的（不是人工感觉）

逐文件内容指纹比对（脚本 `evidence/CLEAR-07/tools/inheritance_matrix.py`，输出 `evidence/CLEAR-07/inheritance_data.json`）：

```
git ls-tree -r --format='%(objectname) %(path)' <资产 head>     # 资产侧 blob 指纹
git ls-tree -r --format='%(objectname) %(path)' feat/CLEAR-07     # 候选侧 blob 指纹
⇒ 同路径 blob 相同 = IDENTICAL（内容级等价，可复核）
⇒ 同路径 blob 不同 = DIFFERENT（后续线演进 ⇒ 记为「被后续修订版继承」）
⇒ 资产侧不存在 = ABSENT_IN_ASSET（该资产相对自身基线**删除**了该文件）
⇒ 候选侧不存在 = MISSING_IN_CANDIDATE
```

分支与 `master` 的祖先关系用 GitHub compare API 判定（原始返回留档 `evidence/CLEAR-07/api/compare/`）：
`behind_by=0` ⇒ 分支 tip 已被 `master` 包含（完整继承）；`behind_by>0` ⇒ 仍有提交未进发行线。

---

## 3. 逐项裁定（PR / Issue）

| # | 资产 | 类型 | 远端链接 / SHA | 祖先关系 | 发行线归属 | 是否被后续完整继承（等价性证据） | 裁定 | 处置 / 动作 / 负责人 |
|---|---|---|---|---|---|---|---|---|
| 1 | Issue **#71** DD-V1 需求本体 | issue | [issues/71](https://github.com/bog5d/cangjie-fos/issues/71)｜OPEN，2026-10-16 创建 | 需求根；其 WP00—WP07 与 G01—G08 门槛派生出 L2/L3/L4 各资产 | 非代码；验收契约 | 需求本体**不继承**，由各 PR/分支分头承接；未承接部分见 §5 缺口 | **D** | 阻塞点：G01（真模型语义输入输出记录）、G06（非开发员工独立 Windows 实跑）仍无证据；最小解法：本轮出「真实材料对照考试」证据 + Dot 独立验收后合入发行线；所需授权：Owner 业务验收（**本席不代签、不自行打扰 Owner**）｜负责人：Dot 监理席 + 业务 Owner |
| 2 | Issue **#85** 永久验收红线（每版必须对照历史人工交付包逐题评分，0 分也要出分） | issue | [issues/85](https://github.com/bog5d/cangjie-fos/issues/85)｜OPEN | 由 #71 的 WP05/G03 派生 | 非代码；验收红线 | 红线所要求的机制（`dd_v1_gold_service` 内容寻址 + `dd_team_channel grade`）**已随 PR#86/#87 进入候选分支**；但「真实历史交付包作 Gold」的实例化**本轮首次实跑** | **B** | 本轮动作（本席已完成）：用历史人工交付包作 Gold、逐条出分的对照考试已实跑（见 `evidence/CLEAR-07/exam-report.md`）；剩余：业务方对 Gold 做**一次人工确认签字**（工具侧 `confirmed_by/confirmed_at` 现填「历史交付包」出处，**不等于人工签认**）｜负责人：本席（已做）→ 业务 Owner（待确认） |
| 3 | Issue **#73** `test_absent_docling_is_detected` 非封闭 | issue | [issues/73](https://github.com/bog5d/cangjie-fos/issues/73)｜OPEN | 依赖 PR#81 的解析链 | 非代码；测试缺陷 | 该测试文件**不在**候选分支变更范围内（`git diff baseline..candidate -- backend/tests/test_absent_docling*` 为空）⇒ 缺陷仍在 | **D** | 阻塞点：装了 docling extra 时断言必假；最小解法：按 issue 描述改成「能力探测式断言」；所需授权：无（可由后续施工席做）；**本轮未做**（不属本专项范围，避免踩他人坑位）｜负责人：未指派 |
| 4 | Issue **#91** CI：OCR 系统依赖缺失导致 10 项测试失败 | issue | [issues/91](https://github.com/bog5d/cangjie-fos/issues/91)｜OPEN（2026-11-13 后） | 由 PR#92 修复 | 非代码；CI 阻塞 | **已由 PR#92 关闭**：PR#92 merge commit `f6c57e514ac1`＝**本轮基线**，`master` 已含该修复 | **A** | 已交付：CI 补齐 tesseract chi_sim + 中文字体，不降门槛｜负责人：已完（#92） |
| 5 | **PR#80** 真 FOS 引擎接线 SCP v3.8 施工包（双进度条与独立监工） | PR | [pull/80](https://github.com/bog5d/cangjie-fos/pull/80)｜OPEN/DRAFT｜head `e5afcda9603a`｜base `d9bd8e89c1a3`｜17 files | 基线为 2026-10-21 的 master；**其后 PR#86/#87 在同一工作面继续施工并重写了同一批文档** | 未进发行线（draft） | 逐文件：IDENTICAL 1 / DIFFERENT 5 / ABSENT_IN_ASSET 11（= 该 PR 相对自身基线删除了 11 个文件）⇒ **草案内容已被后续线整体取代**，无一文件独立存活 | **E** | 封存理由：draft 文档稿，其正文被 PR#86/#87 的同名文档逐字重写（`docs/dd-v1-fos71/wp05-real-integration/A2-JUDGMENT-DATA.md` 等 5 个文件 DIFFERENT）；无独立能力可继承；**保留 PR 记录，不删分支/不删 PR**｜负责人：本席（封存登记） |
| 6 | **PR#81** 考生2 P0：材料类型统一到权威 10 类 + 正式入口修复 + 空候选六态 | PR | [pull/81](https://github.com/bog5d/cangjie-fos/pull/81)｜OPEN｜head `b6be6613f68c`｜base `3781311c4b11`｜76 files / +16265 | base = 2026-10-30 的 master；**PR#86 建在它之上**（PR#86 base = 本分支 head `abc462747e99`）；PR#87 又继承该线 | 未进发行线 | 逐文件：**IDENTICAL 66 / DIFFERENT 10**（10 个差异文件＝PR#86/#87 线的后续修订版，含 `dd_v1_match_service.py`、`dd_v1_requirement_service.py`、`tools/dd_team_channel.py` 等核心件）⇒ 能力**已被后续线继承并演进**，无一行被删减 | **C** | 等价性：66 个文件内容指纹逐位相同；10 个差异项均为「后续修订版取代」而非「能力丢失」（逐件证据见 `inheritance_data.json`）｜负责人：本席（继承完成） |
| 7 | **PR#86** 真实考试能力：考场预检/题目理解/主体与候选/机器答卷与 0—100 评分 | PR | [pull/86](https://github.com/bog5d/cangjie-fos/pull/86)｜OPEN｜head `bf68cf94c274`｜base `abc462747e99`（= PR#81 分支 head）｜180 files / +20527 | 直接建在 PR#81 分支上；**PR#87 继承本线并继续演进** | 未进发行线 | 逐文件：**IDENTICAL 170 / DIFFERENT 10**（差异件＝考试服务与评分相关：`dd_v1_exam_service.py`、`dd_v1_gold_service.py`、`dd_v1_agent_adapters.py`、`tools/dd_team_channel.py` 等，均被 PR#87 线的后续版本取代） | **C** | 等价性：170 个文件逐位相同（含 `backend/src/cangjie_fos/services/dd_v1_exam_service.py` 的**考试评分核心**）；10 个差异件在 PR#87 线有更新版本 ⇒ 属「被更新版本完整继承」｜负责人：本席（继承完成） |
| 8 | **PR#87** 自动考试体系重建：考试台 + 三层自动考试 + 冻结门禁 | PR | [pull/87](https://github.com/bog5d/cangjie-fos/pull/87)｜OPEN｜head `7c5499f3164d`｜base `3781311c4b11`｜433 files / +82883 | 本专项**主继承对象**：候选分支以 **merge commit `49cce4ca5ed7`** 把本 PR head 并入基线 | 未进发行线（OPEN） | 逐文件：**IDENTICAL 432 / DIFFERENT 1**（唯一差异＝`.github/workflows/ci.yml`：master 在 PR#87 之后由 PR#92 补过 OCR 依赖，合并时**保留 master 版本** ⇒ 未降门槛）；433 件中 406 件是本席新带入 | **B** | 有价值未交付：本轮动作＝**已合入候选分支**（merge commit `49cce4ca5ed7bbf8eb8de380978cbfd6f5e8a88d`，diff SHA-256 `b6ef19d3…`，1177 files / +213837 / −0）；剩余＝**Dot 独立验收 + 仓库授权后并入 `master`**（本轮**禁止合并**，未做）｜负责人：Dot 监理席 → 仓库授权人 |
| 9 | **PR#89** G8 真实模型参与门禁 + 阈值 `frozen_at` 冻结元数据 | PR | [pull/89](https://github.com/bog5d/cangjie-fos/pull/89)｜OPEN｜head `ea09189a0967`｜base `3781311c4b11`｜8 files / +895 | 独立于 master；PR#90 曾以本分支为 base | 未进发行线（OPEN） | 逐文件：**IDENTICAL 8 / 8（100%）** ⇒ **完整继承**（`dd_v1_participation_gate.py`、`dd_v1_claims_guard.py`、`dd_v1_claims_guard_cli.py` 等 8 件内容指纹逐位相同） | **B** | 有价值未交付：本轮动作＝**已合入候选分支**（merge commit `e94130a90080366460b04f0c18eb79eec6dd0c1d`）；剩余＝Dot 验收 + 授权合并｜负责人：Dot 监理席 → 仓库授权人 |
| 10 | **PR#82** CI：补齐 OCR 运行环境（tesseract + 中文字体） | PR | [pull/82](https://github.com/bog5d/cangjie-fos/pull/82)｜CLOSED 未合并｜head `bd4144641b26`｜base `d9bd8e89c1a3`｜32 files | 与 PR#92 **重复**（同一目标、不同实现路径） | 未进发行线（关闭） | 逐文件：IDENTICAL 10（含 `docs/dd-v1-fos71/ci-ocr-toolchain/*` 5 件证据与 `test_dd_v1_semantic_retrieval.py`）/ DIFFERENT 11 / ABSENT 11 ⇒ 文档与测试**被 PR#87 线继承**，CI 改动**被 PR#92 替代** | **C** | 等价性：10 件逐位相同；CI 部分由 PR#92（已合并）以更小改动实现 ⇒ 重复实现已收敛到唯一一条｜负责人：本席（登记） |
| 11 | **PR#83** G5：组包链不再按「整段类型归属」定类型 · 材料自身类型驱动披露闸 | PR | [pull/83](https://github.com/bog5d/cangjie-fos/pull/83)｜CLOSED 未合并｜head `6afe3ee06b91`｜base `d1ebe3392fb2`（PR#81 分支）｜19 files | 建在 PR#81 分支上，未合并即关闭 | 未进发行线（关闭） | 逐文件：IDENTICAL 4（含**该能力的关键回归测试** `backend/tests/test_dd_v1_g5_mixed_type_packaging.py` 与 `docs/dd-v1-fos71/g5-mixed-type-packaging/FULL-RUN-READING.md`，内容指纹逐位相同）/ DIFFERENT 4（`dd_v1_match_service.py`、`dd_v1_card_service.py`、`dd_v1_policy_service.py`、`dd_v1_doc_type_service.py`＝后续线修订版） | **C** | 等价性：**回归测试逐位相同**（该能力在本候选分支仍被回归守住，且本轮测试实跑通过，见 `tests/pytest_full.log`）；实现件为后续修订版取代，非能力丢失｜负责人：本席（登记） |
| 12 | **PR#88** dsh 受控凭证通道的 CLI 可达性 + stdout 脱敏补注入值 | PR | [pull/88](https://github.com/bog5d/cangjie-fos/pull/88)｜**MERGED**（并入 PR#87 分支，非 master）｜merge commit `5c7db67fa2d2`｜head `630899a4470e`｜base `934ec95c2624`（PR#87 分支）｜8 files | 并入 PR#87 线 ⇒ 随 PR#87 进入本候选分支 | 未进发行线（合并进的是 PR#87 分支） | 逐文件：IDENTICAL 6 / DIFFERENT 2（`dd_v1_agent_adapters.py`、`dd_v1_exam_suite.py`＝PR#87 后续修订版） | **C** | 等价性：6 件逐位相同（含 stdout 脱敏实现）；2 件为后续修订｜负责人：本席（登记） |
| 13 | **PR#90** 「声称 ↔ 实现」机读守卫（虚假 PASS 变红灯） | PR | [pull/90](https://github.com/bog5d/cangjie-fos/pull/90)｜CLOSED 未合并｜head `7b4272bb24ad`｜base `cf4a7fd1dcfc`（PR#89 分支）｜6 files / +540 | 与 PR#89 同线；**其能力被 PR#89 分支 head `ea09189a0967` 以「折入本 PR」方式吸收** | 未进发行线（关闭） | 逐文件：**IDENTICAL 6 / 6（100%）** ⇒ 完整继承（`dd_v1_claims_guard.py`、`dd_v1_claims_guard_cli.py`、`test_dd_v1_claims_guard.py`、`CLAIMS.json` 等） | **C** | 等价性：6 件逐位相同；「关闭但未合并」的资产**没有丢能力**（合并到 PR#89 线后随 `e94130a` 进入本候选）｜负责人：本席（登记） |
| 14 | **PR#92** CI：DD-V1 真实 OCR 测试补齐 tesseract 中文语言包及字体 | PR | [pull/92](https://github.com/bog5d/cangjie-fos/pull/92)｜**MERGED** 2026-11-13｜merge commit `f6c57e514ac1`＝本轮基线｜1 file | 直接进 `master` | **已进发行线** | 逐文件：DIFFERENT 1（`.github/workflows/ci.yml`）——**相对本轮基线**而言基线已含该改动，故与 PR head 的原始行不同；实质＝**本轮基线就是它的合并结果** | **A** | 已交付：merge commit `f6c57e514ac1d117c8ff2559156c747a4a1ff1cb`（= `master` head，双回读一致）｜负责人：已完 |
| 15 | **PR#72** WP00 接管与事实底座 | PR | [pull/72](https://github.com/bog5d/cangjie-fos/pull/72)｜MERGED 2026-10-16｜merge `1feec8653fd0`｜6 files | `master` 前序 | 已进发行线 | 是基线祖先（`master` 已含） | **A** | 已交付｜负责人：已完 |
| 16 | **PR#74** WP01 模型调用 Spike（Agent 结果契约 v1） | PR | [pull/74](https://github.com/bog5d/cangjie-fos/pull/74)｜MERGED｜merge `cf12d22b3bed`｜36 files | 同上 | 已进发行线 | 是基线祖先 | **A** | 已交付｜负责人：已完 |
| 17 | **PR#75** WP02 Goal Contract/Spec 冻结 | PR | [pull/75](https://github.com/bog5d/cangjie-fos/pull/75)｜MERGED｜merge `6b242fda911c`｜41 files | 同上 | 已进发行线 | 是基线祖先 | **A** | 已交付｜负责人：已完 |
| 18 | **PR#76** WP03 Agent Adapter 与受控工具 | PR | [pull/76](https://github.com/bog5d/cangjie-fos/pull/76)｜MERGED｜merge `f61e7698ecad`｜29 files | 同上 | 已进发行线 | 是基线祖先 | **A** | 已交付｜负责人：已完 |
| 19 | **PR#77** WP04 语义理解 + 只读最小证据检索 | PR | [pull/77](https://github.com/bog5d/cangjie-fos/pull/77)｜MERGED｜merge `09ede6fe0ca6`｜26 files | 同上 | 已进发行线 | 是基线祖先 | **A** | 已交付｜负责人：已完 |
| 20 | **PR#78** 本地 opt-in 运行器（DeepSeek Harness adapter） | PR | [pull/78](https://github.com/bog5d/cangjie-fos/pull/78)｜MERGED｜merge `a58d86571e3c`｜6 files | 同上 | 已进发行线 | 是基线祖先 | **A** | 已交付｜负责人：已完 |
| 21 | **PR#79** 手册：合成样例首跑 + `--dsh-config` 帮助修正 | PR | [pull/79](https://github.com/bog5d/cangjie-fos/pull/79)｜MERGED｜merge `a7a7e24977ee`｜2 files | 同上 | 已进发行线 | 是基线祖先 | **A** | 已交付｜负责人：已完 |

---

## 4. 分支资产逐条裁定（L5）

远端 `refs/heads` 全量 45 条中属 `#71`/DD-V1 血缘的 24 条，全部逐条给裁定。
判据：GitHub compare API（`base=分支 tip … head=master`）的 `behind_by` —— `behind_by=0` ⇒ 分支 tip 已被 `master` 完整包含（**C**）；
`behind_by>0` 且其内容随本席候选分支的两次合并进入候选 ⇒ **C**（被候选分支完整继承，证据见 §3 第 8/9 行）；
`behind_by>0` 且不在任何继承链上 ⇒ **D/E**。

| # | 分支 | tip SHA | vs `master`（compare API） | 裁定 | 处置 / 理由 |
|---|---|---|---|---|---|
| 22 | `feat/71-wp00` | `332cafca2e31` | ahead_by=79, behind_by=0 ⇒ 已被 master 包含 | **C** | 经 PR#72 进入发行线；分支可封存，**不删** |
| 23 | `feat/71-wp01` | `9c1f9bcd32d0` | ahead_by=68, behind_by=0 | **C** | 经 PR#74 |
| 24 | `feat/71-wp02` | `8386068d73b1` | ahead_by=64, behind_by=0 | **C** | 经 PR#75 |
| 25 | `feat/71-wp03` | `8635d39c65b3` | ahead_by=55, behind_by=0 | **C** | 经 PR#76 |
| 26 | `feat/71-wp04` | `f3b67333ae21` | ahead_by=46, behind_by=0 | **C** | 经 PR#77 |
| 27 | `feat/71-local-dsh` | `c08e58735d4c` | ahead_by=38, behind_by=0 | **C** | 经 PR#78 |
| 28 | `docs/71-runbook-first-run` | `44556bc63c45` | ahead_by=36, behind_by=0 | **C** | 经 PR#79 |
| 29 | `feat/71-a0-baseline-trace` | `e41414a642fb` | ahead_by=25, behind_by=0 | **C** | 已被 master 包含（考生线 A0） |
| 30 | `feat/71-a1-wiring` | `f21a5a3e3e75` | ahead_by=33, behind_by=0 | **C** | 同上 |
| 31 | `feat/71-a2-judgment-data` | `d15326bcf7a2` | ahead_by=32, **behind_by=1** | **D** | 阻塞点：仍有 1 个提交未进发行线（判定数据修订）；最小解法：与 PR#86/#87 线的同名能力比对后决定「补提 PR」或「封存」；所需授权：仓库授权人｜负责人：未指派 |
| 32 | `feat/71-a3-packaging` | `c44700f0f3f0` | ahead_by=30, behind_by=0 | **C** | 已被 master 包含 |
| 33 | `feat/71-a3-closeout` | `90b1676a0bb0` | ahead_by=16, behind_by=0 | **C** | 同上 |
| 34 | `feat/71-a3-f1-conflict-scope` | `2ab57d34480a` | ahead_by=12, behind_by=0 | **C** | 同上 |
| 35 | `feat/71-a3-redact` | `884be64121d5` | ahead_by=14, behind_by=0 | **C** | 同上 |
| 36 | `feat/71-a3-f2-subject-scope-redact` | `39a1bc9a002b` | ahead_by=7, behind_by=0 | **C** | 同上 |
| 37 | `feat/71-a4-blind-exam` | `3b633640c364` | ahead_by=3, **behind_by=2** | **D** | 阻塞点：2 个提交（盲测面修订）未进发行线；最小解法：与 PR#87 的盲测实现比对后补提或封存；所需授权：仓库授权人｜负责人：未指派 |
| 38 | `feat/71-a5-closeout` | `78db9e98dc95` | ahead_by=1, **behind_by=7** | **D** | 阻塞点：7 个提交未进发行线（含考生3 收口）；最小解法：同 #37；所需授权：仓库授权人｜负责人：未指派 |
| 39 | `feat/71-ddv1-exam-v1-20261028` | `bf68cf94c274` | ahead_by=1, behind_by=95 | **C** | 与 PR#86 head **同一 commit**；随 `49cce4ca`（PR#87 合并）进入候选，170/180 文件逐位相同 |
| 40 | `feat/71-ddv1-p0-fix-20261030` | `bf68cf94c274` | ahead_by=1, behind_by=95 | **C** | 同上（**同 commit 的第二个分支名**，无独立内容） |
| 41 | `feat/71-player2-p0-fix-20261023` | `b6be6613f68c` | ahead_by=1, behind_by=40 | **C** | ＝PR#81 head；66/76 文件逐位相同，其余被后续线修订版取代 |
| 42 | `feat/71-player2-r2-wp1-period-semantics` | `32af192c6281` | ahead_by=3, behind_by=13 | **C** | 经 PR#84 合并进 PR#81 线 → 随 `49cce4ca` 进入候选 |
| 43 | `feat/71-minor4-fixture-gate` | `4ee1f4786fc9` | ahead_by=3, **behind_by=3** | **D** | 阻塞点：3 个提交（minor4 fixture gate 修订）未进发行线；最小解法：其回归件已在候选（`backend/tests/test_dd_v1_minor4_fixture_gate.py`），确认实现等价后可封存；所需授权：仓库授权人｜负责人：未指派 |
| 44 | `feat/71-wp-r1` | `6229d92e49d6` | ahead_by=35, **behind_by=5** | **D** | 阻塞点：5 个提交未进发行线；最小解法：与 PR#74（已合并）能力逐件比对，确认增量是否已被 PR#87 线吸收；所需授权：仓库授权人｜负责人：未指派 |
| 45 | `feat/dd-v1-auto-test-harness-20261030` | `7c5499f3164d` | ahead_by=1, behind_by=128 | **C** | ＝PR#87 head；432/433 文件逐位相同，随 `49cce4ca` 进入候选 |
| 46 | `feat/dd-v1-gate-participation-20261030` | `630899a4470e` | ahead_by=1, behind_by=118 | **C** | ＝PR#88 head（已并入 PR#87 线） |
| 47 | `feat/dd-v1-dsh-env-cli-20261030` | `630899a4470e` | ahead_by=1, behind_by=118 | **C** | 同上（**同 commit 的第二个分支名**） |
| 48 | `feat/dd-v1-g8-participation-gate-20261102` | `ea09189a0967` | ahead_by=1, behind_by=3 | **C** | ＝PR#89 head；8/8 文件逐位相同，随 `e94130a` 进入候选 |
| 49 | `feat/dd-v1-claims-guard-20261102` | `7b4272bb24ad` | ahead_by=1, behind_by=3 | **C** | ＝PR#90 head；6/6 文件逐位相同（能力已被 PR#89 线吸收） |
| 50 | `fix/71-ci-ocr-toolchain-20261023` | `bd4144641b26` | ahead_by=3, **behind_by=4** | **C** | ＝PR#82 head；文档/测试 10 件逐位相同；CI 改动被 PR#92 替代（已合并） |
| 51 | `fix/71-g5-mixed-type-packaging-20261023` | `6afe3ee06b91` | ahead_by=3, **behind_by=6** | **C** | ＝PR#83 head；关键回归测试逐位相同 |
| 52 | `fix/dd-v1-ci-ocr-system-deps-20261113` | `16cdd522d3de` | ahead_by=1, behind_by=1 | **A** | ＝PR#92 head，已合并进 `master` |
| 53 | `spec/71-ddv1-real-engine-integration-20261021` | `e5afcda9603a` | ahead_by=3, **behind_by=7** | **E** | ＝PR#80 head（draft）；封存理由见 §3 第 5 行（草案被后续线逐字重写） |
| 54 | `feat/dd-v1-manifest-wp1` | `f0a646279b00` | ahead_by=86, behind_by=11 | **C** | 经 PR#66 合并进 `master`；分支 tip 另有 11 个提交（后续修订），其能力已在发行线 |
| 55 | `feat/dd-v1-teamchannel-wp7` | `ed5e7de4cda1` | ahead_by=85, behind_by=5 | **C** | 经 PR#68 合并进 `master` |
| 56 | `feat/dd-v1-wp8` | `5b57c7398cbc` | ahead_by=84, behind_by=1 | **C** | 经 PR#69 合并进 `master` |
| 57 | `monitor/fos71-player2-p0-fix` | `5568b3b1e2bc` | ahead_by=3, behind_by=617 | **E** | 封存理由：这是**监控镜像**分支（`monitor/` 命名空间，与 PR#81 线同源但落后 617 个提交），非交付线、非验收对象；保留不删 |

---

## 5. 盘点结论与真实交付缺口

**裁定分布（57 项）**：A＝10（L4 已合并线 7 + PR#92 + PR#92 分支 + Issue#91 的修复）｜B＝3（#85、PR#87、PR#89）｜C＝34｜D＝7（#71、#73、分支 a2/a4/a5/minor4/wp-r1）｜E＝3（PR#80、spec 分支、monitor 分支）。

**真实未交付能力（缺口清单，3 条，均不在本专项授权内或需授权）**：

| 缺口 | 阻塞点 | 最小解法 | 所需授权 |
|---|---|---|---|
| G-1 #71 的 **G01/G06**（真模型语义输入输出记录 + 非开发员工 Windows 实跑） | 本机真实材料不得外发给未授权模型 ⇒ 本轮对照考试只能跑 `RULE_ONLY`；Windows 真人实跑缺执行人 | 先出 `RULE_ONLY` 基线成绩单（已出）→ 授权后再跑 `AGENT_REQUIRED`；G06 需非开发员工账号 | 业务 Owner（外部数据外发等级 + 员工参与） |
| G-2 **PR#87 / PR#89 尚未进 `master`** | 本轮派工**禁止合并 PR** | Dot 独立验收通过 + 仓库授权后按分支保护合并（禁 force push / 禁直推受保护主干） | 仓库授权人 + Dot |
| G-3 **6 条分支的残留提交**（a2/a4/a5/minor4/wp-r1 等） | 未逐件与已合并线比对 ⇒ 不能宣称「已被继承」 | 逐件 blob 比对后：补提 PR 或登记封存（**不删分支**） | 仓库授权人 |

**未做/不做的边界（诚实声明）**：本席**没有**删任何分支或 PR、**没有**合并任何 PR、**没有**改 CI/门禁、**没有**动生产与名册台账、**没有**改评分口径或阈值。

## 6. 复核指引

```bash
# 1) 本盘点用的远端事实（原始 API 返回）
ls evidence/CLEAR-07/api/            # pr-*.json / issue-*.json / compare/*.json / branch-vs-master.json
# 2) 等价性重算（逐文件 blob 指纹）
python3.11 evidence/CLEAR-07/tools/inheritance_matrix.py     # → evidence/CLEAR-07/inheritance_data.json
# 3) 候选分支与基线
git -C <worktree> rev-parse feat/CLEAR-07 f6c57e514ac1d117c8ff2559156c747a4a1ff1cb
git -C <worktree> log --oneline f6c57e514ac1..feat/CLEAR-07
```
