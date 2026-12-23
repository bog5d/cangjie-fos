# CLEAR-07 · 真实测试与安全验证（分母 3 的证据）

> 事件 ID：`bog5d/cangjie-gm#CLEAR-07@2026-12-23`
> 候选 SHA：`e94130a90080366460b04f0c18eb79eec6dd0c1d`（`feat/CLEAR-07`）
> 运行环境：本机 macOS ＋ 后端依赖环境（`langchain_core` / `markitdown` / `pytest 9.0.3` / `tesseract`（含 `chi_sim`））

---

## 1. 实际执行的测试（命令 + 完整输出 + 退出码）

**命令（与 CI `.github/workflows/ci.yml` 的 `test` job 同一口径）**：

```bash
cd backend
export CANGJIE_PITCH_COACH_ROOT=/tmp/mock_pitch_coach
export CANGJIE_DRY_RUN=true
mkdir -p /tmp/mock_pitch_coach/src
<后端依赖环境>/bin/python -m pytest tests/ --ignore=tests/test_doctor_script.py \
    -q --tb=short --junit-xml=<worktree>/evidence/CLEAR-07/tests/g1_pytest.xml
echo "PYTEST_EXIT=$?"
```

**结果（真实输出，未做任何删改）**：

| 项 | 值 |
|---|---|
| 退出码 | **1**（`PYTEST_EXIT=1`，见 `pytest_full.log` 末行） |
| 用时 | **378.188 s** |
| 用例总数 | **2272**（JUnit XML `tests="2272"`） |
| 通过 | **2271**（`failures=1`） |
| 失败 | **1**（见 §2 逐项归因） |
| 错误 | 0 |
| 跳过 | 8 |
| 导入来源自检 | 日志首行 `cangjie_fos from: <worktree>/backend/src/cangjie_fos/__init__.py` ⇒ 测的**就是本候选分支的代码**（不是别的 worktree 的包） |

**证据文件**：

| 文件 | 内容 | 说明 |
|---|---|---|
| `evidence/CLEAR-07/tests/pytest_full.log` | 完整 stdout（2272 用例的逐点进度 + 失败详情 + 汇总 + `PYTEST_EXIT=1`） | **脱敏副本**：只把本机绝对路径换成 `<home>`/`<worktree>`，文件头记录原文 SHA-256 `a3d1b2fa7d3ed9fae33ba5f5661f78652616215b32a38eb6b71090ceb9d95577`；原文留在仓外 artifacts 目录 |
| `evidence/CLEAR-07/tests/g1_pytest.xml` | JUnit XML（机器可解析：tests/failures/errors/skipped/time） | 同上脱敏；原文 SHA-256 `e1b407efbdc44d7ed0ddf4e3d4f38716fa46f13819c017a209c4843d12f004dd` |

> ★ 为什么 CI 里 `--ignore=tests/test_doctor_script.py`：**照抄 CI 的口径**（该用例断言 `doctor.py` 退出码为 0，而本机**没有** `backend/.env`、**没有** `frontend/node_modules` ⇒ 该断言依赖本机环境配置，不依赖代码正确性）。
> 本席**没有**为了让数字好看而删改任何用例、**没有** `-k` 过滤、**没有** `--lf`/`-x` 提前退出。

## 2. 唯一红灯的逐项归因（不归为「历史故障」，给出可复算的根因）

**红灯用例**：`backend/tests/test_dd_v1_delivery_doc_consistency.py::test_gate_report_handoff_selfcheck_matches_current_files`

**断言内容**（日志原文）：

```
AssertionError: 门禁报告的 handoff_sha256_selfcheck 与当前交接包不一致（证据自证失效）：
BLOCKED-清单.md: 报告 fe555ecf4796 ≠ 实际 c9c3cc6c1fd7；
README.md: 报告 786f2ec07899 ≠ 实际 44228eca3f39；
SHA256SUMS: 报告 9386b47c20f4 ≠ 实际 322ce56eb3a9；
兼容性清单.md: 报告 7f0c9e19e265 ≠ 实际 1c99cc8378d6；
复跑命令.md: 报告 306ba9f6712e ≠ 实际 40e0a2316e93；
版本锚点.md: 报告 695e8f747d61 ≠ 实际 0d1fc0e00804
```

**根因（可复算，用 git plumbing 证明，未改任何文件）**：

1. 该用例把**仓内**的机器门禁报告 `.audit/gate-runs/门禁报告.json` 的 `handoff_sha256_selfcheck`
   与**当前**交接包 `docs/dd-v1-fos71/ddv1-auto-test-suite/handoff/` 的逐件 SHA256 对比。
2. 报告里的 `handoff_sha256_selfcheck` 记录的是**交接包改动前**的旧指纹（报告自身 `git_sha=a7984649d014`）；
   交接包后来被改过而报告没有重算 ⇒ **自证失效**。
3. **这不是本席集成造成的**：用 `git show` 逐件比对 **PR#87 自己的 tree**（`7c5499f3164d…`），
   得到**完全相同**的 6 处不一致：

   ```
   == PR#87 head 7c5499f3（报告 git_sha=a7984649d014）==
      BLOCKED-清单.md   report=fe555ecf4796 actual=c9c3cc6c1fd7 MISMATCH
      README.md         report=786f2ec07899 actual=44228eca3f39 MISMATCH
      SHA256SUMS        report=9386b47c20f4 actual=322ce56eb3a9 MISMATCH
      兼容性清单.md      report=7f0c9e19e265 actual=1c99cc8378d6 MISMATCH
      复跑命令.md        report=306ba9f6712e actual=40e0a2316e93 MISMATCH
      版本锚点.md        report=695e8f747d61 actual=0d1fc0e00804 MISMATCH
   ```

   ⇒ **PR#87 交付物内部自相矛盾**（它的机器报告与它自己的交接包对不上），本席**逐位原样继承**（432/433 文件相同）⇒ 红灯被**忠实复现**。
4. **在基线上该用例不是红而是「跳过」**：基线 `f6c57e514ac1…` 里**没有** `.audit/gate-runs/门禁报告.json`
   （`git cat-file -e f6c57e514ac1:.audit/gate-runs/门禁报告.json` ⇒ *路径不在该提交中*），
   而用例的 fixture 写明「报告文件不存在 ⇒ `pytest.skip`」⇒
   **本席的继承把一个「静默跳过」变成「显式红灯」** —— 这是**暴露**，不是**制造**。
5. **为什么本席没有就地修**：试过用仓内产品工具重算（`dd_v1_exam_suite.py gate --runs .audit/gate-runs`），
   结果**把 G4 从 PASS 变成 FAIL**（`NO_RUN_FOR_EXAM_C`：仓内 `.audit/gate-runs/` **没有**考试 C 的规则基线运行产物，
   原报告是在含 C 运行的另一个 runs 目录里评出来的）。
   ⇒ 重算会**用一份更差的报告覆盖原证据**（少一道 PASS），属「改证据/降读数」⇒ **本席不做**，
   登记为待授权动作（§3）。

**最小解法（下一席/授权人可执行）**：用**与原评估相同的 runs 目录**（含考试 C 的 `RULE_ONLY` 运行 `20261030T152227Z`）重跑
`python tools/dd_v1_exam_suite.py gate --runs <原 runs 目录> --out .audit/gate-runs/门禁报告.json`，
使报告的 `handoff_sha256_selfcheck` 与当前交接包逐位一致；**同时**保留旧报告（产品既有约定：「旧读数不删除，另存一份差异说明」）。
**所需授权**：仓库授权人（改 `.audit/` 交付证据）+ 提供原 runs 目录的一方。

**结论**：本轮测试**实际执行**（2272 用例，378 s，退出码 1），**1 红灯已逐项归因到「被继承资产 PR#87 的交付物内部不一致」**，
并给出可复算证据与最小解法；**未**以「历史故障」三个字搪塞，**未**为凑绿而删用例或改门禁。

## 3. 本轮未做（登记为待办，不是已完成）

| 项 | 状态 | 原因 | 最小解法 |
|---|---|---|---|
| 上述红灯转绿 | **未做** | 重算会用更差的报告覆盖原证据（G4 掉 PASS） | 需原 runs 目录 + 仓库授权（见 §2） |
| `tests/test_doctor_script.py` | **未跑**（CI 同口径忽略） | 依赖本机 `.env` / `frontend/node_modules`，非代码正确性 | CI 环境跑（本仓 CI 仍会跑它） |

## 4. 复跑命令

```bash
cd backend
CANGJIE_PITCH_COACH_ROOT=/tmp/mock_pitch_coach CANGJIE_DRY_RUN=true \
  <后端依赖环境>/bin/python -m pytest tests/ --ignore=tests/test_doctor_script.py \
  -q --tb=short --junit-xml=/tmp/result.xml
# 权威计数读 XML（与 CI 一致），不抓人类摘要行
```
