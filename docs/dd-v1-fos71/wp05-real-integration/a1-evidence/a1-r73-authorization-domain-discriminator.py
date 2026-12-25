"""R73-A1-01 判别力实测：同一份场景，分别跑**修复前**（e432e3bd）与**修复后**源码。

用法（在本仓 backend 目录下）：
    PYTHONPATH=src .venv/bin/python <本脚本> --baseline
    PYTHONPATH=src .venv/bin/python <本脚本> --fixed

- ``--baseline``：用 ``git show e432e3bd:.../dd_v1_requirement_service.py``
  取出的**修复前**源码（以模块别名注入 ``sys.modules``）跑场景 ⇒ 预期 FAIL。
- ``--fixed``：用工作区**修复后**源码跑同一场景 ⇒ 预期 PASS。

两份源码跑的是**同一个场景、同一组断言、同一套退出码口径**——这正是
「修复前 FAIL / 修复后 PASS」两套真实退出码与断言原文的来源。

权威返修入口事件 ID = ``bog5d/cangjie-fos#71:8075330199@2026-12-25T20:07:36Z``
（Dot R73-A1-01，CHANGES_REQUIRED，P0）；同步索引 = ``bog5d/cangjie-gm#325:8075332734``。

## 场景（固定分母，不扩）

**根因 1**（未登记 Manifest 的实体仍可绑定）
  无 Manifest 登记的实体 C：仅用 ``register_entity`` / ``ingest_checklist`` 给
  权威实体与记录，签发时给出**显式** C+source ⇒
  修复前 bind=BOUND/created=True/1 行；修复后**拒绝、0 行**。
  另：Manifest 授权登记表读取异常 ⇒ 修复前仍 BOUND；修复后**读取失败即拒**。

**根因 2**（授权域事后被重解释）
  A/B 两个合法库同名项目；用 issuer A 签发后经 ``mf.register_library``
  **重登记**（A 授权者变 NEW-A、B 授权者变 A）**未重新签发** ⇒
  修复前旧凭证绑 B 新记录仍 BOUND/1 行；修复后**拒绝、0 行**。
  另：只登记 B（授权者 B）时用旧签发接口（``db_path`` 空）⇒ 签名域为空 ⇒
  修复前仍 BOUND B/1 行；修复后**无可信授权域即拒、0 行**。

**原两个反例**（继承 R67-A1-01）
  反例 A（跨库同名项目 ID）：跨库被拒、**总数仍为 1**。
  反例 B（撤权库）：拒绝、**零新增**。

**三组正负对照**（带计数，防只做反例误伤正常路径）
  同域绑定 BOUND/created=true；重复同 op ALREADY_BOUND/created=false 且指纹一致；
  production 范围仍拒绝（正式入口保持关闭）。

零真实数据、零真实企业名、零真实租户；真实合成临时 SQLite。
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

BASELINE_SHA = "e432e3bde23c0e68898a13e41bcb8a4c49ed0e15"
SERVICE_REL = "backend/src/cangjie_fos/services/dd_v1_requirement_service.py"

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

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str) -> None:
    RESULTS.append((name, bool(ok), detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name} :: {detail}", flush=True)


def _load_baseline(repo_root: Path):
    """把**修复前**源码以模块别名注入 ``sys.modules``，返回 (rq, mf)。"""
    out = subprocess.run(
        ["git", "show", f"{BASELINE_SHA}:{SERVICE_REL}"],
        cwd=str(repo_root), capture_output=True, text=True, check=True,
    ).stdout
    tmp = Path(tempfile.mkdtemp(prefix="a1-r73-baseline-")) / "baseline_requirement_service.py"
    tmp.write_text(out, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("a1_r73_baseline_requirement_service", tmp)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    from cangjie_fos.services import dd_v1_manifest_service as mf
    return mod, mf


def _ingest(rq, db, library_id, source_ref) -> str:
    before = {o["item_uid"] for o in rq.list_obligations(library_id, db_path=db)}
    rq.ingest_checklist(
        library_id,
        [{"item_no": "SYNTH-ITEM-0001", "raw_text": RAW_TEXT,
          "source_ref": source_ref}],
        institution=INSTITUTION, db_path=db,
    )
    after = rq.list_obligations(library_id, db_path=db)
    new = [o["item_uid"] for o in after if o["item_uid"] not in before]
    return new[0]


def _register_root(rq, db, library_id, entity_id=PROJECT_ID, source_ref=None):
    rq.register_entity(
        library_id, entity_id, "SYNTH-PROJECT-DISPLAY-NAME",
        relation="parent", is_group_root=True,
        source_ref=source_ref or SOURCE_A, db_path=db,
    )


def _register_library(mf, db, library_id, authorized_by, tmp_path):
    root = tmp_path / f"_root_{library_id}"
    root.mkdir(parents=True, exist_ok=True)
    return mf.register_library(
        library_id, str(root), authorized_by,
        display_name=f"SYNTH-DISPLAY-{library_id}", db_path=db,
    )


def _issue(rq, **kwargs):
    """签发凭证：修复前签名没有 ``library_id`` / ``source_ref`` / ``db_path``。"""
    pid = kwargs.pop("project_id", PROJECT_ID)
    who = kwargs.pop("authorized_by", AUTHORITY_A)
    scope = kwargs.pop("scope", None)
    grant_id = kwargs.pop("grant_id", None)
    call = {"grant_id": grant_id}
    if scope is not None:
        call["scope"] = scope
    try:
        return rq.issue_authorization_grant(pid, who, **call, **kwargs)
    except TypeError:
        # 修复前的签名没有 library_id / source_ref / db_path。
        call.pop("scope", None)
        return rq.issue_authorization_grant(pid, who, **call)


def _try_bind(rq, uid, project_id, token, op_id, db):
    """绑定并把结果归一成 (ok, status, reason)。"""
    try:
        out = rq.bind_record_to_authorized_project(
            uid, project_id, token, op_id=op_id, db_path=db,
        )
        return True, out.get("status", ""), ""
    except rq.BindingRejected as exc:
        return False, "REJECTED", exc.reason
    except Exception as exc:                       # noqa: BLE001
        return False, "ERROR", f"{type(exc).__name__}: {exc}"


# ── 根因 1 ──────────────────────────────────────────────────────────────────
def scenario_root_cause_1(rq, mf, db, tmp_path) -> None:
    """根因 1：未登记 Manifest 的库 ⇒ 修复后必须拒绝、0 行。"""
    _register_root(rq, db, LIB_C, source_ref=SOURCE_C)
    uid = _ingest(rq, db, LIB_C, SOURCE_C)
    gone = mf.get_library(LIB_C, db_path=db) is None
    check("根因1·前置C未登记(get_library=None)", gone, f"get_library is None={gone}")

    grant = _issue(
        rq, authorized_by=AUTHORITY_C, grant_id="SYNTH-GRANT-R73-UNREG",
        library_id=LIB_C, source_ref=SOURCE_C, db_path=db,
    )
    before = rq.bindings_count(db_path=db)
    ok, status, reason = _try_bind(
        rq, uid, PROJECT_ID, grant["token"], "op-synth-r73-unreg", db,
    )
    after = rq.bindings_count(db_path=db)
    check(
        "根因1·未登记库绑定被拒",
        (not ok) and status == "REJECTED",
        f"rejected={not ok} status={status} reason={reason or 'NONE(仍BOUND⇒未授权库可写)'}",
    )
    check(
        "根因1·零新增",
        after == before,
        f"before={before} after={after} delta={after - before}（修复前 delta=+1）",
    )


def scenario_root_cause_1_read_failure(rq, mf, db, tmp_path) -> None:
    """根因 1 的另一半：Manifest 授权登记**读取异常** ⇒ 修复后必须拒。

    **独立库**：本场景要真删掉 ``dd_v1_libraries`` 表制造读取异常，
    删表会污染共享库 ⇒ 另起一个临时库跑本场景。
    """
    rdb = tmp_path / "_dp_readfail" / "manifest.sqlite"
    _register_library(mf, rdb, LIB_A, AUTHORITY_A, tmp_path)
    _register_root(rq, rdb, LIB_A, source_ref=SOURCE_A)
    uid = _ingest(rq, rdb, LIB_A, SOURCE_A)

    grant = _issue(
        rq, grant_id="SYNTH-GRANT-R73-READFAIL",
        library_id=LIB_A, source_ref=SOURCE_A, db_path=rdb,
    )
    conn = mf._connect(rdb)
    conn.execute("DROP TABLE dd_v1_libraries")
    conn.commit()
    read_failed = False
    try:
        conn.execute("SELECT revoked_at FROM dd_v1_libraries WHERE library_id=?",
                     (LIB_A,)).fetchone()
    except sqlite3.Error:
        read_failed = True
    check("根因1b·前置读取真异常(sqlite3.Error)", read_failed,
          f"read_failed={read_failed}")

    before = rq.bindings_count(db_path=rdb)
    ok, status, reason = _try_bind(
        rq, uid, PROJECT_ID, grant["token"], "op-synth-r73-readfail", rdb,
    )
    after = rq.bindings_count(db_path=rdb)
    check(
        "根因1b·读取异常绑定被拒",
        (not ok) and status == "REJECTED",
        f"rejected={not ok} status={status} reason={reason or 'NONE(仍BOUND⇒读失败被当没撤销)'}",
    )
    check(
        "根因1b·零新增",
        after == before,
        f"before={before} after={after} delta={after - before}（修复前 delta=+1）",
    )


# ── 根因 2 ──────────────────────────────────────────────────────────────────
def scenario_root_cause_2_reregister(rq, mf, db, tmp_path) -> None:
    """根因 2：重登记后旧凭证 ⇒ 修复后必须拒绝、0 行。"""
    _register_library(mf, db, LIB_A, AUTHORITY_A, tmp_path)
    _register_library(mf, db, LIB_B, AUTHORITY_B, tmp_path)
    _register_root(rq, db, LIB_A, source_ref=SOURCE_A)
    _register_root(rq, db, LIB_B, source_ref=SOURCE_B)
    _ingest(rq, db, LIB_B, SOURCE_B)

    grant = _issue(
        rq, authorized_by=AUTHORITY_A, grant_id="SYNTH-GRANT-R73-REREG", db_path=db,
    )
    signed = f"library_id={grant.get('library_id')!r} source_ref={grant.get('source_ref')!r}"
    check("根因2·签发后签名域已定死", bool(grant.get("library_id")), signed)

    # 重登记：A 授权者变 NEW-A、B 授权者变 A（可变登记被改写）。
    _register_library(mf, db, LIB_A, NEW_AUTHORITY, tmp_path)
    _register_library(mf, db, LIB_B, AUTHORITY_A, tmp_path)

    uid_b2 = _ingest(rq, db, LIB_B, SOURCE_B)
    before = rq.bindings_count(db_path=db)
    ok, status, reason = _try_bind(
        rq, uid_b2, PROJECT_ID, grant["token"], "op-synth-r73-rereg", db,
    )
    after = rq.bindings_count(db_path=db)
    check(
        "根因2·重登记后旧凭证绑定被拒",
        (not ok) and status == "REJECTED",
        f"rejected={not ok} status={status} reason={reason or 'NONE(仍BOUND⇒授权域被事后重解释)'}",
    )
    check(
        "根因2·零新增",
        after == before,
        f"before={before} after={after} delta={after - before}（修复前 delta=+1）",
    )


def scenario_root_cause_2_empty_domain(rq, mf, db, tmp_path) -> None:
    """根因 2 的另一半：空签名域 ⇒ 修复后必须拒、0 行。"""
    _register_library(mf, db, LIB_B, AUTHORITY_B, tmp_path)
    _register_root(rq, db, LIB_B, source_ref=SOURCE_B)
    uid = _ingest(rq, db, LIB_B, SOURCE_B)

    # 旧签发接口：**不传** db_path ⇒ 服务端拿不到权威登记 ⇒ 签不出域。
    grant = rq.issue_authorization_grant(
        PROJECT_ID, AUTHORITY_A, grant_id="SYNTH-GRANT-R73-EMPTYDOMAIN",
    )
    empty = grant.get("library_id") == "" and grant.get("source_ref") == ""
    check("根因2b·前置签名域为空", empty,
          f"library_id={grant.get('library_id')!r} source_ref={grant.get('source_ref')!r}")

    before = rq.bindings_count(db_path=db)
    ok, status, reason = _try_bind(
        rq, uid, PROJECT_ID, grant["token"], "op-synth-r73-emptydomain", db,
    )
    after = rq.bindings_count(db_path=db)
    check(
        "根因2b·空签名域绑定被拒",
        (not ok) and status == "REJECTED",
        f"rejected={not ok} status={status} reason={reason or 'NONE(仍BOUND⇒无可信授权域也放行)'}",
    )
    check(
        "根因2b·零新增",
        after == before,
        f"before={before} after={after} delta={after - before}（修复前 delta=+1）",
    )


# ── 原两个反例 + 三组正负对照 ──────────────────────────────────────────────
def scenario_counterexample_a(rq, mf, db, tmp_path) -> None:
    """反例 A：跨库同名项目 ID ⇒ 跨库被拒、总数仍为 1。"""
    _register_library(mf, db, LIB_A, AUTHORITY_A, tmp_path)
    _register_library(mf, db, LIB_B, AUTHORITY_B, tmp_path)
    _register_root(rq, db, LIB_A, source_ref=SOURCE_A)
    _register_root(rq, db, LIB_B, source_ref=SOURCE_B)
    uid_a = _ingest(rq, db, LIB_A, SOURCE_A)
    uid_b = _ingest(rq, db, LIB_B, SOURCE_B)

    grant = _issue(
        rq, authorized_by=AUTHORITY_A, grant_id="SYNTH-GRANT-R73-DOM-A",
        library_id=LIB_A, source_ref=SOURCE_A, db_path=db,
    )
    ok_a, status_a, reason_a = _try_bind(
        rq, uid_a, PROJECT_ID, grant["token"], "op-synth-r73-a", db,
    )
    check(
        "反例A·A库绑定正常(BOUND/created=true)",
        ok_a and status_a == "BOUND",
        f"ok={ok_a} status={status_a} reason={reason_a}",
    )

    ok_b, status_b, reason_b = _try_bind(
        rq, uid_b, PROJECT_ID, grant["token"], "op-synth-r73-b", db,
    )
    check(
        "反例A·B库绑定被拒",
        (not ok_b) and status_b == "REJECTED",
        f"rejected={not ok_b} status={status_b} reason={reason_b or 'NONE(仍BOUND⇒跨库串权)'}",
    )
    total = rq.bindings_count(db_path=db)
    check("反例A·总数仍为1", total == 1, f"bindings_count={total}（修复前=2）")


def scenario_counterexample_b(rq, mf, db, tmp_path) -> None:
    """反例 B：撤权库 ⇒ 拒绝、零新增。"""
    _register_library(mf, db, LIB_C, AUTHORITY_C, tmp_path)
    _register_root(rq, db, LIB_C, source_ref=SOURCE_C)
    uid = _ingest(rq, db, LIB_C, SOURCE_C)

    grant = _issue(
        rq, authorized_by=AUTHORITY_C, grant_id="SYNTH-GRANT-R73-REVOKED",
        library_id=LIB_C, source_ref=SOURCE_C, db_path=db,
    )
    ok, status, reason = _try_bind(
        rq, uid, PROJECT_ID, grant["token"], "op-synth-r73-rev-1", db,
    )
    check("反例B·撤销前同域绑定正常(BOUND)", ok and status == "BOUND",
          f"ok={ok} status={status} reason={reason}")

    mf.revoke_library(LIB_C, db_path=db)
    gone = mf.get_library(LIB_C, db_path=db) is None
    check("反例B·撤销后manifest.get_library=None", gone, f"get_library is None={gone}")

    uid2 = _ingest(rq, db, LIB_C, SOURCE_C)
    before = rq.bindings_count(db_path=db)
    ok2, status2, reason2 = _try_bind(
        rq, uid2, PROJECT_ID, grant["token"], "op-synth-r73-rev-2", db,
    )
    after = rq.bindings_count(db_path=db)
    check(
        "反例B·撤权库既有凭证再绑定被拒",
        (not ok2) and status2 == "REJECTED",
        f"rejected={not ok2} status={status2} reason={reason2 or 'NONE(仍BOUND⇒撤权库可写)'}",
    )
    check("反例B·零新增", after == before,
          f"before={before} after={after} delta={after - before}（修复前 delta=+1）")


def scenario_same_domain_controls(rq, mf, db, tmp_path) -> None:
    """同域对照（带计数）：同域仍 BOUND；重复同 op 仍 ALREADY_BOUND 且指纹一致；
    production 范围仍拒绝。"""
    _register_library(mf, db, LIB_A, AUTHORITY_A, tmp_path)
    _register_root(rq, db, LIB_A, source_ref=SOURCE_A)
    uid = _ingest(rq, db, LIB_A, SOURCE_A)

    grant = _issue(
        rq, authorized_by=AUTHORITY_A, grant_id="SYNTH-GRANT-R73-SAME",
        library_id=LIB_A, source_ref=SOURCE_A, db_path=db,
    )
    before = rq.bindings_count(db_path=db)
    ok, status, reason = _try_bind(
        rq, uid, PROJECT_ID, grant["token"], "op-synth-r73-same-1", db,
    )
    mid = rq.bindings_count(db_path=db)
    check(
        "同域·绑定BOUND/created=true",
        ok and status == "BOUND",
        f"ok={ok} status={status} reason={reason} count {before}->{mid}",
    )

    ok2, status2, reason2 = _try_bind(
        rq, uid, PROJECT_ID, grant["token"], "op-synth-r73-same-1", db,
    )
    after = rq.bindings_count(db_path=db)
    check(
        "同域·重复同op ALREADY_BOUND/created=false",
        ok2 and status2 == "ALREADY_BOUND",
        f"ok={ok2} status={status2} reason={reason2} count {mid}->{after}",
    )

    prod = _issue(
        rq, authorized_by=AUTHORITY_A, scope=rq.SCOPE_PRODUCTION,
        grant_id="SYNTH-GRANT-R73-PROD", library_id=LIB_A, source_ref=SOURCE_A,
        db_path=db,
    )
    uid3 = _ingest(rq, db, LIB_A, SOURCE_A)
    ok3, status3, reason3 = _try_bind(
        rq, uid3, PROJECT_ID, prod["token"], "op-synth-r73-prod", db,
    )
    final = rq.bindings_count(db_path=db)
    check(
        "同域·production范围仍拒绝",
        (not ok3) and reason3 == "PRODUCTION_SCOPE_NOT_ENABLED",
        f"rejected={not ok3} status={status3} reason={reason3} count={final}",
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", action="store_true")
    ap.add_argument("--fixed", action="store_true")
    ap.add_argument("--repo-root", default="/Users/mac/cangjie-fos-wt-a1")
    args = ap.parse_args()
    mode = "baseline" if args.baseline else "fixed"

    repo_root = Path(args.repo_root)
    if mode == "baseline":
        rq, mf = _load_baseline(repo_root)
        src = f"git show {BASELINE_SHA}:{SERVICE_REL}"
    else:
        from cangjie_fos.services import dd_v1_manifest_service as mf
        from cangjie_fos.services import dd_v1_requirement_service as rq
        src = f"working tree {SERVICE_REL}"

    print(f"# mode={mode}")
    print(f"# source={src}")
    print(f"# interpreter={sys.executable} ({sys.version.split()[0]})")
    print(f"# started_at={time.strftime('%Y-%m-%dT%H:%M:%S%z')}")

    with tempfile.TemporaryDirectory(prefix="a1-r73-discrim-") as td:
        tmp = Path(td)
        key = tmp / "_server_key"
        key.write_text(SERVER_KEY, encoding="utf-8")
        os.chmod(key, 0o600)
        os.environ["CANGJIE_DD_V1_AUTH_KEY_FILE"] = str(key)
        os.environ["CANGJIE_DD_V1_DATA_DIR"] = str(tmp / "_plane")
        mf.close_all()

        # **每个场景独立库**：场景之间不得互相污染（登记/绑定计数必须可比）。
        # 场景名 → 独立临时 SQLite 路径。
        def db_for(name: str) -> Path:
            return tmp / f"_dp_{name}" / "manifest.sqlite"

        scenario_root_cause_1(rq, mf, db_for("rc1"), tmp)
        scenario_root_cause_1_read_failure(rq, mf, db_for("rc1readfail"), tmp)
        scenario_root_cause_2_reregister(rq, mf, db_for("rc2"), tmp)
        scenario_root_cause_2_empty_domain(rq, mf, db_for("rc2empty"), tmp)
        scenario_counterexample_a(rq, mf, db_for("ca"), tmp)
        scenario_counterexample_b(rq, mf, db_for("cb"), tmp)
        scenario_same_domain_controls(rq, mf, db_for("ctl"), tmp)

    passed = sum(1 for _n, ok, _d in RESULTS if ok)
    total = len(RESULTS)
    print(f"# summary {passed}/{total} PASS")
    print("# json " + json.dumps(
        {"mode": mode, "passed": passed, "total": total,
         "cases": [{"name": n, "passed": ok, "detail": d} for n, ok, d in RESULTS]},
        ensure_ascii=False,
    ))
    # 退出码口径：全部断言通过 ⇒ 0；任一失败 ⇒ 1。
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
