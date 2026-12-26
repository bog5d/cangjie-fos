"""DD-V1 金融尽调需求理解（WP3 · M1）。

把机构清单的一条要求，拆成**可逐条判定、可逐条追责**的原子义务。

## 三条不可让步的纪律

1. **机构原编号与原文零丢失。**
   ``dd_v1_checklist_items`` 原样保存 ``item_no`` 与 ``raw_text``；
   原子义务只做**派生**（``obligation``），并通过 ``item_uid`` 指回原文。
   任何拆分都不得让原文或编号消失——评审时必须能对照机构原件。

2. **拆不出来的维度一律 UNKNOWN，绝不编造。**
   主体范围、年度、文件类型、合并/单体口径、签章、附件、有效性，
   每项都带出处 ``FACT``（原文有明文）/ ``INFERRED``（规则推导）/ ``UNKNOWN``。

3. **主体范围不凭文件名猜。**
   「集团及下属公司」要求的是**成员名单**，必须由 ``dd_v1_entities`` 里的
   权威主体登记决定；没有名单时 ``entity_scope`` 记 ``UNKNOWN`` 并阻断完整性判定，
   绝不把目录名当集团成员依据（这正是 D2/D3 的老毛病）。

相对年份（「近三年」）需要**锚定年**：不提供锚点时只记 ``period_basis=relative``
并把 ``period_from/to`` 留 0，交由调用方补锚，**不擅自假定今年**。

本模块纯确定性，**零 LLM 调用**。

「记录 → 已授权项目绑定」接线（WP05 真实接入 A1）见文件末节：
它**复用**本模块既有的 ``source_ref`` 硬门与权威主体登记，
**不新建第二台账**，**不开放正式入口**（只做合成隔离范围）。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import re
import sqlite3
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from cangjie_fos.core import paths as fos_paths
from cangjie_fos.services import dd_v1_manifest_service as mf

logger = logging.getLogger(__name__)

FACT = "FACT"
INFERRED = "INFERRED"
UNKNOWN = "UNKNOWN"

_DDL = """
-- 机构清单原始条目：原文与编号原样保存，任何拆分不得覆盖它
CREATE TABLE IF NOT EXISTS dd_v1_checklist_items (
    item_uid    TEXT PRIMARY KEY,
    library_id  TEXT NOT NULL,
    institution TEXT NOT NULL DEFAULT '',
    item_no     TEXT NOT NULL DEFAULT '',
    raw_text    TEXT NOT NULL,
    source_ref  TEXT NOT NULL DEFAULT '',
    parsed_at   REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_dd_v1_items_lib ON dd_v1_checklist_items(library_id);

-- 原子义务：一条清单项可派生多个义务
CREATE TABLE IF NOT EXISTS dd_v1_obligations (
    obligation_id    TEXT PRIMARY KEY,
    item_uid         TEXT NOT NULL,
    library_id       TEXT NOT NULL,
    seq              INTEGER NOT NULL DEFAULT 1,
    obligation       TEXT NOT NULL,
    entity_scope     TEXT NOT NULL DEFAULT '',
    entity_basis     TEXT NOT NULL DEFAULT '',
    period_from      INTEGER NOT NULL DEFAULT 0,
    period_to        INTEGER NOT NULL DEFAULT 0,
    period_basis     TEXT NOT NULL DEFAULT '',
    doc_type         TEXT NOT NULL DEFAULT '',
    doc_type_basis   TEXT NOT NULL DEFAULT '',
    caliber          TEXT NOT NULL DEFAULT '',
    caliber_basis    TEXT NOT NULL DEFAULT '',
    seal_required    TEXT NOT NULL DEFAULT '',
    needs_attachments INTEGER NOT NULL DEFAULT 0,
    attachment_basis TEXT NOT NULL DEFAULT '',
    disclosure       TEXT NOT NULL DEFAULT '',
    fields_json      TEXT NOT NULL DEFAULT '{}',
    notes            TEXT NOT NULL DEFAULT '',
    created_at       REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_dd_v1_obl_item ON dd_v1_obligations(item_uid);
CREATE INDEX IF NOT EXISTS idx_dd_v1_obl_lib  ON dd_v1_obligations(library_id);
CREATE INDEX IF NOT EXISTS idx_dd_v1_obl_period ON dd_v1_obligations(library_id, period_from, period_to);

-- 权威主体登记（集团成员名单）。**没有它，多主体覆盖无法判定。**
CREATE TABLE IF NOT EXISTS dd_v1_entities (
    library_id    TEXT NOT NULL,
    entity_id     TEXT NOT NULL,
    display_name  TEXT NOT NULL,
    parent_id     TEXT NOT NULL DEFAULT '',
    relation      TEXT NOT NULL DEFAULT '',   -- parent/subsidiary/affiliate/other
    valid_from    INTEGER NOT NULL DEFAULT 0,
    valid_to      INTEGER NOT NULL DEFAULT 0,  -- 0 = 至今
    is_group_root INTEGER NOT NULL DEFAULT 0,
    source_ref    TEXT NOT NULL DEFAULT '',   -- 权威依据出处（工商登记/年报等）
    registered_at REAL NOT NULL,
    PRIMARY KEY (library_id, entity_id)
);

-- 记录 → 已授权项目 绑定事实（**派生台账**：不复制任何权威字段）
-- project_id / source_ref 的权威出处仍是 dd_v1_entities 与 dd_v1_checklist_items；
-- 本表只落「哪条记录在什么时候被绑到了哪个已授权项目」这一条绑定事实及其校验指纹。
CREATE TABLE IF NOT EXISTS dd_v1_project_bindings (
    op_id            TEXT PRIMARY KEY,
    record_uid       TEXT NOT NULL,
    library_id       TEXT NOT NULL,
    project_id       TEXT NOT NULL,
    source_ref       TEXT NOT NULL,          -- 绑定时刻的权威出处快照（指纹绑定它）
    authorization_grant_id TEXT NOT NULL,    -- 授权事件 ID（服务端签发）
    authorized_by    TEXT NOT NULL,          -- 授权主体（**服务端签发**，非调用方自填）
    fingerprint      TEXT NOT NULL,          -- 校验指纹
    bound_at         REAL NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_dd_v1_bind_record ON dd_v1_project_bindings(record_uid);
CREATE INDEX IF NOT EXISTS idx_dd_v1_bind_project ON dd_v1_project_bindings(project_id);
"""

# ── 主体范围 ────────────────────────────────────────────────────────────────
_SCOPE_GROUP_SUB = re.compile(r"(集团(?:及|和|与)(?:其)?(?:全资)?(?:下属|附属)?(?:子)?公司|集团整体|集团合并)")
_SCOPE_PARENT = re.compile(r"(母公司|总部|上市主体|标的公司主体)")
_SCOPE_SUBS = re.compile(r"(各(?:全资)?子公司|下属各公司|所有子公司)")
_SCOPE_SELF = re.compile(r"(?:^|[^\w])(?:贵司|公司自身)(?:[^\w]|$)")

# ── 期间 ────────────────────────────────────────────────────────────────────
_PERIOD_RANGE_CN = re.compile(r"(\d{4})\s*(?:年)?\s*(?:至|到|-|—|–|~)\s*(\d{4})\s*年?")
_PERIOD_LIST = re.compile(r"(\d{4})\s*年?")
_PERIOD_REL = re.compile(r"(近|最近|过去)\s*([一二三四五六七八九十两\d]+)\s*年")
_PERIOD_SINGLE = re.compile(r"(\d{4})\s*年度?")
_CN_NUM = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
           "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}

# ── 口径 / 签章 / 附件 ──────────────────────────────────────────────────────
_CALIBER_CONSOL = re.compile(r"(合并报表|合并口径|合并财务报表|合并数)")
_CALIBER_SINGLE = re.compile(r"(母公司(?:单体)?(?:报表|口径)?|单体报表|单体|个别报表)")
_SEAL_BOTH = re.compile(r"(?:盖章|加盖.{0,4}公章|盖公章).{0,8}(?:签字|签署|签章)|(?:签字|签署|签章).{0,8}(?:盖章|加盖.{0,4}公章)")
_SEAL_ONLY = re.compile(r"(盖章|加盖.{0,4}公章|盖公章|签章)")
_SIGN_ONLY = re.compile(r"(签字|签署|签名|法人签字)")
# 允许「及其附件」「及附件」「附证明材料」等常见写法
_ATTACH = re.compile(r"(?:其|本)?及?附件|附.{0,8}(?:证明|材料|文件|扫描件|清单)|连同|附件[:：]")

# ── 材料类型关键词（映射到认知卡 purpose 词典）──────────────────────────────
_DOC_TYPE_RULES = (
    ("audit_report", "审计报告"),
    ("financial_statement", "(财务报表|资产负债表|利润表|现金流量表|财务报表附注)"),
    ("tax", "(纳税|税务|完税|纳税申报)"),
    ("license", "(营业执照|登记证书)"),
    ("charter", "(公司章程|章程)"),
    ("capital", "(验资|出资|实缴)"),
    ("resolution", "(决议|股东会|董事会)"),
    ("ip", "(专利|商标|知识产权|软著)"),
    ("labor", "(劳动合同|社保|花名册|员工)"),
    ("contract", "(合同|协议)"),
)


def _ensure_schema(conn) -> None:
    conn.executescript(_DDL)
    conn.commit()


@dataclass
class Obligation:
    """一条原子义务。每个维度都带 basis（FACT / INFERRED / UNKNOWN）。"""
    obligation: str = ""
    entity_scope: str = ""
    entity_basis: str = UNKNOWN
    period_from: int = 0
    period_to: int = 0
    period_basis: str = UNKNOWN
    doc_type: str = ""
    doc_type_basis: str = UNKNOWN
    caliber: str = ""
    caliber_basis: str = UNKNOWN
    seal_required: str = ""
    needs_attachments: int = 0
    attachment_basis: str = UNKNOWN
    disclosure: str = ""
    notes: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "obligation": self.obligation,
            "entity_scope": self.entity_scope,
            "entity_basis": self.entity_basis,
            "period_from": self.period_from,
            "period_to": self.period_to,
            "period_basis": self.period_basis,
            "doc_type": self.doc_type,
            "doc_type_basis": self.doc_type_basis,
            "caliber": self.caliber,
            "caliber_basis": self.caliber_basis,
            "seal_required": self.seal_required,
            "needs_attachments": self.needs_attachments,
            "attachment_basis": self.attachment_basis,
            "disclosure": self.disclosure,
            "notes": self.notes,
        }


def doc_type_search_terms(doc_type: str) -> list[str]:
    """把 ``doc_type`` 的内部 key 翻成**材料里的中文词**，供全文召回使用。

    首轮实现直接把 ``"audit_report"`` 这样的英文 key 当检索词，
    而认知卡/正文全是中文 → 召回恒为空，四维覆盖全部算成 0。
    必须翻成真实会出现在材料里的中文词。

    **未映射的类型返回空列表，不返回原样 key。**
    把 ``"financial_report"`` 这种英文 key 拿去检索中文语料，结果必然是 0 命中，
    只会让人误以为「材料不存在」——**判不出类型时应走「无法判定」，不是「查不到」**。
    """
    if not doc_type:
        return []
    for key, pat in _DOC_TYPE_RULES:
        if key == doc_type:
            terms = re.findall(r"[一-鿿]{2,}", pat)
            return terms or [pat]
    return []


# 中文**功能词/连词**：用作语义单元的切分点。
# 切分后取词就不会产生「制人及股」「及股权结」这类跨词边界的碎片——
# 在二元组 FTS 索引下，跨边界碎片几乎必然 0 命中，只白发查询、拖慢召回。
_UNIT_SPLIT_RE = re.compile(r"(?:以及|并且|或|及其|及|和|与|其|的|等|含|同|为)")

# 请求动词/客套前缀：出现在每条要求开头，**先剥掉**再取词，
# 否则抽出来全是「请提」「提供被」这类无意义碎片。
_TEXT_PREFIX_RE = re.compile(
    r"^(请(?:予以)?(?:提供|出具|说明|给出|补充|提交|列明|描述|解释|附上|发来)"
    r"|烦请|需(?:要)?提供|请|烦)+")

# 低信息词：本身不携带业务信息
_TEXT_STOPWORDS = {
    "提供", "说明", "给出", "补充", "需要", "要求", "相关", "对应",
    "包括", "包含", "以下", "上述", "情况", "材料", "文件", "资料",
    "内容", "信息", "一份", "完整", "全部", "所有", "其他", "有关",
    "本项", "该项", "该公司", "公司", "企业", "被投企业", "真实",
    "情况说明", "有关情况",
}


def _unit_terms(unit: str, limit: int = 3) -> list[str]:
    """从一个语义单元里取词。整段可用就整段取（≤6 字），过长才滑窗。"""
    n = len(unit)
    if n < 2:
        return []
    if 2 <= n <= 6:
        # 整段保留：FTS 是二元组索引，长词更具体、误召回更少
        return [unit]
    return [unit[i:i + 4] for i in range(n - 3)][:limit]


def text_search_terms(text: str, max_terms: int = 8) -> list[str]:
    """从义务原文里抽**可用于召回**的词。

    ## 为什么不按位置取（WP7 独立验收 D-5）

    原实现是「剥前缀 → 4 字滑窗 → **只保留前 6 个**」。滑窗从位置 0 顺序生成，
    ``max_terms`` 的截断于是**系统性地只覆盖句首约 9 个字**：

        「请说明实际控制人及股权结构」
          → ['实际控制','际控制人','控制人及','制人及股','人及股权','及股权结']
          **没有「股权结构」**

    「请提供…财务报告及审计意见」「请提供…股东名单及其持股比例」同样丢失句尾。
    只要关键名词恰好不在句首那 6 个窗口里就 0 召回——**这是「碰巧对」不是「设计上对」**。
    而判出的仍是 MISSING，输出**自信的错误答案**，用户会去追不存在的缺口。

    ## 现在的做法

    1. 剥掉「请提供 / 请说明 / 请出具」等请求前缀；
    2. 按**功能词**（及/和/与/其/的/等/或/并且）切成**语义单元**——
       这样取词不会跨词边界，不再产生「制人及股」这类必然 0 命中的碎片；
    3. 从**每个**单元取词，**跨单元交错合并**（单元A第1个、单元B第1个、单元A第2个…），
       保证句尾单元不会被前面的单元挤掉。

    与 :func:`doc_type_search_terms` 的产物合并使用：doc_type 词优先，原文词兜底。
    """
    if not text:
        return []
    s = _TEXT_PREFIX_RE.sub("", str(text).strip())
    units = [u for u in _UNIT_SPLIT_RE.split(s) if u and len(u) >= 2]
    if not units:
        return []

    # 跨单元交错，保证每个语义单元都露脸
    per_unit = [_unit_terms(u) for u in units]
    out: list[str] = []
    for i in range(max(len(x) for x in per_unit)):
        for terms in per_unit:
            if i < len(terms) and terms[i] not in out:
                out.append(terms[i])
                if len(out) >= max_terms:
                    return out
    return out


def parse_entity_scope(raw: str) -> tuple[str, str]:
    """识别主体范围。**只认原文明文**，不推测。"""
    if _SCOPE_GROUP_SUB.search(raw):
        return "group_and_subs", FACT
    if _SCOPE_SUBS.search(raw):
        return "subsidiaries", FACT
    if _SCOPE_PARENT.search(raw):
        return "parent_only", FACT
    if _SCOPE_SELF.search(raw):
        return "self", FACT
    return "", UNKNOWN


def parse_period(raw: str, anchor_year: int | None = None) -> tuple[int, int, str, list]:
    """识别期间。

    返回 ``(period_from, period_to, basis, notes)``。
    相对年份（「近三年」）在缺 ``anchor_year`` 时**不擅自假定**，
    返回 0/0 并在 notes 说明需锚定年。
    """
    notes: list[str] = []

    m = _PERIOD_RANGE_CN.search(raw)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        if a <= b:
            return a, b, FACT, notes
        notes.append(f"区间倒序 {a}>{b}，按原样记录")
        return b, a, FACT, notes

    m = _PERIOD_REL.search(raw)
    if m:
        span_txt = m.group(2)
        span = _CN_NUM.get(span_txt, None)
        if span is None and span_txt.isdigit():
            span = int(span_txt)
        if span and anchor_year:
            return anchor_year - span + 1, anchor_year, FACT, \
                notes + [f"相对年份「{m.group(1)}{span_txt}年」以锚定年 {anchor_year} 展开"]
        notes.append(f"相对年份「{m.group(1)}{span_txt}年」缺锚定年，未展开")
        return 0, 0, "relative_unresolved", notes

    years = [int(y) for y in _PERIOD_LIST.findall(raw)]
    if len(years) >= 2:
        uniq = sorted(set(years))
        return uniq[0], uniq[-1], INFERRED, notes + ["由文中散落年份推断区间"]

    m = _PERIOD_SINGLE.search(raw)
    if m:
        y = int(m.group(1))
        return y, y, FACT, notes

    return 0, 0, UNKNOWN, notes


def parse_doc_type(raw: str) -> tuple[str, str]:
    for key, pat in _DOC_TYPE_RULES:
        if re.search(pat, raw):
            return key, FACT
    return "", UNKNOWN


def parse_caliber(raw: str) -> tuple[str, str]:
    if _CALIBER_CONSOL.search(raw):
        return "consolidated", FACT
    if _CALIBER_SINGLE.search(raw):
        return "single_entity", FACT
    return "", UNKNOWN


def parse_seal(raw: str) -> tuple[str, str]:
    if _SEAL_BOTH.search(raw):
        return "seal_and_sign", FACT
    if _SEAL_ONLY.search(raw):
        return "seal", FACT
    if _SIGN_ONLY.search(raw):
        return "sign", FACT
    return "", UNKNOWN


def parse_attachments(raw: str) -> tuple[int, str]:
    if _ATTACH.search(raw):
        return 1, FACT
    return 0, UNKNOWN


def build_obligations(
    raw: str,
    anchor_year: int | None = None,
) -> list[Obligation]:
    """把一条清单要求拆成原子义务。

    拆分策略：按**并列连接词**（且/以及/、/及）切分出多个并列要求；
    切不出并列的，按单条义务处理。拆分只作用于派生文本，
    原文由调用方另行原样保存。
    """
    raw = (raw or "").strip()
    if not raw:
        return []

    parts = _split_parallel(raw)
    out: list[Obligation] = []
    for part in parts:
        ob = Obligation(obligation=part)
        ob.entity_scope, ob.entity_basis = parse_entity_scope(part)
        ob.period_from, ob.period_to, ob.period_basis, notes = parse_period(
            part, anchor_year)
        ob.notes.extend(notes)
        ob.doc_type, ob.doc_type_basis = parse_doc_type(part)
        ob.caliber, ob.caliber_basis = parse_caliber(part)
        ob.seal_required, _ = parse_seal(part)
        ob.needs_attachments, ob.attachment_basis = parse_attachments(part)
        ob.disclosure = ""
        out.append(ob)
    return out


_SPLIT_RE = re.compile(r"[、]|(?:以及)|(?:，\s*并且)")


def _split_parallel(raw: str) -> list[str]:
    """按并列连接词拆分。只在**明显并列**处切，避免把长句切碎丢信息。"""
    parts = [p.strip(" 　；;，,。.") for p in _SPLIT_RE.split(raw)]
    parts = [p for p in parts if p]
    return parts or [raw]


# ── 落库 ────────────────────────────────────────────────────────────────────
def ingest_checklist(
    library_id: str,
    rows: list[dict],
    anchor_year: int | None = None,
    institution: str = "",
    db_path: Path | None = None,
) -> dict:
    """录入机构清单并拆解为原子义务。

    ``rows`` 每项需含 ``item_no``（机构原编号，可为空串）与 ``raw_text``（机构原文，必填）。

    返回统计，含「原文与编号是否零丢失」的硬校验。
    """
    conn = mf._connect(db_path)
    _ensure_schema(conn)
    now = time.time()
    n_items = n_obls = 0
    dropped: list[dict] = []

    for r in rows:
        raw = (r.get("raw_text") or "").strip()
        if not raw:
            dropped.append({"item_no": r.get("item_no", ""),
                            "reason": "原文为空，拒绝入库（不得凭空生成要求）"})
            continue
        item_uid = uuid.uuid4().hex
        conn.execute(
            """INSERT INTO dd_v1_checklist_items
               (item_uid, library_id, institution, item_no, raw_text, source_ref, parsed_at)
               VALUES (?,?,?,?,?,?,?)""",
            (item_uid, library_id, institution, r.get("item_no") or "",
             raw, r.get("source_ref") or "", now),
        )
        n_items += 1

        for seq, ob in enumerate(build_obligations(raw, anchor_year), 1):
            payload = ob.to_dict()
            conn.execute(
                """INSERT INTO dd_v1_obligations
                   (obligation_id, item_uid, library_id, seq, obligation,
                    entity_scope, entity_basis, period_from, period_to, period_basis,
                    doc_type, doc_type_basis, caliber, caliber_basis, seal_required,
                    needs_attachments, attachment_basis, disclosure, fields_json,
                    notes, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (uuid.uuid4().hex, item_uid, library_id, seq, ob.obligation,
                 ob.entity_scope, ob.entity_basis, ob.period_from, ob.period_to,
                 ob.period_basis, ob.doc_type, ob.doc_type_basis, ob.caliber,
                 ob.caliber_basis, ob.seal_required, ob.needs_attachments,
                 ob.attachment_basis, ob.disclosure,
                 json.dumps(payload, ensure_ascii=False),
                 "; ".join(ob.notes), now),
            )
            n_obls += 1

    conn.commit()

    # 硬校验：每条原文必须仍能按 item_no + raw_text 原样取回
    stored = conn.execute(
        "SELECT item_no, raw_text FROM dd_v1_checklist_items WHERE library_id=?",
        (library_id,),
    ).fetchall()
    roundtrip_ok = len(stored) == n_items
    for r in rows:
        raw = (r.get("raw_text") or "").strip()
        if not raw:
            continue
        hit = any(s["raw_text"] == raw and s["item_no"] == (r.get("item_no") or "")
                  for s in stored)
        if not hit:
            roundtrip_ok = False
            break

    return {
        "library_id": library_id,
        "items": n_items,
        "obligations": n_obls,
        "dropped": dropped,
        "original_text_roundtrip_ok": roundtrip_ok,
        "anchor_year": anchor_year,
    }


def get_item(item_uid: str, db_path: Path | None = None) -> dict | None:
    conn = mf._connect(db_path)
    _ensure_schema(conn)
    row = conn.execute(
        "SELECT * FROM dd_v1_checklist_items WHERE item_uid=?", (item_uid,)
    ).fetchone()
    return dict(row) if row else None


def list_obligations(
    library_id: str, item_uid: str | None = None, db_path: Path | None = None
) -> list[dict]:
    conn = mf._connect(db_path)
    _ensure_schema(conn)
    if item_uid:
        rows = conn.execute(
            "SELECT * FROM dd_v1_obligations WHERE item_uid=? ORDER BY seq", (item_uid,)
        )
    else:
        rows = conn.execute(
            "SELECT * FROM dd_v1_obligations WHERE library_id=? ORDER BY created_at",
            (library_id,))
    return [dict(r) for r in rows]


# ── 权威主体登记（多主体覆盖的前提）─────────────────────────────────────────
def _require_source_ref(source_ref: str) -> str:
    """**权威依据出处硬门**——登记与绑定共用同一实现。

    空出处 = 没有权威依据 = 不得入册，也不得绑定。

    「记录 → 已授权项目绑定」的接线必须**复用**本函数，
    不允许在绑定路径上另写一份更宽松的判定（那是旁路硬门）。
    """
    ref = (source_ref or "").strip()
    if not ref:
        raise ValueError("source_ref 不能为空：主体登记必须有权威依据出处")
    return ref


def register_entity(
    library_id: str,
    entity_id: str,
    display_name: str,
    relation: str = "other",
    parent_id: str = "",
    valid_from: int = 0,
    valid_to: int = 0,
    is_group_root: bool = False,
    source_ref: str = "",
    db_path: Path | None = None,
) -> None:
    """登记权威主体。``source_ref`` 必填理由——没有权威依据的主体不得入册。"""
    _require_source_ref(source_ref)
    conn = mf._connect(db_path)
    _ensure_schema(conn)
    conn.execute(
        """INSERT INTO dd_v1_entities
           (library_id, entity_id, display_name, parent_id, relation,
            valid_from, valid_to, is_group_root, source_ref, registered_at)
           VALUES (?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(library_id, entity_id) DO UPDATE SET
             display_name=excluded.display_name, parent_id=excluded.parent_id,
             relation=excluded.relation, valid_from=excluded.valid_from,
             valid_to=excluded.valid_to, is_group_root=excluded.is_group_root,
             source_ref=excluded.source_ref""",
        (library_id, entity_id, display_name, parent_id, relation,
         valid_from, valid_to, 1 if is_group_root else 0, source_ref, time.time()),
    )
    conn.commit()


def resolve_entities(
    library_id: str,
    scope: str,
    as_of_year: int | None = None,
    db_path: Path | None = None,
) -> list[dict]:
    """按主体范围解析**权威**主体名单。

    **没有 `dd_v1_entities` 名单就返回空列表**——
    调用方据此把多主体覆盖判为 UNKNOWN，而不是拿目录名凑数。
    """
    conn = mf._connect(db_path)
    _ensure_schema(conn)
    rows = [dict(r) for r in conn.execute(
        "SELECT * FROM dd_v1_entities WHERE library_id=?", (library_id,))]

    if as_of_year:
        rows = [
            r for r in rows
            if (r["valid_from"] <= as_of_year)
            and (r["valid_to"] == 0 or r["valid_to"] >= as_of_year)
        ]

    if scope == "group_and_subs":
        return rows
    if scope == "subsidiaries":
        return [r for r in rows if r["relation"] == "subsidiary"]
    if scope == "parent_only":
        return [r for r in rows if r["relation"] == "parent"]
    if scope == "self":
        return [r for r in rows if r["is_group_root"]]
    return []


def entities_registered(library_id: str, db_path: Path | None = None) -> int:
    conn = mf._connect(db_path)
    _ensure_schema(conn)
    return conn.execute(
        "SELECT COUNT(*) c FROM dd_v1_entities WHERE library_id=?", (library_id,)
    ).fetchone()["c"]


def obligation_quality(library_id: str, db_path: Path | None = None) -> dict:
    """义务解析的出处分布——「我们真的读懂了多少」的诚实度量。"""
    conn = mf._connect(db_path)
    _ensure_schema(conn)
    rows = [dict(r) for r in conn.execute(
        "SELECT * FROM dd_v1_obligations WHERE library_id=?", (library_id,))]
    dims = ("entity_basis", "period_basis", "doc_type_basis",
            "caliber_basis", "attachment_basis")
    tally = {d: {FACT: 0, INFERRED: 0, UNKNOWN: 0} for d in dims}
    for r in rows:
        for d in dims:
            v = r.get(d, UNKNOWN)
            tally[d][v] = tally[d].get(v, 0) + 1
    return {
        "obligations": len(rows),
        "by_dimension": tally,
        "entities_registered": entities_registered(library_id, db_path),
    }


# ══════════════════════════════════════════════════════════════════════════
# 记录 → 已授权项目绑定（WP05 真实接入 A1 · 合成隔离范围）
# ══════════════════════════════════════════════════════════════════════════
#
# 本段只做**服务层**接线：CLI / API / 调度**一律不接**（正式入口未开放）。
#
# 四条不可让步的纪律（与本文件既有纪律同级）：
#
# 1. **不新建第二台账。** 权威主体登记仍是 ``dd_v1_entities``（``register_entity``），
#    记录的权威出处仍是 ``dd_v1_checklist_items.source_ref``。
#    本段只新增**派生绑定事实**表 ``dd_v1_project_bindings``：它不复制任何权威
#    登记，只落「哪条记录在什么时候被绑到了哪个已授权项目」这一条绑定事实。
#
# 2. **空 source_ref 一律拒绝。** 登记与绑定共用 ``_require_source_ref`` 同一实现
#    ⇒ 绑定路径**没有**自己的、更宽松的判定（不存在旁路硬门）。
#
# 3. **授权只能由服务端签发。** 调用方自填 ``authorized_by`` 一律拒绝
#    （``CALLER_SUPPLIED_AUTHORIZED_BY``）；绑定只认**服务端用私钥签名**的凭证。
#    私钥在服务端自有的密钥文件里（候选侧拿不到 ⇒ 签不出凭证）。
#
# 4. **不开放正式入口。** ``FORMAL_ENTRY_ENABLED = False``；
#    生产范围的授权凭证一律拒绝（``PRODUCTION_SCOPE_NOT_ENABLED``）。
#    正式入口接入另需 Owner 授权（属授权类别缺口，本轮不解决）。
#
# 5. **凭证绑定完整授权域（硬门）。** 授权凭证的签名载荷必须同时绑定
#    **库 + 项目 + 权威来源**（``library_id`` / ``project_id`` / ``source_ref``）。
#    原因：``dd_v1_entities`` 主键是 ``(library_id, entity_id)`` ⇒ **实体 ID 仅库内唯一**；
#    只带 ``project_id`` 的凭证无法区分「A 库的同名项目」与「B 库的同名项目」⇒ 跨库串权。
#
# 5a. **授权域只认签名载荷里的那一份（R73-A1-01 硬门）。**
#     绑定点**只**校验：签名确定的库/来源 ＋ 该库**当前**的活动授权登记。
#     **不得**在绑定时用可变登记（``dd_v1_libraries.authorized_by``、
#     ``dd_v1_entities`` 的登记集合）去**推断/补齐**签名空域：
#     登记可被 ``mf.register_library`` / ``rq.register_entity`` 事后改写 ⇒
#     用它推断等于「授权域事后被重解释」（旧凭证会漂到另一个库）。
#     签发时若无法唯一确定授权域 ⇒ 签发物**不可用于绑定**（绑定点直接拒）。
#
# 5b. **活动授权读取必须存在且未撤销，读取失败即拒（R73-A1-01 硬门）。**
#     「未撤销」≠「活动授权」：库**必须**在 Manifest 授权登记（``dd_v1_libraries``）
#     里有行且未撤销才算活动授权；查无行（未登记）与读取异常（SQLite 错误）
#     **一律按未授权处理**（fail-closed），不得当成「未撤销 ⇒ 活动授权」。

AUTH_KEY_ENV = "CANGJIE_DD_V1_AUTH_KEY_FILE"
AUTH_KEY_FILENAME = "auth_signing.key"
AUTH_KEY_MIN_BYTES = 32

# 授权范围
SCOPE_SYNTHETIC_ISOLATED = "synthetic_isolated"   # 本轮唯一允许的范围
SCOPE_PRODUCTION = "production"                   # 正式入口用（**未开放**）

# 正式入口开关：接生产入口需要服务端可信授权 **＋** Owner 授权，两者缺一不可。
# 本轮只具备前者的技术形态 ⇒ 保持 False。
FORMAL_ENTRY_ENABLED = False


class BindingRejected(ValueError):
    """绑定被拒。

    ``reason`` 是机器可读的拒绝码，``status`` 恒为 ``REJECTED``。
    继承 ``ValueError``：与既有 ``source_ref`` 硬门同类——
    **所有拒绝都是拒绝**，不留「半成功」状态。
    """

    status = "REJECTED"

    def __init__(self, reason: str, message: str):
        super().__init__(f"[{reason}] {message}")
        self.reason = reason
        self.message = message

    def to_dict(self) -> dict:
        return {"status": self.status, "reason": self.reason, "message": self.message}


# ── 服务端签名密钥（信任边界）──────────────────────────────────────────────
def server_key_path() -> Path:
    """服务端签名密钥文件路径。

    路径**只**来自服务端环境变量或服务端自有 Data Plane 默认位，
    **不接受调用方传入**——否则候选侧可以指一个自己的密钥文件，
    自己签、自己验，信任边界就没了。
    """
    env = (os.getenv(AUTH_KEY_ENV) or "").strip()
    if env:
        return Path(env).expanduser()
    return fos_paths.get_dd_v1_data_dir() / AUTH_KEY_FILENAME


def _load_server_signing_key() -> bytes:
    """读服务端私钥。读不到 ⇒ 无法签发也无法验签 ⇒ 一律拒绝（fail-closed）。"""
    path = server_key_path()
    try:
        raw = path.read_bytes()
    except OSError:
        raise BindingRejected(
            "SERVER_SIGNING_KEY_UNAVAILABLE",
            f"服务端签名密钥不可读：{path}（候选侧拿不到私钥 ⇒ 无法自签授权凭证）",
        )
    try:
        mode = path.stat().st_mode & 0o077
    except OSError:
        mode = 0
    if mode:
        raise BindingRejected(
            "SERVER_SIGNING_KEY_PERMISSIONS",
            f"服务端签名密钥权限过宽（group/other 可读 = 0{mode:o}）：{path}",
        )
    key = raw.strip()
    if len(key) < AUTH_KEY_MIN_BYTES:
        raise BindingRejected(
            "SERVER_SIGNING_KEY_INVALID",
            f"服务端签名密钥长度不足（<{AUTH_KEY_MIN_BYTES} 字节）：{path}",
        )
    return key


def _grant_payload_bytes(grant: dict) -> bytes:
    """授权凭证载荷的**规范化**序列化（签名与验签共用同一份字节）。

    载荷绑定的是**完整授权域**：库 + 项目 + 权威来源 + 授权者 + 范围 + 时间 + 事件 ID。

    **为什么必须带库与来源**：`dd_v1_entities` 的主键是 `(library_id, entity_id)`
    ⇒ 实体 ID **仅库内唯一**。只带 `project_id` 的凭证在两个库同名项目之间
    无法区分授权域 ⇒ 跨库串权（这是 R67-A1-01 判定的根因）。

    ``library_id`` / ``source_ref`` 允许为空串——那是**签发时没能唯一确定授权域**
    的情形（R73-A1-01）：此时该凭证**不可用于绑定**，绑定点直接拒
    （见 :func:`_check_authorization_domain`）。绑定点**不会**拿可变登记去补空域。
    """
    fields = (
        "grant_id", "project_id", "library_id", "source_ref",
        "authorized_by", "scope", "issued_at",
    )
    return json.dumps(
        {k: grant[k] for k in fields},
        sort_keys=True, ensure_ascii=False, separators=(",", ":"),
    ).encode("utf-8")


def _sign_payload(payload: bytes, key: bytes) -> str:
    return hmac.new(key, payload, hashlib.sha256).hexdigest()


def _encode_grant(payload: bytes, signature: str) -> str:
    b64 = base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")
    return f"{b64}.{signature}"


def issue_authorization_grant(
    project_id: str,
    authorized_by: str,
    scope: str = SCOPE_SYNTHETIC_ISOLATED,
    grant_id: str | None = None,
    issued_at: float | None = None,
    library_id: str = "",
    source_ref: str = "",
    db_path: Path | None = None,
) -> dict:
    """**服务端**签发授权凭证（候选侧拿不到私钥 ⇒ 签不出来）。

    返回 ``grant_id / project_id / library_id / source_ref / authorized_by / scope /
    issued_at / token``。``token`` = ``base64url(payload).hmac_sha256(payload)``，
    绑定时由服务端用**同一把私钥**验签。

    ## 授权域（**签发即绑定**）

    凭证载荷绑定的是**完整授权域**，不是裸的 ``project_id``：

    - ``library_id``：**授权覆盖哪个库**。留空 ⇒ 由服务端在**签发时**按可信授权登记
      （``dd_v1_libraries`` 活动授权 ＋ ``dd_v1_entities`` 项目登记）唯一确定：
      候选库 = 该库**当前活动授权**（已登记且未撤销）且登记了该项目，
      其中**授权者等于本签发主体**的库必须**唯一**；唯一 ⇒ 把它与其权威出处**签进载荷**。
      定不下来 ⇒ 留空 ⇒ 该凭证**不可用于绑定**（绑定点按「无可信授权域」拒）。
    - ``source_ref``：**可信权威来源**（该库该项目的权威出处）。留空 ⇒ 由服务端
      从权威登记（``dd_v1_entities``）解析；解析不到 ⇒ 必须显式给出。

    **为什么必须在签发时定死**：绑定点的登记（``dd_v1_libraries.authorized_by``、
    ``dd_v1_entities`` 的登记集合）**可被事后改写** ⇒ 在绑定时用它推断授权域，
    等于让旧凭证的授权域**事后被重解释**（R73-A1-01 根因 2）。
    签发时确定并签入载荷 ⇒ 授权域此后**不可变**。

    注意：本函数是**签发方**的接口（服务端持有私钥才跑得起来），
    与调用方接口 :func:`bind_record_to_authorized_project` 是两件事——
    后者**不接受** ``authorized_by``。
    """
    pid = (project_id or "").strip()
    if not pid:
        raise ValueError("project_id 不能为空")
    who = (authorized_by or "").strip()
    if not who:
        raise ValueError("authorized_by 不能为空：服务端签发也必须有授权主体")
    if scope not in (SCOPE_SYNTHETIC_ISOLATED, SCOPE_PRODUCTION):
        raise ValueError(f"未知授权范围：{scope}")
    key = _load_server_signing_key()
    lib = (library_id or "").strip()
    src = (source_ref or "").strip()
    if db_path is not None:
        # 服务端持有权威登记 ⇒ 把授权域**在签发时**解析成明确的一份并写进签名载荷。
        # R76-A1-01：**完整显式域**（库＋来源都给全）同样必须过这条可信解析 ——
        # 旧实现在「库与来源都给全」时**整段跳过**解析 ⇒ 显式域绕过授权主体校验
        # ⇒ 任何主体都能给任意库签出**可绑定**的凭证。
        # 解析不到（未登记 / 授权者不唯一 / 库非活动授权 / **该主体对该库无授权证明**）
        # ⇒ 留空 ⇒ 该凭证不可用于绑定（绑定点按「无可信授权域」拒）。
        conn = mf._connect(db_path)
        _ensure_schema(conn)
        resolved_lib, resolved_src = _resolve_signing_domain(
            conn, pid, who, lib, src,
        )
        # 解析结果**原样**采用：解析不出就留空，**不得**回落到调用方给的
        # 未经校验的显式值（回落＝显式域绕过解析＝R76-A1-01 根因 2）。
        lib = resolved_lib
        src = resolved_src
    grant = {
        "grant_id": (grant_id or "").strip() or f"grant-{uuid.uuid4().hex[:16]}",
        "project_id": pid,
        "library_id": lib,
        "source_ref": src,
        "authorized_by": who,
        "scope": scope,
        "issued_at": float(issued_at if issued_at is not None else time.time()),
    }
    payload = _grant_payload_bytes(grant)
    token = _encode_grant(payload, _sign_payload(payload, key))
    return {**grant, "token": token}


def _project_registrations(conn, project_id: str) -> list[tuple[str, str]]:
    """权威登记里该项目的登记项：``[(library_id, source_ref), …]``（仅集团根）。"""
    rows = conn.execute(
        "SELECT library_id, source_ref FROM dd_v1_entities "
        "WHERE entity_id=? AND is_group_root=1",
        (project_id,),
    ).fetchall()
    return [(r["library_id"], (r["source_ref"] or "").strip()) for r in rows]


def _library_authorized_by(conn, library_id: str) -> str:
    """Manifest 授权登记里该库的授权者（未登记 ⇒ 空串）。

    ``dd_v1_libraries`` 与 ``dd_v1_entities`` 在**同一个** Manifest 库里
    （两者都走 ``mf._connect``）⇒ 这里直接查同一连接即可，不必另开库。
    """
    try:
        row = conn.execute(
            "SELECT authorized_by FROM dd_v1_libraries WHERE library_id=?",
            (library_id,),
        ).fetchone()
    except sqlite3.Error:
        return ""
    return ((row["authorized_by"] if row else "") or "").strip()


def _library_authorized_at(conn, library_id: str) -> float | None:
    """Manifest 授权登记里该库**当前**授权登记时刻（查无行 / 读不到 ⇒ ``None``）。

    复用既有权威字段 ``dd_v1_libraries.authorized_at``（**不新建台账**）：
    它是「这一次授权**何时**由谁给出」的既有事实 ⇒ 可用于判
    「凭证签发于本次授权登记**之前** ⇒ 属旧授权实例的旧票」。
    """
    try:
        row = conn.execute(
            "SELECT authorized_at FROM dd_v1_libraries WHERE library_id=?",
            (library_id,),
        ).fetchone()
    except sqlite3.Error:
        return None
    if row is None or row["authorized_at"] is None:
        return None
    try:
        return float(row["authorized_at"])
    except (TypeError, ValueError):
        return None


# ── Manifest 活动授权读取结果（R73-A1-01 硬门）────────────────────────────
# 「未撤销」**不等于**「活动授权」：库必须**已登记**且**未撤销**才算活动授权。
AUTH_ACTIVE = "ACTIVE"                # 已登记且未撤销 ⇒ 活动授权
AUTH_REVOKED = "REVOKED"              # 已登记但已撤销
AUTH_NOT_REGISTERED = "NOT_REGISTERED"  # 从未登记（查无行）
AUTH_READ_FAILED = "READ_FAILED"      # 读取异常（SQLite 错误）


def _library_authorization_state(conn, library_id: str) -> str:
    """Manifest 活动授权登记的**当前状态**（fail-closed）。

    语义（R73-A1-01）：

    - 查无行 ⇒ ``AUTH_NOT_REGISTERED``：**从未授权**的库按**未授权**处理。
      旧实现把「查无行」当成「未撤销 ⇒ 活动授权」，等于把「没授权」当成
      「有授权」——这是 R73-A1-01 根因 1。
    - 有行但 ``revoked_at`` 非空 ⇒ ``AUTH_REVOKED``。
    - 读取异常（``sqlite3.Error``）⇒ ``AUTH_READ_FAILED``：**读取失败即拒**，
      绝不能把「读不到」当成「没撤销」。
    - 有行且未撤销 ⇒ ``AUTH_ACTIVE``（唯一放行态）。
    """
    try:
        row = conn.execute(
            "SELECT revoked_at FROM dd_v1_libraries WHERE library_id=?",
            (library_id,),
        ).fetchone()
    except sqlite3.Error:
        return AUTH_READ_FAILED
    if row is None:
        return AUTH_NOT_REGISTERED
    return AUTH_REVOKED if row["revoked_at"] is not None else AUTH_ACTIVE


def _registered_source_ref(conn, library_id: str, project_id: str) -> str:
    """权威登记中该库该项目的权威出处（查不到 ⇒ 空串）。"""
    row = conn.execute(
        "SELECT source_ref FROM dd_v1_entities WHERE library_id=? AND entity_id=?",
        (library_id, project_id),
    ).fetchone()
    return ((row["source_ref"] if row else "") or "").strip()


def _verify_authorization_grant(token: str) -> dict:
    """服务端验签。凭证不是本服务端签的 ⇒ 直接拒。"""
    # 先取私钥：服务端拿不到私钥时**一律拒**（fail-closed），
    # 不给「格式不对 / 缺凭证」这类理由开后门。
    key = _load_server_signing_key()
    raw = (token or "").strip()
    if not raw:
        raise BindingRejected("AUTHORIZATION_GRANT_MISSING", "缺少服务端签发的授权凭证")
    if "." not in raw:
        raise BindingRejected("AUTHORIZATION_GRANT_MALFORMED", "授权凭证格式非法")
    b64, sig = raw.rsplit(".", 1)
    try:
        payload = base64.urlsafe_b64decode(b64 + "=" * (-len(b64) % 4))
    except Exception:
        raise BindingRejected("AUTHORIZATION_GRANT_MALFORMED", "授权凭证载荷无法解码")
    if not hmac.compare_digest(_sign_payload(payload, key), sig):
        raise BindingRejected(
            "AUTHORIZATION_SIGNATURE_INVALID",
            "授权凭证验签失败：不是本服务端签发的凭证",
        )
    try:
        grant = json.loads(payload.decode("utf-8"))
    except Exception:
        raise BindingRejected("AUTHORIZATION_GRANT_MALFORMED", "授权凭证载荷无法解析")
    for field in ("grant_id", "project_id", "authorized_by", "scope", "issued_at"):
        if field not in grant:
            raise BindingRejected("AUTHORIZATION_GRANT_MALFORMED", f"授权凭证缺字段：{field}")
    return grant


# ── 绑定指纹 ───────────────────────────────────────────────────────────────
def binding_fingerprint(
    record_uid: str,
    library_id: str,
    project_id: str,
    source_ref: str,
    authorization_grant_id: str,
    authorized_by: str,
) -> str:
    """校验指纹 = sha256(规范化绑定事实)。

    指纹**绑定权威出处**：改了 source_ref / 授权事件 / 授权主体，指纹必变。
    """
    payload = json.dumps(
        {
            "record_uid": record_uid,
            "library_id": library_id,
            "project_id": project_id,
            "source_ref": source_ref,
            "authorization_grant_id": authorization_grant_id,
            "authorized_by": authorized_by,
        },
        sort_keys=True, ensure_ascii=False, separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def verify_binding_fingerprint(binding: dict) -> bool:
    """回读时自校验：指纹与绑定事实是否仍然自洽。"""
    if not binding:
        return False
    expect = binding_fingerprint(
        record_uid=binding.get("record_uid", ""),
        library_id=binding.get("library_id", ""),
        project_id=binding.get("project_id", ""),
        source_ref=binding.get("source_ref", ""),
        authorization_grant_id=binding.get("authorization_grant_id", ""),
        authorized_by=binding.get("authorized_by", ""),
    )
    return hmac.compare_digest(expect, binding.get("fingerprint", ""))


def _binding_readback(row: dict) -> dict:
    """绑定事实的**只读回读**形状：项目标识 + 授权出处 + 校验指纹。"""
    return {
        "op_id": row["op_id"],
        "record_uid": row["record_uid"],
        "library_id": row["library_id"],
        "project_id": row["project_id"],
        "source_ref": row["source_ref"],
        "authorization_grant_id": row["authorization_grant_id"],
        "authorized_by": row["authorized_by"],
        "fingerprint": row["fingerprint"],
        "bound_at": row["bound_at"],
        "authority_registry": "dd_v1_entities",
        "formal_entry_enabled": FORMAL_ENTRY_ENABLED,
    }


# ── 绑定入口（调用方接口）──────────────────────────────────────────────────
def _resolve_signing_domain(
    conn,
    project_id: str,
    issuer: str,
    want_lib: str = "",
    want_src: str = "",
) -> tuple[str, str]:
    """**签发时**确定授权域：``(library_id, source_ref)``——结果会被**签进载荷**。

    分层收窄（由强到弱），任何一层给出**唯一**结果就采用；都定不下来
    ⇒ 返回 ``("", "")`` ⇒ 该凭证**不可用于绑定**（绑定点按「无可信授权域」拒）：

    1. ``want_lib``：调用方**显式指定**的库（最强）。
    2. 候选 = 三件事都成立者：
       a. 该库在权威主体登记（``dd_v1_entities``）里把该项目登记为**集团根**；
       b. 该库在 Manifest 授权登记（``dd_v1_libraries``）里**当前活动授权**
          （已登记且未撤销）——未登记/已撤销/读不到的库**不算候选**；
       c. 该库登记的**授权者**等于本次签发主体 ``issuer``——
          否则这份凭证等于替「无权授权该库的主体」签了字，不可信。
    3. ``want_src`` 非空 ⇒ 先按权威出处收窄。
    4. 候选仍多于一个 ⇒ **不确定即拒**（返回空域，不猜）。

    **为什么必须在签发时定死**：绑定点的登记（``dd_v1_libraries.authorized_by``、
    ``dd_v1_entities`` 的登记集合）**可被事后改写** ⇒ 在绑定时用它推断授权域，
    等于让旧凭证的授权域**事后被重解释**（R73-A1-01 根因 2：
    ``mf.register_library`` 重登记后，旧凭证漂到了另一个库）。
    签发时确定并签入载荷 ⇒ 授权域此后**不可变**。
    """
    if want_lib:
        lib = want_lib
        src = want_src or _registered_source_ref(conn, lib, project_id)
        # R76-A1-01（授权主体与签名授权事实不匹配）：**显式**指定库同样要过
        # **授权主体**校验。否则完整显式域（库＋来源都给全）会绕过解析 ⇒
        # 任何签发主体都能给任意库签出**可绑定**的凭证（签出来的主体与该库的
        # 授权主体毫无关系）。
        # 判定用**既有权威字段**（``dd_v1_libraries.authorized_by`` ＋ 活动授权状态）：
        # 该库当前**活动授权**的授权者必须就是本次签发主体 ``issuer``；
        # 不成立 ⇒ 本主体对该库**无授权证明** ⇒ 该签发物**不可用于绑定**
        # （授权域留空 ⇒ 绑定点按「无可信授权域」拒）。
        # 未登记 / 已撤销 / 读不到的库**不在此判**（绑定点各有专属拒绝码），
        # 避免抢在既有拒绝码前面改变既有语义。
        if _library_authorization_state(conn, lib) == AUTH_ACTIVE:
            registered_by = _library_authorized_by(conn, lib)
            if registered_by and registered_by != issuer:
                return "", ""
        return lib, src

    candidates = [
        (lib, src) for lib, src in _project_registrations(conn, project_id)
        if _library_authorization_state(conn, lib) == AUTH_ACTIVE
        and _library_authorized_by(conn, lib) == issuer
    ]
    if want_src:
        candidates = [(lib, src) for lib, src in candidates if src == want_src]
    if len(candidates) != 1:
        return "", ""
    lib, src = candidates[0]
    if not src:
        src = _registered_source_ref(conn, lib, project_id)
    return lib, src


def _check_authorization_domain(
    grant: dict,
    library_id: str,
    project_source_ref: str,
    conn,
    db_path: Path | None = None,
) -> None:
    """绑定点**复核**授权域：签名确定的域必须完整、逐项一致，且库当前活动授权。

    这是 R67-A1-01 的硬门，R73-A1-01 在其上收紧两点。

    - ① **签名域必须完整**：凭证载荷里的 ``library_id`` 与 ``source_ref``
      都必须非空。空 ⇒ **无可信授权域 ⇒ 拒**（``AUTHORIZATION_DOMAIN_UNRESOLVED``）。
      绑定点**不再**用可变登记去补签名空域（旧实现的「按授权者收窄」与
      「len(raw)==1 回退」都基于可变登记 ⇒ 授权域会被事后重解释）。
    - ② **逐项一致**：凭证覆盖的库 == 记录所属库（否则跨库串权被拒）；
      凭证绑定的权威来源 == 该库该项目的权威登记出处 == 记录的权威出处。
    - ③ **当前活动授权**：该库必须在 Manifest 授权登记里**存在且未撤销**；
      **查无行（未登记）与读取异常一律按未授权处理**（fail-closed）。

    拒绝一律抛 :class:`BindingRejected`（状态恒为 REJECTED，不留半成功）。
    """
    pid = grant.get("project_id") or ""

    # ① 签名域必须完整 —— 空域无可信授权事实 ⇒ 拒（不再推断补齐）。
    grant_lib = (grant.get("library_id") or "").strip()
    grant_src = (grant.get("source_ref") or "").strip()
    if not grant_lib or not grant_src:
        raise BindingRejected(
            "AUTHORIZATION_DOMAIN_UNRESOLVED",
            f"授权凭证未签入完整授权域（库={grant_lib!r} 来源={grant_src!r}）："
            f"无可信授权域即拒（授权域必须在签发时确定并签入）",
        )

    # ② 库：凭证覆盖的库 == 记录所属库（跨库串权硬门）。
    if grant_lib != library_id:
        raise BindingRejected(
            "AUTHORIZATION_LIBRARY_MISMATCH",
            f"授权凭证覆盖的库与请求记录所属库不一致："
            f"凭证库={grant_lib}，记录库={library_id}（跨库串权一律拒绝）",
        )

    # ③ 来源：凭证绑定的来源 == 该库该项目的权威登记出处 == 记录的权威出处。
    registered_src = _registered_source_ref(conn, library_id, pid)
    if grant_src != registered_src or grant_src != project_source_ref:
        raise BindingRejected(
            "AUTHORIZATION_SOURCE_MISMATCH",
            f"授权凭证绑定的权威来源与登记出处不一致："
            f"凭证来源={grant_src}，登记出处={registered_src}，"
            f"记录出处={project_source_ref}",
        )

    # ④ 当前活动授权：必须**存在**且未撤销（查无行 / 读取异常 ⇒ 未授权）。
    state = _library_authorization_state(conn, library_id)
    if state == AUTH_REVOKED:
        raise BindingRejected(
            "AUTHORIZATION_LIBRARY_REVOKED",
            f"材料库已撤销授权：{library_id}（撤权库不得再绑定）",
        )
    if state == AUTH_NOT_REGISTERED:
        raise BindingRejected(
            "AUTHORIZATION_LIBRARY_NOT_REGISTERED",
            f"材料库未在 Manifest 授权登记中登记：{library_id}"
            f"（未授权的库不得绑定）",
        )
    if state == AUTH_READ_FAILED:
        raise BindingRejected(
            "AUTHORIZATION_LIBRARY_STATE_UNREADABLE",
            f"读取材料库授权状态失败：{library_id}（读取失败即拒）",
        )

    # ⑤ 签名授权事实**仍适用**（R76-A1-01 硬门）。
    #    凭证签名载荷里的授权主体，必须**仍是**该库**当前**登记的授权主体
    #    （``dd_v1_libraries.authorized_by``）⇒ 原授权被**不同主体接管**后，
    #    旧凭证**不得复活**；且凭证签发时刻不得早于该库**当前**授权登记时刻
    #    （``dd_v1_libraries.authorized_at``）⇒ 撤销后重新授权属于**新**授权实例，
    #    旧实例的凭证**不得复活**。
    #    这两项只做**否决**（fail-closed），**不**用可变登记去推断/补齐签名域
    #    （R73 硬门 5a 仍然成立：签名域为空依旧直接拒）。
    current_subject = _library_authorized_by(conn, library_id)
    grant_subject = (grant.get("authorized_by") or "").strip()
    if current_subject != grant_subject:
        raise BindingRejected(
            "AUTHORIZATION_SUBJECT_MISMATCH",
            f"授权凭证的授权主体与该库当前登记的授权主体不一致："
            f"凭证授权主体={grant_subject or '(空)'}，"
            f"当前授权主体={current_subject or '(未登记/读不到)'}",
        )
    authorized_at = _library_authorized_at(conn, library_id)
    issued_at = grant.get("issued_at")
    if authorized_at is not None and issued_at is not None:
        try:
            issued_value = float(issued_at)
        except (TypeError, ValueError):
            issued_value = None
        if issued_value is not None and issued_value < authorized_at:
            raise BindingRejected(
                "AUTHORIZATION_GRANT_STALE",
                f"授权凭证签发于该库当前授权登记之前："
                f"凭证签发={issued_value}，当前授权登记={authorized_at}"
                f"（旧授权实例的凭证不得复活）",
            )


def bind_record_to_authorized_project(
    record_uid: str,
    project_id: str,
    authorization_grant: str,
    op_id: str | None = None,
    authorized_by: str | None = None,
    db_path: Path | None = None,
) -> dict:
    """把一条**记录**（``dd_v1_checklist_items.item_uid``）绑定到**已授权项目**。

    ## 拒绝什么（明确拒绝码）

    - ``CALLER_SUPPLIED_AUTHORIZED_BY``：调用方自填 ``authorized_by`` ⇒ 一律拒绝。
      授权主体只能来自服务端签发的凭证。
    - ``AUTHORIZATION_SIGNATURE_INVALID`` / ``AUTHORIZATION_GRANT_MISSING``：
      凭证不是服务端签的 ⇒ 一律拒绝。
    - ``PRODUCTION_SCOPE_NOT_ENABLED`` / ``AUTHORIZATION_SCOPE_NOT_ALLOWED``：
      正式入口未开放 ⇒ 生产范围凭证一律拒绝。
    - ``PROJECT_NOT_REGISTERED``：项目不在权威主体登记里
      ⇒ **手写归属**与**自动假设项目**一律拒绝。
    - ``PROJECT_NOT_AUTHORITATIVE``：项目不是权威登记中标记的集团根。
    - ``PROJECT_SOURCE_MISMATCH``：记录的权威出处与项目的权威出处不一致
      ⇒ 不得以手写归属冒充授权。
    - ``ValueError``（空 ``source_ref``）：登记与绑定共用的硬门，空出处一律拒绝。

    ## 幂等

    同一 ``op_id`` 重复提交 ⇒ **0 新增**（返回既有绑定事实，``created=False``）。
    ``op_id`` 省略时按绑定事实派生 ⇒ 同一绑定重复提交仍是 0 新增。
    """
    if authorized_by is not None:
        raise BindingRejected(
            "CALLER_SUPPLIED_AUTHORIZED_BY",
            "authorized_by 只能由服务端签发：调用方自填一律拒绝",
        )

    uid = (record_uid or "").strip()
    if not uid:
        raise ValueError("record_uid 不能为空")
    pid = (project_id or "").strip()
    if not pid:
        raise ValueError("project_id 不能为空")

    grant = _verify_authorization_grant(authorization_grant)
    scope = grant["scope"]
    if scope == SCOPE_PRODUCTION and not FORMAL_ENTRY_ENABLED:
        raise BindingRejected(
            "PRODUCTION_SCOPE_NOT_ENABLED",
            "正式入口未开放：生产范围的授权凭证一律拒绝",
        )
    if scope != SCOPE_SYNTHETIC_ISOLATED:
        raise BindingRejected(
            "AUTHORIZATION_SCOPE_NOT_ALLOWED",
            f"本轮只接受合成隔离范围的授权凭证：{scope}",
        )
    if grant["project_id"] != pid:
        raise BindingRejected(
            "AUTHORIZATION_PROJECT_MISMATCH",
            "授权凭证覆盖的项目与请求的项目不一致",
        )
    issuer = (grant["authorized_by"] or "").strip()
    if not issuer:
        raise BindingRejected("AUTHORIZATION_GRANT_MALFORMED", "授权凭证缺授权主体")

    conn = mf._connect(db_path)
    _ensure_schema(conn)

    item = conn.execute(
        "SELECT * FROM dd_v1_checklist_items WHERE item_uid=?", (uid,)
    ).fetchone()
    if item is None:
        raise BindingRejected("RECORD_NOT_FOUND", f"记录不存在：{uid}")
    record = dict(item)
    library_id = record["library_id"]

    # 硬门复用：登记与绑定同一个实现，空出处一律 ValueError。
    record_source_ref = _require_source_ref(record.get("source_ref") or "")

    entity = conn.execute(
        "SELECT * FROM dd_v1_entities WHERE library_id=? AND entity_id=?",
        (library_id, pid),
    ).fetchone()
    if entity is None:
        raise BindingRejected(
            "PROJECT_NOT_REGISTERED",
            f"项目未在权威主体登记中登记：{pid}（手写归属 / 自动假设项目一律拒绝）",
        )
    project = dict(entity)
    project_source_ref = _require_source_ref(project.get("source_ref") or "")
    if not project.get("is_group_root"):
        raise BindingRejected(
            "PROJECT_NOT_AUTHORITATIVE",
            "项目必须是权威登记中标记为集团根（is_group_root=1）的那一条",
        )
    if project_source_ref != record_source_ref:
        raise BindingRejected(
            "PROJECT_SOURCE_MISMATCH",
            "记录与项目的权威出处不一致：不得以手写归属冒充授权",
        )

    _check_authorization_domain(grant, library_id, project_source_ref, conn, db_path)

    fingerprint = binding_fingerprint(
        record_uid=uid,
        library_id=library_id,
        project_id=pid,
        source_ref=project_source_ref,
        authorization_grant_id=grant["grant_id"],
        authorized_by=issuer,
    )
    op = (op_id or "").strip() or f"op-{fingerprint[:32]}"

    existing = conn.execute(
        "SELECT * FROM dd_v1_project_bindings WHERE op_id=?", (op,)
    ).fetchone()
    if existing is not None:
        ex = dict(existing)
        if ex["fingerprint"] != fingerprint:
            raise BindingRejected(
                "OP_ID_CONFLICT",
                "同一 op_id 已绑定到不同内容：不得覆盖既有绑定事实",
            )
        return {**_binding_readback(ex), "status": "ALREADY_BOUND",
                "created": False, "idempotent": True}

    same_record = conn.execute(
        "SELECT * FROM dd_v1_project_bindings WHERE record_uid=?", (uid,)
    ).fetchone()
    if same_record is not None:
        ex = dict(same_record)
        if ex["fingerprint"] != fingerprint:
            raise BindingRejected(
                "RECORD_ALREADY_BOUND",
                "该记录已绑定到其他项目：一个记录只能归属一个已授权项目",
            )
        return {**_binding_readback(ex), "status": "ALREADY_BOUND",
                "created": False, "idempotent": True}

    try:
        conn.execute(
            """INSERT INTO dd_v1_project_bindings
               (op_id, record_uid, library_id, project_id, source_ref,
                authorization_grant_id, authorized_by, fingerprint, bound_at)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (op, uid, library_id, pid, project_source_ref, grant["grant_id"],
             issuer, fingerprint, time.time()),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        raise BindingRejected(
            "RECORD_ALREADY_BOUND",
            "该记录已被绑定：一个记录只能归属一个已授权项目",
        )

    row = conn.execute(
        "SELECT * FROM dd_v1_project_bindings WHERE op_id=?", (op,)
    ).fetchone()
    return {**_binding_readback(dict(row)), "status": "BOUND",
            "created": True, "idempotent": False}


# ── 只读回读 ───────────────────────────────────────────────────────────────
def get_binding(op_id: str, db_path: Path | None = None) -> dict | None:
    """按 ``op_id`` 回读绑定事实（项目标识 + 授权出处 + 校验指纹）。"""
    conn = mf._connect(db_path)
    _ensure_schema(conn)
    row = conn.execute(
        "SELECT * FROM dd_v1_project_bindings WHERE op_id=?", (op_id,)
    ).fetchone()
    return _binding_readback(dict(row)) if row else None


def get_binding_by_record(record_uid: str, db_path: Path | None = None) -> dict | None:
    """按记录回读绑定事实。"""
    conn = mf._connect(db_path)
    _ensure_schema(conn)
    row = conn.execute(
        "SELECT * FROM dd_v1_project_bindings WHERE record_uid=?", (record_uid,)
    ).fetchone()
    return _binding_readback(dict(row)) if row else None


def list_bindings(library_id: str = "", db_path: Path | None = None) -> list[dict]:
    """列出绑定事实（可按 library_id 过滤）。"""
    conn = mf._connect(db_path)
    _ensure_schema(conn)
    if library_id:
        rows = conn.execute(
            "SELECT * FROM dd_v1_project_bindings WHERE library_id=? ORDER BY bound_at",
            (library_id,),
        )
    else:
        rows = conn.execute(
            "SELECT * FROM dd_v1_project_bindings ORDER BY bound_at")
    return [_binding_readback(dict(r)) for r in rows]


def bindings_count(db_path: Path | None = None) -> int:
    """绑定事实条数（幂等读数用）。"""
    conn = mf._connect(db_path)
    _ensure_schema(conn)
    return conn.execute(
        "SELECT COUNT(*) c FROM dd_v1_project_bindings"
    ).fetchone()["c"]
