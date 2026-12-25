# A1 · R73-A1-01「原授权域硬门」返修证据（attempt8 席，本席亲跑）

- 任务号（沿用，不新增）：`T-DD-V1-REALINT-2026-WP-A1` / WP-A1
- 权威返修入口事件 ID：`bog5d/cangjie-fos#71:8075330199@2026-12-25T20:07:36Z`
  （Dot R73-A1-01 独立复验，CHANGES_REQUIRED，severity=P0，**唯一返修入口**）
- 同步索引：`bog5d/cangjie-gm#325:8075332734@2026-12-25T20:07:44Z`（Dot R73）
- 接棒顺序：`bog5d/cangjie-gm#325:8074183342@2026-12-25T19:06:50Z`（R72）
- 续作授权：`bog5d/cangjie-gm#325:8070684404@2025-12-25T16:07:16Z`（R70）
- 本轮基线候选 SHA（父）：`e432e3bde23c0e68898a13e41bcb8a4c49ed0e15`
  （父 `4049775d9ceecbd6f4baddfa5256c78f7b1aecc8`）
- 工作树：`/Users/mac/cangjie-fos-wt-a1`，分支 `feat/71-a1-wiring`，
  HEAD 实测 `= e432e3bde23c0e68898a13e41bcb8a4c49ed0e15`，
  远端 `refs/heads/feat/71-a1-wiring` 实测同 SHA（未 push、未动 master/主线）
- 本席 executor：`her-m2-tc-fos-a1-r73-attempt8`（不自签独立 PASS；独立验收属 Dot）

## 0. 继承物复核（attempt7 未交卷产物，本席逐件读懂 + 亲自复跑）

attempt7（pid 48757）实测已退席且未交卷：工作树内留有 5 件修复产物（3 改 2 增）。
本席**逐件读懂 + 亲自复跑**后确认其内容真实、方向正确，**在其之上续作**；
全程未执行 `git checkout --` / `reset --hard` / `clean` / `stash`。

| 文件 | 状态 | SHA-256 | bytes | 本席复核方式 |
|---|---|---|---|---|
| `backend/src/cangjie_fos/services/dd_v1_requirement_service.py` | 改 | `ced2d6954d5ac1c73460c4fa19b674cb1f1803a1d7711a7ab42a1648131608b3` | 58874 | 逐行读懂 diff（236 行）＋ 本席复跑判别器 `--fixed` 22/22 PASS |
| `backend/tests/test_dd_v1_a1_authorization_domain.py` | 改 | `2917c3b5f8948f153f2eb723a2cee53d49358f6787c151462cde51fccc59bad2` | 14595 | 本席实跑 6 passed |
| `backend/tests/test_dd_v1_a1_project_binding.py` | 改 | `5ff3c0428afae2c9c693a10509e73001f0889fefbabfd86ca6ce9b7c689b51c7` | 16425 | 本席实跑 18 passed |
| `backend/tests/test_dd_v1_a1_r73_authorization_domain.py` | 增 | `99c1f8838de52db895d2545607a9ec3db5f79a18dbb8888d02cff4670087980a` | 18380 | 本席实跑 8 passed |
| `docs/dd-v1-fos71/wp05-real-integration/a1-evidence/a1-r73-authorization-domain-discriminator.py` | 增 | `8be4a7b7f11ced3dcbe7a3564804bfc5024f60fa3a6eda128a64b59ce8f01229` | 20046 | 本席实跑 `--baseline` exit=1 / `--fixed` exit=0 |

结论：继承物与本席判断**一致**（服务层落点＝签发时定死授权域 + 绑定点只验签名域与当前活动授权），
本席未改判、未回退、未覆盖任何一件；本席仅补齐 attempt7 未完成的 6 项。

## 1. 两项新根因（原样复述，不改口径）

**根因 1（未登记 Manifest 的实体仍可绑定）**
无 Manifest 登记的实体 C，仅用 `register_entity` / `ingest_checklist` 给权威实体与记录，
签发时给出**显式** C+source；`mf.get_library(C)` 返回 `None`（该库从未在授权登记里）。
修复前实际 `bind` = **BOUND / created=True / 1 行**；预期**拒绝、0 行**。
根因在旧 `_library_revoked`：对**查无行**与 **SQLite 异常**一律返回 `False`
⇒ 把「未撤销」当成了「活动授权」。

**根因 2（授权域事后被重解释）**
签发与验签只带**可变登记推断出的**库/来源/授权者（授权者推断与 `len(raw)==1` 回退
**不是不可变授权事实**）；事后经 `mf.register_library` 重登记（A 授权者变 NEW-A、
B 授权者变 A）**未重新签发**，旧凭证绑定 B 的新记录仍 **BOUND / 1 行**。
另：只登记 B（授权者 B）时用旧签发接口 `issue_authorization_grant(P,A)`（`db_path` 空）
签名域为空，实际仍 **BOUND B / 1 行**；预期**无可信授权域即拒**。

## 2. 最低修法落地口径（复用优先，未另建权限系统、未新增库、未改生产）

1. **原 Manifest 活动授权读取必须存在且未撤销；读取失败即拒**（fail-closed）：
   新增 `_library_authorization_state()`，四态 `ACTIVE / REVOKED / NOT_REGISTERED /
   READ_FAILED`；查无行（从未登记）与 `sqlite3.Error` 一律按**未授权**处理。
2. **签发时按可信授权登记确定唯一完整的库/项目/来源并签入载荷**：
   新增 `_resolve_signing_domain()`，候选库须同时满足
   ① 该项目在权威登记里登记为集团根、② 该库**当前活动授权**（已登记且未撤销）、
   ③ 该库登记的授权者 == 本次签发主体；候选不唯一 ⇒ **空域**（签发物不可用于绑定）。
3. **绑定只检验签名确定域 + 当前活动授权**：
   `_check_authorization_domain()` 要求凭证载荷里的 `library_id` 与 `source_ref`
   **都非空**（空 ⇒ `AUTHORIZATION_DOMAIN_UNRESOLVED`），
   且不再用可变登记（`dd_v1_libraries.authorized_by`、`dd_v1_entities` 登记集合）
   或裸项目 ID 去**推断/补齐**签名空域。
4. **现有合法同域路径保留**；旧接口（`db_path` 空）不再伪造弱凭证 ⇒ 旧弱凭证**须重新授权**。
5. 正式入口保持关闭：`FORMAL_ENTRY_ENABLED = False`，
   `issue_authorization_grant` / `bind_record_to_authorized_project`
   在 `src/cangjie_fos/api/` 与 `src/cangjie_fos/tools/` 层**零引用**（grep 无输出）。

## 3. 判别力实测（同一脚本 / 同一场景 / 同一组断言 / 两个真实退出码）

脚本：`docs/dd-v1-fos71/wp05-real-integration/a1-evidence/a1-r73-authorization-domain-discriminator.py`
（每场景**独立临时 SQLite**：`tmp/_dp_<场景名>/manifest.sqlite`，场景间零计数污染）

- 修复前（`git show e432e3bd:...dd_v1_requirement_service.py` 注入 `sys.modules`）：
  `cd /Users/mac/cangjie-fos-wt-a1/backend && PYTHONPATH=src .venv/bin/python ../docs/dd-v1-fos71/wp05-real-integration/a1-evidence/a1-r73-authorization-domain-discriminator.py --baseline`
  ⇒ **exit=1，13/22 PASS**（原文见 `a1-r73-discriminator-baseline.txt`）
- 修复后（工作树源码）：同命令 `--fixed` ⇒ **exit=0，22/22 PASS**
  （原文见 `a1-r73-discriminator-fixed.txt`）

★ 与上一席自报的差异（如实登记，不照抄）：attempt7 自报「exit=1、**14/22** PASS」，
本席实跑为 **13/22**（9 条 FAIL）。差异来源已定位：其中
`根因2·签发后签名域已定死` 一条在**修复前**必然 FAIL
（修复前签发接口不解析/不签入库与来源 ⇒ 签入域为空），attempt7 自报数出自
其**最后一处改动（每场景独立临时 SQLite）之前**的旧跑数；该改动落地后本席复跑得 13/22。
无论 13 还是 14，两项新根因的断言都**按预期 FAIL**，修复后 22/22 全 PASS。

修复前（baseline）9 条 FAIL 原文（关键四条）：

```
[FAIL] 根因1·未登记库绑定被拒 :: rejected=False status=BOUND reason=NONE(仍BOUND⇒未授权库可写)
[FAIL] 根因1·零新增 :: before=0 after=1 delta=1（修复前 delta=+1）
[FAIL] 根因2·重登记后旧凭证绑定被拒 :: rejected=False status=BOUND reason=NONE(仍BOUND⇒授权域被事后重解释)
[FAIL] 根因2b·空签名域绑定被拒 :: rejected=False status=BOUND reason=NONE(仍BOUND⇒无可信授权域也放行)
```

修复后（fixed）同场景原文：

```
[PASS] 根因1·未登记库绑定被拒 :: rejected=True status=REJECTED reason=AUTHORIZATION_LIBRARY_NOT_REGISTERED
[PASS] 根因1·零新增 :: before=0 after=0 delta=0（修复前 delta=+1）
[PASS] 根因2·签发后签名域已定死 :: library_id='SYNTH-LIB-R73-A' source_ref='SYNTH-AUTH-REGISTRY-R73-A'
[PASS] 根因2·重登记后旧凭证绑定被拒 :: rejected=True status=REJECTED reason=AUTHORIZATION_LIBRARY_MISMATCH
[PASS] 根因2b·空签名域绑定被拒 :: rejected=True status=REJECTED reason=AUTHORIZATION_DOMAIN_UNRESOLVED
```

## 4. 复测范围读数（真实合成临时 SQLite，带计数与正向对照）

**两项新根因**

| 场景 | 修复前 | 修复后 | 计数对照 |
|---|---|---|---|
| 根因 1（未登记库 C） | BOUND / created=true / **1 行** | REJECTED `AUTHORIZATION_LIBRARY_NOT_REGISTERED` / **0 行** | before=0 → after=0 |
| 根因 1b（授权登记**读取异常**，真删 `dd_v1_libraries` 表 ⇒ `sqlite3.OperationalError`） | BOUND / **1 行** | REJECTED `AUTHORIZATION_LIBRARY_STATE_UNREADABLE` / **0 行** | before=0 → after=0 |
| 根因 2（重登记后旧凭证） | BOUND / **1 行** | REJECTED `AUTHORIZATION_LIBRARY_MISMATCH` / **0 行** | before=0 → after=0 |
| 根因 2b（空签名域旧接口） | BOUND B / **1 行** | REJECTED `AUTHORIZATION_DOMAIN_UNRESOLVED` / **0 行** | before=0 → after=0 |

**原两个反例（继承 R67-A1-01 口径，本轮必须保持）**

| 反例 | 读数 | 计数 |
|---|---|---|
| 反例 A：跨库同名项目 ID | A 库绑定正常 `BOUND/created=true`；B 库被拒 `AUTHORIZATION_LIBRARY_MISMATCH` | 总数仍为 **1**（修复前=2） |
| 反例 B：撤权库 | 撤销前同域绑定 `BOUND`；撤销后 `get_library=None`；旧凭证再绑定被拒 `AUTHORIZATION_LIBRARY_REVOKED` | before=1 → after=1（**零新增**） |

**三组正负对照（带计数，防只做反例误伤正常路径）**

| 对照 | 读数 | 计数 |
|---|---|---|
| 同域绑定 | `BOUND` / `created=true` | count 0→1 |
| 重复同 op 幂等 | `ALREADY_BOUND` / `created=false` | count 1→1（0 新增） |
| production 范围 | 拒绝 `PRODUCTION_SCOPE_NOT_ENABLED` | count=1（0 新增） |

正向对照有效性：修复前同域 4 项**全部 PASS** ⇒ 反例修复**未误伤**正常路径；
修复后同域 3 项亦全部 PASS 且**带计数**。

## 5. 全量 backend pytest 真实读数（本席亲跑，非定向冒充）

| 树 | 命令 | tests | failures | errors | skipped | 退出码 |
|---|---|---|---|---|---|---|
| 修复后（工作树） | `cd /Users/mac/cangjie-fos-wt-a1/backend && env -u all_proxy -u ALL_PROXY -u http_proxy -u https_proxy -u HTTP_PROXY -u HTTPS_PROXY PYTHONPATH=src .venv/bin/python -m pytest tests/ -q --no-header -p no:cacheprovider --junitxml=<scratch>/fixed-junit.xml` | **1497** | **1** | 0 | 5 | 1 |
| 基线树（`git archive e432e3bd` 逐件抽出，非工作副本） | 同命令同解释器（`<wt>/backend/.venv/bin/python`） | **1489** | **1** | 0 | 5 | 1 |

- 唯一失败用例名（两树**逐字相同**）：
  `tests/test_doctor_script.py::test_doctor_script_exits_zero`
  ⇒ **环境读数**（本机 `backend/.env` 缺失 + `frontend/node_modules` 未安装），
  基线树同命令同样失败 ⇒ **非本轮引入回归**。
- 失败集合差分：`diff <(grep '^FAILED' baseline | sed 's/ - .*//' | sort) <(grep '^FAILED' fixed | sed 's/ - .*//' | sort)` ⇒ **无输出**（集合稳定，非 flaky）。
- 计数差：Δtests = **+8**（= 本轮新增用例文件 `test_dd_v1_a1_r73_authorization_domain.py` 的 8 条），
  Δfailures = **0**，Δerrors = **0**，Δskipped = **0** ⇒ **零回归**。
- 定向组（本席实跑，exit=0）：`tests/test_dd_v1_a1_r73_authorization_domain.py` **8 passed**、
  `tests/test_dd_v1_a1_authorization_domain.py` **6 passed**、
  `tests/test_dd_v1_a1_project_binding.py` **18 passed** ⇒ 合计 **32 passed in 0.49s**。
- junit 摘要：修复后 `pytest-wp-a1-r73-full-junit.xml`、
  基线 `pytest-wp-a1-r73-baseline-junit.xml`、定向 `pytest-wp-a1-r73-targeted-junit.xml`
  （同目录，证据面）。
- stdout 留档：修复后 `a1-r73-full-tests.txt`、基线 `a1-r73-baseline-tests.txt`
  （同目录，含完整命令行与失败用例原文）。
  ★ 注：本仓 `.gitignore` 含 `*.log`（第 61 行）⇒ 本轮新增留档件一律用 `.txt` 后缀，
  以免司仓固化时 `git add` 因忽略规则失败；既有轮次已入库的 `.log` 件**逐字未动**。

## 6. 合成隔离扫描（命中数必须 0，且扫描器带正向对照）

命令：`cd /Users/mac/cangjie-fos-wt-a1 && /opt/homebrew/bin/python3.11 docs/dd-v1-fos71/wp05-real-integration/a1-evidence/a1-synthetic-isolation-scan.py <本轮 12 件>`
（原文见 `a1-r73-isolation-scan.txt`，扫描退出码 = 0）

- **正向对照 5/5 PASS**（每类命中 ≥1 ⇒ 扫描器有效，不是坏了的假阴性）：
  真实企业名 ×2、真实租户 URL、真实租户邮箱、明文凭据 —— 每类命中 = 1。
- **反向对照 2/2 PASS**（保留名 `example.com` / `api.example.org` 不命中 ⇒ 扫描器未过宽）。
- 被扫 12 件（服务层 / 3 个测试文件 / R73 判别器 / 扫描器自身 / 本轮证据 md /
  SHA256SUMS 重建留档 / 判别器 baseline+fixed 留档 / 全量+基线 pytest stdout 留档）：
  **真实企业名 = []、真实租户 = []、明文凭据 = []、非合成标识 = []**（命中数 **0**）。
- 全部标识为 `SYNTH-*` 合成串，无真实企业名 / 真实项目名 / 会议内容。
- ★ 扫描器 stdout 留档里的**仪器探针字面量已掩码**（`探针=<已掩码:…>`）——
  否则留档件自身会被同一 deny-list 扫成「命中」（命中项属仪器探针，非本席产物含真实数据）；
  原始未掩码 stdout 由本席实跑同命令即时产出，可原样复跑复核。

## 7. 证据清单口径：`SHA256SUMS-a1-binding.txt` 重建 + FAILED 如实登记

- 重建前实测：`cd /Users/mac/cangjie-fos-wt-a1 && shasum -a 256 -c docs/dd-v1-fos71/wp05-real-integration/a1-evidence/SHA256SUMS-a1-binding.txt`
  ⇒ **2 行 FAILED**（其余 10 行 OK）：
  1. `backend/src/cangjie_fos/services/dd_v1_requirement_service.py`（本轮授权域判定修复改写了本文件）
  2. `backend/tests/test_dd_v1_a1_project_binding.py`（本轮改写了该测试文件）
  ⇒ 失败原因：**指纹被本轮真实改动打破**（非产物缺失、非校验器失效）。
- 处置：**按真实产物重建**该清单（逐件当前真实 SHA-256），并在本清单内**如实登记**
  那 2 行 FAILED（旧指纹 + 失败原因 + 新指纹），**不得**为了让清单变绿而改判失败项。
- **既有轮次驱动脚本未改动**：`a1-binding-evidence-runner.py`、`a1-binding-run.log`、
  `a1-binding-targeted-tests.log`、`a1-binding-full-tests.log`、
  `a1-binding-baseline-compare.log`、`a1-binding-baseline-discriminating.log`、
  `pytest-wp-a1-binding-*.xml`、`A1-WP-A1-BINDING-EVIDENCE.md` 全部**逐字未动**
  （指纹与原清单一致）⇒ 上一轮 SHA256SUMS 清单**未被打破**。
- `SHA256SUMS-a1-evidence.txt`（18 项）与 `SHA256SUMS-wp05.txt`（20 项）**未受影响**：
  二者均不含 `SHA256SUMS-a1-binding.txt`，实测逐项 OK。

## 8. 范围与禁碰项核对

- 禁碰项命中数 = **0**：
  - `backend/uv.lock`：开工前既有改动（mtime `Oct 22 07:18`，sha256 `db2e4cfb6c230252aaef77056f7e7faaf1aed5232e927dfe69c9a2a87c724a94`）
    ⇒ 本轮**未改、未入库**，不进变更文件清单。
  - `docs/dd-v1-fos71/wp05-real-integration/a1-evidence/R554-A1-RECONCILIATION.md`
    （R554 只读核对件）：sha256 `4f1d8f8832403f875ef8da0ff4151b4dddc82b73173b2b632a2ec10dcdecafcb`
    ⇒ 与上一席记录**逐字一致**，**未删未改**、不入库。
- 未合并任何 PR、未开 PR、未 push、未动 FOS master/主线（`origin/master` 未动）、
  未改 #71 验收目标、未开正式入口、未追加 `data/authorizations.jsonl`、
  未接真实数据/真实凭据/真实企业材料/真实租户、未登录生产、
  未改生产开关/名册/台账/时钟/CI workflow、未解除生产冻结、未部署/发布网址、
  未新增费用、未新建调度/新台账、未新增验收门/分母/任务号、
  未打印或落盘明文凭据、未删证据。
- 未整机 `find` / `grep -r`；未读取或复制用户全局 Skills。
- 007 席现场（`/Users/mac/.gm-wt/tc-win-007-r47`）**零改动**（本席未在其工作树读写）。

## 9. 候选固化与提交方式

- 候选父提交：`e432e3bde23c0e68898a13e41bcb8a4c49ed0e15`（HEAD 未动，父不变）。
- 候选树：`git write-tree`（用**临时索引** `GIT_INDEX_FILE` 逐路径 add 变更文件，
  不污染工作树索引、不改动 HEAD、不提交）—— 见回执 `notes`。
- 提交方式：**本席不自行 commit / push**；产物落在工作区，
  **commit 由司仓运行时统一执行**（`artifacts.auto_commit=true`），
  **push 由司仓代执行**（Dot R66 授权口径：只 commit 不 push）。
  提交时须**逐路径 add**（禁止 `git add -A` / `commit -a`），
  以免把禁碰项 `backend/uv.lock` 与 `R554-A1-RECONCILIATION.md` 带入。
- 候选父提交：`e432e3bde23c0e68898a13e41bcb8a4c49ed0e15`（HEAD 未动，父不变）。
- 候选 commit SHA = **PENDING-司仓固化后回填**（席内不可预知：commit 含作者与时间戳；且回执锚点件内容取决于 result.json 的 sha256 ⇒ 席内亦不可自算）。
- 可稳定复算的候选标识 = **变更文件集合指纹**（逐件 SHA-256 清单 + 排序后整体 sha256），
  见司仓回执 result.json 的 `candidate.changed_set_fingerprint_sha256` 与逐件 `changed_files_sha256`；
  禁碰项命中数 = 0（`backend/uv.lock` 与 `R554-A1-RECONCILIATION.md` 均不在候选清单内）。
- 回执锚点：`a1-receipt-anchor-r73.txt`（记录 result.json / DONE 的 SHA-256）。
  该件**不在** `SHA256SUMS-a1-binding.txt` 内 —— 其内容取决于 result.json 的 sha256，
  而 result.json 又登记该清单的 sha256 ⇒ 自含循环，故外锚不入表，由司仓现场复算。
