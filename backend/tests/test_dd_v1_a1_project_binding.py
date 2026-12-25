"""A1 真实接入 ·「记录 → 已授权项目绑定」最小合成隔离接线测试。

范围（WP05 真实接入 A1 · 合成隔离）：

1. **source_ref 硬门复用**：登记与绑定共用同一个硬门，空 source_ref 一律
   ``ValueError``；绑定路径**没有**自己的、更宽松的判定。
2. **权威绑定**：项目必须在权威主体登记（``dd_v1_entities``）里，
   且其权威出处必须与记录的权威出处一致；
   手写归属 / 自动假设项目一律拒绝。
3. **幂等**：同一 ``op_id`` 重复提交 ⇒ 0 新增。
4. **服务端签发**：调用方自填 ``authorized_by`` 一律拒绝；
   凭证验签失败 / 无服务端私钥 ⇒ 一律拒绝；正式入口保持关闭。
5. **只读回读**：绑定事实可回读（项目标识 + 授权出处 + 校验指纹）。
6. **合成隔离**：本文件只用合成标识（``SYNTH-*``），不出现真实企业名/项目名。

零真实数据、零真实企业名、零真实租户。
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from cangjie_fos.services import dd_v1_manifest_service as mf
from cangjie_fos.services import dd_v1_requirement_service as rq

# ── 合成隔离常量（全部 SYNTH-*，不得出现真实企业名）───────────────────────
LIB = "SYNTH-LIB-A1-0001"
RECORD_REF = "SYNTH-AUTH-REGISTRY-0001"
OTHER_REF = "SYNTH-AUTH-REGISTRY-0002"
PROJECT_ID = "SYNTH-PROJECT-ROOT-0001"
OTHER_PROJECT_ID = "SYNTH-PROJECT-ROOT-0002"
SUBSIDIARY_ID = "SYNTH-SUBSIDIARY-0001"
INSTITUTION = "SYNTH-INSTITUTION-0001"
RAW_TEXT = "SYNTH-CHECKLIST-ITEM-TEXT"
SERVER_KEY = "SYNTH-server-signing-key-for-tests-only-0123456789"


def _synthetic(*values: str) -> None:
    """合成隔离自检：本文件用的标识必须都是 SYNTH-* 开头。"""
    for v in values:
        assert v.startswith("SYNTH-"), f"非合成标识：{v!r}"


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


def _ingest(db, library_id=LIB, source_ref=RECORD_REF, raw_text=RAW_TEXT) -> str:
    """录入一条合成记录，返回 item_uid。"""
    rq.ingest_checklist(
        library_id,
        [{"item_no": "SYNTH-ITEM-0001", "raw_text": raw_text, "source_ref": source_ref}],
        institution=INSTITUTION,
        db_path=db,
    )
    obl = rq.list_obligations(library_id, db_path=db)
    assert obl, "合成记录未产生义务"
    return obl[0]["item_uid"]


def _register_root(db, entity_id=PROJECT_ID, source_ref=RECORD_REF):
    rq.register_entity(
        LIB, entity_id, "SYNTH-PROJECT-DISPLAY-NAME",
        relation="parent", is_group_root=True, source_ref=source_ref, db_path=db,
    )


# ── ① source_ref 硬门复用 ────────────────────────────────────────────────
def test_register_entity_rejects_empty_source_ref(db):
    with pytest.raises(ValueError) as ei:
        rq.register_entity(LIB, PROJECT_ID, "SYNTH-X", source_ref="", db_path=db)
    assert "source_ref" in str(ei.value)
    assert rq.entities_registered(LIB, db_path=db) == 0


def test_binding_reuses_same_source_ref_hard_gate(db, server_key):
    """绑定路径复用登记硬门：记录没有权威出处 ⇒ ValueError（不是别的异常）。"""
    uid = _ingest(db, source_ref="")
    grant = rq.issue_authorization_grant(PROJECT_ID, "SYNTH-AUTHORITY-SERVER")
    _register_root(db)
    with pytest.raises(ValueError) as ei:
        rq.bind_record_to_authorized_project(
            uid, PROJECT_ID, grant["token"], op_id="op-synth-001", db_path=db,
        )
    assert "source_ref" in str(ei.value)
    assert rq.bindings_count(db_path=db) == 0


def test_binding_hard_gate_is_same_implementation(db, server_key):
    """登记与绑定命中**同一个**硬门实现（消息一致 ⇒ 没有旁路一份宽松判定）。"""
    with pytest.raises(ValueError) as reg:
        rq.register_entity(LIB, PROJECT_ID, "SYNTH-X", source_ref="  ", db_path=db)
    uid = _ingest(db, source_ref="")
    grant = rq.issue_authorization_grant(PROJECT_ID, "SYNTH-AUTHORITY-SERVER")
    with pytest.raises(ValueError) as bind:
        rq.bind_record_to_authorized_project(
            uid, PROJECT_ID, grant["token"], op_id="op-synth-002", db_path=db,
        )
    assert str(reg.value) == str(bind.value)


# ── ② 权威绑定：手写归属 / 自动假设项目一律拒绝 ────────────────────────────
def test_binding_to_unregistered_project_rejected(db, server_key):
    """手写归属 / 自动假设的项目：不在权威登记里 ⇒ 拒绝。"""
    uid = _ingest(db)
    grant = rq.issue_authorization_grant("SYNTH-PROJECT-NOT-REGISTERED",
                                         "SYNTH-AUTHORITY-SERVER")
    with pytest.raises(rq.BindingRejected) as ei:
        rq.bind_record_to_authorized_project(
            uid, "SYNTH-PROJECT-NOT-REGISTERED", grant["token"],
            op_id="op-synth-003", db_path=db,
        )
    assert ei.value.reason == "PROJECT_NOT_REGISTERED"
    assert ei.value.status == "REJECTED"
    assert rq.bindings_count(db_path=db) == 0


def test_binding_source_mismatch_rejected(db, server_key):
    """记录与项目的权威出处不一致 ⇒ 拒绝（不得手写归属冒充授权）。"""
    uid = _ingest(db, source_ref=RECORD_REF)
    _register_root(db, entity_id=PROJECT_ID, source_ref=OTHER_REF)
    grant = rq.issue_authorization_grant(PROJECT_ID, "SYNTH-AUTHORITY-SERVER")
    with pytest.raises(rq.BindingRejected) as ei:
        rq.bind_record_to_authorized_project(
            uid, PROJECT_ID, grant["token"], op_id="op-synth-004", db_path=db,
        )
    assert ei.value.reason == "PROJECT_SOURCE_MISMATCH"
    assert rq.bindings_count(db_path=db) == 0


def test_binding_to_non_root_entity_rejected(db, server_key):
    """自动假设项目：非权威集团根的那一条主体 ⇒ 拒绝。"""
    uid = _ingest(db)
    rq.register_entity(LIB, SUBSIDIARY_ID, "SYNTH-SUB-DISPLAY-NAME",
                       relation="subsidiary", source_ref=RECORD_REF, db_path=db)
    grant = rq.issue_authorization_grant(SUBSIDIARY_ID, "SYNTH-AUTHORITY-SERVER")
    with pytest.raises(rq.BindingRejected) as ei:
        rq.bind_record_to_authorized_project(
            uid, SUBSIDIARY_ID, grant["token"], op_id="op-synth-005", db_path=db,
        )
    assert ei.value.reason == "PROJECT_NOT_AUTHORITATIVE"


def test_binding_requires_grant_matching_project(db, server_key):
    """授权凭证覆盖的项目与请求项目不一致 ⇒ 拒绝。"""
    uid = _ingest(db)
    _register_root(db)
    grant = rq.issue_authorization_grant(OTHER_PROJECT_ID, "SYNTH-AUTHORITY-SERVER")
    with pytest.raises(rq.BindingRejected) as ei:
        rq.bind_record_to_authorized_project(
            uid, PROJECT_ID, grant["token"], op_id="op-synth-006", db_path=db,
        )
    assert ei.value.reason == "AUTHORIZATION_PROJECT_MISMATCH"


# ── ③ 幂等 ────────────────────────────────────────────────────────────────
def test_same_op_id_repeat_submission_adds_nothing(db, server_key):
    uid = _ingest(db)
    _register_root(db)
    grant = rq.issue_authorization_grant(PROJECT_ID, "SYNTH-AUTHORITY-SERVER",
                                          grant_id="SYNTH-GRANT-0001")
    before = rq.bindings_count(db_path=db)
    first = rq.bind_record_to_authorized_project(
        uid, PROJECT_ID, grant["token"], op_id="op-synth-100", db_path=db)
    mid = rq.bindings_count(db_path=db)
    second = rq.bind_record_to_authorized_project(
        uid, PROJECT_ID, grant["token"], op_id="op-synth-100", db_path=db)
    after = rq.bindings_count(db_path=db)
    assert (before, mid, after) == (0, 1, 1)
    assert first["created"] is True and second["created"] is False
    assert first["fingerprint"] == second["fingerprint"]
    assert second["status"] == "ALREADY_BOUND"


def test_same_op_id_with_different_content_is_rejected(db, server_key):
    uid = _ingest(db)
    _register_root(db)
    _register_root(db, entity_id=OTHER_PROJECT_ID)
    grant_a = rq.issue_authorization_grant(PROJECT_ID, "SYNTH-AUTHORITY-SERVER")
    grant_b = rq.issue_authorization_grant(OTHER_PROJECT_ID, "SYNTH-AUTHORITY-SERVER")
    rq.bind_record_to_authorized_project(
        uid, PROJECT_ID, grant_a["token"], op_id="op-synth-101", db_path=db)
    with pytest.raises(rq.BindingRejected) as ei:
        rq.bind_record_to_authorized_project(
            uid, OTHER_PROJECT_ID, grant_b["token"], op_id="op-synth-101", db_path=db)
    assert ei.value.reason == "OP_ID_CONFLICT"
    assert rq.bindings_count(db_path=db) == 1


def test_derived_op_id_is_idempotent(db, server_key):
    """op_id 省略时按绑定事实派生 ⇒ 重复提交仍 0 新增。"""
    uid = _ingest(db)
    _register_root(db)
    grant = rq.issue_authorization_grant(PROJECT_ID, "SYNTH-AUTHORITY-SERVER")
    a = rq.bind_record_to_authorized_project(uid, PROJECT_ID, grant["token"], db_path=db)
    b = rq.bind_record_to_authorized_project(uid, PROJECT_ID, grant["token"], db_path=db)
    assert a["op_id"] == b["op_id"]
    assert b["created"] is False
    assert rq.bindings_count(db_path=db) == 1


# ── ④ 服务端签发 / 正式入口不开放 ──────────────────────────────────────────
def test_caller_supplied_authorized_by_is_rejected(db, server_key):
    uid = _ingest(db)
    _register_root(db)
    grant = rq.issue_authorization_grant(PROJECT_ID, "SYNTH-AUTHORITY-SERVER")
    with pytest.raises(rq.BindingRejected) as ei:
        rq.bind_record_to_authorized_project(
            uid, PROJECT_ID, grant["token"], op_id="op-synth-200",
            authorized_by="SYNTH-CALLER-SELF-FILLED", db_path=db,
        )
    assert ei.value.reason == "CALLER_SUPPLIED_AUTHORIZED_BY"
    assert rq.bindings_count(db_path=db) == 0


def test_self_signed_grant_is_rejected(db, server_key, monkeypatch):
    """候选侧自签凭证（自己一把钥匙）⇒ 验签失败 ⇒ 拒绝。"""
    import base64
    import hashlib
    import hmac

    uid = _ingest(db)
    _register_root(db)
    payload = json.dumps(
        {"grant_id": "SYNTH-GRANT-SELF", "project_id": PROJECT_ID,
         "authorized_by": "SYNTH-CALLER-SELF-FILLED", "scope": "synthetic_isolated",
         "issued_at": 0.0},
        sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    sig = hmac.new(b"caller-own-key", payload, hashlib.sha256).hexdigest()
    b64 = base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")
    token = f"{b64}.{sig}"
    with pytest.raises(rq.BindingRejected) as ei:
        rq.bind_record_to_authorized_project(
            uid, PROJECT_ID, token, op_id="op-synth-201", db_path=db)
    assert ei.value.reason == "AUTHORIZATION_SIGNATURE_INVALID"
    assert rq.bindings_count(db_path=db) == 0


def test_without_server_key_cannot_issue_or_verify(db, tmp_path, monkeypatch):
    """候选侧拿不到服务端私钥 ⇒ 既签不出、也验不过。"""
    monkeypatch.setenv("CANGJIE_DD_V1_AUTH_KEY_FILE", str(tmp_path / "_absent_key"))
    uid = _ingest(db)
    _register_root(db)
    with pytest.raises(rq.BindingRejected) as ei:
        rq.issue_authorization_grant(PROJECT_ID, "SYNTH-AUTHORITY-SERVER")
    assert ei.value.reason == "SERVER_SIGNING_KEY_UNAVAILABLE"
    with pytest.raises(rq.BindingRejected) as ei2:
        rq.bind_record_to_authorized_project(
            uid, PROJECT_ID, "synthetic.token", op_id="op-synth-202", db_path=db)
    assert ei2.value.reason == "SERVER_SIGNING_KEY_UNAVAILABLE"


def test_production_scope_grant_is_rejected(db, server_key):
    """正式入口未开放：生产范围凭证一律拒绝。"""
    uid = _ingest(db)
    _register_root(db)
    grant = rq.issue_authorization_grant(PROJECT_ID, "SYNTH-AUTHORITY-SERVER",
                                          scope=rq.SCOPE_PRODUCTION)
    with pytest.raises(rq.BindingRejected) as ei:
        rq.bind_record_to_authorized_project(
            uid, PROJECT_ID, grant["token"], op_id="op-synth-203", db_path=db)
    assert ei.value.reason == "PRODUCTION_SCOPE_NOT_ENABLED"
    assert rq.FORMAL_ENTRY_ENABLED is False


def test_formal_entry_is_not_wired_to_any_api_or_tool():
    """正式入口未开放：API / CLI / 工具层**零引用**本接线函数。"""
    root = Path(__file__).resolve().parents[2]
    targets = [root / "backend" / "src" / "cangjie_fos" / "api", root / "tools"]
    needle = "bind_record_to_authorized_project"
    hits = []
    for t in targets:
        if not t.exists():
            continue
        for f in t.rglob("*.py"):
            if needle in f.read_text("utf-8", errors="ignore"):
                hits.append(str(f))
    assert hits == [], f"正式入口被误接：{hits}"


# ── ⑤ 只读回读 ────────────────────────────────────────────────────────────
def test_binding_is_readable_back(db, server_key):
    uid = _ingest(db)
    _register_root(db)
    grant = rq.issue_authorization_grant(PROJECT_ID, "SYNTH-AUTHORITY-SERVER",
                                          grant_id="SYNTH-GRANT-0002")
    bound = rq.bind_record_to_authorized_project(
        uid, PROJECT_ID, grant["token"], op_id="op-synth-300", db_path=db)

    by_op = rq.get_binding("op-synth-300", db_path=db)
    by_record = rq.get_binding_by_record(uid, db_path=db)
    listed = rq.list_bindings(LIB, db_path=db)
    for row in (by_op, by_record, listed[0]):
        assert row["project_id"] == PROJECT_ID            # 项目标识
        assert row["source_ref"] == RECORD_REF            # 授权出处（权威出处）
        assert row["authorization_grant_id"] == "SYNTH-GRANT-0002"  # 授权事件 ID
        assert row["authorized_by"] == "SYNTH-AUTHORITY-SERVER"
        assert row["fingerprint"] == bound["fingerprint"]  # 校验指纹
        assert rq.verify_binding_fingerprint(row) is True
    assert len(listed) == 1
    assert rq.get_binding("op-synth-absent", db_path=db) is None


def test_fingerprint_changes_when_authority_source_changes(db, server_key):
    """指纹绑定权威出处：换一个权威登记来源 ⇒ 绑定被拒，不是「悄悄改指纹」。"""
    uid = _ingest(db, source_ref=RECORD_REF)
    _register_root(db, source_ref=RECORD_REF)
    grant = rq.issue_authorization_grant(PROJECT_ID, "SYNTH-AUTHORITY-SERVER")
    rq.bind_record_to_authorized_project(
        uid, PROJECT_ID, grant["token"], op_id="op-synth-301", db_path=db)
    _register_root(db, source_ref=OTHER_REF)   # 权威登记被改写
    with pytest.raises(rq.BindingRejected) as ei:
        rq.bind_record_to_authorized_project(
            uid, PROJECT_ID, grant["token"], op_id="op-synth-302", db_path=db)
    assert ei.value.reason == "PROJECT_SOURCE_MISMATCH"
    assert rq.bindings_count(db_path=db) == 1


# ── ⑥ 合成隔离自检 ────────────────────────────────────────────────────────
def test_all_fixtures_are_synthetic():
    _synthetic(LIB, RECORD_REF, OTHER_REF, PROJECT_ID, OTHER_PROJECT_ID,
               SUBSIDIARY_ID, INSTITUTION, RAW_TEXT, SERVER_KEY)
