"""A1 · R76-A1-01「授权主体与签名授权事实不匹配」返修回归测试。

权威返修入口事件：``bog5d/cangjie-fos#71:8078647079@2026-12-25T23:07:27Z``
（Dot R76-A1-01 独立复验：CHANGES_REQUIRED，severity=P0，**唯一残留根因**）。
同步索引：``bog5d/cangjie-gos#325:8075332734@2026-12-25T20:07:44Z``（R73）。
本轮**只做 R76-A1-01 一处**（继承 R67/R73 原授权域硬门，不新增 Gate／分母／任务号）。

## 两项新根因（原样复述，不改口径）

**根因 1（授权主体变更后旧凭证复活）**
  合法登记合成 A、授权者 AUTH-A、合法域 SRC-A；签发明确 A+SRC-A 且首次绑定 BOUND。
  原 ``mf.revoke_library(A)`` 后旧凭证拒绝。再用原 ``mf.register_library(A, 同路径,
  AUTH-NEW-A)`` 重新登记为**不同授权主体**（项目来源不变），原旧凭证**未重新签发**。
  ⇒ 实际绑定新记录仍 **BOUND / created=True / 累计 2**；预期**拒绝、累计仍 1**。
  根因：绑定点只判「库当前是否活动授权」，**未核旧 grant 的授权主体是否仍可信**
  ⇒ 换主体重新登记后旧票复活。

**根因 2（完整显式域绕过授权主体校验）**
  合法登记 B／授权者 AUTH-B／项目 SRC-B，调用**真实签发入口**
  ``issue_authorization_grant(P, AUTH-A, library_id=B, source_ref=SRC-B, db_path=db)``
  完整显式域 ⇒ 实际签出并绑定 **BOUND / count1**；预期**无该主体授权证明即拒**。
  落点：service L848（完整显式域绕过解析）＋ L1059（显式库直接返还）＋ L1132（绑定只判库状态）。

## 最低修法（本轮落地口径）

1. **所有签发（显式／推导）**沿原可信 Manifest 既有授权体系校验**授权主体**与库／项目／来源：
   显式指定库时该库**当前活动授权的授权者必须**就是本次签发主体；
   不成立 ⇒ 授权域留空 ⇒ 该签发物**不可用于绑定**（绑定点按「无可信授权域」拒）。
2. **绑定点复核签发授权事实仍适用**：签名载荷里的授权主体必须**仍是**该库**当前**登记的
   授权主体（``dd_v1_libraries.authorized_by``）；且凭证签发时刻不得早于该库**当前**授权
   登记时刻（``dd_v1_libraries.authorized_at``）⇒ 撤销后重新授权属**新**授权实例，
   旧实例凭证**不得复活**。
3. **优先复用已有权威字段**（``authorized_by``／``authorized_at``）与原签发机制；
   **不另造权限系统、不新建台账、不改生产开关**。
4. 若允许可信 Owner 代授权，**必须由原显式可信授权事实证明**，而非裸参数冒充 ——
   本轮**未放开**任何代授权路径（登记里只有**一个**授权主体字段，无代授权契约）。

## 本文件覆盖（固定分母：2 新根因 + 2 正负对照）

- 根因 1：授权主体变更后旧凭证被拒、**累计仍 1**。
- 根因 2：完整显式域 ⇒ 该主体无授权证明 ⇒ 拒、**count 仍 0**。
- 正对照：同域绑定 BOUND/created=true（**计数 0→1**）；重复同 op ALREADY_BOUND/created=false
  且指纹一致（**计数 1→1**）。
- 另含：撤销后重新登记（同主体、**新授权实例**）⇒ 旧凭证亦不得复活。

**每场景独立临时 SQLite**（``tmp_path`` 隔离 ⇒ 计数互不污染）。

零真实数据、零真实企业名、零真实租户；正式入口保持关闭。
"""
from __future__ import annotations

import os

import pytest

from cangjie_fos.services import dd_v1_manifest_service as mf
from cangjie_fos.services import dd_v1_requirement_service as rq

# ── 合成隔离常量（全部 SYNTH-*，不得出现真实企业名）───────────────────────
LIB_A = "SYNTH-LIB-R76-A"
LIB_B = "SYNTH-LIB-R76-B"
PROJECT_ID = "SYNTH-PROJECT-R76-SAME-NAME"
SOURCE_A = "SYNTH-AUTH-REGISTRY-R76-A"
SOURCE_B = "SYNTH-AUTH-REGISTRY-R76-B"
AUTHORITY_A = "SYNTH-AUTHORITY-R76-A"
AUTHORITY_B = "SYNTH-AUTHORITY-R76-B"
NEW_AUTHORITY = "SYNTH-AUTHORITY-R76-NEW-A"
INSTITUTION = "SYNTH-INSTITUTION-R76"
RAW_TEXT = "SYNTH-CHECKLIST-ITEM-TEXT-R76"
SERVER_KEY = "SYNTH-server-signing-key-for-tests-only-r76-0123456789"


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
    """**每场景独立**临时 SQLite（计数互不污染）。"""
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


# ── 根因 1：授权主体变更后旧凭证复活 ────────────────────────────────────────
def test_root_cause_1_old_credential_does_not_revive_after_subject_change(
    db, server_key, tmp_path,
):
    """根因 1：授权主体变更后，**未重新签发**的旧凭证不得复活。

    修复前：重登记为 AUTH-NEW-A 后，旧凭证绑定新记录仍 **BOUND / created=True /
    累计 2**；修复后：**拒绝、累计仍 1**。
    """
    _register_library(db, LIB_A, AUTHORITY_A, tmp_path)
    _register_root(db, LIB_A, source_ref=SOURCE_A)
    uid = _ingest(db, LIB_A, SOURCE_A)

    grant = rq.issue_authorization_grant(
        PROJECT_ID, AUTHORITY_A,
        grant_id="SYNTH-GRANT-R76-RC1",
        library_id=LIB_A, source_ref=SOURCE_A, db_path=db,
    )

    # 前置：首次同域绑定 BOUND（证明不是「一直拒」）。
    first = rq.bind_record_to_authorized_project(
        uid, PROJECT_ID, grant["token"], op_id="op-synth-r76-rc1-1", db_path=db,
    )
    assert first["status"] == "BOUND"
    assert first["created"] is True
    assert rq.bindings_count(db_path=db) == 1

    # 撤权 ⇒ 旧凭证拒绝（既有硬门，修复前后都成立）。
    mf.revoke_library(LIB_A, db_path=db)
    uid2 = _ingest(db, LIB_A, SOURCE_A)
    with pytest.raises(rq.BindingRejected) as ei:
        rq.bind_record_to_authorized_project(
            uid2, PROJECT_ID, grant["token"], op_id="op-synth-r76-rc1-rev", db_path=db,
        )
    assert ei.value.reason == "AUTHORIZATION_LIBRARY_REVOKED"
    assert rq.bindings_count(db_path=db) == 1

    # **重登记为不同授权主体**（项目来源不变）⇒ 原旧凭证**未重新签发**。
    _register_library(db, LIB_A, NEW_AUTHORITY, tmp_path)
    uid3 = _ingest(db, LIB_A, SOURCE_A)
    before = rq.bindings_count(db_path=db)
    with pytest.raises(rq.BindingRejected) as ei:
        rq.bind_record_to_authorized_project(
            uid3, PROJECT_ID, grant["token"], op_id="op-synth-r76-rc1-new", db_path=db,
        )
    assert ei.value.status == "REJECTED"
    # **累计仍 1**（修复前这里是 2）。
    after = rq.bindings_count(db_path=db)
    assert after == before == 1
    assert rq.get_binding_by_record(uid3, db_path=db) is None


def test_root_cause_1_regrant_with_same_subject_is_new_authorization_instance(
    db, server_key, tmp_path,
):
    """根因 1 的另一半：撤销后**重新登记**（同主体）＝**新**授权实例。

    旧凭证签发于**上一**次授权登记之前 ⇒ 属旧实例 ⇒ 不得复活。
    复用既有权威字段 ``dd_v1_libraries.authorized_at``（不新建台账）。
    """
    _register_library(db, LIB_A, AUTHORITY_A, tmp_path)
    _register_root(db, LIB_A, source_ref=SOURCE_A)
    uid = _ingest(db, LIB_A, SOURCE_A)
    grant = rq.issue_authorization_grant(
        PROJECT_ID, AUTHORITY_A,
        grant_id="SYNTH-GRANT-R76-RC1-SAME",
        library_id=LIB_A, source_ref=SOURCE_A, db_path=db,
    )
    first = rq.bind_record_to_authorized_project(
        uid, PROJECT_ID, grant["token"], op_id="op-synth-r76-rc1s-1", db_path=db,
    )
    assert first["status"] == "BOUND"
    assert rq.bindings_count(db_path=db) == 1

    # 撤销后**重新登记**（同一主体、同路径）⇒ authorized_at 刷新为**新**授权实例。
    mf.revoke_library(LIB_A, db_path=db)
    _register_library(db, LIB_A, AUTHORITY_A, tmp_path)
    uid2 = _ingest(db, LIB_A, SOURCE_A)
    before = rq.bindings_count(db_path=db)
    with pytest.raises(rq.BindingRejected) as ei:
        rq.bind_record_to_authorized_project(
            uid2, PROJECT_ID, grant["token"], op_id="op-synth-r76-rc1s-2", db_path=db,
        )
    assert ei.value.status == "REJECTED"
    assert ei.value.reason in {
        "AUTHORIZATION_GRANT_STALE",
        "AUTHORIZATION_SUBJECT_MISMATCH",
    }
    assert rq.bindings_count(db_path=db) == before == 1


# ── 根因 2：完整显式域绕过授权主体校验 ──────────────────────────────────────
def test_root_cause_2_explicit_domain_requires_authorization_proof(
    db, server_key, tmp_path,
):
    """根因 2：完整显式域**必须**同样过授权主体校验。

    修复前：``issue_authorization_grant(P, AUTH-A, library_id=B, source_ref=SRC-B,
    db_path=db)`` 真实签出并绑定 **BOUND / count1**；
    修复后：**无该主体授权证明 ⇒ 拒、count 仍 0**。
    """
    _register_library(db, LIB_B, AUTHORITY_B, tmp_path)
    _register_root(db, LIB_B, source_ref=SOURCE_B)
    uid = _ingest(db, LIB_B, SOURCE_B)

    # 真实签发入口，**完整显式域**（库＋来源都给全），主体却是 AUTH-A。
    grant = rq.issue_authorization_grant(
        PROJECT_ID, AUTHORITY_A,
        grant_id="SYNTH-GRANT-R76-RC2",
        library_id=LIB_B, source_ref=SOURCE_B, db_path=db,
    )
    # 签发**不抛异常**（服务端签发接口语义不变），但**签不出可用授权域**。
    assert isinstance(grant, dict) and grant["token"]
    assert grant["library_id"] == ""
    assert grant["source_ref"] == ""

    before = rq.bindings_count(db_path=db)
    with pytest.raises(rq.BindingRejected) as ei:
        rq.bind_record_to_authorized_project(
            uid, PROJECT_ID, grant["token"], op_id="op-synth-r76-rc2", db_path=db,
        )
    assert ei.value.status == "REJECTED"
    assert ei.value.reason == "AUTHORIZATION_DOMAIN_UNRESOLVED"
    assert rq.bindings_count(db_path=db) == before == 0
    assert rq.get_binding_by_record(uid, db_path=db) is None


def test_root_cause_2_legitimate_explicit_domain_still_binds(
    db, server_key, tmp_path,
):
    """根因 2 的正对照：**主体确有授权证明**时，完整显式域照旧可用。

    防「把显式域整体禁掉」这种过度修法：合法主体 + 合法库 + 合法来源
    ⇒ 仍须 BOUND / created=true。
    """
    _register_library(db, LIB_B, AUTHORITY_B, tmp_path)
    _register_root(db, LIB_B, source_ref=SOURCE_B)
    uid = _ingest(db, LIB_B, SOURCE_B)

    grant = rq.issue_authorization_grant(
        PROJECT_ID, AUTHORITY_B,
        grant_id="SYNTH-GRANT-R76-RC2-OK",
        library_id=LIB_B, source_ref=SOURCE_B, db_path=db,
    )
    assert grant["library_id"] == LIB_B
    assert grant["source_ref"] == SOURCE_B

    bound = rq.bind_record_to_authorized_project(
        uid, PROJECT_ID, grant["token"], op_id="op-synth-r76-rc2-ok", db_path=db,
    )
    assert bound["status"] == "BOUND"
    assert bound["created"] is True
    assert bound["library_id"] == LIB_B
    assert rq.bindings_count(db_path=db) == 1


# ── 正负对照（带计数；防只做反例、误伤正常路径）────────────────────────────
def test_positive_controls_with_counts(db, server_key, tmp_path):
    """正负对照：同域绑定 BOUND/created=true（计数 0→1）；重复同 op ALREADY_BOUND。"""
    _register_library(db, LIB_A, AUTHORITY_A, tmp_path)
    _register_root(db, LIB_A, source_ref=SOURCE_A)
    uid = _ingest(db, LIB_A, SOURCE_A)

    grant = rq.issue_authorization_grant(
        PROJECT_ID, AUTHORITY_A,
        grant_id="SYNTH-GRANT-R76-SAME",
        library_id=LIB_A, source_ref=SOURCE_A, db_path=db,
    )
    before = rq.bindings_count(db_path=db)
    first = rq.bind_record_to_authorized_project(
        uid, PROJECT_ID, grant["token"], op_id="op-synth-r76-same-1", db_path=db,
    )
    mid = rq.bindings_count(db_path=db)
    assert first["status"] == "BOUND"
    assert first["created"] is True
    assert (before, mid) == (0, 1)

    second = rq.bind_record_to_authorized_project(
        uid, PROJECT_ID, grant["token"], op_id="op-synth-r76-same-1", db_path=db,
    )
    after = rq.bindings_count(db_path=db)
    assert second["status"] == "ALREADY_BOUND"
    assert second["created"] is False
    assert second["fingerprint"] == first["fingerprint"]
    assert (mid, after) == (1, 1)


def test_all_fixtures_are_synthetic():
    """合成隔离自检：本文件的常量里不得出现真实企业名／真实租户／凭据。"""
    import re

    blob = " ".join([
        LIB_A, LIB_B, PROJECT_ID, SOURCE_A, SOURCE_B,
        AUTHORITY_A, AUTHORITY_B, NEW_AUTHORITY,
        INSTITUTION, RAW_TEXT, SERVER_KEY,
    ])
    assert "SYNTH-" in blob
    # 明文凭据形态（key= / token= / password=）不得出现在本文件常量里。
    assert re.search(r"(?i)(api[_-]?key|secret|password|bearer)\s*=", blob) is None
    # 真实租户形态（点分域名）不得出现。
    assert re.search(r"[a-z0-9-]+\.(com|cn|net|org)\b", blob) is None
