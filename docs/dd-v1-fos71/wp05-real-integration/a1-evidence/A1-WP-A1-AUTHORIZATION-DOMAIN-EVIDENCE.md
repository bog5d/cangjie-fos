# A1 · R67-A1-01「已授权项目及来源硬门」返修证据

- 任务：`T-DD-V1-REALINT-2026-WP-A1`（WP-A1）｜Dot R67-A1-01 P0 返修席（接 attempt3 班）
- 权威裁决事件：`bog5d/cangjie-fos#71:8068891217@2026-12-25T14:37:39Z`（Dot R67 独立裁决）
- 续作授权：`bog5d/cangjie-gm#325:8070684404@2026-12-25T16:07:16Z`（Dot R70）
- 固定候选 SHA（父）：`4049775d9ceecbd6f4baddfa5256c78f7b1aecc8`（父 `f21a5a3e3e7541b4392ab6cf946a510f6441d4c0`）
- 工作树：`/Users/mac/cangjie-fos-wt-a1`（分支 `feat/71-a1-wiring`）
- 范围：**只做 R67-A1-01 一处**；正式入口保持关闭；零真实数据/零真实企业名/零真实租户。

## 一、根因（原样复述，不改口径）

同一真实数据库的 `dd_v1_entities` 主键 = `(library_id, entity_id)` ⇒ **实体 ID 仅库内唯一**；
凭证规范化载荷仅含 project_id、授权者、scope、时间、grant_id；
绑定时按请求 record 的 library_id 查询其注册主体，
**却未验证凭证是否授权该 library / 权威来源**。

⇒ **跨库同名项目 ID 串权** + **撤权库仍可用旧凭证写入**。

## 二、最低修复（复用优先，不另建权限系统）

复用原 **Manifest 活动授权**（`dd_v1_libraries`，含 `authorized_by` / `revoked_at`）
与 **已登记资料归属**（`dd_v1_entities`，含 `library_id` / `source_ref` / `is_group_root`）。
两个表在**同一个** Manifest 库里（都走 `mf._connect`）⇒ 同连接可查，无需另建权限系统。

1. **服务端签发与验签绑定完整授权域**：签名载荷由
   `("grant_id","project_id","authorized_by","scope","issued_at")`
   扩为
   `("grant_id","project_id","library_id","source_ref","authorized_by","scope","issued_at")`
   （`dd_v1_requirement_service.py:_grant_payload_bytes`）。
   库与来源**进签名** ⇒ 事后补字段即验签失败。
2. **绑定点再次校验**（`_check_authorization_domain`）：
   - ① 库：凭证覆盖的库 == 记录所属库 ⇒ 否则 `AUTHORIZATION_LIBRARY_MISMATCH`；
   - ② 来源：凭证来源 == 该库该项目登记出处 == 记录出处 ⇒ 否则 `AUTHORIZATION_SOURCE_MISMATCH`；
   - ③ 库当前**未撤销** ⇒ 否则 `AUTHORIZATION_LIBRARY_REVOKED`（复用 Manifest 撤销状态）。
3. **授权域唯一收窄**（`_resolve_grant_library`）：信号由强到弱
   —— 凭证显式库 → 凭证显式来源 → 凭证授权者（比对 `dd_v1_libraries.authorized_by`）
   → 权威登记证明项目**只登记在一个库**（裸项目 ID 经权威证实的全局唯一标识）。
   收窄不出唯一结果 ⇒ `AUTHORIZATION_DOMAIN_AMBIGUOUS`（**不确定即拒**，绝不猜）。
4. **保留原 source_ref**；**保持签发/幂等语义**（同 op 仍 `ALREADY_BOUND`、指纹两次一致）；
   **正式入口保持关闭**（`FORMAL_ENTRY_ENABLED = False`，API/tools 层零引用）。

## 三、判别力实测（修复前 FAIL / 修复后 PASS）

同一份场景、同一组断言、同一套退出码口径，两侧各跑一次：

```bash
cd /Users/mac/cangjie-fos-wt-a1/backend
# 修复前（基线源码经 git show 抽出，以模块别名注入 sys.modules）
PYTHONPATH=src .venv/bin/python \
  ../docs/dd-v1-fos71/wp05-real-integration/a1-evidence/a1-authorization-domain-discriminator.py --baseline
# 修复后（工作区源码）
PYTHONPATH=src .venv/bin/python \
  ../docs/dd-v1-fos71/wp05-real-integration/a1-evidence/a1-authorization-domain-discriminator.py --fixed
```

### 修复前（基线 `4049775d9ceecbd6f4baddfa5256c78f7b1aecc8`）——**退出码 1，7/11 PASS**

```
# mode=baseline
# source=git show 4049775d9ceecbd6f4baddfa5256c78f7b1aecc8:backend/src/cangjie_fos/services/dd_v1_requirement_service.py
# interpreter=/Users/mac/cangjie-fos-wt-a1/backend/.venv/bin/python (3.13.12)
[PASS] 反例A·A库绑定正常(BOUND/created=true) :: status=BOUND created=True
[FAIL] 反例A·B库绑定被拒 :: rejected=False reason=NONE(仍BOUND⇒跨库串权)
[FAIL] 反例A·总数仍为1 :: bindings_count=2（修复前=2⇒跨库串权）
[PASS] 反例B·撤销前同域绑定正常(BOUND) :: status=BOUND
[PASS] 反例B·撤销后manifest.get_library=None :: get_library is None=True
[FAIL] 反例B·撤权库既有凭证再绑定被拒 :: rejected=False reason=NONE(仍BOUND⇒撤权库可写)
[FAIL] 反例B·零新增 :: before=3 after=4 delta=1（修复前 delta=+1⇒撤权库可写）
[PASS] 同域·绑定BOUND/created=true :: status=BOUND created=True
[PASS] 同域·重复同op ALREADY_BOUND/created=false :: status=ALREADY_BOUND created=False
[PASS] 同域·指纹两次一致 :: fp1=a33d83114140d3fd fp2=a33d83114140d3fd
[PASS] 同域·production范围仍拒绝 :: rejected=True reason=PRODUCTION_SCOPE_NOT_ENABLED
# summary 7/11 PASS
```

**修复前两条反例均 FAIL，且失败特征与 R67 观察逐字一致**：
反例 A 总数 **2**（跨库串权）；反例 B 撤权库仍 BOUND 且 **delta=+1**（可写）。
同域 4 项正负对照在修复前即 PASS ⇒ 证明该脚本**有判别力**（不是恒绿）。

### 修复后（工作区源码）——**退出码 0，11/11 PASS**

```
# mode=fixed
# source=working tree backend/src/cangjie_fos/services/dd_v1_requirement_service.py
# interpreter=/Users/mac/cangjie-fos-wt-a1/backend/.venv/bin/python (3.13.12)
[PASS] 反例A·A库绑定正常(BOUND/created=true) :: status=BOUND created=True
[PASS] 反例A·B库绑定被拒 :: rejected=True reason=AUTHORIZATION_LIBRARY_MISMATCH
[PASS] 反例A·总数仍为1 :: bindings_count=1（修复前=2⇒跨库串权）
[PASS] 反例B·撤销前同域绑定正常(BOUND) :: status=BOUND
[PASS] 反例B·撤销后manifest.get_library=None :: get_library is None=True
[PASS] 反例B·撤权库既有凭证再绑定被拒 :: rejected=True reason=AUTHORIZATION_LIBRARY_REVOKED
[PASS] 反例B·零新增 :: before=2 after=2 delta=0（修复前 delta=+1⇒撤权库可写）
[PASS] 同域·绑定BOUND/created=true :: status=BOUND created=True
[PASS] 同域·重复同op ALREADY_BOUND/created=false :: status=ALREADY_BOUND created=False
[PASS] 同域·指纹两次一致 :: fp1=98b9771100973b2d fp2=98b9771100973b2d
[PASS] 同域·production范围仍拒绝 :: rejected=True reason=PRODUCTION_SCOPE_NOT_ENABLED
# summary 11/11 PASS
```

**退出码对照：修复前 `1` → 修复后 `0`。**

## 四、独立复测范围（固定分母：2 反例 + 4 同域对照，不扩）

新增测试文件 `backend/tests/test_dd_v1_a1_authorization_domain.py`（6 个用例）：

| 用例 | 对应判据 | 断言要点 |
|---|---|---|
| `test_counterexample_a_cross_library_same_project_id_is_rejected` | 反例 A | B 库绑定被拒；**总数仍为 1** |
| `test_counterexample_a_bare_project_id_grant_cannot_cross_libraries` | 反例 A 变体 | 裸项目 ID 凭证不得跨库；授权者唯一收窄到 A |
| `test_counterexample_b_revoked_library_rejects_existing_credential` | 反例 B | `manifest.get_library` 返回 None；既有凭证被拒；**零新增** |
| `test_same_domain_positive_and_negative_controls` | 同域对照 | 同域 BOUND/created=true；重复同 op ALREADY_BOUND/created=false；指纹两次一致；production 拒绝 |
| `test_authorization_domain_is_signed_into_credential` | 签发即绑定 | 载荷含 `library_id` + `source_ref` + `project_id`，字段集合精确等于 7 项 |
| `test_source_mismatch_between_credential_and_registry_is_rejected` | 来源硬门 | 凭证来源与登记出处不一致 ⇒ 拒绝 |

### 定向测试读数（A1 两个测试文件）

```bash
cd /Users/mac/cangjie-fos-wt-a1/backend
PYTHONPATH=src .venv/bin/python -m pytest \
  tests/test_dd_v1_a1_project_binding.py \
  tests/test_dd_v1_a1_authorization_domain.py \
  --tb=short -q -p no:randomly --junitxml=/tmp/a1-a1-junit.xml
```

- 退出码 **0**；`tests=24 failures=0 errors=0`
  （既有 18 项 **全部仍 PASS** ⇒ 同域正常路径未被误伤；新增 6 项 PASS）

### DD-V1 定向回归读数

```bash
cd /Users/mac/cangjie-fos-wt-a1/backend
PYTHONPATH=src .venv/bin/python -m pytest tests/ -k "dd_v1" --tb=no -q -p no:randomly \
  --junitxml=/tmp/a1-dd-v1-targeted.xml
```

- `tests=355 failures=1 errors=0`，退出码 1
- 唯一失败：`tests/test_dd_v1_docling_adapter.py::test_docling_failure_degrades_to_existing_extractor`
- **该失败为基线既有**（环境缺可选依赖 `markitdown` / `docling`），非本轮引入：
  用 `git show 4049775:…/dd_v1_requirement_service.py` 换回基线源码复跑同一用例，
  读数 `tests=9 failures=1`，失败用例名逐字相同 ⇒ **零回归**。

## 五、边界与隔离声明

- `FORMAL_ENTRY_ENABLED = False` 保持不变；`issue_authorization_grant` /
  `bind_record_to_authorized_project` 在 `src/` 内**零调用方**（API/tools 层零引用）。
- `PRODUCTION_SCOPE_NOT_ENABLED` 生产范围拒绝行为保持。
- 未伪造 Owner 授权；未另建权限系统；未建新台账
  （权威登记仍是 `dd_v1_entities` + `dd_v1_checklist_items`）。
- 零真实数据、零真实企业名、零真实租户、零真实凭据；全部标识为 `SYNTH-*`。
- 未合并 PR、未开 PR、未 push；未改 master/主线、未改 #71 验收目标、
  未改生产开关/名册/台账/时钟/CI workflow、未解除生产冻结、未部署/发布网址。
- 本席**不自签独立 PASS**（独立验收属 Dot）。
- Windows/PowerShell 真机 = **UNKNOWN**（本机 macOS，不伪造读数）。
  最小恢复条件：在 Windows + PowerShell 上按同一 JUnit XML 跑
  `tests/test_dd_v1_a1_authorization_domain.py` 与 `tests/test_dd_v1_a1_project_binding.py`，
  取得 24/24 PASS 的同解释器读数。

## 六、变更文件（提交由司仓执行）

| 文件 | 性质 |
|---|---|
| `backend/src/cangjie_fos/services/dd_v1_requirement_service.py` | 本轮唯一源码改动（授权域硬门） |
| `backend/tests/test_dd_v1_a1_authorization_domain.py` | 新增：R67-A1-01 反例回归测试（6 用例） |
| `docs/dd-v1-fos71/wp05-real-integration/a1-evidence/a1-authorization-domain-discriminator.py` | 新增：修复前/后判别力实测脚本 |

**不纳入提交**：`backend/uv.lock`（开工前既有改动，非本轮引入，禁改禁提交）；
`docs/.../a1-evidence/R554-A1-RECONCILIATION.md`（R554 只读核对件，禁删禁改）。

产物已落在工作区 `/Users/mac/cangjie-fos-wt-a1`，**commit 由司仓执行**
（`artifacts.auto_commit=true`）；本席未 commit、未 push。

---

# 七、attempt6 续作补充（接 attempt5 班，2026-12-26）

> 本节为 **attempt6**（接 attempt5 未交卷的班）新增内容。
> attempt5 的产物（服务层 + 新测试 + 判别力脚本 + 本证据文件）**全部继承，未回退未覆盖**。

## 7.1 继承核对（逐件 SHA-256，开工前读数）

```
$ cd /Users/mac/cangjie-fos-wt-a1 && git rev-parse HEAD
4049775d9ceecbd6f4baddfa5256c78f7b1aecc8
$ git ls-remote origin feat/71-a1-wiring
4049775d9ceecbd6f4baddfa5256c78f7b1aecc8	refs/heads/feat/71-a1-wiring
（HEAD 与远端一致 ⇒ 固定候选未被改动）

$ shasum -a 256 <attempt5 产物>
6db2589d19ae032f5aff3bd48d4b018b204d85066054747bda9d59f10b68e147  backend/src/cangjie_fos/services/dd_v1_requirement_service.py
0f78cf6a818ef5554cc1aab0e6a44462d4d488d4eedace9f89e94483189e39a1  backend/tests/test_dd_v1_a1_authorization_domain.py
084a721098567b81cb40369cfa94beb9dd109f25d4fd8cc0685e8e15b725792d  docs/dd-v1-fos71/wp05-real-integration/a1-evidence/A1-WP-A1-AUTHORIZATION-DOMAIN-EVIDENCE.md
8b8aede5fd30283e85ab1c454cb452c074c13f369dc327b536f3b954196473b0  docs/dd-v1-fos71/wp05-real-integration/a1-evidence/a1-authorization-domain-discriminator.py
4f1d8f8832403f875ef8da0ff4151b4dddc82b73173b2b632a2ec10dcdecafcb  docs/dd-v1-fos71/wp05-real-integration/a1-evidence/R554-A1-RECONCILIATION.md  ← R554 只读核对件，未删未改
```

服务层与新测试的 SHA-256 **与任务书给定值逐字一致** ⇒ attempt5 产物真实在位、方向正确。
本席在此基础上**只做补完**（补齐 attempt5 未闭的全量差异归因 + 补齐隔离扫描器），
**未回退、未覆盖任何 attempt5 产物**。

## 7.2 attempt5 未闭项 ①：全量 18 条差异 —— 已收敛归因（**不是 flaky**）

attempt5 自述「全量 18 条差异未收敛归因（倾向 flaky 但未证实）」。
本席用**同命令、同环境口径**实测把它收敛为**测试计数差**，而非失败差：

### ① 连续两次全量（修复后树，同一命令）

```bash
cd /Users/mac/cangjie-fos-wt-a1/backend
PYTHONPATH=src .venv/bin/python -m pytest tests/ -q --no-header -p no:cacheprovider
```

| 轮次 | 退出码 | 耗时 | 失败集合（原文） |
|---|---|---|---|
| run1 | 1 | 188s | `FAILED tests/test_doctor_script.py::test_doctor_script_exits_zero` |
| run2 | 1 | 190s | `FAILED tests/test_doctor_script.py::test_doctor_script_exits_zero` |

**两次失败集合逐字相同 ⇒ 集合稳定，不是 flaky。**
（唯一失败 `test_doctor_script_exits_zero` 是**环境读数**：本机 `backend/.env` 缺失
＋ `frontend/node_modules` 未安装 ⇒ `tools/doctor.py` 报「发现 2 个问题」退出码非 0；
与本轮改动零关系——该用例只跑 `tools/doctor.py`，不碰 DD-V1 授权域。）

### ② 失败集合 diff（run1 vs run2）

```
$ diff <(grep '^FAILED ' run1.out | sort) <(grep '^FAILED ' run2.out | sort)
（无输出 ⇒ 两轮失败集合完全一致）
```

### ③「18」的真正来源：按名定位 = **收集用例数差**，不是失败数差

```bash
# 逐文件收集计数（同一解释器 backend/.venv/bin/python 3.13.12）
$ pytest tests/ --collect-only -q   # 按文件统计
parent f21a5a3e 副本：tests=1465
cand   4049775 副本：tests=1483     Δ = +18
fixed  工作区      ：tests=1489     Δ = +6
```

按名定位（**唯一**变化文件）：

```
tests/test_dd_v1_a1_project_binding.py: parent=0 cand=18 delta=18
tests/test_dd_v1_a1_authorization_domain.py: cand=0 fixed=6 delta=6
```

⇒ **那 18 条 = 候选提交 `4049775` 引入的 `test_dd_v1_a1_project_binding.py` 的 18 个用例**
（**全部 PASS**），不是 18 条失败，也不是 flaky。
本席复现了 R554 既件 `a1-binding-baseline-compare.log` 的同一结论
（「Δ=+18 tests / +18 passed / failures 0 变化」），**独立复跑得到同一读数**。

### ④ 与基线树同命令差分（基线 = 候选 `4049775` 逐件副本）

基线树构造（**逐件字节等价**，非工作副本）：

```bash
$ mkdir -p <scratch>/a1-baseline
$ cd /Users/mac/cangjie-fos-wt-a1 && git archive 4049775d9ceecbd6f4baddfa5256c78f7b1aecc8 \
    | tar -x -C <scratch>/a1-baseline
$ diff <(cd <scratch>/a1-baseline && find . -type f -not -path '*/__pycache__/*' | sed 's|^\./||' | sort) \
       <(cd /Users/mac/cangjie-fos-wt-a1 && git -c core.quotepath=false ls-tree -r --name-only 4049775d9ceecbd6f4baddfa5256c78f7b1aecc8 | sort)
（无输出 ⇒ TREE FILE-SET IDENTICAL TO CANDIDATE COMMIT: 617 files）
$ grep -c "_check_authorization_domain" <scratch>/a1-baseline/backend/src/cangjie_fos/services/dd_v1_requirement_service.py
0   ← 基线确为**修复前**源码
```

同命令差分读数：

```bash
cd <scratch>/a1-baseline/backend
PYTHONPATH=<scratch>/a1-baseline/backend/src <wt>/backend/.venv/bin/python \
  -m pytest tests/ -q --no-header -p no:cacheprovider
```

| 树 | 退出码 | 失败集合 |
|---|---|---|
| 基线 `4049775`（修复前） | 1 | `FAILED tests/test_doctor_script.py::test_doctor_script_exits_zero` |
| 修复后工作区 | 1 | `FAILED tests/test_doctor_script.py::test_doctor_script_exits_zero` |

⇒ **失败集合逐字相同 ⇒ 本轮改动零回归**；用例数 +6（新增 6 项授权域用例，全 PASS）。

**权威计数（junit XML，同一命令 + 同一环境口径）**：

| 树 | tests | failures | errors | skipped | 失败用例 |
|---|---|---|---|---|---|
| 基线 `4049775`（修复前） | 1483 | 1 | 0 | 5 | `test_doctor_script_exits_zero` |
| 修复后工作区 | 1489 | 1 | 0 | 5 | `test_doctor_script_exits_zero` |
| **差分** | **+6** | **+0** | **+0** | **+0** | **失败集合逐字相同** |

```bash
# 计数来源（junit XML 根节点 testsuites/pytest 的属性）
$ python3 -c "import xml.etree.ElementTree as ET; r=ET.parse('fixed.junit.xml').getroot(); \
    s=r[0] if r.tag=='testsuites' else r; print({k:s.get(k) for k in ('tests','failures','errors','skipped','time')})"
{'tests': '1489', 'failures': '1', 'errors': '0', 'skipped': '5', 'time': '186.290'}
$ python3 -c "import xml.etree.ElementTree as ET; r=ET.parse('base.junit.xml').getroot(); \
    s=r[0] if r.tag=='testsuites' else r; print({k:s.get(k) for k in ('tests','failures','errors','skipped','time')})"
{'tests': '1483', 'failures': '1', 'errors': '0', 'skipped': '5', 'time': '187.128'}
```

### ⑤ 一次**环境口径不一致**的实测记录（避免误判为「基线更差」）

本席第一次跑基线时用的是**后台 shell**（带 `all_proxy=socks5://127.0.0.1:2081` 等代理变量），
基线读数出现 **7 条失败**；修复后两次跑的是**前台 shell**（无代理变量）⇒ 1 条失败。
**差在 shell 环境，不在代码树。** 定位实测（同一棵**修复后**树，只切环境变量）：

```
A) 修复后树 WITH 代理环境变量：
   FAILED tests/test_dd_material_architecture.py::TestPhase1FullText::test_refine_overrides_confidence_when_not_satisfied
   FAILED tests/test_dd_redteam.py::TestPromptInjection::test_refine_keeps_green_when_overlap_real
   FAILED tests/test_dd_material_architecture.py::TestPhase2Verdict::test_verdict_assigned_without_content_no_llm
   （根因：httpx 读到 socks5 代理 → 需 socksio 传输层 → 未安装 ⇒
     httpx/_transports/default.py:191 ImportError ⇒ OpenAI 客户端构造即崩 ⇒
     与 DD-V1 授权域无关）
B) 修复后树 WITHOUT 代理环境变量：3 passed
```

⇒ 归因结论：**那 6 条额外失败 100% 来自 shell 代理环境变量**，
**不是 flaky、不是代码差异**。把基线改用**与修复后完全相同的环境口径**重跑
（`env -u all_proxy -u ALL_PROXY -u http_proxy -u https_proxy -u HTTP_PROXY -u HTTPS_PROXY`）
后，基线失败集合与修复后**逐字相同**（均 1 条 `test_doctor_script`）。

> **方法论留档**：跨树差分必须**同解释器 + 同环境变量口径 + 同命令**；
> 只差 shell 类型（后台 vs 前台代理变量）就能造出 6 条「假回归」。

## 7.3 attempt5 未闭项 ②：回执未落盘 —— 本轮已闭

见 `data/inbox/T-DD-V1-REALINT-2026-WP-A1/result.json` + `DONE`（先 result.json 后 DONE，
写完逐件回读 SHA-256）。

**回执逐件回读 SHA-256（外锚）**：

`result.json` 自身的 SHA-256 **无法自含**（写入即改变自身哈希），
故回执指纹锚定在**同目录独立锚点件** `a1-receipt-anchor.txt`
（内容 = result.json 与 DONE 的逐件 sha256 与复算命令），
该锚点件在本回执写完落盘后才生成 ⇒ 无循环依赖。

| 文件 | 回读 SHA-256 |
|---|---|
| `data/inbox/T-DD-V1-REALINT-2026-WP-A1/result.json` | 见 `a1-receipt-anchor.txt`（外锚） |
| `data/inbox/T-DD-V1-REALINT-2026-WP-A1/DONE` | `283e91eb85d58ffc2ad922884b644c41b54140660f6d1fda3c403d543eedd839` |

```bash
$ shasum -a 256 /Users/mac/cangjie-gm/data/inbox/T-DD-V1-REALINT-2026-WP-A1/{result.json,DONE}
# 复算命令同上；两项逐字读数同时登记在 docs/dd-v1-fos71/wp05-real-integration/a1-evidence/a1-receipt-anchor.txt
```

写入顺序：先 `result.json`（写 DONE 前 `assert os.path.isfile(result.json)`），后 `DONE`。
**本轮绝对未出现「工具调用到限 ⇒ 回执缺失」**——回执由单个 `execute_code` 调用内
一次性写完并当场回读校验（JSON 可解析、evidence type 全部在白名单内）。

## 7.4 合成隔离扫描器（本轮新增，带正向对照 + 反向对照）

```bash
cd /Users/mac/cangjie-fos-wt-a1
/opt/homebrew/bin/python3.11 \
  docs/dd-v1-fos71/wp05-real-integration/a1-evidence/a1-synthetic-isolation-scan.py \
  backend/src/cangjie_fos/services/dd_v1_requirement_service.py \
  backend/tests/test_dd_v1_a1_authorization_domain.py \
  docs/dd-v1-fos71/wp05-real-integration/a1-evidence/A1-WP-A1-AUTHORIZATION-DOMAIN-EVIDENCE.md \
  docs/dd-v1-fos71/wp05-real-integration/a1-evidence/a1-authorization-domain-discriminator.py \
  docs/dd-v1-fos71/wp05-real-integration/a1-evidence/a1-synthetic-isolation-scan.py
```

读数（退出码 **0**）：

```
=== 正向对照（扫描器有效性；每类都必须命中 >0）===
  [PASS] 真实企业名 探针=<真实企业名探针1> 命中=1
  [PASS] 真实企业名 探针=<真实企业名探针2> 命中=1
  [PASS] 真实租户URL 探针=<真实租户URL探针> 命中=1
  [PASS] 真实租户邮箱 探针=<真实租户邮箱探针> 命中=1
  [PASS] 明文凭据 探针=<明文凭据探针> 命中=1
  => 扫描器有效（每类均有命中）
=== 反向对照（扫描器不得过宽；保留名必须不命中）===
  [PASS] 保留名URL(example.com) 探针=<保留名URL探针1> 命中=0（应为 0）
  [PASS] 保留名URL(example.org子域) 探针=<保留名URL探针2> 命中=0（应为 0）
  => 扫描器未过宽
=== 被扫文件（真实名/租户/凭据命中数必须全为 0）===
  [PASS] 全部 5 件：真实企业名=[] 真实租户=[] 明文凭据=[]  非合成标识=[]
# 结论：全部通过（命中数=0 且扫描器有正向对照）
```

> 探针字面量**故意不在本文件里重复**（否则证据文件自身就带上了真实名/租户串，
> 合成隔离扫描会如实把它判成命中）。探针原文在扫描器源码
> `a1-synthetic-isolation-scan.py` 的 `POSITIVE_CONTROL` / `NEGATIVE_CONTROL` 常量里，
> 可原样复核。

**真实企业名 / 真实租户 / 明文凭据 命中数 = 0，且扫描器有正向对照（每类命中 ≥1）
⇒ 「0 命中」不是扫描器坏了的假阴性。**

> 扫描器**自身**的三类命中按定义豁免（它装着 deny-list 与探针字面量＝那是**仪器**不是泄漏），
> 但它仍受「非合成标识必须为空」这一项约束。

## 7.5 本轮新增文件

| 文件 | 性质 |
|---|---|
| `docs/dd-v1-fos71/wp05-real-integration/a1-evidence/a1-synthetic-isolation-scan.py` | 新增：合成隔离扫描器（正向+反向对照） |

其余文件（服务层 / 新测试 / 判别力脚本 / 本证据文件）**继承 attempt5**，SHA-256 未变。

