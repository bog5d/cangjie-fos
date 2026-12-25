"""A1 · R67-A1-01「已授权项目及来源硬门」反例回归测试。

R67 权威裁决事件：``bog5d/cangjie-fos#71:8068891217@2026-12-25T14:37:39Z``
（Dot R67 独立裁决：R67-A1-01 P0 CHANGES_REQUIRED）。

## 根因（原样复述，不改口径）

同一真实数据库的 ``dd_v1_entities`` 主键 = ``(library_id, entity_id)``
⇒ **实体 ID 仅库内唯一**；凭证规范化载荷仅含 project_id、授权者、scope、
时间、grant_id；绑定时按请求 record 的 library_id 查询其注册主体，
**却未验证凭证是否授权该 library / 权威来源**。

## 本文件覆盖（固定分母：2 反例 + 4 同域对照）

- **反例 A（跨库同名项目 ID）**：两个独立合法注册库 A/B（不同授权者、
  不同来源、**同名项目 ID**）；A 授权后 A 绑定正常（BOUND/created=true）；
  B 记录与 B 自身主体来源一致时，新绑定**仍返回 BOUND/created=true**，
  实际总数 2 ⇒ **预期 B 拒绝、总数仍为 1**。
- **反例 B（撤权库）**：合成库 C 依法撤销，``manifest.get_library`` 返回
  None；既有已签发凭证再绑定**仍 BOUND** ⇒ **预期拒绝、零新增**。
- **同域正负对照（防只做反例、误伤正常路径）**：同域绑定仍 BOUND/created=true；
  重复同 op 仍 ALREADY_BOUND/created=false 且指纹两次一致；production 范围仍拒绝。

零真实数据、零真实企业名、零真实租户；正式入口保持关闭。
"""
from __future__ import annotations

import os

import pytest

from cangjie_fos.services import dd_v1_manifest_service as mf
from cangjie_fos.services import dd_v1_requirement_service as rq

# ── 合成隔离常量（全部 SYNTH-*，不得出现真实企业名）───────────────────────
LIB_A = "SYNTH-LIB-A1-A"
LIB_B = "SYNTH-LIB-A1-B"
LIB_C = "SYNTH-LIB-A1-C"
PROJECT_ID = "SYNTH-PROJECT-A1-SAME-NAME"      # A/B 两个库**同名**登记
SOURCE_A = "SYNTH-AUTH-REGISTRY-A1-A"
SOURCE_B = "SYNTH-AUTH-REGISTRY-A1-B"
SOURCE_C = "SYNTH-AUTH-REGISTRY-A1-C"
AUTHORITY_A = "SYNTH-AUTHORITY-A1-A"
AUTHORITY_B = "SYNTH-AUTHORITY-A1-B"
AUTHORITY_C = "SYNTH-AUTHORITY-A1-C"
INSTITUTION = "SYNTH-INSTITUTION-A1"
RAW_TEXT = "SYNTH-CHECKLIST-ITEM-TEXT"
SERVER_KEY = "SYNTH-server-signing-key-for-tests-only-0123456789"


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
    """录入一条合成记录，返回**本次新增**的 item_uid。"""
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
    """在指定库里登记权威集团根项目（同名项目可登记在多个库）。"""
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


# ── 反例 A：跨库同名项目 ID ────────────────────────────────────────────────
def test_counterexample_a_cross_library_same_project_id_is_rejected(
    db, server_key, tmp_path,
):
    """反例 A：同名项目登记在两个库 ⇒ 凭证只覆盖一个库 ⇒ 另一个库必须拒绝。

    修复前：A 的凭证在 B 库绑定**仍返回 BOUND/created=true**，总数 2。
    修复后：B 库绑定被拒（跨库串权），**总数仍为 1**。
    """
    # 两个**独立合法注册**库：不同授权者、不同来源、同名项目 ID。
    _register_library(db, LIB_A, AUTHORITY_A, tmp_path)
    _register_library(db, LIB_B, AUTHORITY_B, tmp_path)
    _register_root(db, LIB_A, source_ref=SOURCE_A)
    _register_root(db, LIB_B, source_ref=SOURCE_B)

    uid_a = _ingest(db, LIB_A, SOURCE_A)
    uid_b = _ingest(db, LIB_B, SOURCE_B)

    # A 授权后签发的凭证（授权域覆盖 A 库 + A 的权威来源）。
    grant = rq.issue_authorization_grant(
        PROJECT_ID, AUTHORITY_A,
        grant_id="SYNTH-GRANT-A1-DOMAIN-A",
        library_id=LIB_A, source_ref=SOURCE_A, db_path=db,
    )

    # A 库绑定正常（BOUND / created=true）——同域正常路径不得被误伤。
    bound_a = rq.bind_record_to_authorized_project(
        uid_a, PROJECT_ID, grant["token"], op_id="op-synth-dom-a", db_path=db,
    )
    assert bound_a["status"] == "BOUND"
    assert bound_a["created"] is True
    assert bound_a["library_id"] == LIB_A

    # B 库记录（来源与 B 自身主体来源一致）用 A 的凭证 ⇒ 必须拒绝。
    with pytest.raises(rq.BindingRejected) as ei:
        rq.bind_record_to_authorized_project(
            uid_b, PROJECT_ID, grant["token"], op_id="op-synth-dom-b", db_path=db,
        )
    assert ei.value.status == "REJECTED"
    assert ei.value.reason in {
        "AUTHORIZATION_LIBRARY_MISMATCH",
        "AUTHORIZATION_SOURCE_MISMATCH",
        "AUTHORIZATION_DOMAIN_AMBIGUOUS",
    }

    # **总数仍为 1**（修复前这里是 2）。
    assert rq.bindings_count(db_path=db) == 1
    assert rq.get_binding_by_record(uid_b, db_path=db) is None


def test_counterexample_a_bare_project_id_grant_cannot_cross_libraries(
    db, server_key, tmp_path,
):
    """反例 A 变体：**裸项目 ID** 的凭证在多库同名时不得串权（不确定即拒）。

    R73-A1-01：**授权域在签发时**按可信授权登记（库的活动授权 ＋ 授权者）
    唯一确定并**签进签名载荷**；绑定期只校验签名确定的域，
    **不再**拿可变登记去推断（推断 ⇒ 授权域可被事后重解释）。

    所以：签发即得唯一授权域（授权者 AUTHORITY_A 只对应 LIB_A）⇒
    该凭证**只覆盖 A 库** ⇒ 绑 B 库记录必被拒，绑 A 库记录仍正常。
    """
    _register_library(db, LIB_A, AUTHORITY_A, tmp_path)
    _register_library(db, LIB_B, AUTHORITY_B, tmp_path)
    _register_root(db, LIB_A, source_ref=SOURCE_A)
    _register_root(db, LIB_B, source_ref=SOURCE_B)
    uid_a = _ingest(db, LIB_A, SOURCE_A)
    uid_b = _ingest(db, LIB_B, SOURCE_B)

    # 凭证**只带 project_id**（旧载荷形状），不带库与来源。
    grant = rq.issue_authorization_grant(
        PROJECT_ID, AUTHORITY_A, grant_id="SYNTH-GRANT-A1-BARE", db_path=db,
    )
    # R73：签发时即按可信授权登记唯一收窄，并**签进载荷**（事后不可重解释）。
    assert grant["library_id"] == LIB_A
    assert grant["source_ref"] == SOURCE_A

    # B 库不得被 A 的授权者授权 ⇒ 拒绝（签名域锁定在 A ⇒ 库不一致）。
    with pytest.raises(rq.BindingRejected) as ei:
        rq.bind_record_to_authorized_project(
            uid_b, PROJECT_ID, grant["token"], op_id="op-synth-bare-b", db_path=db,
        )
    assert ei.value.status == "REJECTED"
    assert ei.value.reason in {
        "AUTHORIZATION_LIBRARY_MISMATCH",
        "AUTHORIZATION_DOMAIN_AMBIGUOUS",
    }
    assert rq.bindings_count(db_path=db) == 0

    # A 库仍可绑定：签发时确定的授权域就是 A（同域合法路径未被误伤）。
    bound_a = rq.bind_record_to_authorized_project(
        uid_a, PROJECT_ID, grant["token"], op_id="op-synth-bare-a", db_path=db,
    )
    assert bound_a["status"] == "BOUND"
    assert bound_a["library_id"] == LIB_A
    assert rq.bindings_count(db_path=db) == 1


# ── 反例 B：撤权库 ──────────────────────────────────────────────────────────
def test_counterexample_b_revoked_library_rejects_existing_credential(
    db, server_key, tmp_path,
):
    """反例 B：库 C 依法撤销 ⇒ ``manifest.get_library`` 返回 None。

    修复前：既有已签发凭证再绑定**仍 BOUND**（可继续用旧凭证写入撤权库）。
    修复后：**拒绝、零新增**。
    """
    _register_library(db, LIB_C, AUTHORITY_C, tmp_path)
    _register_root(db, LIB_C, source_ref=SOURCE_C)
    uid = _ingest(db, LIB_C, SOURCE_C)

    grant = rq.issue_authorization_grant(
        PROJECT_ID, AUTHORITY_C,
        grant_id="SYNTH-GRANT-A1-REVOKED",
        library_id=LIB_C, source_ref=SOURCE_C, db_path=db,
    )

    # 撤销前：同域正常绑定（对照读数，证明撤销后拒绝不是「一直拒绝」）。
    bound = rq.bind_record_to_authorized_project(
        uid, PROJECT_ID, grant["token"], op_id="op-synth-revoked-1", db_path=db,
    )
    assert bound["status"] == "BOUND"
    assert rq.bindings_count(db_path=db) == 1

    # 依法撤销库 C。
    mf.revoke_library(LIB_C, db_path=db)
    assert mf.get_library(LIB_C, db_path=db) is None

    # 撤权后：既有凭证再绑定 ⇒ 拒绝、**零新增**。
    uid2 = _ingest(db, LIB_C, SOURCE_C)
    with pytest.raises(rq.BindingRejected) as ei:
        rq.bind_record_to_authorized_project(
            uid2, PROJECT_ID, grant["token"], op_id="op-synth-revoked-2", db_path=db,
        )
    assert ei.value.status == "REJECTED"
    assert ei.value.reason == "AUTHORIZATION_LIBRARY_REVOKED"
    assert rq.bindings_count(db_path=db) == 1        # 零新增
    assert rq.get_binding_by_record(uid2, db_path=db) is None


# ── 同域正负对照（防只做反例、误伤正常路径）────────────────────────────────
def test_same_domain_positive_and_negative_controls(db, server_key, tmp_path):
    """同域对照：同域绑定仍 BOUND/created=true；重复同 op 仍 ALREADY_BOUND。

    指纹两次一致；production 范围仍拒绝。
    """
    _register_library(db, LIB_A, AUTHORITY_A, tmp_path)
    _register_root(db, LIB_A, source_ref=SOURCE_A)
    uid = _ingest(db, LIB_A, SOURCE_A)

    grant = rq.issue_authorization_grant(
        PROJECT_ID, AUTHORITY_A,
        grant_id="SYNTH-GRANT-A1-SAME-DOMAIN",
        library_id=LIB_A, source_ref=SOURCE_A, db_path=db,
    )

    first = rq.bind_record_to_authorized_project(
        uid, PROJECT_ID, grant["token"], op_id="op-synth-same-1", db_path=db,
    )
    assert first["status"] == "BOUND"
    assert first["created"] is True

    # 重复同 op ⇒ ALREADY_BOUND / created=false，指纹两次一致。
    second = rq.bind_record_to_authorized_project(
        uid, PROJECT_ID, grant["token"], op_id="op-synth-same-1", db_path=db,
    )
    assert second["status"] == "ALREADY_BOUND"
    assert second["created"] is False
    assert second["fingerprint"] == first["fingerprint"]
    assert rq.bindings_count(db_path=db) == 1

    # production 范围仍拒绝。
    prod = rq.issue_authorization_grant(
        PROJECT_ID, AUTHORITY_A, scope=rq.SCOPE_PRODUCTION,
        grant_id="SYNTH-GRANT-A1-PROD",
        library_id=LIB_A, source_ref=SOURCE_A, db_path=db,
    )
    uid3 = _ingest(db, LIB_A, SOURCE_A)
    with pytest.raises(rq.BindingRejected) as ei:
        rq.bind_record_to_authorized_project(
            uid3, PROJECT_ID, prod["token"], op_id="op-synth-same-prod", db_path=db,
        )
    assert ei.value.reason == "PRODUCTION_SCOPE_NOT_ENABLED"
    assert rq.bindings_count(db_path=db) == 1


def test_authorization_domain_is_signed_into_credential(db, server_key, tmp_path):
    """授权域（库 + 项目 + 权威来源）必须**进签名载荷**——不是签完再补。

    凭证载荷里没有 ``library_id`` / ``source_ref`` ⇒ 跨库串权无法在验签层挡住。
    """
    import base64
    import json

    _register_library(db, LIB_A, AUTHORITY_A, tmp_path)
    _register_root(db, LIB_A, source_ref=SOURCE_A)

    grant = rq.issue_authorization_grant(
        PROJECT_ID, AUTHORITY_A,
        grant_id="SYNTH-GRANT-A1-SIGNED",
        library_id=LIB_A, source_ref=SOURCE_A, db_path=db,
    )
    b64 = grant["token"].split(".", 1)[0]
    payload = json.loads(
        base64.urlsafe_b64decode(b64 + "=" * (-len(b64) % 4)).decode("utf-8")
    )
    assert payload["library_id"] == LIB_A
    assert payload["source_ref"] == SOURCE_A
    assert payload["project_id"] == PROJECT_ID
    assert set(payload) == {
        "grant_id", "project_id", "library_id", "source_ref",
        "authorized_by", "scope", "issued_at",
    }


def test_source_mismatch_between_credential_and_registry_is_rejected(
    db, server_key, tmp_path,
):
    """凭证绑定的权威来源与登记出处不一致 ⇒ 拒绝（来源硬门）。"""
    _register_library(db, LIB_A, AUTHORITY_A, tmp_path)
    _register_root(db, LIB_A, source_ref=SOURCE_A)
    uid = _ingest(db, LIB_A, SOURCE_A)

    grant = rq.issue_authorization_grant(
        PROJECT_ID, AUTHORITY_A,
        grant_id="SYNTH-GRANT-A1-SRC-MISMATCH",
        library_id=LIB_A, source_ref=SOURCE_B, db_path=db,
    )
    with pytest.raises(rq.BindingRejected) as ei:
        rq.bind_record_to_authorized_project(
            uid, PROJECT_ID, grant["token"], op_id="op-synth-src-mismatch", db_path=db,
        )
    assert ei.value.status == "REJECTED"
    assert ei.value.reason == "AUTHORIZATION_SOURCE_MISMATCH"
    assert rq.bindings_count(db_path=db) == 0
