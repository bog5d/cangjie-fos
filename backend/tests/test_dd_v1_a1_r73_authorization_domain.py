"""A1 · R73-A1-01「原授权域硬门」返修回归测试（继承 R67-A1-01，不新增 Gate）。

R73 权威裁决事件：``bog5d/cangjie-fos#71:8075330199@2026-12-25T20:07:36Z``
（Dot R73-A1-01 独立复验：CHANGES_REQUIRED，severity=P0，唯一返修入口）。
同步索引：``bog5d/cangjie-gm#325:8075332734@2026-12-25T20:07:44Z``（Dot R73）。

## 两项新根因（原样复述，不改口径）

**根因 1（未登记 Manifest 的实体仍可绑定）**
无 Manifest 登记的实体 C，仅用原 ``register_entity`` / ``ingest_checklist``
给权威实体与记录，签发时给出**显式** C+source；此时
``mf.get_library(C)`` 返回 ``None``（该库**从未**在授权登记里），
实际 ``bind`` 仍返回 **BOUND / created=True / 1 行**。
预期：**拒绝、0 行**。
根因在旧实现的 ``_library_revoked``：对**查无行**与 **SQLite 异常**一律返回
``False`` ⇒ 把「未撤销」当成了「活动授权」。

**根因 2（授权域事后被重解释）**
签发与验签只带**可变登记推断出的**库／来源／授权者（授权者推断与
``len(raw)==1`` 回退**不是**不可变授权事实）。事后经 ``mf.register_library``
**重登记**（A 的授权者变 ``NEW-A``、B 的授权者变 ``A``）**未重新签发**，
旧凭证绑定 B 的新记录**仍 BOUND / 1 行** ⇒ 原授权域被事后重解释。
另：只登记 B（授权者 B）时用旧签发接口 ``issue_authorization_grant(P, A)``
（``db_path`` 空）签名域为空，实际**仍 BOUND B / 1 行**；
预期：**无可信授权域即拒**。

## 最低修法（本轮落地口径）

1. 原 Manifest **活动授权**读取必须**存在且未撤销**；**读取失败即拒**
   （查无行 = 未登记 ≠ 未撤销）。
2. **签发时**按可信授权登记确定**唯一完整**的库／项目／来源并**签入载荷**；
   确定不了 ⇒ 该凭证**不可用于绑定**。
3. **绑定只检验签名确定域 ＋ 当前活动授权**；**不得**在绑定时用可变登记
   或裸项目 ID 补签名空域。
4. 现有合法同域路径保留（回归见本文件末与既有 R67 文件）。

## 本文件覆盖（固定分母：2 新根因 + 2 反例 + 3 组正负对照）

- 根因 1：未登记 Manifest 的库 ⇒ 拒绝、**0 行**。
- 根因 2：重登记后旧凭证 ⇒ 拒绝、**0 行**；空签名域 ⇒ 拒绝、**0 行**。
- 反例 A：跨库同名项目 ID ⇒ 跨库被拒、**总数仍为 1**。
- 反例 B：撤权库 ⇒ 拒绝、**零新增**。
- 正负对照：同域绑定 BOUND/created=true；重复同 op ALREADY_BOUND/created=false
  且指纹两次一致；production 范围仍拒绝（**带计数**）。

零真实数据、零真实企业名、零真实租户；正式入口保持关闭。
"""
from __future__ import annotations

import os
import sqlite3

import pytest

from cangjie_fos.services import dd_v1_manifest_service as mf
from cangjie_fos.services import dd_v1_requirement_service as rq

# ── 合成隔离常量（全部 SYNTH-*，不得出现真实企业名）───────────────────────
LIB_A = "SYNTH-LIB-R73-A"
LIB_B = "SYNTH-LIB-R73-B"
LIB_C = "SYNTH-LIB-R73-C"          # **从未**在 Manifest 授权登记里
PROJECT_ID = "SYNTH-PROJECT-R73-SAME-NAME"
SOURCE_A = "SYNTH-AUTH-REGISTRY-R73-A"
SOURCE_B = "SYNTH-AUTH-REGISTRY-R73-B"
SOURCE_C = "SYNTH-AUTH-REGISTRY-R73-C"
AUTHORITY_A = "SYNTH-AUTHORITY-R73-A"
AUTHORITY_B = "SYNTH-AUTHORITY-R73-B"
AUTHORITY_C = "SYNTH-AUTHORITY-R73-C"
NEW_AUTHORITY = "SYNTH-AUTHORITY-R73-NEW-A"
INSTITUTION = "SYNTH-INSTITUTION-R73"
RAW_TEXT = "SYNTH-CHECKLIST-ITEM-TEXT-R73"
SERVER_KEY = "SYNTH-server-signing-key-for-tests-only-r73-0123456789"


@pytest.fixture(autouse=True)
def _isolate(tmp_path, monkeypatch):
    monkeypatch.setenv("CANGJIE_DD_V1_DATA_DIR", str(tmp_path / "_plane"))
    monkeypatch.setenv("CANGJIE_DD_V1_AUTH_KEY_FILE", str(tmp_path / "_server_key"))
    mf.close_all()
    yield
    mf.close_all()


@pytest.fixture()
def server_key(tmp_path, monkeypatch):
    """服务端自有私钥（0600）。测试扮演**服务端**签发方。"""
    p = tmp_path / "_server_key"
    p.write_text(SERVER_KEY, encoding="utf-8")
    os.chmod(p, 0o600)
    monkeypatch.setenv("CANGJIE_DD_V1_AUTH_KEY_FILE", str(p))
    return p


@pytest.fixture()
def db(tmp_path):
    return tmp_path / "_dp" / "manifest.sqlite"


def _ingest(db, library_id, source_ref) -> str:
    before = {o["item_uid"] for o in rq.list_obligations(library_id, db_path=db)}
    rq.ingest_checklist(
        library_id,
        [{"item_no": "SYNTH-ITEM-0001", "raw_text": RAW_TEXT,
          "source_ref": source_ref}],
        institution=INSTITUTION, db_path=db,
    )
    after = rq.list_obligations(library_id, db_path=db)
    new = [o["item_uid"] for o in after if o["item_uid"] not in before]
    assert len(new) == 1, f"本次应只新增一条记录，实际 {len(new)} 条"
    return new[0]


def _register_root(db, library_id, entity_id=PROJECT_ID, source_ref=None):
    rq.register_entity(
        library_id, entity_id, "SYNTH-PROJECT-DISPLAY-NAME",
        relation="parent", is_group_root=True,
        source_ref=source_ref or SOURCE_A, db_path=db,
    )


def _register_library(db, library_id, authorized_by, tmp_path):
    """**合法注册**一个材料库（Manifest 活动授权登记）。"""
    root = tmp_path / f"_root_{library_id}"
    root.mkdir(parents=True, exist_ok=True)
    return mf.register_library(
        library_id, str(root), authorized_by,
        display_name=f"SYNTH-DISPLAY-{library_id}", db_path=db,
    )


def _issue(rq, project_id=PROJECT_ID, authorized_by=AUTHORITY_A, **kwargs):
    return rq.issue_authorization_grant(project_id, authorized_by, **kwargs)


# ── 根因 1：未登记 Manifest 的库不得绑定 ────────────────────────────────────
def test_root_cause_1_unregistered_library_cannot_bind(db, server_key, tmp_path):
    """根因 1：**从未**在 Manifest 授权登记里的库 ⇒ 拒绝、0 行。

    修复前：``mf.get_library(C)`` 为 ``None``（未登记），但 ``bind`` 仍
    **BOUND / created=True / 1 行**——旧 ``_library_revoked`` 把「查无行」
    当成了「未撤销 ⇒ 活动授权」。
    修复后：**拒绝、0 行**。
    """
    # C **不**调用 mf.register_library ⇒ Manifest 授权登记里没有它。
    _register_root(db, LIB_C, source_ref=SOURCE_C)
    uid = _ingest(db, LIB_C, SOURCE_C)
    assert mf.get_library(LIB_C, db_path=db) is None, "前置：C 必须未登记"

    # 签发时给出**显式** C+source（旧实现的「显式指定」路径照样有洞）。
    grant = _issue(
        rq, authorized_by=AUTHORITY_C, grant_id="SYNTH-GRANT-R73-UNREG",
        library_id=LIB_C, source_ref=SOURCE_C, db_path=db,
    )

    with pytest.raises(rq.BindingRejected) as ei:
        rq.bind_record_to_authorized_project(
            uid, PROJECT_ID, grant["token"], op_id="op-synth-r73-unreg",
            db_path=db,
        )
    assert ei.value.status == "REJECTED"
    assert ei.value.reason == "AUTHORIZATION_LIBRARY_NOT_REGISTERED"
    # **0 行**（修复前这里是 1 行）。
    assert rq.bindings_count(db_path=db) == 0
    assert rq.get_binding_by_record(uid, db_path=db) is None


def test_root_cause_1_read_failure_is_treated_as_not_authorized(
    db, server_key, tmp_path,
):
    """根因 1 的另一半：**读取异常**也必须按「未授权」处理（fail-closed）。

    旧 ``_library_revoked`` 遇 ``sqlite3.Error`` 返回 ``False`` ⇒
    「读不到」被当成「没撤销 ⇒ 活动授权」。

    制造**真实**的读取异常：把 Manifest 授权登记表 ``dd_v1_libraries``
    从底层库里删掉 ⇒ 读该表时 SQLite 抛 ``sqlite3.OperationalError``
    （``sqlite3.Error`` 子类）⇒ 绑定点必须**读取失败即拒**。
    """
    _register_library(db, LIB_A, AUTHORITY_A, tmp_path)
    _register_root(db, LIB_A, source_ref=SOURCE_A)
    _ingest(db, LIB_A, SOURCE_A)

    # 真删表 ⇒ 后续读取 dd_v1_libraries 抛 sqlite3.OperationalError。
    # **独立库**：删表会污染共享库 ⇒ 本场景另起一个临时库。
    rdb = tmp_path / "_dp_readfail" / "manifest.sqlite"
    _register_library(rdb, LIB_A, AUTHORITY_A, tmp_path)
    _register_root(rdb, LIB_A, source_ref=SOURCE_A)
    r_uid = _ingest(rdb, LIB_A, SOURCE_A)
    r_grant = _issue(
        rq, grant_id="SYNTH-GRANT-R73-READFAIL2",
        library_id=LIB_A, source_ref=SOURCE_A, db_path=rdb,
    )
    conn = mf._connect(rdb)
    conn.execute("DROP TABLE dd_v1_libraries")
    conn.commit()
    with pytest.raises(sqlite3.Error):
        conn.execute("SELECT revoked_at FROM dd_v1_libraries WHERE library_id=?",
                     (LIB_A,)).fetchone()

    with pytest.raises(rq.BindingRejected) as ei:
        rq.bind_record_to_authorized_project(
            r_uid, PROJECT_ID, r_grant["token"], op_id="op-synth-r73-readfail",
            db_path=rdb,
        )
    assert ei.value.status == "REJECTED"
    assert ei.value.reason == "AUTHORIZATION_LIBRARY_STATE_UNREADABLE"
    assert rq.bindings_count(db_path=rdb) == 0


# ── 根因 2：授权域不得被事后重解释 ──────────────────────────────────────────
def test_root_cause_2_reregistered_library_does_not_reinterpret_old_grant(
    db, server_key, tmp_path,
):
    """根因 2：重登记后**未重新签发**的旧凭证不得绑定到另一个库。

    修复前：A/B 两个合法库同名项目；用 issuer A 签发后，经 ``mf.register_library``
    重登记（A 授权者变 NEW-A、B 授权者变 A），旧凭证绑定 **B** 的新记录
    **仍 BOUND / 1 行** ⇒ 原授权域被事后重解释。
    修复后：授权域在**签发时**定死并签入载荷 ⇒ **拒绝、0 行**。
    """
    _register_library(db, LIB_A, AUTHORITY_A, tmp_path)
    _register_library(db, LIB_B, AUTHORITY_B, tmp_path)
    _register_root(db, LIB_A, source_ref=SOURCE_A)
    _register_root(db, LIB_B, source_ref=SOURCE_B)
    uid_b = _ingest(db, LIB_B, SOURCE_B)

    # 签发：A 的授权者此刻是 AUTHORITY_A ⇒ 授权域唯一确定为 (LIB_A, SOURCE_A)。
    grant = _issue(
        rq, authorized_by=AUTHORITY_A, grant_id="SYNTH-GRANT-R73-REREG",
        db_path=db,
    )
    assert grant["library_id"] == LIB_A
    assert grant["source_ref"] == SOURCE_A

    # **重登记**：A 的授权者变 NEW-A、B 的授权者变 A（可变登记被改写）。
    _register_library(db, LIB_A, NEW_AUTHORITY, tmp_path)
    _register_library(db, LIB_B, AUTHORITY_A, tmp_path)

    # 未重新签发 ⇒ 旧凭证仍只覆盖 A 库 ⇒ 绑 B 库的新记录必须被拒。
    uid_b2 = _ingest(db, LIB_B, SOURCE_B)
    with pytest.raises(rq.BindingRejected) as ei:
        rq.bind_record_to_authorized_project(
            uid_b2, PROJECT_ID, grant["token"], op_id="op-synth-r73-rereg",
            db_path=db,
        )
    assert ei.value.status == "REJECTED"
    assert ei.value.reason in {
        "AUTHORIZATION_LIBRARY_MISMATCH",
        "AUTHORIZATION_SOURCE_MISMATCH",
    }
    # **0 行**（修复前这里是 1 行）。
    assert rq.bindings_count(db_path=db) == 0
    assert rq.get_binding_by_record(uid_b2, db_path=db) is None
    assert rq.get_binding_by_record(uid_b, db_path=db) is None


def test_root_cause_2_empty_signed_domain_grant_cannot_bind(
    db, server_key, tmp_path,
):
    """根因 2 的另一半：**空签名域**的凭证不得用于绑定（无可信授权域即拒）。

    修复前：只登记 B（授权者 B）时用旧签发接口
    ``issue_authorization_grant(P, A)``（``db_path`` 空）⇒ 签名域为空，
    但绑定点拿可变登记推断出 B ⇒ **仍 BOUND B / 1 行**。
    修复后：签名域为空 ⇒ 绑定点**拒**，**0 行**。
    """
    _register_library(db, LIB_B, AUTHORITY_B, tmp_path)
    _register_root(db, LIB_B, source_ref=SOURCE_B)
    uid = _ingest(db, LIB_B, SOURCE_B)

    # 旧签发接口：**不传** db_path ⇒ 服务端拿不到权威登记 ⇒ 签不出域。
    grant = rq.issue_authorization_grant(
        PROJECT_ID, AUTHORITY_A, grant_id="SYNTH-GRANT-R73-EMPTYDOMAIN",
    )
    assert grant["library_id"] == ""
    assert grant["source_ref"] == ""

    with pytest.raises(rq.BindingRejected) as ei:
        rq.bind_record_to_authorized_project(
            uid, PROJECT_ID, grant["token"], op_id="op-synth-r73-emptydomain",
            db_path=db,
        )
    assert ei.value.status == "REJECTED"
    assert ei.value.reason == "AUTHORIZATION_DOMAIN_UNRESOLVED"
    # **0 行**（修复前这里是 1 行）。
    assert rq.bindings_count(db_path=db) == 0
    assert rq.get_binding_by_record(uid, db_path=db) is None


# ── 反例 A / 反例 B（原 R67 口径，本轮必须保持）────────────────────────────
def test_counterexample_a_cross_library_same_project_id_is_rejected(
    db, server_key, tmp_path,
):
    """反例 A：跨库同名项目 ID ⇒ 跨库被拒、**总数仍为 1**。"""
    _register_library(db, LIB_A, AUTHORITY_A, tmp_path)
    _register_library(db, LIB_B, AUTHORITY_B, tmp_path)
    _register_root(db, LIB_A, source_ref=SOURCE_A)
    _register_root(db, LIB_B, source_ref=SOURCE_B)
    uid_a = _ingest(db, LIB_A, SOURCE_A)
    uid_b = _ingest(db, LIB_B, SOURCE_B)

    grant = _issue(
        rq, authorized_by=AUTHORITY_A, grant_id="SYNTH-GRANT-R73-DOM-A",
        library_id=LIB_A, source_ref=SOURCE_A, db_path=db,
    )
    bound_a = rq.bind_record_to_authorized_project(
        uid_a, PROJECT_ID, grant["token"], op_id="op-synth-r73-a", db_path=db,
    )
    assert bound_a["status"] == "BOUND"
    assert bound_a["created"] is True
    assert bound_a["library_id"] == LIB_A

    with pytest.raises(rq.BindingRejected) as ei:
        rq.bind_record_to_authorized_project(
            uid_b, PROJECT_ID, grant["token"], op_id="op-synth-r73-b", db_path=db,
        )
    assert ei.value.status == "REJECTED"
    assert ei.value.reason in {
        "AUTHORIZATION_LIBRARY_MISMATCH",
        "AUTHORIZATION_SOURCE_MISMATCH",
    }
    assert rq.bindings_count(db_path=db) == 1
    assert rq.get_binding_by_record(uid_b, db_path=db) is None


def test_counterexample_b_revoked_library_rejects_existing_credential(
    db, server_key, tmp_path,
):
    """反例 B：撤权库 ⇒ 拒绝、**零新增**。"""
    _register_library(db, LIB_C, AUTHORITY_C, tmp_path)
    _register_root(db, LIB_C, source_ref=SOURCE_C)
    uid = _ingest(db, LIB_C, SOURCE_C)

    grant = _issue(
        rq, authorized_by=AUTHORITY_C, grant_id="SYNTH-GRANT-R73-REVOKED",
        library_id=LIB_C, source_ref=SOURCE_C, db_path=db,
    )
    bound = rq.bind_record_to_authorized_project(
        uid, PROJECT_ID, grant["token"], op_id="op-synth-r73-rev-1", db_path=db,
    )
    assert bound["status"] == "BOUND"
    assert rq.bindings_count(db_path=db) == 1

    mf.revoke_library(LIB_C, db_path=db)
    assert mf.get_library(LIB_C, db_path=db) is None

    uid2 = _ingest(db, LIB_C, SOURCE_C)
    with pytest.raises(rq.BindingRejected) as ei:
        rq.bind_record_to_authorized_project(
            uid2, PROJECT_ID, grant["token"], op_id="op-synth-r73-rev-2", db_path=db,
        )
    assert ei.value.status == "REJECTED"
    assert ei.value.reason == "AUTHORIZATION_LIBRARY_REVOKED"
    assert rq.bindings_count(db_path=db) == 1        # 零新增
    assert rq.get_binding_by_record(uid2, db_path=db) is None


# ── 正负对照（带计数；防只做反例、误伤正常路径）────────────────────────────
def test_same_domain_controls_with_counts(db, server_key, tmp_path):
    """同域对照：同域绑定 BOUND/created=true；重复同 op ALREADY_BOUND/created=false
    且指纹两次一致；production 范围仍拒绝。**带计数**。"""
    _register_library(db, LIB_A, AUTHORITY_A, tmp_path)
    _register_root(db, LIB_A, source_ref=SOURCE_A)
    uid = _ingest(db, LIB_A, SOURCE_A)

    grant = _issue(
        rq, authorized_by=AUTHORITY_A, grant_id="SYNTH-GRANT-R73-SAME",
        library_id=LIB_A, source_ref=SOURCE_A, db_path=db,
    )
    before = rq.bindings_count(db_path=db)
    first = rq.bind_record_to_authorized_project(
        uid, PROJECT_ID, grant["token"], op_id="op-synth-r73-same-1", db_path=db,
    )
    mid = rq.bindings_count(db_path=db)
    assert first["status"] == "BOUND"
    assert first["created"] is True
    assert (before, mid) == (0, 1)

    second = rq.bind_record_to_authorized_project(
        uid, PROJECT_ID, grant["token"], op_id="op-synth-r73-same-1", db_path=db,
    )
    after = rq.bindings_count(db_path=db)
    assert second["status"] == "ALREADY_BOUND"
    assert second["created"] is False
    assert second["fingerprint"] == first["fingerprint"]
    assert (mid, after) == (1, 1)          # 重复同 op ⇒ 0 新增

    prod = _issue(
        rq, authorized_by=AUTHORITY_A, scope=rq.SCOPE_PRODUCTION,
        grant_id="SYNTH-GRANT-R73-PROD", library_id=LIB_A, source_ref=SOURCE_A,
        db_path=db,
    )
    uid3 = _ingest(db, LIB_A, SOURCE_A)
    with pytest.raises(rq.BindingRejected) as ei:
        rq.bind_record_to_authorized_project(
            uid3, PROJECT_ID, prod["token"], op_id="op-synth-r73-prod", db_path=db,
        )
    assert ei.value.reason == "PRODUCTION_SCOPE_NOT_ENABLED"
    assert rq.bindings_count(db_path=db) == 1
    assert rq.FORMAL_ENTRY_ENABLED is False


def test_all_fixtures_are_synthetic():
    """合成隔离自检：本文件的常量里不得出现真实企业名／真实租户／凭据。"""
    import re

    blob = " ".join([
        LIB_A, LIB_B, LIB_C, PROJECT_ID, SOURCE_A, SOURCE_B, SOURCE_C,
        AUTHORITY_A, AUTHORITY_B, AUTHORITY_C, NEW_AUTHORITY,
        INSTITUTION, RAW_TEXT, SERVER_KEY,
    ])
    assert "SYNTH-" in blob
    # 明文凭据形态（key= / token= / password=）不得出现在本文件常量里。
    assert re.search(r"(?i)(api[_-]?key|secret|password|bearer)\s*=", blob) is None
    # 真实租户形态（点分域名）不得出现。
    assert re.search(r"[a-z0-9-]+\.(com|cn|net|org)\b", blob) is None
