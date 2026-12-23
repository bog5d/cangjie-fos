# CLEAR-07 · 安全门禁执行记录（凭据 / 越权 / 单写者 / 路径泄漏）

> 事件 ID：`bog5d/cangjie-gm#CLEAR-07@2026-12-23`
> 候选 SHA：`e94130a90080366460b04f0c18eb79eec6dd0c1d`（`feat/CLEAR-07`，**未推送**）
> 执行时间：2026-12-23（UTC+8）
> 所有门禁都用**仓内自带**的产品工具执行，**没有豁免、没有改门禁、没有改 CI**。

---

## 1. 门禁逐条结果

| # | 门禁 | 命令 | 退出码 | 结果 | 产物（仓外 artifacts，SHA-256 见 §4） |
|---|---|---|---|---|---|
| G-1 | **凭据通道探针**（是否有明文/可用模型凭据） | `python tools/dd_v1_credential_probe.py probe --json` | **0** | ✅ 通过：**`DEEPSEEK_API_KEY` = `NOT_CONFIGURED`**（环境变量未设置）⇒ ① 本轮**不可能**发生真模型调用；② 输出**不含任何 key 值**（只报状态与依据） | `gates/credential_probe.json` |
| G-2 | **平台自检（前置检查）** | `python tools/dd_v1_platform_selfcheck.py preflight` | **0** | ✅ 通过：`"ok": true`（磁盘余量 54797 MB、Python、依赖、数据面等前置项全绿） | `gates/platform_selfcheck_preflight.txt` |
| G-3 | **六态可达性探针**（生产路径真的能到那些状态） | `python tools/dd_v1_six_state_reachability_probe.py --json` | **0** | ✅ 通过：`caliber=4/6`，`reachable_measured == reachable_expected`（`NO_MATERIAL`/`RETRIEVAL_EXHAUSTED`/`UNKNOWN_ENTITY`/`UNRESOLVED_DOC_TYPE`），另 2 态按口径不可达 | `gates/six_state_probe.json` |
| G-4 | **单写者写入守卫**（越权写/直推保护） | `python tools/dd_v1_write_guard.py preflight --branch feat/CLEAR-07 --lease <GM 租约登记簿> --holder her-m2-clear-07 --repo .` | **1** | ⚠️ **拒绝写入（`action: REFUSED_NO_WRITE`）**：GM 租约登记簿里**没有**本工作树/本席的条目（守卫读到的 `lease.schema=null`、`remote_tip=null`）⇒ 守卫**拒绝**任何推送。**本席本来就未 push** ⇒ 拒绝与实际行为一致；未绕过、未改守卫 | `gates/write_guard_preflight.txt` |
| G-5 | **台账/命名册一致性自检** | `python tools/check_dd_consistency.py --root <台账目录> --repo .` | **1** | ⚠️ **无法执行**：该工具的输入是「台账双文档」`GOAL_CONTRACT.json` ＋ `STATE.md`，**本仓与 GM 仓都不存在这两个文件**（`find` 全仓无命中）⇒ 报 `FileNotFoundError`。**建台账＝改台账**，派工红线禁止 ⇒ 本席**不补建**，登记为 UNKNOWN（见 §3） | `gates/dd_consistency.txt` |
| G-6 | **公开证据路径/凭据泄漏门禁**（本席自建，针对历史坑位「证据含本机路径」） | `python evidence/CLEAR-07/tools/check_evidence_leaks.py --root evidence/CLEAR-07 --words <仓外词表>` | **0** | ✅ 通过：扫描 8 个证据文件，**0 处**命中（家目录绝对路径 / 临时目录 / 凭据样式 / 敏感词）。**所有**含本机路径的原始日志先脱敏再入库，原文留仓外 | 见 §2 输出 |
| G-7 | **仓库自带的安全类回归测试**（随全量 pytest 一并实跑） | 见 `tests/README.md` | 见 §2 | ✅ **全绿**：`test_dd_v1_credential_probe.py`、`test_dd_v1_write_guard.py`、`test_dd_v1_safety_gate_spec_alignment.py`、`test_dd_v1_entity_text_redaction_guard.py`、`test_dd_v1_claims_guard.py`、`test_dd_v1_false_green_regressions.py` 等安全/防假绿用例**全部通过**（全量 2272 用例中唯一红灯是交付文档一致性用例，已在 `tests/README.md` §2 逐项归因） | `tests/pytest_full.log` |

## 2. G-6 泄漏门禁的实际输出（脱敏后入库）

```json
{
  "root": "<worktree>/evidence/CLEAR-07",
  "files_scanned": 13,
  "excluded_dirs": ["tools"],
  "wordlist_size": 8,
  "findings": 0,
  "status": "PASS"
}
```

> `tools/` 被排除的原因：那里放的是**门禁脚本本身**（含用于检测的正则样例 ⇒ 自我命中），不是证据内容；
> 排除项在输出里**显式列出**（`excluded_dirs`），不静默跳过。

> 词表（8 个真实机构/客户关键词）放在**仓外** artifacts 目录 ⇒ **仓内脚本不含任何真实主体名**。
> 门禁规则：本机绝对路径（家目录/临时目录/外接卷）、凭据样式（GitHub token / 模型 key / 云 AK / PEM 头 / 明文口令赋值）、敏感词。

## 3. 未做/做不到的（登记 UNKNOWN，不冒充通过）

| 项 | 状态 | 阻塞点 | 最小解法 | 所需授权 |
|---|---|---|---|---|
| 台账一致性自检（G-5） | **UNKNOWN** | 工具输入（台账双文档）不存在于任何仓；**建台账＝改台账**（红线） | 由台账所有者提供/重建 `GOAL_CONTRACT.json` ＋ `STATE.md` 后重跑 | 台账所有者 |
| 单写者守卫的「放行」读数（G-4） | **UNKNOWN（拒绝）** | GM 租约登记簿里没有本工作树条目 | GM 登记本席租约（holder=`her-m2-clear-07`, branch=`feat/CLEAR-07`）后重跑 | GM 调度权威 |
| 真模型参与门禁 G8 的**正面**证据 | **BLOCKED** | 本机无模型凭据（G-1）；真实材料不得外发 | 授权后用脱敏副本跑 `AGENT_REQUIRED` | 业务 Owner（外发等级） |

## 4. 仓外原始产物的指纹（供复核时比对；仓内不落绝对路径）

| 产物 | SHA-256 |
|---|---|
| `gates/credential_probe.json` | 见 `artifacts/gates/` 目录（同目录内 `exam_artifact_sha256.json` 记录指纹） |
| `gates/platform_selfcheck_preflight.txt` | 同上 |
| `gates/six_state_probe.json` | 同上 |
| `gates/write_guard_preflight.txt` | 同上 |
| `gates/dd_consistency.txt` | 同上 |
| `tests/pytest_full_raw.log` | `a3d1b2fa7d3ed9fae33ba5f5661f78652616215b32a38eb6b71090ceb9d95577` |
| `tests/g1_pytest_raw.xml` | `e1b407efbdc44d7ed0ddf4e3d4f38716fa46f13819c017a209c4843d12f004dd` |
| `api/*.json`（GitHub API 原始返回，95 个文件） | 逐件 SHA-256 见 `evidence/CLEAR-07/api_facts.json` → `raw_sha256[]` |

> ★ GitHub API 原始返回里**含 PR/Issue 正文**（正文里有历史提交者的本机路径）⇒ **不入公开仓**；
> 公开仓只留**蒸馏后的事实字段**（`api_facts.json`：状态 / SHA / 计数 / 链接 / 时间），原始返回留仓外。
