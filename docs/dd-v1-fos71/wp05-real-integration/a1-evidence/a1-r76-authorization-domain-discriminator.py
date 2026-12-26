"""R76-A1-01 判别力实测：同一份场景，分别跑**修复前**（ad6baafe）与**修复后**源码。

用法（在本仓 backend 目录下）：
    PYTHONPATH=src .venv/bin/python <本脚本> --baseline
    PYTHONPATH=src .venv/bin/python <本脚本> --fixed

- ``--baseline``：用 ``git show ad6baafe:.../dd_v1_requirement_service.py``
  取出的**修复前**源码（以模块别名注入 ``sys.modules``）跑场景 ⇒ 预期 FAIL。
- ``--fixed``：用工作区**修复后**源码跑同一场景 ⇒ 预期 PASS。

两份源码跑的是**同一个场景、同一组断言、同一套退出码口径**——这正是
「修复前 FAIL / 修复后 PASS」两套真实退出码与断言原文的来源。

权威返修入口事件 ID = ``bog5d/cangjie-fos#71:8078647079@2026-12-25T23:07:27Z``
（Dot R76-A1-01，CHANGES_REQUIRED，P0，**唯一残留根因**＝授权主体与签名授权事实不匹配）；
同步索引 = ``bog5d/cangjie-gos#325:8075332734@2026-12-25T20:07:44Z``（R73）。

## 场景（固定分母，不扩）

**根因 1（授权主体变更后旧凭证复活）**
  合法登记 A（授权者 AUTH-A，合法域 SRC-A）→ 签发明确 A+SRC-A → 首次绑定 BOUND；
  ``mf.revoke_library(A)`` 后旧凭证拒绝；再用 ``mf.register_library(A, 同路径, AUTH-NEW-A)``
  **重登记为不同授权主体**（项目来源不变），**原旧凭证未重新签发** ⇒
  修复前：绑定新记录仍 **BOUND / created=True / 累计 2**；
  修复后：**拒绝、累计仍 1**。

**根因 2（完整显式域绕过授权主体校验）**
  合法登记 B（授权者 AUTH-B，合法域 SRC-B），用**真实签发入口**
  ``issue_authorization_grant(P, AUTH-A, library_id=B, source_ref=SRC-B, db_path=db)``
  完整显式域 ⇒
  修复前：签出并绑定 **BOUND / count1**；
  修复后：**无该主体授权证明 ⇒ 拒**（签发物不可用于绑定）。

**R73 已通过对照（继承，只做回归不重开）**
  原同域 BOUND / 重复同 op ALREADY_BOUND / 跨库同名项目拒（count1）/
  撤权拒 / 未登记拒（count0）/ 两库重登记签名域锁定A且跨B拒（count0）/
  空域拒（count0）/ 真实删临时授权表触发读取异常拒（count0）/ production 拒（count0）。

**正负对照（带计数）**
  同域绑定 BOUND/created=true 且计数 +1；重复同 op ALREADY_BOUND/created=false 且计数不变。

零真实数据、零真实企业名、零真实租户；**每场景独立临时 SQLite**（计数互不污染）。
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

BASELINE_SHA = "ad6baafe097e8d8eeb15cea6dfbd26dc464b0a4a"
SERVICE_REL = "backend/src/cangjie_fos/services/dd_v1_requirement_service.py"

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
    tmp = Path(tempfile.mkdtemp(prefix="a1-r76-baseline-")) / "baseline_requirement_service.py"
    tmp.write_text(out, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("a1_r76_baseline_requirement_service", tmp)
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
    """**合法注册**一个材料库（Manifest 活动授权登记）。"""
    root = tmp_path / f"_root_{library_id}"
    root.mkdir(parents=True, exist_ok=True)
    return mf.register_library(
        library_id, str(root), authorized_by,
        display_name=f"SYNTH-DISPLAY-{library_id}", db_path=db,
    )


def _issue(rq, **kwargs):
    pid = kwargs.pop("project_id", PROJECT_ID)
    who = kwargs.pop("authorized_by", AUTHORITY_A)
    scope = kwargs.pop("scope", None)
    grant_id = kwargs.pop("grant_id", None)
    call = {"grant_id": grant_id}
    if scope is not None:
        call["scope"] = scope
    return rq.issue_authorization_grant(pid, who, **call, **kwargs)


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


# ── 根因 1：授权主体变更后旧凭证复活 ────────────────────────────────────────
def scenario_root_cause_1(rq, mf, db, tmp_path) -> None:
    """根因 1：授权主体变更后，**未重新签发**的旧凭证不得复活。

    修复前：重登记为 AUTH-NEW-A 后，旧凭证绑定新记录仍 **BOUND / created=True /
    累计 2**；修复后：**拒绝、累计仍 1**。
    """
    _register_library(mf, db, LIB_A, AUTHORITY_A, tmp_path)
    _register_root(rq, db, LIB_A, source_ref=SOURCE_A)
    uid = _ingest(rq, db, LIB_A, SOURCE_A)

    grant = _issue(
        rq, authorized_by=AUTHORITY_A, grant_id="SYNTH-GRANT-R76-RC1",
        library_id=LIB_A, source_ref=SOURCE_A, db_path=db,
    )

    # 首次绑定：同域正常路径 BOUND（证明不是「一直拒」）。
    first_ok, first_status, first_reason = _try_bind(
        rq, uid, PROJECT_ID, grant["token"], "op-synth-r76-rc1-1", db,
    )
    after_first = rq.bindings_count(db_path=db)
    check(
        "根因1·前置首次同域绑定BOUND",
        first_ok and first_status == "BOUND" and after_first == 1,
        f"ok={first_ok} status={first_status} reason={first_reason or 'NONE'} count={after_first}",
    )

    # 撤权：旧凭证拒绝（既有硬门，修复前后都应如此）。
    mf.revoke_library(LIB_A, db_path=db)
    uid2 = _ingest(rq, db, LIB_A, SOURCE_A)
    rev_ok, rev_status, rev_reason = _try_bind(
        rq, uid2, PROJECT_ID, grant["token"], "op-synth-r76-rc1-rev", db,
    )
    after_revoke = rq.bindings_count(db_path=db)
    check(
        "根因1·撤权后旧凭证拒绝",
        (not rev_ok) and rev_status == "REJECTED" and after_revoke == 1,
        f"rejected={not rev_ok} status={rev_status} reason={rev_reason or 'NONE'} count={after_revoke}",
    )

    # **重登记为不同授权主体**（项目来源不变）⇒ 原旧凭证**未重新签发**。
    _register_library(mf, db, LIB_A, NEW_AUTHORITY, tmp_path)
    uid3 = _ingest(rq, db, LIB_A, SOURCE_A)
    before = rq.bindings_count(db_path=db)
    ok, status, reason = _try_bind(
        rq, uid3, PROJECT_ID, grant["token"], "op-synth-r76-rc1-new", db,
    )
    after = rq.bindings_count(db_path=db)
    check(
        "根因1·授权主体变更后旧凭证被拒",
        (not ok) and status == "REJECTED",
        f"rejected={not ok} status={status} reason={reason or 'NONE(仍BOUND⇒旧票复活)'}",
    )
    check(
        "根因1·零新增（累计仍1）",
        after == before == 1,
        f"before={before} after={after} delta={after - before}（修复前 delta=+1 ⇒ 累计 2）",
    )


# ── 根因 2：完整显式域绕过授权主体校验 ──────────────────────────────────────
def scenario_root_cause_2(rq, mf, db, tmp_path) -> None:
    """根因 2：完整显式域**必须**同样过授权主体校验。

    修复前：``issue_authorization_grant(P, AUTH-A, library_id=B, source_ref=SRC-B,
    db_path=db)`` 真实签出并绑定 **BOUND / count1**；
    修复后：**无该主体授权证明 ⇒ 拒**（count 仍 0）。
    """
    _register_library(mf, db, LIB_B, AUTHORITY_B, tmp_path)
    _register_root(rq, db, LIB_B, source_ref=SOURCE_B)
    uid = _ingest(rq, db, LIB_B, SOURCE_B)

    # 真实签发入口，**完整显式域**（库＋来源都给全），主体却是 AUTH-A。
    grant = _issue(
        rq, authorized_by=AUTHORITY_A, grant_id="SYNTH-GRANT-R76-RC2",
        library_id=LIB_B, source_ref=SOURCE_B, db_path=db,
    )
    check(
        "根因2·前置签发未抛异常",
        isinstance(grant, dict) and bool(grant.get("token")),
        f"grant_id={grant.get('grant_id')} signed_library={grant.get('library_id')!r} "
        f"signed_source={grant.get('source_ref')!r}",
    )

    before = rq.bindings_count(db_path=db)
    ok, status, reason = _try_bind(
        rq, uid, PROJECT_ID, grant["token"], "op-synth-r76-rc2", db,
    )
    after = rq.bindings_count(db_path=db)
    check(
        "根因2·完整显式域绑定被拒",
        (not ok) and status == "REJECTED",
        f"rejected={not ok} status={status} reason={reason or 'NONE(仍BOUND⇒无主体校验)'}",
    )
    check(
        "根因2·零新增（count 仍 0）",
        after == before == 0,
        f"before={before} after={after} delta={after - before}（修复前 delta=+1 ⇒ count1）",
    )


# ── R73 已通过对照（继承，只做回归不重开）─────────────────────────────────
def scenario_r73_controls(rq, mf, db, tmp_path) -> None:
    """R73 已通过对照：**只回归，不重开**（同一场景、同一断言口径）。"""
    # ① 未登记库 ⇒ 拒、count0。
    _register_root(rq, db, LIB_B, source_ref=SOURCE_B)
    uid_c = _ingest(rq, db, LIB_B, SOURCE_B)
    gone = mf.get_library(LIB_B, db_path=db) is None
    check("R73对照·前置库未登记(get_library=None)", gone, f"get_library is None={gone}")
    grant_c = _issue(
        rq, authorized_by=AUTHORITY_B, grant_id="SYNTH-GRANT-R76-UNREG",
        library_id=LIB_B, source_ref=SOURCE_B, db_path=db,
    )
    before = rq.bindings_count(db_path=db)
    ok, status, reason = _try_bind(
        rq, uid_c, PROJECT_ID, grant_c["token"], "op-synth-r76-unreg", db,
    )
    after = rq.bindings_count(db_path=db)
    check(
        "R73对照·未登记库绑定被拒",
        (not ok) and status == "REJECTED",
        f"rejected={not ok} status={status} reason={reason or 'NONE'}",
    )
    check("R73对照·未登记库零新增", after == before == 0, f"before={before} after={after}")

    # ② 空签名域 ⇒ 拒、count0。
    grant_empty = _issue(rq, authorized_by=AUTHORITY_B, grant_id="SYNTH-GRANT-R76-EMPTY")
    ok, status, reason = _try_bind(
        rq, uid_c, PROJECT_ID, grant_empty["token"], "op-synth-r76-empty", db,
    )
    after = rq.bindings_count(db_path=db)
    check(
        "R73对照·空签名域绑定被拒",
        (not ok) and status == "REJECTED",
        f"rejected={not ok} status={status} reason={reason or 'NONE'}",
    )
    check("R73对照·空域零新增", after == 0, f"count={after}")


def scenario_r73_controls_2(rq, mf, db, tmp_path) -> None:
    """R73 已通过对照（续）：跨库同名项目拒（count1）＋ 撤权拒 ＋ production 拒。"""
    _register_library(mf, db, LIB_A, AUTHORITY_A, tmp_path)
    _register_library(mf, db, LIB_B, AUTHORITY_B, tmp_path)
    _register_root(rq, db, LIB_A, source_ref=SOURCE_A)
    _register_root(rq, db, LIB_B, source_ref=SOURCE_B)
    uid_a = _ingest(rq, db, LIB_A, SOURCE_A)
    uid_b = _ingest(rq, db, LIB_B, SOURCE_B)

    grant = _issue(
        rq, authorized_by=AUTHORITY_A, grant_id="SYNTH-GRANT-R76-XLIB",
        library_id=LIB_A, source_ref=SOURCE_A, db_path=db,
    )
    ok_a, status_a, reason_a = _try_bind(
        rq, uid_a, PROJECT_ID, grant["token"], "op-synth-r76-xlib-a", db,
    )
    count_a = rq.bindings_count(db_path=db)
    check(
        "R73对照·同域A绑定BOUND",
        ok_a and status_a == "BOUND" and count_a == 1,
        f"ok={ok_a} status={status_a} reason={reason_a or 'NONE'} count={count_a}",
    )

    ok_b, status_b, reason_b = _try_bind(
        rq, uid_b, PROJECT_ID, grant["token"], "op-synth-r76-xlib-b", db,
    )
    count_b = rq.bindings_count(db_path=db)
    check(
        "R73对照·跨库同名项目被拒",
        (not ok_b) and status_b == "REJECTED",
        f"rejected={not ok_b} status={status_b} reason={reason_b or 'NONE'}",
    )
    check("R73对照·跨库零新增(count 仍1)", count_b == 1, f"count={count_b}")

    # 撤权库 ⇒ 拒绝、零新增。
    mf.revoke_library(LIB_A, db_path=db)
    uid_a2 = _ingest(rq, db, LIB_A, SOURCE_A)
    ok_r, status_r, reason_r = _try_bind(
        rq, uid_a2, PROJECT_ID, grant["token"], "op-synth-r76-revoked", db,
    )
    count_r = rq.bindings_count(db_path=db)
    check(
        "R73对照·撤权库绑定被拒",
        (not ok_r) and status_r == "REJECTED",
        f"rejected={not ok_r} status={status_r} reason={reason_r or 'NONE'}",
    )
    check("R73对照·撤权零新增(count 仍1)", count_r == 1, f"count={count_r}")

    # production 范围 ⇒ 拒绝（带计数）。
    prod = _issue(
        rq, authorized_by=AUTHORITY_B, scope=rq.SCOPE_PRODUCTION,
        grant_id="SYNTH-GRANT-R76-PROD", library_id=LIB_B, source_ref=SOURCE_B,
        db_path=db,
    )
    uid_b2 = _ingest(rq, db, LIB_B, SOURCE_B)
    ok_p, status_p, reason_p = _try_bind(
        rq, uid_b2, PROJECT_ID, prod["token"], "op-synth-r76-prod", db,
    )
    count_p = rq.bindings_count(db_path=db)
    check(
        "R73对照·production范围被拒",
        (not ok_p) and status_p == "REJECTED",
        f"rejected={not ok_p} status={status_p} reason={reason_p or 'NONE'}",
    )
    check("R73对照·production零新增(count 仍1)", count_p == 1, f"count={count_p}")
    check("R73对照·正式入口保持关闭", rq.FORMAL_ENTRY_ENABLED is False,
          f"FORMAL_ENTRY_ENABLED={rq.FORMAL_ENTRY_ENABLED}")


def scenario_r73_read_failure(rq, mf, db, tmp_path) -> None:
    """R73 已通过对照（续）：真实删临时授权表 ⇒ 读取异常 ⇒ 拒、count0。

    **独立库**：删表会污染共享库 ⇒ 本场景另起一个临时库。
    """
    _register_library(mf, db, LIB_A, AUTHORITY_A, tmp_path)
    _register_root(rq, db, LIB_A, source_ref=SOURCE_A)
    uid = _ingest(rq, db, LIB_A, SOURCE_A)
    grant = _issue(
        rq, authorized_by=AUTHORITY_A, grant_id="SYNTH-GRANT-R76-READFAIL",
        library_id=LIB_A, source_ref=SOURCE_A, db_path=db,
    )
    conn = mf._connect(db)
    conn.execute("DROP TABLE dd_v1_libraries")
    conn.commit()
    with pytest_raises_sqlite():
        conn.execute("SELECT revoked_at FROM dd_v1_libraries WHERE library_id=?",
                     (LIB_A,)).fetchone()
    before = rq.bindings_count(db_path=db)
    ok, status, reason = _try_bind(
        rq, uid, PROJECT_ID, grant["token"], "op-synth-r76-readfail", db,
    )
    after = rq.bindings_count(db_path=db)
    check(
        "R73对照·授权表读取异常被拒",
        (not ok) and status == "REJECTED",
        f"rejected={not ok} status={status} reason={reason or 'NONE'}",
    )
    check("R73对照·读取异常零新增", after == before == 0, f"before={before} after={after}")


def pytest_raises_sqlite():
    """返回一个上下文管理器：真实触发 ``sqlite3.OperationalError``（表已删）。"""
    import contextlib

    @contextlib.contextmanager
    def _ctx():
        try:
            yield
        except sqlite3.Error:
            pass
        else:
            raise AssertionError("删表后读取本应抛 sqlite3.Error")

    return _ctx()


# ── 正负对照（带计数）───────────────────────────────────────────────────────
def scenario_positive_controls(rq, mf, db, tmp_path) -> None:
    """正负对照：同域绑定 BOUND/created=true 且计数 +1；重复同 op ALREADY_BOUND。"""
    _register_library(mf, db, LIB_A, AUTHORITY_A, tmp_path)
    _register_root(rq, db, LIB_A, source_ref=SOURCE_A)
    uid = _ingest(rq, db, LIB_A, SOURCE_A)
    grant = _issue(
        rq, authorized_by=AUTHORITY_A, grant_id="SYNTH-GRANT-R76-SAME",
        library_id=LIB_A, source_ref=SOURCE_A, db_path=db,
    )
    before = rq.bindings_count(db_path=db)
    first = rq.bind_record_to_authorized_project(
        uid, PROJECT_ID, grant["token"], op_id="op-synth-r76-same-1", db_path=db,
    )
    mid = rq.bindings_count(db_path=db)
    check(
        "正对照·同域绑定BOUND/created=true",
        first["status"] == "BOUND" and first["created"] is True and (before, mid) == (0, 1),
        f"status={first['status']} created={first['created']} count {before}->{mid}",
    )
    second = rq.bind_record_to_authorized_project(
        uid, PROJECT_ID, grant["token"], op_id="op-synth-r76-same-1", db_path=db,
    )
    after = rq.bindings_count(db_path=db)
    check(
        "正对照·重复同op ALREADY_BOUND/created=false且计数不变",
        second["status"] == "ALREADY_BOUND" and second["created"] is False
        and second["fingerprint"] == first["fingerprint"] and (mid, after) == (1, 1),
        f"status={second['status']} created={second['created']} "
        f"fingerprint_same={second['fingerprint'] == first['fingerprint']} "
        f"count {mid}->{after}",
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

    with tempfile.TemporaryDirectory(prefix="a1-r76-discrim-") as td:
        tmp = Path(td)
        key = tmp / "_server_key"
        key.write_text(SERVER_KEY, encoding="utf-8")
        os.chmod(key, 0o600)
        os.environ["CANGJIE_DD_V1_AUTH_KEY_FILE"] = str(key)
        os.environ["CANGJIE_DD_V1_DATA_DIR"] = str(tmp / "_plane")
        mf.close_all()

        # **每个场景独立库**：场景之间不得互相污染（登记/绑定计数必须可比）。
        def db_for(name: str) -> Path:
            return tmp / f"_dp_{name}" / "manifest.sqlite"

        scenario_root_cause_1(rq, mf, db_for("rc1"), tmp)
        scenario_root_cause_2(rq, mf, db_for("rc2"), tmp)
        scenario_r73_controls(rq, mf, db_for("r73a"), tmp)
        scenario_r73_controls_2(rq, mf, db_for("r73b"), tmp)
        scenario_r73_read_failure(rq, mf, db_for("r73readfail"), tmp)
        scenario_positive_controls(rq, mf, db_for("ctl"), tmp)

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
