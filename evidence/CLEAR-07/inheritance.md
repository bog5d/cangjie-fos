# CLEAR-07 · 代码集成与能力继承（继承矩阵 + 真实交付缺口清单）

> 事件 ID：`bog5d/cangjie-gm#CLEAR-07@2026-12-23`
> 基线 SHA：`f6c57e514ac1d117c8ff2559156c747a4a1ff1cb`（＝远端 `master` head）
> 候选 SHA：`e94130a90080366460b04f0c18eb79eec6dd0c1d`（`feat/CLEAR-07`，**未推送、未合并**）
> 取证脚本：`evidence/CLEAR-07/tools/inheritance_matrix.py` → 数据 `evidence/CLEAR-07/inheritance_data.json`（逐文件 blob 指纹，可复算）

---

## 1. 集成方式（为什么不是「机械逐个合并」）

候选分支 = **基线 + 两次真正的 `git merge`**（不是手工拷文件、不是 squash、不是把 5 条 PR 全合一遍）：

| 提交 | 类型 | 第一父 | 第二父（被并入的资产 head） | 集成动作 |
|---|---|---|---|---|
| `49cce4ca5ed7bbf8eb8de380978cbfd6f5e8a88d` | **merge commit** | `f6c57e514ac1…`（基线） | `7c5499f3164d…`（**PR#87 head**） | 把「自动考试体系重建」整条 PR 并入候选 |
| `e94130a90080366460b04f0c18eb79eec6dd0c1d` | **merge commit** | `49cce4ca…` | `ea09189a0967…`（**PR#89 head**） | 把「G8 真实模型参与门禁（含 PR#90 已折入的声称↔实现守卫）」并入候选 |

**没有做的事（逐条可核）**：

- **没有重复合并**：PR#90（`7b4272bb24ad`）**未**被单独合并——它的 6 个文件已由 PR#89 分支 head `ea09189a0967` 以「折入本 PR」方式吸收（逐文件 6/6 逐位相同），再随 `e94130a` 一次性进入候选 ⇒ 同一能力**只进一次**。
- **没有删减历史能力**：`git diff --diff-filter=D baseline..candidate` = **0 行**（无任何文件被删除）；基线 772 个文件**一个不少**地存在于候选（1184 个）⇒ 历史能力零删减。
- **没有把 5 条 PR 全合一遍**：PR#80/#81/#86 的内容**已被 PR#87 线继承**（逐文件等价见 §2），再单独合并会造成重复与冲突；PR#82/#83 同理。
- **没有改门禁/阈值/CI 语义**：唯一被「覆盖」的是 `.github/workflows/ci.yml`——合并时**保留 master 版本**（含 PR#92 的 OCR 依赖），即「不降门槛」方向。

## 2. 继承矩阵（资产 → 被谁继承 → 等价性证据 → 处置）

> 等价性证据口径：**同路径文件的内容指纹（git blob sha）逐位比对**（脚本可复算，见 §5）。

| 资产（远端） | 被谁继承 | 等价性证据（逐文件 blob 指纹） | 处置 |
|---|---|---|---|
| **PR#87**（自动考试体系重建，433 files） | 候选 `49cce4ca`（merge PR#87 head） | **IDENTICAL 432 / 433（99.77%）**；唯一 DIFFERENT＝`.github/workflows/ci.yml`（保留 master 的 PR#92 版本）；其中 406 件是**本席新带入**的 | 继承（未合并到 master ⇒ 待 Dot + 授权） |
| **PR#89**（G8 真实模型参与门禁，8 files） | 候选 `e94130a`（merge PR#89 head） | **IDENTICAL 8 / 8（100%）**：`dd_v1_participation_gate.py`(212)、`dd_v1_claims_guard.py`(229)、`dd_v1_claims_guard_cli.py`(63)、`test_dd_v1_participation_gate.py`(158)、`test_dd_v1_claims_guard.py`(123)、`test_dd_v1_fos71_contract.py`(+23)、`GOAL-CONTRACT-WP02.json`(+11)、`CLAIMS.json`(+76) | 继承（未合并到 master ⇒ 待 Dot + 授权） |
| **PR#90**（声称↔实现机读守卫，6 files） | PR#89 分支 → 候选 `e94130a` | **IDENTICAL 6 / 6（100%）** | 继承（**未重复合并**） |
| **PR#86**（真实考试能力，180 files） | PR#87 线 → 候选 `49cce4ca` | **IDENTICAL 170 / 180（94.4%）**；10 件 DIFFERENT 均为 PR#87 的**后续修订版**（`dd_v1_exam_service.py`、`dd_v1_gold_service.py`、`dd_v1_agent_adapters.py`、`dd_v1_agent_result_service.py`、`dd_v1_bridge_service.py`、`dd_v1_requirement_service.py`、`test_dd_v1_exam_scoring.py`、`test_dd_v1_model_participation.py`、`tools/dd_team_channel.py`、`tools/doctor.py`） | 继承（被更新版本取代） |
| **PR#81**（考生2 P0，76 files） | PR#86 → PR#87 线 → 候选 | **IDENTICAL 66 / 76（86.8%）**；10 件 DIFFERENT 均为后续线修订版（含 `dd_v1_match_service.py`、`dd_v1_requirement_service.py`、`tools/dd_team_channel.py`、`tools/dd_v1_local_run.py`、`ci.yml`、4 个测试件） | 继承（被更新版本取代） |
| **PR#88**（dsh 受控凭证通道 + stdout 脱敏，8 files） | PR#87 线 → 候选 | **IDENTICAL 6 / 8**；2 件 DIFFERENT＝`dd_v1_agent_adapters.py`、`dd_v1_exam_suite.py`（后续修订版） | 继承 |
| **PR#83**（G5 混合类型组包，19 files） | PR#87 线 → 候选 | **IDENTICAL 4**，含**关键回归测试** `backend/tests/test_dd_v1_g5_mixed_type_packaging.py` 与 `docs/dd-v1-fos71/g5-mixed-type-packaging/FULL-RUN-READING.md`；4 件 DIFFERENT＝`dd_v1_match_service.py`/`dd_v1_card_service.py`/`dd_v1_policy_service.py`/`dd_v1_doc_type_service.py`（后续修订版） | 继承（能力被回归守住，本轮测试实跑通过） |
| **PR#82**（CI OCR 工具链，32 files） | PR#87 线（文档/测试）＋ PR#92（CI 部分） | **IDENTICAL 10**（含 `docs/dd-v1-fos71/ci-ocr-toolchain/*` 5 件证据、2 个测试件）；CI 部分由 **PR#92（已合并，=基线）** 以更小改动实现 ⇒ **重复实现收敛到唯一一条** | 继承（替代关系已确认） |
| **PR#80**（draft 施工包，17 files） | — | IDENTICAL 1 / DIFFERENT 5 / ABSENT_IN_ASSET 11（该 PR **自己删掉**了 11 个文件）⇒ 无独立存活内容 | 封存（E），不删 PR/分支 |
| **PR#92**（CI OCR 系统依赖，1 file） | 已在 `master` | 合并 commit `f6c57e514ac1…` ＝ **本轮基线** | 已交付（A） |
| **PR#72/#74—#79**（WP00—WP04 + 本地运行器 + 手册） | 已在 `master` | 合并 commit：`1feec8653fd0`/`cf12d22b3bed`/`6b242fda911c`/`f61e7698ecad`/`09ede6fe0ca6`/`a58d86571e3c`/`a7a7e24977ee` | 已交付（A），是基线祖先 |

## 3. 实际集成 diff（可复核）

| 提交 | 集成内容 | 文件数 | 增 | 删 | diff SHA-256 | numstat SHA-256 | 复算命令 |
|---|---|---|---|---|---|---|---|
| `49cce4ca5ed7…` | merge PR#87 head | 433 | +82,883 | −443 | `74410c5a607fe6312500abdea39d8ba4ad4e6534d8f2569848eaacee15022813` | `8c8036504af5e7babfa4bcbf7b342eda8f4fe100b8ddfa426a576f473070ba83` | `git diff --binary 49cce4ca5ed7^1 49cce4ca5ed7 \| sha256sum` |
| `e94130a90080…` | merge PR#89 head | 8 | +895 | −0 | `fcfab6c8823b9b4834e5e4a24850d513c246aa2ab2c339aeda946e9cedb14cef` | `538a6b35f5e82d13268f3261f691d55a90eff261f5d30785c8a68babdc8b2e4c` | `git diff --binary e94130a90080^1 e94130a90080 \| sha256sum` |
| **候选 vs 基线（合计）** | — | +412 新增 / 29 改写 / **0 删除** | — | — | 见 `inheritance_data.json` → `integration_commits[]` | — | `git diff --stat f6c57e514ac1..feat/CLEAR-07` |

**零删减的可核证据**：

```bash
git diff --diff-filter=D --name-only f6c57e514ac1..feat/CLEAR-07   # ⇒ 输出为空（0 个文件被删）
git diff --diff-filter=R --name-only f6c57e514ac1..feat/CLEAR-07   # ⇒ 输出为空（0 个文件被改名/移走）
```

## 4. 真实交付缺口清单（继承之后**仍然没有**的能力）

| 编号 | 缺口 | 为什么没被继承 | 阻塞点 | 最小解法 | 所需授权 |
|---|---|---|---|---|---|
| **GAP-1** | **真模型参与（G8 的正面证据）**：候选继承了 G8 门禁**实现**，但本机**没有**一次真模型参与的运行记录 | G8 门禁只判「跑没跑真模型」；真实尽调材料**不得**外发给未授权模型 ⇒ 本轮对照考试只能 `RULE_ONLY` | 没有合规的真模型运行（材料外发授权缺失） | 授权后用 `dd_team_channel run --agent dsh --allow-local-dsh` 在**脱敏副本**上跑一次，产出 `model_participation` 回执 | 业务 Owner（数据外发等级） |
| **GAP-2** | **进发行线**：PR#87 + PR#89 尚未并入 `master` | 本轮派工**明令禁止合并 PR** | 缺 Dot 独立验收 + 仓库合并授权 | Dot 回执绑定候选 SHA `e94130a…` ⇒ 授权人按分支保护合并（禁 force push） | Dot 监理席 + 仓库授权人 |
| **GAP-3** | **5 条分支的残留提交**（`71-a2`/`71-a4`/`71-a5`/`71-minor4`/`71-wp-r1`，共 18 个提交未进 `master`） | 这些分支与已合并线**分叉**，逐件比对尚未完成 ⇒ 不能宣称继承 | 未做逐件 blob 比对 | 按 §6 命令逐件比对 → 补提 PR 或登记封存（**不删分支**） | 仓库授权人 |
| **GAP-4** | **考卷原文**：本轮对照考试的历史考卷只有**条目号 + 条目短名**（历史交付包只留了分组，没有原清单全文） | 原始清单文本不在本机 | 短名 ⇒ 材料类型解析受限 | 取回该机构原始清单全文后重跑一次对照考试（脚本可复跑） | 业务 Owner（提供清单原件） |
| **GAP-5** | **人工确认签字**：Gold 的 `confirmed_by/confirmed_at` 目前写的是「历史交付包出处」，**不是**人工签认 | 派工禁止自行打扰 Owner | 缺一次业务方确认 | 业务方对一次 Gold 做书面确认（`confirmed_by` 改为人名 + 依据） | 业务 Owner |

## 5. 复核指引（逐件复算）

```bash
cd <worktree>
python3.11 evidence/CLEAR-07/tools/inheritance_matrix.py
#   → evidence/CLEAR-07/inheritance_data.json（含每个资产每个文件的 blob 指纹与状态）
git rev-list --first-parent --reverse f6c57e514ac1..feat/CLEAR-07     # 两个 merge commit
git diff --binary 49cce4ca5ed7^1 49cce4ca5ed7 | sha256sum               # ⇒ 74410c5a…
git diff --binary e94130a90080^1 e94130a90080 | sha256sum               # ⇒ fcfab6c88…
git diff --diff-filter=D --name-only f6c57e514ac1..feat/CLEAR-07       # ⇒ 空
```

## 6. 红线自检（本席没做、也不许做的）

| 红线 | 本席状态 |
|---|---|
| 禁止合并 PR | 未合并（`git log` 无 merge 到 master；`git ls-remote origin refs/heads/master` 仍是 `f6c57e5…`） |
| 禁止改 CI / 门禁 / 阈值 / 评分口径 | 未改；`ci.yml` 保留 master 版本；评分仍用仓内冻结口径 `backend/config/dd_v1_exam_scoring_spec.v1.json` |
| 禁止重新开发整套组包系统 | 未新造系统；只新增**考试构建器**（`evidence/CLEAR-07/tools/`）与取证脚本 |
| 禁止用合成答案替代真实历史标准答案 | 未使用合成 Gold；本轮 Gold 来自**历史人工交付包**（逐件 SHA256） |
| 禁止删证据 / 改门禁 / 豁免 CI | 未删任何既有证据；未改 workflow；未豁免 |
| 禁止 push / 自行打扰 Owner | **未 push**（产物留在工作区，commit 由司仓运行时执行）；未联系 Owner |
