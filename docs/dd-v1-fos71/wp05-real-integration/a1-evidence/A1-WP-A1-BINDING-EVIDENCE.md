# A1 · WP-A1「记录 → 已授权项目绑定」最小合成隔离接线 · 证据（执行席：her-m2-tc-fos-a1-r54）

- 任务号（沿用原 TID，禁新开）：`T-DD-V1-REALINT-2026-WP-A1`（WP `WP-A1`）
- 授权事件 ID：`bog5d/cangjie-gm#325:8063073251@2026-12-25T10:07:00Z`
  ＋ 同步索引 `bog5d/cangjie-teams-channel#478:8063076466@2026-12-25T10:07:09Z`（Dot R60 技术范围裁决）
- 基线 SHA：`f21a5a3e3e7541b4392ab6cf946a510f6441d4c0`（分支 `feat/71-a1-wiring`，开工前 HEAD 实测相等）
- 工作树：`/Users/mac/cangjie-fos-wt-a1`
- 范围锚点：`docs/dd-v1-fos71/wp05-real-integration/a1-evidence/R554-A1-RECONCILIATION.md`（司仓只读论证件）
- 本轮性质：**合成隔离范围内的服务层接线**；正式入口**未开放**；**本席不自签独立 PASS**。

---

## 0. 开工前置读数

```
$ cd /Users/mac/cangjie-fos-wt-a1 && git rev-parse HEAD
f21a5a3e3e7541b4392ab6cf946a510f6441d4c0          ← 与任务书候选 SHA 一致
$ git branch --show-current
feat/71-a1-wiring
$ git status --porcelain        （开工前）
 M backend/uv.lock                                  ← 开工前既有改动，非本席产物
?? docs/dd-v1-fos71/wp05-real-integration/a1-evidence/R554-A1-RECONCILIATION.md   ← 司仓提供的未跟踪论证件
```

`backend/uv.lock` 的 diffstat 开工前后**逐字相同**（`1 file changed, 1797 insertions(+), 21 deletions(-)`），
本轮**未改动**它（环境准备只用了 `uv sync --frozen` / `uv pip install`，不改 lock）。

---

## 1. 实现范围锚点 → 落地映射（不扩范围）

| # | 锚点要求（司仓论证件原文） | 本轮落地 | 落地位置 |
|---|---|---|---|
| (1) | 复用既有 `source_ref` 权威出处硬门，不新建第二台账 | 抽出 `_require_source_ref()`，**登记与绑定共用同一实现**；`register_entity` 改为调用它（消息/异常类型逐字不变）。权威台账仍是 `dd_v1_entities` + `dd_v1_checklist_items` | `backend/src/cangjie_fos/services/dd_v1_requirement_service.py` |
| (2) | 绑定对象须为权威登记责任方产出的已授权项目；不得手写归属/自动假设项目 | 项目必须存在于 `dd_v1_entities`（`is_group_root=1`），且其 `source_ref` 与记录 `source_ref` **完全一致**；否则拒绝 | 同上（`bind_record_to_authorized_project`） |
| (3) | 绑定事实可只读回读（项目标识 + 授权出处 + 校验指纹），同 `op_id` 幂等 | 新增**派生**表 `dd_v1_project_bindings`（不复制任何权威登记）；`get_binding` / `get_binding_by_record` / `list_bindings` / `bindings_count` 只读回读；`op_id` 主键 + `record_uid` 唯一索引 ⇒ 重复提交 0 新增 | 同上 |
| (4) | 授权来源须服务端可信签发；调用方自填 `authorized_by` 必须被拒；正式入口不开放 | 授权凭证 = 服务端私钥 HMAC-SHA256 签名令牌；绑定接口**不接收** `authorized_by`（显式传入即 `CALLER_SUPPLIED_AUTHORIZED_BY` 拒绝）；私钥在服务端自有文件（0600），候选侧拿不到 ⇒ 签不出也验不过；`FORMAL_ENTRY_ENABLED = False`，生产范围凭证一律拒绝 | 同上 |
| (5) | 合成隔离 | 测试与证据只出现 `SYNTH-*` 合成标识；无真实企业名/项目名/会议内容/租户 | `backend/tests/test_dd_v1_a1_project_binding.py`、本证据目录 |

**未做（明确不做）**：不接 CLI/API/调度（正式入口不开放）；不改 `dd_v1_manifest_service.py`（只读复用 `_connect`/schema）；
不改生产开关/名册/台账/时钟/CI；不追加 `data/authorizations.jsonl`；不 commit/push（见 §5）。

---

## 2. 判据逐条闭合（① ~ ⑧）

### ① source_ref 硬门复用（ValueError，退出码 + 断言读数）

```
$ backend/.venv/bin/python docs/dd-v1-fos71/wp05-real-integration/a1-evidence/a1-binding-evidence-runner.py
[PASS] ① register_entity 空 source_ref 被拒: ValueError: source_ref 不能为空：主体登记必须有权威依据出处
[PASS] ① 绑定路径空 source_ref 被拒: ValueError: source_ref 不能为空：主体登记必须有权威依据出处（与登记同一硬门）
[PASS] ① 绑定表在拒绝后仍为 0 行: dd_v1_project_bindings COUNT=0
```
退出码 `0`；单测 `test_binding_hard_gate_is_same_implementation` 断言**登记与绑定的异常消息逐字相同**
（同一实现 ⇒ 绑定路径没有旁路出第二份更宽松的判定）。

### ② 权威绑定（手写归属 / 自动假设项目被拒）

```
[PASS] ② 未登记项目被拒: REJECTED/PROJECT_NOT_REGISTERED: 项目未在权威主体登记中登记：SYNTH-PROJECT-NOT-REGISTERED（手写归属 / 自动假设项目一律拒绝）
[PASS] ② 非权威项目根被拒: REJECTED/PROJECT_NOT_AUTHORITATIVE: 项目必须是权威登记中标记为集团根（is_group_root=1）的那一条
```
另有 `PROJECT_SOURCE_MISMATCH`（记录与项目权威出处不一致 ⇒ 不得手写归属冒充授权）
与 `AUTHORIZATION_PROJECT_MISMATCH`（凭证覆盖项目 ≠ 请求项目）。

### ③ 幂等（同 `op_id` 重复提交 0 新增）

```
[PASS] ③ 同一 op_id 重复提交 0 新增: COUNT 前/中/后 = 0/1/1；created=True/False；status=BOUND→ALREADY_BOUND
[PASS] ③ 库表直读行数: SELECT COUNT(*) FROM dd_v1_project_bindings = 1
```
库表直读：`sqlite3` 独立连接 `SELECT COUNT(*) FROM dd_v1_project_bindings` = **1**（重复提交后仍为 1）。
同 `op_id` 但内容不同 ⇒ `OP_ID_CONFLICT`；同记录绑到别的项目 ⇒ `RECORD_ALREADY_BOUND`（不覆盖既有绑定事实）。

### ④ 服务端签发（调用方自填 `authorized_by` 被拒；正式入口不开放）

```
[PASS] ④ 调用方自填 authorized_by 被拒: REJECTED/CALLER_SUPPLIED_AUTHORIZED_BY: authorized_by 只能由服务端签发：调用方自填一律拒绝
[PASS] ④ 生产范围凭证被拒（正式入口未开放）: REJECTED/PRODUCTION_SCOPE_NOT_ENABLED: 正式入口未开放：生产范围的授权凭证一律拒绝
[PASS] ④ FORMAL_ENTRY_ENABLED 读数: FORMAL_ENTRY_ENABLED=False
```
- 自签凭证（候选侧自带另一把密钥）⇒ `AUTHORIZATION_SIGNATURE_INVALID`。
- 服务端私钥不可读 ⇒ `SERVER_SIGNING_KEY_UNAVAILABLE`（fail-closed：**先取私钥**，不给「格式不对」开后门）。
- 私钥文件权限 group/other 可读 ⇒ `SERVER_SIGNING_KEY_PERMISSIONS`（拒绝签发）。
- 正式入口未开放的可核查读数：`grep -rn "bind_record_to_authorized_project" backend/src/cangjie_fos/api tools` = **0 命中**（单测 `test_formal_entry_is_not_wired_to_any_api_or_tool` 断言）。

### ⑤ 只读回读（项目标识 + 授权出处 + 校验指纹）

回读命令（结果原文见 `a1-binding-run.log`）：
```
rq.get_binding("op-synth-main", db_path=db)
rq.get_binding_by_record(item_uid, db_path=db)
rq.list_bindings(LIB, db_path=db)
```
实际输出：
```json
{
  "authority_registry": "dd_v1_entities",
  "authorization_grant_id": "SYNTH-GRANT-0001",
  "authorized_by": "SYNTH-AUTHORITY-SERVER",
  "bound_at": 1798206242.9936619,
  "fingerprint": "8becf4b474f1a43c55cc9541d3c33a16b04fa929e3f9b1f91bc56299c62ab558",
  "formal_entry_enabled": false,
  "library_id": "SYNTH-LIB-A1-0001",
  "op_id": "op-synth-main",
  "project_id": "SYNTH-PROJECT-ROOT-0001",
  "record_uid": "57b4ff5ae6a242179e335b6dd881121e",
  "source_ref": "SYNTH-AUTH-REGISTRY-0001"
}
get_binding_by_record → project_id=SYNTH-PROJECT-ROOT-0001 source_ref=SYNTH-AUTH-REGISTRY-0001 authorization_grant_id=SYNTH-GRANT-0001 fingerprint=8becf4b474f1a43c55cc9541d3c33a16b04fa929e3f9b1f91bc56299c62ab558
list_bindings(LIB) 行数 = 1
[PASS] ⑤ 校验指纹自校验通过: verify_binding_fingerprint(8becf4b474f1a43c…) = True
```
（指纹随每次运行的时间戳不同而变，但**回读自洽**：`verify_binding_fingerprint()` 重算一致。）

### ⑥ 合成隔离（真实企业名命中数 = 0）

```
$ grep -nE '民生证券|新川基金|真格基金|泽天科技|深圳市创新投资集团|华为|腾讯|阿里巴巴|比亚迪|宁德时代|隆基|招商银行|中国平安|三一重工|格力电器|海康威视|京东方|药明康德|小米|蔚来|理想汽车|顺丰|美的集团|万科|保利|中信证券|中金公司|国泰君安|招商证券|平安银行|工商银行|建设银行|农业银行|中国银行|交通银行|邮储银行|兴业银行|民生银行|浦发银行|光大银行|华夏银行|中信银行|广发证券|海通证券|华泰证券|易方达|南方基金|嘉实基金|富国基金|银华基金|示例科技|样板贸易|测试公司' \
    backend/src/cangjie_fos/services/dd_v1_requirement_service.py \
    backend/tests/test_dd_v1_a1_project_binding.py \
    docs/dd-v1-fos71/wp05-real-integration/a1-evidence/a1-binding-evidence-runner.py | wc -l
       0
```
另：跑者内置自检 `[PASS] ⑥ 全部标识为合成前缀: 非合成标识=[]`（全部标识以 `SYNTH-` 开头）。

### ⑦ 范围零越界

```
$ git status --porcelain            （本席产物）
 M backend/src/cangjie_fos/services/dd_v1_requirement_service.py
?? backend/tests/test_dd_v1_a1_project_binding.py
?? docs/dd-v1-fos71/wp05-real-integration/a1-evidence/a1-binding-evidence-runner.py
?? docs/dd-v1-fos71/wp05-real-integration/a1-evidence/pytest-wp-a1-binding-full-junit.xml
?? docs/dd-v1-fos71/wp05-real-integration/a1-evidence/pytest-wp-a1-binding-targeted-junit.xml
（非本席产物： M backend/uv.lock〔开工前既有〕；?? .../R554-A1-RECONCILIATION.md〔司仓提供的论证件〕）

$ git diff --stat
 .../services/dd_v1_requirement_service.py          |  493 +++++-
 backend/uv.lock                                    | 1818 +++++++++++++++++++-
 2 files changed, 2288 insertions(+), 23 deletions(-)
```
- FOS master 本机引用 `d9bd8e89c1a35aa7f27893bfcd84be4713cf27d2`：**未动**（本轮无任何 master/main/远端写操作）。
- `#71` 验收目标、SPEC、合同、策略文件：**零改动**（本轮只改 `backend/src/.../dd_v1_requirement_service.py` 与新增测试/证据文件）。
- GM 仓：本轮只写 `data/inbox/T-DD-V1-REALINT-2026-WP-A1/{result.json,DONE}` 两个文件。

### ⑧ 可交付可读

- 变更文件清单与逐件 SHA-256：见 `SHA256SUMS-a1-binding.txt`（同目录）。
- **commit 由司仓运行时统一执行**（`artifacts.auto_commit=true`）：本席**不 commit、不 push**。
  基线父提交 = `f21a5a3e3e7541b4392ab6cf946a510f6441d4c0`；产物已落在工作区，等司仓提交。
- 禁止项自检：未 push、未开 PR、未合并、未改 #71 验收目标、未改生产开关/名册/台账/时钟/CI、未重启 daemon、
  未追加 `data/authorizations.jsonl`、未使用 `git checkout --/reset --hard/clean/stash`。

---

## 3. 测试读数

| 读数 | 命令 | 结果 |
|---|---|---|
| 新增用例 | `pytest tests/test_dd_v1_a1_project_binding.py` | **18 passed / 0 failed**（exit 0） |
| DD-V1 定向回归（11 个测试文件） | 见 `a1-binding-targeted-tests.log` | tests=**174** failures=**0** errors=0 skipped=0（exit 0） |
| 全量回归（本工作树） | 见 `a1-binding-full-tests.log` | tests=**1481** failures=**7** errors=0 skipped=5 ⇒ passed=**1469** |
| 同解释器基线对照 | 见 `a1-binding-baseline-compare.log` | 基线 `f21a5a3e` 代码：tests=**1463** failures=**7** errors=0 skipped=5 ⇒ passed=**1451** |
| 证据跑者 | `python a1-binding-evidence-runner.py` | **14/14 PASS**，exit **0** |

全量回归的 7 条失败**与本轮改动无关**，基线同环境同样失败，原因逐条为环境缺件：
- 6 条：`openai.OpenAIError: Missing credentials ... set the OPENAI_API_KEY`（无模型凭据；用例本身要调 LLM）
- 1 条：`AssertionError: Docling 崩了必须降级，不能整条链失败`（未安装可选 `docling` 依赖）

对照结论：Δ=**+18 tests / +18 passed / failures 0 变化**（同一批 7 条环境失败，基线同样失败）⇒ **无回归**。
判别力：把新增测试文件放回基线代码上跑 ⇒ **15 条新用例失败**（基线无该接线）⇒ 新用例不是空跑。

环境说明：本机 `/opt/homebrew/bin/python3.11` 缺项目依赖，本轮用 worktree 自建 venv
`backend/.venv`（Python 3.13.12，gitignore 覆盖，不进版本库）跑测试；基线对照副本在 `/tmp/fos-baseline-wp-a1`
（**仓外**临时目录，基线版 `dd_v1_requirement_service.py` = `git show f21a5a3e:...`）。

---

## 4. 未完成 / UNKNOWN（不写成 PASS）

| 项 | 状态 | 说明 |
|---|---|---|
| 独立验收（Dot / Reviewer） | **UNKNOWN** | 本席**不自签独立 PASS**；独立验收属 Dot 责任线 |
| Windows / PowerShell 真机项 | **UNKNOWN** | 本轮改动为纯 Python 服务层 + pytest 用例；Mac 上不可跑 ⇒ 一律标 UNKNOWN，**未写成 PASS** |
| 正式入口接入（生产） | **未做（有意）** | 需服务端可信授权 **＋** Owner 授权；本轮只做合成隔离，`FORMAL_ENTRY_ENABLED=False` |
| 生产范围授权凭证 | **未做（有意）** | 生产范围一律 `PRODUCTION_SCOPE_NOT_ENABLED` |
| `data/authorizations.jsonl` | **未改** | 本轮无显式 Owner 授权事件 ⇒ 不追加、不伪造 |
| commit / push | **未做** | 按固定要求：产物提交由司仓运行时统一执行；本席不 push |

---

## 5. 边界声明

- 本席只做**实现 + 机器可读证据**，**不签独立验收结论**；PASS/FAIL 由司仓独立复核给出。
- 未触碰 FOS master/主线/远端、未开 PR、未改 `#71` 验收目标、未动生产配置与台账、未使用真实数据。
- 实现范围严格限于任务书给定的 5 条锚点；(1)(2)(3)(4)(5) 逐条对应到 §1 表格，可逐行核对。
