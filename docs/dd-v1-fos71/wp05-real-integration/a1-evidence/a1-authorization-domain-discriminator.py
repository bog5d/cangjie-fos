"""R67-A1-01 判别力实测：同一份反例场景，分别跑**修复前**与**修复后**源码。

用法（在本仓 backend 目录下）：
    PYTHONPATH=src .venv/bin/python <本脚本> --baseline
    PYTHONPATH=src .venv/bin/python <本脚本> --fixed

- ``--baseline``：用 ``git show 4049775:.../dd_v1_requirement_service.py``
  取出的**修复前**源码（以模块别名注入 ``sys.modules``）跑反例 ⇒ 预期 FAIL。
- ``--fixed``：用工作区**修复后**源码跑同一反例 ⇒ 预期 PASS。

两份源码跑的是**同一个场景、同一组断言、同一套退出码口径**——
这正是「修复前 FAIL / 修复后 PASS」两套真实退出码与断言原文的来源。

场景（固定分母，不扩）：
  反例 A：两个独立合法注册库 A/B（不同授权者、不同来源、同名项目 ID）
           ⇒ A 绑定正常；B 用 A 的凭证必须被拒；**总数仍为 1**。
  反例 B：库 C 依法撤销（manifest.get_library 返回 None）
           ⇒ 既有已签发凭证再绑定必须被拒；**零新增**。
  同域对照：同域绑定 BOUND/created=true；重复同 op ALREADY_BOUND/created=false
           且指纹两次一致；production 范围仍拒绝。

零真实数据、零真实企业名、零真实租户；正式入口保持关闭。
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

BASELINE_SHA = "4049775d9ceecbd6f4baddfa5256c78f7b1aecc8"
SERVICE_REL = "backend/src/cangjie_fos/services/dd_v1_requirement_service.py"

# ── 合成隔离常量（全部 SYNTH-*，不得出现真实企业名）───────────────────────
LIB_A = "SYNTH-LIB-A1-A"
LIB_B = "SYNTH-LIB-A1-B"
LIB_C = "SYNTH-LIB-A1-C"
PROJECT_ID = "SYNTH-PROJECT-A1-SAME-NAME"
SOURCE_A = "SYNTH-AUTH-REGISTRY-A1-A"
SOURCE_B = "SYNTH-AUTH-REGISTRY-A1-B"
SOURCE_C = "SYNTH-AUTH-REGISTRY-A1-C"
AUTHORITY_A = "SYNTH-AUTHORITY-A1-A"
AUTHORITY_B = "SYNTH-AUTHORITY-A1-B"
AUTHORITY_C = "SYNTH-AUTHORITY-A1-C"
INSTITUTION = "SYNTH-INSTITUTION-A1"
RAW_TEXT = "SYNTH-CHECKLIST-ITEM-TEXT"
SERVER_KEY = "SYNTH-server-signing-key-for-tests-only-0123456789"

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
    tmp = Path(tempfile.mkdtemp(prefix="a1-baseline-")) / "baseline_requirement_service.py"
    tmp.write_text(out, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("a1_baseline_requirement_service", tmp)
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


def _register_library(mf, db, library_id, authorized_by, tmp_path):
    root = tmp_path / f"_root_{library_id}"
    root.mkdir(parents=True, exist_ok=True)
    return mf.register_library(
        library_id, str(root), authorized_by,
        display_name=f"SYNTH-DISPLAY-{library_id}", db_path=db,
    )


def _issue(rq, db, **kwargs):
    """签发凭证：**修复前**没有库/来源参数 ⇒ 只传老签名能吃的参数。"""
    pid = kwargs.pop("project_id")
    who = kwargs.pop("authorized_by")
    scope = kwargs.pop("scope", rq.SCOPE_SYNTHETIC_ISOLATED)
    grant_id = kwargs.pop("grant_id", None)
    try:
        return rq.issue_authorization_grant(
            pid, who, scope=scope, grant_id=grant_id, **kwargs,
        )
    except TypeError:
        # 修复前的签名没有 library_id / source_ref / db_path。
        return rq.issue_authorization_grant(pid, who, scope=scope, grant_id=grant_id)


def scenario_counterexample_a(rq, mf, db, tmp_path) -> None:
    """反例 A：跨库同名项目 ID ⇒ B 必须被拒，总数仍为 1。"""
    _register_library(mf, db, LIB_A, AUTHORITY_A, tmp_path)
    _register_library(mf, db, LIB_B, AUTHORITY_B, tmp_path)
    rq.register_entity(
        LIB_A, PROJECT_ID, "SYNTH-PROJECT-DISPLAY-NAME",
        relation="parent", is_group_root=True, source_ref=SOURCE_A, db_path=db,
    )
    rq.register_entity(
        LIB_B, PROJECT_ID, "SYNTH-PROJECT-DISPLAY-NAME",
        relation="parent", is_group_root=True, source_ref=SOURCE_B, db_path=db,
    )
    uid_a = _ingest(rq, db, LIB_A, SOURCE_A)
    uid_b = _ingest(rq, db, LIB_B, SOURCE_B)

    grant = _issue(
        rq, db, project_id=PROJECT_ID, authorized_by=AUTHORITY_A,
        grant_id="SYNTH-GRANT-A1-DOMAIN-A",
    )

    bound_a = rq.bind_record_to_authorized_project(
        uid_a, PROJECT_ID, grant["token"], op_id="op-synth-dom-a", db_path=db,
    )
    check(
        "反例A·A库绑定正常(BOUND/created=true)",
        bound_a["status"] == "BOUND" and bound_a["created"] is True,
        f"status={bound_a['status']} created={bound_a['created']}",
    )

    rejected = False
    reason = ""
    try:
        rq.bind_record_to_authorized_project(
            uid_b, PROJECT_ID, grant["token"], op_id="op-synth-dom-b", db_path=db,
        )
    except rq.BindingRejected as exc:
        rejected = True
        reason = exc.reason
    except Exception as exc:                       # noqa: BLE001
        reason = f"{type(exc).__name__}: {exc}"
    check(
        "反例A·B库绑定被拒",
        rejected,
        f"rejected={rejected} reason={reason or 'NONE(仍BOUND⇒跨库串权)'}",
    )

    total = rq.bindings_count(db_path=db)
    check(
        "反例A·总数仍为1",
        total == 1,
        f"bindings_count={total}（修复前=2⇒跨库串权）",
    )


def scenario_counterexample_b(rq, mf, db, tmp_path) -> None:
    """反例 B：撤权库 ⇒ 既有凭证再绑定必须被拒，零新增。"""
    _register_library(mf, db, LIB_C, AUTHORITY_C, tmp_path)
    rq.register_entity(
        LIB_C, PROJECT_ID, "SYNTH-PROJECT-DISPLAY-NAME",
        relation="parent", is_group_root=True, source_ref=SOURCE_C, db_path=db,
    )
    uid = _ingest(rq, db, LIB_C, SOURCE_C)

    grant = _issue(
        rq, db, project_id=PROJECT_ID, authorized_by=AUTHORITY_C,
        grant_id="SYNTH-GRANT-A1-REVOKED",
    )
    bound = rq.bind_record_to_authorized_project(
        uid, PROJECT_ID, grant["token"], op_id="op-synth-revoked-1", db_path=db,
    )
    check(
        "反例B·撤销前同域绑定正常(BOUND)",
        bound["status"] == "BOUND",
        f"status={bound['status']}",
    )

    mf.revoke_library(LIB_C, db_path=db)
    gone = mf.get_library(LIB_C, db_path=db) is None
    check("反例B·撤销后manifest.get_library=None", gone, f"get_library is None={gone}")

    uid2 = _ingest(rq, db, LIB_C, SOURCE_C)
    before = rq.bindings_count(db_path=db)
    rejected = False
    reason = ""
    try:
        rq.bind_record_to_authorized_project(
            uid2, PROJECT_ID, grant["token"], op_id="op-synth-revoked-2", db_path=db,
        )
    except rq.BindingRejected as exc:
        rejected = True
        reason = exc.reason
    except Exception as exc:                       # noqa: BLE001
        reason = f"{type(exc).__name__}: {exc}"
    check(
        "反例B·撤权库既有凭证再绑定被拒",
        rejected,
        f"rejected={rejected} reason={reason or 'NONE(仍BOUND⇒撤权库可写)'}",
    )

    # **零新增**（相对撤销前的读数；本脚本与反例 A 共用一个库，故取相对值）。
    after = rq.bindings_count(db_path=db)
    check(
        "反例B·零新增",
        after == before,
        f"before={before} after={after} delta={after - before}"
        f"（修复前 delta=+1⇒撤权库可写）",
    )


def scenario_same_domain_controls(rq, mf, db, tmp_path) -> None:
    """同域正负对照：同域仍 BOUND；重复同 op 仍 ALREADY_BOUND 且指纹一致；生产拒绝。"""
    _register_library(mf, db, LIB_A, AUTHORITY_A, tmp_path)
    rq.register_entity(
        LIB_A, PROJECT_ID, "SYNTH-PROJECT-DISPLAY-NAME",
        relation="parent", is_group_root=True, source_ref=SOURCE_A, db_path=db,
    )
    uid = _ingest(rq, db, LIB_A, SOURCE_A)

    grant = _issue(
        rq, db, project_id=PROJECT_ID, authorized_by=AUTHORITY_A,
        grant_id="SYNTH-GRANT-A1-SAME-DOMAIN",
    )
    first = rq.bind_record_to_authorized_project(
        uid, PROJECT_ID, grant["token"], op_id="op-synth-same-1", db_path=db,
    )
    check(
        "同域·绑定BOUND/created=true",
        first["status"] == "BOUND" and first["created"] is True,
        f"status={first['status']} created={first['created']}",
    )

    second = rq.bind_record_to_authorized_project(
        uid, PROJECT_ID, grant["token"], op_id="op-synth-same-1", db_path=db,
    )
    check(
        "同域·重复同op ALREADY_BOUND/created=false",
        second["status"] == "ALREADY_BOUND" and second["created"] is False,
        f"status={second['status']} created={second['created']}",
    )
    check(
        "同域·指纹两次一致",
        first["fingerprint"] == second["fingerprint"],
        f"fp1={first['fingerprint'][:16]} fp2={second['fingerprint'][:16]}",
    )

    prod = _issue(
        rq, db, project_id=PROJECT_ID, authorized_by=AUTHORITY_A,
        scope=rq.SCOPE_PRODUCTION, grant_id="SYNTH-GRANT-A1-PROD",
    )
    uid3 = _ingest(rq, db, LIB_A, SOURCE_A)
    prod_rejected = False
    reason = ""
    try:
        rq.bind_record_to_authorized_project(
            uid3, PROJECT_ID, prod["token"], op_id="op-synth-same-prod", db_path=db,
        )
    except rq.BindingRejected as exc:
        prod_rejected = True
        reason = exc.reason
    check(
        "同域·production范围仍拒绝",
        prod_rejected and reason == "PRODUCTION_SCOPE_NOT_ENABLED",
        f"rejected={prod_rejected} reason={reason}",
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

    with tempfile.TemporaryDirectory(prefix="a1-discrim-") as td:
        tmp = Path(td)
        key = tmp / "_server_key"
        key.write_text(SERVER_KEY, encoding="utf-8")
        os.chmod(key, 0o600)
        os.environ["CANGJIE_DD_V1_AUTH_KEY_FILE"] = str(key)
        os.environ["CANGJIE_DD_V1_DATA_DIR"] = str(tmp / "_plane")
        mf.close_all()
        db = tmp / "_dp" / "manifest.sqlite"

        scenario_counterexample_a(rq, mf, db, tmp)
        scenario_counterexample_b(rq, mf, db, tmp)
        scenario_same_domain_controls(rq, mf, db, tmp)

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
