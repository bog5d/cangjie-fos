# CLEAR-07 · 自动组包对照考试报告（真实历史标准答案 × 授权材料）

> 事件 ID：`bog5d/cangjie-gm#CLEAR-07@2026-12-23`
> 候选 SHA：`e94130a90080366460b04f0c18eb79eec6dd0c1d`（`feat/CLEAR-07`，未推送、未合并）
> 考试 ID：`CLEAR-07-REAL-CONTRAST-20261223`
> 运行模式：`RULE_ONLY`（**真实模型未参与**：本机无模型凭据，真实尽调材料不得外发 ⇒ 见 §6）
> 评分口径：**仓内冻结口径** `backend/config/dd_v1_exam_scoring_spec.v1.json`（`DDV1-EXAM-SCORING-V1`，指纹 `bd02ad8ba4ee71f1…`）——**本轮一个字未改**

---

## 1. 这场考试考的是什么（材料/考卷/标准答案各是什么）

| 要素 | 真实来源（脱敏代号） | 规模 | 指纹 |
|---|---|---|---|
| **考卷** | 历史人工交付包内**逐条目的清单**（条目号 + 条目短名，83 条） | 83 条 | `checklist.tsv` SHA-256 `36155290655661217978c5c72d25e60448574fab5d0de5529a1eb30b0896f6bf` |
| **材料库** | 同一历史交付包里的 **132 件真实授权材料**副本（PDF/DOCX/XLS/XLSX/DOC/ZIP/PNG/JPG，472.8 MB） | 132 件 | 见 `prepare_manifest.json`（`79ce52c4…` / R2 `0de989eb…`） |
| **标准答案（Gold）** | **同一历史交付包的条目→文件分组**（= 历史上真实交付给投融资团队的那份包），逐件 SHA256 | 83 条义务 / 132 件 | `gold/gold_manifest.json` SHA-256 `dd149879b202ae76145bf18330aad00f00161d6b731574f7f9d8a19e9b936237` |
| **阅卷器** | 仓内既有产品能力 `tools/dd_team_channel.py answer` + `grade`（未改一行） | — | 成绩单 SHA-256 `26ce84e8ca2ce08d5e2f681db9330fa10861d8a541ed144073692023b5f7e2da` |
| **Gold 泄漏检测** | 阅卷器内置 `detect_gold_leak` | — | `leak_report.leaked=false`、`leak_count=0`（考生面读不到 Gold） |

**为什么这是「真实历史标准答案」而不是合成答案**：Gold 的每一条 `expected_files[].sha256` 都是**历史交付包原件的逐件指纹**，
标准答案 = 历史上人真的交付过的那份包；本轮**没有**使用任何合成 fixture（仓内 `backend/tests/fixtures/dd-v1-exam-suite` 的 A/B/C 合成卷**未参与**本场考试）。

**考卷的已知缺陷（诚实声明）**：历史交付包只保留了「条目号 + 条目短名」（如 `4.21_贷款合同`），**原始清单全文不在本机** ⇒
题目理解覆盖率上限被压到 **20.5%**（`question_understanding_coverage=0.2048`）。这是本场成绩的**最大外生限制**，§4 逐项归因。

## 2. 四项指标（逐条可复核）

### 2.1 主口径（R1：最小前置条件 —— 无权威主体名单）

| 指标 | 读数 | 口径与来源 |
|---|---|---|
| **准确率** | **0 / 14 条目完全一致 = 0%**（`score_ratio=0.0`）；文件级命中 **6 / 50 = 12%**（`material_recall=0.12`）；**选材精度 1.27%**（`selection_precision=0.0127`）；**完整正确交付条目比例 0%**；**总分 0.0 / 100** | 冻结口径 `DDV1-EXAM-SCORING-V1`；分母只含「Gold 已解析到具体材料」的义务（14 条）；`zero_delivery_forced_zero=true`（有效 Gold + 0 件交付 ⇒ 总分强制 0） |
| **漏选** | **44 / 50 可评分期望文件未被选中（88%）**；按全部历史交付件口径：**132 件历史交付材料，机器实际交付 0 件 ⇒ 漏选 100%** | `missed`/`missed_rate`；`delivered_files=0`、`delivered_files_attributed=0` |
| **错选** | **468 件**进入候选面但不在历史交付集合内（`wrong_rate=0.9639`）——**注意口径**：RULE_ONLY 答卷的「选中」= 规则链**可交付候选集**（每条义务上限 6，桥接层 `MAX_FILES_PER_OBLIGATION=6`），**不是最终交付**；**实际错交 0 件**（因为最终交付 0 件） | `extra`/`wrong_rate`；`selection_source={"RULE_HINT":80,"NONE":3}` |
| **耗时** | **整场 wall-clock 354.4 s**（建库→扫描 132 件→抽正文→建画像 129 张→拆 83 条义务→逐条匹配→生成审核包，rc=0）；其中**匹配阶段 8.5 s**（R2 增量复跑实测，同一批材料已解析缓存）；**逐条义务耗时 < 1 s**（库内 `dd_v1_matches.created_at` 秒级粒度，实测 delta=0.0 s ⇒ 全部在同秒内完成）；阅卷 0.50 s、隔离阅卷出分 0.56 s | `run_manifest-out.json`（`459eab34…`）、`grade_manifest.json`（`572a6b0b…`）、库内时间戳 |

### 2.2 对照口径（R2：同一材料/同一考卷/同一 Gold，**只追加权威主体名单**）

| 指标 | R1（无主体名单） | R2（登记 2 家权威法人） | 差 |
|---|---|---|---|
| 条目完全一致 | 0 / 14（0%） | **0 / 14（0%）** | 无 |
| 文件级命中 | 6 / 50（12.0%） | **6 / 50（12.0%）** | 无 |
| 选材精度 | 1.27% | **1.29%** | +0.02pp |
| 漏选 | 44 / 50（88%） | **44 / 50（88%）** | 无 |
| 错选（候选面） | 468 | **458** | −10 |
| 实际交付 | 0 件 | **0 件** | 无 |
| 总分 | 0.0 | **0.0** | 无 |
| 人工干预比例 | 83 / 83（100%） | **83 / 83（100%）** | 无 |
| 义务主体依据 | UNKNOWN 83 条 | **AUTHORITY 2 条 + UNKNOWN 81 条** | +2 |

**读法（重要）**：补齐「权威主体名单」只让 **2 条**义务的主体依据从 UNKNOWN 变成 AUTHORITY ⇒
**瓶颈不在主体登记，而在「题目文本太短 + 材料类型认不出 + 候选窗口触顶」**（§4 归因）。

### 2.3 逐条明细

`evidence/CLEAR-07/exam/per_item_redacted.json`：83 条目逐条给出 `outcome`（CORRECT / OVER_DELIVERED / INCOMPLETE / MISSED / WRONG_ONLY / EXPECTED_NONE）、
Gold 件数、选中件数、命中/漏选/错选件数、Gold 解析状态（RESOLVED / AMBIGUOUS_CONTENT / MISSING_IN_LIBRARY / NO_EXPECTED_FILES）。
（**脱敏**：只出现条目号与计数，不出现任何材料文件名/机构名。）

## 3. 人工干预证据（哪些要人工介入、比例、原因）

| 指标 | 读数 |
|---|---|
| 需要人工介入的义务 | **83 / 83 = 100%** |
| 逐条交付闸未通过 | **83 / 83**（审核包「缺口与待确认清单.txt」逐条列出，默认**不进正式交付包**，需人工逐条 `confirm_obligation` 才放行） |
| 机器判定分布 | `UNCERTAIN 80` + `MISSING 3`（R1）；`UNCERTAIN 80` + `MISSING 3`（R2） |
| 人工审核记录表 | `05-人工审核记录.tsv`（**表头即空** ⇒ 本轮**零人工放行**记录，符合「未经人工批准不得复制原件」的纪律） |
| 复制原件数 | **0**（审核包只读、零复制） |

**干预原因分类（逐条可复核，来源＝桥接产物逐义务诊断）**：

| 原因组合 | 条数 | 说明 |
|---|---|---|
| 主体未核实 + 主体依据=UNKNOWN + 材料类型未定 | 66 | 该条义务**没有可用的主体线索**，且材料**类型认不出** ⇒ 不得靠「看起来像」放行 |
| 主体未核实 + 主体依据=UNKNOWN | 14 | 主体不可核实（INFERRED，不构成法律事实） |
| 主体未核实 + 主体依据=UNKNOWN + 无候选 | 3 | 连候选都没有 ⇒ `MISSING` |
| 无（机器已判定） | 0（R1）/ 2（R2） | — |

**系统自报的两条警告（如实记账，不掩饰）**：

- 「**83 条义务无任何主体线索**（无权威登记、卡片也无主体）⇒ 语义层的『同主体』过滤退化为『同 doc_type』，取到的证据**可能横跨多个法人**」；
- 「**74 条义务的候选窗口已达上限**（`MAX_FILES_PER_OBLIGATION=6`），合计还有 **4400 份候选未看** ⇒ 未看部分**不得**当作『不存在』」；
- 材料侧：**129 张认知卡里 71 张 `doc_type` 认不出**。

⇒ **人工干预计数（本场）**：**83 条逐条核对 + 74 条候选窗口扩查 + 71 张卡片定类型**；本席**没有代签任何一条**（零人工放行）。

## 4. 失分归因（把 0 分拆开，避免「都是模型的错」这种含糊结论）

| 归因层 | 证据 | 对成绩的影响 |
|---|---|---|
| **① 考卷外生限制（最大）**：只有条目短名，无原始清单全文 | `question_understanding_coverage=0.2048`（83 条里只有 17 条被判定「已理解」） | 题目理解层直接封顶 20%；**不可归咎于算法** |
| **② 材料类型识别缺口**：129 张卡里 71 张 `doc_type=unknown`（.doc/.xls 解析失败、扫描件无正文、zip 未展开） | 运行日志「无法读取文件全文 / MarkItDown 抽取失败」逐条列出 | 71 件材料进不了类型闸 ⇒ 候选只能靠文件名/正文关键词兜底 |
| **③ 候选窗口触顶**：74 条义务触顶（上限 6），4400 份候选未看 | 桥接 warnings | 漏选的一部分原因是**没看**，不是**没有** |
| **④ 主体线索缺失**：83 条义务 UNKNOWN（R2 登记权威名单后仍 81 条 UNKNOWN） | `entity_basis` 统计 | 跨法人风险 ⇒ 不敢判 MATCHED（**保守是对的**） |
| **⑤ Gold 内容寻址在「内容重复件」上不可唯一定位** | `gold_resolution`：132 件里 **79 件 AMBIGUOUS_CONTENT**、51 RESOLVED、2 MISSING_IN_LIBRARY | **36 条义务不可评分**（不进分母）⇒ 分母只有 14 条（**这是方法学缺口，不是机器错**） |
| **⑥ 真实能力差距（真实存在的部分）** | 即使在可评分的 14 条里：命中 6 件、精度 1.3%、交付 0 件 | **命中 6 件说明「完全选不出」不成立**；但**交付 0 件**说明当前 RULE_ONLY 在真实历史考场上**达不到可交付水平** |

**结论（一句话）**：**在真实历史考场上，当前 RULE_ONLY 组包能力＝0 分（0/14 条目一致、0 件交付、召回 12%、精度 1.3%）；**
失分主要由「考卷只有短名 + 材料类型识别缺口 + 候选窗口触顶 + 主体线索缺失 + Gold 内容重复不可唯一定位」五项**前置/方法学因素**构成，
但**「0 件交付」这一事实本身是真实的业务差距**，不能全部外推给前置条件。

## 5. 复跑命令（别人可原样复跑核对）

```bash
# 0) 依赖：后端环境（langchain_core / markitdown …）+ 一个**外部**历史交付包目录 + 一个仓外考试数据面
export CLEAR07_HIST_PKG="<历史交付包目录>"          # ★ 真实路径不写进公开仓
export CLEAR07_PYTHON="<带后端依赖的解释器>"
export CLEAR07_PLANE="<仓外考试数据面目录>"

# 1) 铺材料 + 出考卷 + 抽历史标准答案（写入 Gold 的 SHA256）
python3.11 evidence/CLEAR-07/tools/build_real_contrast_exam.py --stage prepare
# 2) 跑真实组包（既有产品能力，真实材料需 --allow-real-material）
python3.11 evidence/CLEAR-07/tools/build_real_contrast_exam.py --stage run
# 2b) 可选：登记权威主体名单后增量复跑（对照组 R2）
python3.11 evidence/CLEAR-07/tools/build_real_contrast_exam.py --stage entities --entity-registry <仓外名单.json>
python3.11 evidence/CLEAR-07/tools/build_real_contrast_exam.py --stage run --out-name out2
# 3) 出 Gold（按库侧义务键绑定）→ 4) 机器答卷 → 5) 隔离阅卷 → 6) 四项指标
python3.11 evidence/CLEAR-07/tools/build_real_contrast_exam.py --stage gold
python3.11 evidence/CLEAR-07/tools/build_real_contrast_exam.py --stage grade
python3.11 evidence/CLEAR-07/tools/build_real_contrast_exam.py --stage metrics
```

产物指纹（R1）：`metrics.json` `a7081a8c5285297150f72df8c8ce2810be94fa76c626e031a5d3609509c39eea`｜
R2：`metrics.json` `3e5640e6310193f17a8e21b7664df19023c59d066775c74ce0ea3361680f1e43`｜
`per_item_redacted.json` 随本报告同目录。

## 6. 本轮**没有**做到的事（不写成已完成）

| 未做 | 原因 | 需要什么 |
|---|---|---|
| **真实模型参与（G8 正面证据）** | 本机 `DEEPSEEK_API_KEY` **未配置**（凭证探针 `NOT_CONFIGURED`）；真实尽调材料**不得**外发给未授权模型 | 业务 Owner 的数据外发等级授权 ＋ 一次脱敏副本上的 `AGENT_REQUIRED` 运行 |
| **Owner/团队经正常入口的真实使用** | 派工**禁止自行打扰 Owner**；本场由本席以产品正式入口（`dd_team_channel run`）在**真实授权材料**上跑通 | Owner 或团队用正常入口跑一次并留痕 |
| **完整清单原文的考卷** | 原始清单全文不在本机（历史交付包只留分组） | 业务方提供清单原件 → 重跑（脚本可复跑） |
| **Gold 的人工确认签字** | 派工禁止打扰 Owner；`confirmed_by` 现填「历史交付包出处」= **出处**，**不是**人工签认 | 业务方一次书面确认 |
| **PR 合并 / 进入 `master`** | 派工**禁止合并 PR** | Dot 独立验收 + 仓库授权 |

## 7. 安全红线自检

- **未外发**：全程本机处理，**无任何模型调用**（无凭据），材料副本只落在仓外考试数据面；
- **未落盘明文凭据**：凭证探针只报「未配置」，不打印任何 key；
- **未复制原件**：审核包只读、零复制（`复制原件数 0`），无 `--package`、无 `--approved-by`；
- **Gold 隔离**：考生面读不到 Gold（`leak_report.leaked=false`）；
- **公开证据脱敏**：本报告与 `per_item_redacted.json` **不含**机构名、材料文件名、绝对路径（门禁见 `security-gates.md`）。
