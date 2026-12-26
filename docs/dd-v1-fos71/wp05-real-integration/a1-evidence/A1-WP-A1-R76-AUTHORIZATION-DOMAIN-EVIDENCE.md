# A1 · R76-A1-01「授权主体与签名授权事实不匹配」返修证据（attempt9 席）

- 任务号（沿用，禁新开）：`T-DD-V1-REALINT-2026-WP-A1`（回收台账键），WP = `WP-A1`。
- 权威返修入口事件 ID：`bog5d/cangjie-fos#71:8078647079@2026-12-25T23:07:27Z`
  （Dot R76-A1-01 独立复验：**CHANGES_REQUIRED**，severity=P0，**唯一残留根因**）。
- 继承索引：`bog5d/cangjie-gos#325:8075332734@2026-12-25T20:07:44Z`（R73）
  ＋`bog5d/cangjie-gm#325:8074183342@2026-12-25T19:06:50Z`（R72 接棒顺序）
  ＋`bog5d/cangjie-gm#325:8077540986@2026-12-25T22:06:31Z`（R75 有界纠偏）
  ＋`bog5d/cangjie-gm#325:8070684404@2025-12-25T16:07:16Z`（R70 续作授权）。
- 本轮**只做 R76-A1-01 一处**：**继承 R67/R73 原授权域硬门，不新增 Gate／分母／任务号**。
- 固定候选（修复前基线）：`ad6baafe097e8d8eeb15cea6dfbd26dc464b0a4a`
  （父 `e432e3bde23c0e68898a13e41bcb8a4c49ed0e15`）；工作树 `/Users/mac/cangjie-fos-wt-a1`
  （分支 `feat/71-a1-wiring`）。开工实测 HEAD = 该候选、远端 `refs/heads/feat/71-a1-wiring` 同 SHA。

## 1. 现场事实核对（开工前，禁碰项零改动）

| 项 | 实测 |
|---|---|
| HEAD | `ad6baafe097e8d8eeb15cea6dfbd26dc464b0a4a`（= 固定候选） |
| 父提交 | `e432e3bde23c0e68898a13e41bcb8a4c49ed0e15` |
| 远端 `refs/heads/feat/71-a1-wiring` | `ad6baafe097e8d8eeb15cea6dfbd26dc464b0a4a`（同 SHA） |
| `backend/uv.lock`（禁碰） | sha256 `db2e4cfb6c230252aaef77056f7e7faaf1aed5232e927dfe69c9a2a87c724a94`（与上一席记录**逐字一致**，未改未入库） |
| `a1-evidence/R554-A1-RECONCILIATION.md`（只读核对件，禁删禁改） | sha256 `4f1d8f8832403f875ef8da0ff4151b4dddc82b73173b2b632a2ec10dcdecafcb`（**逐字一致**） |
| `defer-check` | `defer=False`（本轮开工前置检查） |

## 2. 两项新根因（原样复述，不改口径，不扩分母）

**根因 1（授权主体变更后旧凭证复活）**
合法登记合成 A、授权者 AUTH-A、合法域 SRC-A；签发明确 A+SRC-A 且首次绑定 BOUND。
原 `mf.revoke_library(A)` 后旧凭证拒绝。再用原 `mf.register_library(A, 同路径, AUTH-NEW-A)`
重新登记为**不同授权主体**（项目来源不变），原旧凭证**未重新签发**。
⇒ 实际绑定新记录 **BOUND / created=True / 累计 2**；预期**拒绝、累计仍 1**。
根因：`_library_authorization_state` **只读 `revoked_at`**，**未核旧 grant 的授权主体是否仍可信**
⇒ 换主体重新登记后旧票复活。

**根因 2（完整显式域绕过授权主体校验）**
合法登记 B／授权者 AUTH-B／项目 SRC-B，调用**真实签发入口**
`issue_authorization_grant(P, AUTH-A, library_id=B, source_ref=SRC-B, db_path=db)` 完整显式域
⇒ 实际签出并绑定 **BOUND / count1**；预期**无该主体授权证明即拒**。
落点：service L848（完整显式域绕过解析）＋ L1059（显式库直接返还）＋ L1132（绑定只判库状态）。

## 3. 最低修法（本轮落地口径，复用优先）

**不另造权限系统、不新建台账、不改生产开关、不新增 Gate／分母／任务号。**
全部复用**既有权威字段** `dd_v1_libraries.authorized_by` / `dd_v1_libraries.authorized_at`
与**原签发机制**（`_resolve_signing_domain` + `_check_authorization_domain`）。

### 3.1 签发侧（service L848 ＋ L1059）

- `issue_authorization_grant`：`db_path` 存在时**一律**走可信解析 `_resolve_signing_domain`
  （旧实现在「库＋来源都给全」时**整段跳过**解析 ⇒ 显式域绕过解析）。
  解析结果**原样**采用，**不得**回落到调用方给的未经校验的显式值（回落＝绕过解析＝根因 2）。
- `_resolve_signing_domain` 的显式库分支：**该库当前活动授权的授权者必须就是本次签发主体**
  （`AUTH_ACTIVE` ＋ `authorized_by == issuer`）；不成立 ⇒ 返回空域
  ⇒ 该签发物**不可用于绑定**（绑定点按「无可信授权域」拒）。
  未登记／已撤销／读不到的库**不在此判**（绑定点各有专属拒绝码，避免抢码改变既有语义）。

### 3.2 绑定侧（service L1132 邻近）

在既有四道检查之后新增第 ⑤ 道**只做否决**的复核：

1. **授权主体仍适用**：签名载荷里的 `authorized_by` 必须**仍是**该库**当前**登记的授权主体
   ⇒ 原授权被**不同主体接管**后，旧凭证**不得复活**（拒绝码 `AUTHORIZATION_SUBJECT_MISMATCH`）。
2. **授权实例未过期**：凭证签发时刻不得早于该库**当前**授权登记时刻
   ⇒ 撤销后重新授权属**新**授权实例，旧实例凭证**不得复活**（拒绝码 `AUTHORIZATION_GRANT_STALE`）。

两项**只用可变登记做否决**，**不**用它推断/补齐签名空域 ⇒ R73 硬门 5a 仍然成立。

### 3.3 关于「可信 Owner 代授权」

本轮**未放开**任何代授权路径：既有登记 `dd_v1_libraries` 只有**一个**授权主体字段
（`authorized_by`），仓内**不存在**「代授权／委托授权」的既有契约
⇒ 无可复用的显式可信授权事实证明 ⇒ 不允许裸参数冒充（`issue_authorization_grant` 的
`authorized_by` 是**服务端签发参数**，调用方自填 `authorized_by` 仍被
`CALLER_SUPPLIED_AUTHORIZED_BY` 硬门拒绝，见既有测试）。

## 4. 判别力实测（同一脚本、同一场景、同一组断言、同一套退出码口径）

脚本：`a1-evidence/a1-r76-authorization-domain-discriminator.py`
（**每场景独立临时 SQLite** ⇒ 计数互不污染；`tmp` 目录按场景分库 `_dp_<name>`）。

| 模式 | 源码 | 退出码 | 读数 |
|---|---|---|---|
| `--baseline` | `git show ad6baafe:backend/src/cangjie_fos/services/dd_v1_requirement_service.py`（注入 `sys.modules`） | **1** | **20/24 PASS** |
| `--fixed` | 工作区 `backend/src/cangjie_fos/services/dd_v1_requirement_service.py` | **0** | **24/24 PASS** |

修复前 4 条 FAIL **全部落在两项新根因各自的断言上**（其余 20 条对照全 PASS）：

- `根因1·授权主体变更后旧凭证被拒` ⇒ 修复前 `rejected=False status=BOUND reason=NONE(仍BOUND⇒旧票复活)`
- `根因1·零新增（累计仍1）` ⇒ 修复前 `before=1 after=2 delta=1（累计 2）`
- `根因2·完整显式域绑定被拒` ⇒ 修复前 `rejected=False status=BOUND reason=NONE(仍BOUND⇒无主体校验)`
- `根因2·零新增（count 仍 0）` ⇒ 修复前 `before=0 after=1 delta=1（count1）`

修复后对应读数：

- `根因1·授权主体变更后旧凭证被拒` ⇒ `rejected=True status=REJECTED reason=AUTHORIZATION_SUBJECT_MISMATCH`
- `根因1·零新增（累计仍1）` ⇒ `before=1 after=1 delta=0`
- `根因2·完整显式域绑定被拒` ⇒ `rejected=True status=REJECTED reason=AUTHORIZATION_DOMAIN_UNRESOLVED`
  （签发侧实测 `signed_library='' signed_source=''` ⇒ 该主体**签不出可用授权域**）
- `根因2·零新增（count 仍 0）` ⇒ `before=0 after=0 delta=0`

日志：`a1-r76-discriminator-baseline.txt`、`a1-r76-discriminator-fixed.txt`。

## 5. R73 已通过对照（继承，**只回归不重开**）

判别器内 12 条对照断言（修复后 24/24 全 PASS，修复前亦全 PASS ⇒ 对照未被本轮改动打破）：

| 对照项 | 修复后读数 |
|---|---|
| 同域 A 绑定 BOUND | `ok=True status=BOUND count=1` |
| 跨库同名项目被拒 | `reason=AUTHORIZATION_LIBRARY_MISMATCH`，`count=1`（零新增） |
| 撤权库绑定被拒 | `reason=AUTHORIZATION_LIBRARY_REVOKED`，`count=1`（零新增） |
| 未登记库绑定被拒 | `reason=AUTHORIZATION_LIBRARY_NOT_REGISTERED`，`count=0` |
| 空签名域绑定被拒 | `reason=AUTHORIZATION_DOMAIN_UNRESOLVED`，`count=0` |
| 真实删临时授权表 ⇒ 读取异常被拒 | `reason=AUTHORIZATION_LIBRARY_STATE_UNREADABLE`，`count=0` |
| production 范围被拒 | `reason=PRODUCTION_SCOPE_NOT_ENABLED`，`count=1`（零新增） |
| 正式入口保持关闭 | `FORMAL_ENTRY_ENABLED=False` |

**正负对照（带计数）**：同域绑定 `BOUND/created=true`（`count 0->1`）；
重复同 op `ALREADY_BOUND/created=false`、指纹两次一致（`count 1->1`）。

**既有轮次驱动脚本行为未变**：`a1-binding-evidence-runner.py` 在**修复后树**与**基线树**
（同命令同解释器）产出**逐字相同**的失败语义（同为
`[AUTHORIZATION_DOMAIN_UNRESOLVED] … 库='' 来源=''`）⇒ 该脚本的既有行为**未被本轮改动打破**
（它在 R73 轮即已因「空签名域」口径而拒，本轮不改变该行为）。
`a1-r73-authorization-domain-discriminator.py --fixed` 仍 **22/22 PASS**（exit=0）。

## 6. A1 定向回归组（新增 R76 + 继承 R73/R67/project_binding）

命令：
`cd backend && PYTHONPATH=src .venv/bin/python -m pytest tests/test_dd_v1_a1_r76_authorization_domain.py tests/test_dd_v1_a1_r73_authorization_domain.py tests/test_dd_v1_a1_authorization_domain.py tests/test_dd_v1_a1_project_binding.py -v --no-header -p no:cacheprovider`

读数：**38 passed**（exit=0）＝ R76 新增 6 ＋ R73 8 ＋ R67 6 ＋ project_binding 18。
日志：`a1-r76-targeted-tests.txt`；junit：`pytest-wp-a1-r76-targeted-junit.xml`。

新增测试文件 `backend/tests/test_dd_v1_a1_r76_authorization_domain.py` 覆盖（固定分母）：
根因 1（含「撤销后重新登记＝新授权实例」变体）、根因 2、**合法显式域仍须 BOUND** 的正对照、
同域/幂等带计数正对照、合成隔离自检。

## 7. 全量 backend pytest（基线树 vs 改动树，同命令同解释器）

- 基线树：`git archive ad6baafe | tar -x -C /tmp/a1r76_base`（逐件副本），
  解释器 `/Users/mac/cangjie-fos-wt-a1/backend/.venv/bin/python`（3.13.12）。
- 读数见 `a1-r76-baseline-tests.txt` 与 `a1-r76-full-tests.txt`
  （junit：`pytest-wp-a1-r76-full-junit.xml` ＝修复后树；`pytest-wp-a1-r76-baseline-junit.xml` ＝基线树）。

| 树 | tests | failures | errors | skipped | 退出码 |
|---|---|---|---|---|---|
| 基线树（`ad6baafe` 逐件副本） | **1497** | **1** | 0 | 5 | 1 |
| 改动树（本轮工作区） | **1503** | **1** | 0 | 5 | 1 |

失败集合（junit 逐条比对）：两树**完全相同**，
唯一失败 = `tests.test_doctor_script::test_doctor_script_exits_zero`
（环境读数：`backend/.env` 不存在 ＋ 前端 `node_modules` 未安装）
⇒ **非本轮引入的回归**；`tests` 差额 +6 ＝ 本轮新增 R76 测试 6 条（全部通过）。

## 7.1 SHA256SUMS 清单重建（如实登记 FAILED）

- 重建前实测：`shasum -a 256 -c .../SHA256SUMS-a1-binding.txt` ⇒ **1 行 FAILED**（其余 23 行 OK）：
  - `backend/src/cangjie_fos/services/dd_v1_requirement_service.py`
    旧指纹 `ced2d6954d5ac1c73460c4fa19b674cb1f1803a1d7711a7ab42a1648131608b3`
    ⇒ 本轮 R76-A1-01 返修**真实改写**该文件 ⇒ 旧指纹失效
    （**不是**产物缺失、**不是**校验器失效、**不是**任何失败项被改判）。
  - 重建前原始读数留档：`a1-r76-sha256sums-binding-rebuild.txt`。
- 重建后清单 **36 行全部 OK、0 FAILED**（逐行指纹由脚本实算 sha256，非手抄）。
- 清单**不含自身条目** ⇒ 无自含循环；回执锚点件外锚不入表（沿用上一席口径）。
- 既有轮次驱动脚本与日志**逐字未改**（`a1-binding-evidence-runner.py`、`a1-binding-*.log`、
  `a1-r73-*` 全部保留旧指纹）⇒ 上一轮清单**未被打破**。

## 8. 范围与禁碰项核对

- 本轮改动文件仅落在授权域判定相关文件：`backend/src/cangjie_fos/services/dd_v1_requirement_service.py`
  ＋`backend/tests/test_dd_v1_a1_r76_authorization_domain.py` ＋ `a1-evidence/` 下证据件。
- 禁碰项命中数 = **0**：`backend/uv.lock`、`R554-A1-RECONCILIATION.md` 均**未改未删未入库**。
- 未合并任何 PR、未开 PR、**未 push**（Dot R66 授权口径：只 commit 不 push）；
  **本席不自行 commit**，产物落工作区，commit 由司仓运行时统一执行。
- 未改 FOS master/主线、未改 #71 验收目标、未开正式入口（`FORMAL_ENTRY_ENABLED=False`，
  `api/` 与 `tools/` 对本接线函数**零引用**）、未接真实数据/真实企业名/真实凭据/真实租户、
  未改生产开关/名册/台账/时钟/CI workflow、未新增费用/调度/验收门/分母/任务号、
  未打印或落盘明文凭据、未删证据、未整机 `find`/`grep -r`。
- 007 席工作树 `/Users/mac/.gm-wt/tc-win-007-r47` **零改动**（本席未在其工作树读写）。
- A1 未获独立验收 ⇒ **不得**当已授权真实来源；本席**不自签独立 PASS**（独立验收属 Dot）。
- Windows/PowerShell 真机 = **UNKNOWN**（本机 macOS 26.6.2，不伪造读数）。

## 9. 候选固化与提交方式

- 候选父提交：`ad6baafe097e8d8eeb15cea6dfbd26dc464b0a4a`（HEAD 未动，父不变）。
- 候选 commit SHA = **PENDING-司仓固化后回填**（席内不可预知：commit 含作者与时间戳）。
- 可稳定复算的候选标识 = **变更文件集合指纹**（逐件 SHA-256 清单见
  `SHA256SUMS-a1-binding.txt` ＋ 回执 `notes` 的 `changed_files_sha256`）。
- 提交时须**逐路径 add**（禁 `git add -A` / `commit -a`），以免把禁碰项
  `backend/uv.lock` 与 `R554-A1-RECONCILIATION.md` 带入。
