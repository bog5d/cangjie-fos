#!/usr/bin/env python3
"""A1 ·「记录 → 已授权项目绑定」机器可读证据跑者（合成隔离）。

用途：把本轮接线的每一条判据跑成**机器可读读数**（退出码 + 断言 + 库表读数），
并把「只读回读」的真实输出打印出来，供他人原样复跑核对。

性质：纯观察 + 合成数据。不碰真实企业名/项目名/会议内容/真实租户；
不连生产库（SQLite 落在临时目录）；不改任何生产配置。

用法：
    python3 a1-binding-evidence-runner.py            # 打印全部读数，退出码 0 = 全过

退出码：
    0 = 全部判据通过；1 = 有判据未通过（读数里会写明哪条失败）。
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

REPO = Path("/Users/mac/cangjie-fos-wt-a1")
SRC = REPO / "backend" / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from cangjie_fos.services import dd_v1_manifest_service as mf  # noqa: E402
from cangjie_fos.services import dd_v1_requirement_service as rq  # noqa: E402

# ── 合成标识（全部 SYNTH-*；禁真实企业名/项目名/会议内容）─────────────────
LIB = "SYNTH-LIB-A1-0001"
SOURCE_REF = "SYNTH-AUTH-REGISTRY-0001"
OTHER_SOURCE_REF = "SYNTH-AUTH-REGISTRY-0002"
PROJECT = "SYNTH-PROJECT-ROOT-0001"
SUBSIDIARY = "SYNTH-SUBSIDIARY-0001"
RECORD_TEXT = "SYNTH-CHECKLIST-ITEM-TEXT"
AUTHORITY = "SYNTH-AUTHORITY-SERVER"
SERVER_KEY = "SYNTH-server-signing-key-evidence-runner-0123456789"

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str) -> None:
    RESULTS.append((name, bool(ok), detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")


def _count_rows(db: Path, table: str) -> int:
    conn = sqlite3.connect(str(db))
    try:
        return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        conn.close()


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="synth-a1-binding-"))
    db = work / "manifest.sqlite"
    key_file = work / "server_signing.key"
    key_file.write_text(SERVER_KEY, encoding="utf-8")
    os.chmod(key_file, 0o600)
    os.environ["CANGJIE_DD_V1_AUTH_KEY_FILE"] = str(key_file)
    os.environ["CANGJIE_DD_V1_DATA_DIR"] = str(work / "_plane")
    mf.close_all()

    print(f"# work_dir={work}")
    print(f"# db={db}")
    print(f"# interpreter={sys.executable} ({sys.version.split()[0]})")

    # ── 前置：权威主体登记（权威登记责任方）+ 合成记录 ─────────────────────
    rq.register_entity(
        LIB, PROJECT, "SYNTH-PROJECT-DISPLAY-NAME", relation="parent",
        is_group_root=True, source_ref=SOURCE_REF, db_path=db,
    )
    rq.register_entity(
        LIB, SUBSIDIARY, "SYNTH-SUBSIDIARY-DISPLAY-NAME", relation="subsidiary",
        source_ref=SOURCE_REF, db_path=db,
    )
    rq.ingest_checklist(
        LIB,
        [{"item_no": "SYNTH-ITEM-0001", "raw_text": RECORD_TEXT,
          "source_ref": SOURCE_REF}],
        institution="SYNTH-INSTITUTION-0001", db_path=db,
    )
    item_uid = rq.list_obligations(LIB, db_path=db)[0]["item_uid"]
    print(f"# item_uid={item_uid}")

    # ── ① source_ref 硬门复用 ───────────────────────────────────────────
    try:
        rq.register_entity(LIB, "SYNTH-NO-REF", "SYNTH-X", source_ref="", db_path=db)
        check("① register_entity 空 source_ref 被拒", False, "没有抛异常")
    except ValueError as exc:
        check("① register_entity 空 source_ref 被拒", True,
              f"ValueError: {exc}")

    rq.ingest_checklist(
        LIB,
        [{"item_no": "SYNTH-ITEM-0002", "raw_text": RECORD_TEXT, "source_ref": ""}],
        institution="SYNTH-INSTITUTION-0001", db_path=db,
    )
    no_ref_uid = [
        o["item_uid"] for o in rq.list_obligations(LIB, db_path=db)
        if o["item_uid"] != item_uid
    ][0]
    grant = rq.issue_authorization_grant(PROJECT, AUTHORITY, grant_id="SYNTH-GRANT-0001")
    try:
        rq.bind_record_to_authorized_project(
            no_ref_uid, PROJECT, grant["token"], op_id="op-synth-noref", db_path=db)
        check("① 绑定路径空 source_ref 被拒", False, "没有抛异常")
    except ValueError as exc:
        check("① 绑定路径空 source_ref 被拒", True,
              f"ValueError: {exc}（与登记同一硬门）")
    check("① 绑定表在拒绝后仍为 0 行", rq.bindings_count(db_path=db) == 0,
          f"dd_v1_project_bindings COUNT={rq.bindings_count(db_path=db)}")

    # ── ② 权威绑定：手写归属 / 自动假设项目被拒 ──────────────────────────
    # 注：授权凭证必须覆盖被请求的项目，否则先命中
    # AUTHORIZATION_PROJECT_MISMATCH（先失败优先）；这里发一张同项目的凭证，
    # 让「项目不在权威登记里」这条判据真正被命中。
    unregistered_grant = rq.issue_authorization_grant(
        "SYNTH-PROJECT-NOT-REGISTERED", AUTHORITY)
    try:
        rq.bind_record_to_authorized_project(
            item_uid, "SYNTH-PROJECT-NOT-REGISTERED", unregistered_grant["token"],
            op_id="op-synth-unregistered", db_path=db)
        check("② 未登记项目被拒", False, "没有抛异常")
    except rq.BindingRejected as exc:
        check("② 未登记项目被拒", exc.reason == "PROJECT_NOT_REGISTERED",
              f"{exc.status}/{exc.reason}: {exc.message}")

    sub_grant = rq.issue_authorization_grant(SUBSIDIARY, AUTHORITY)
    try:
        rq.bind_record_to_authorized_project(
            item_uid, SUBSIDIARY, sub_grant["token"], op_id="op-synth-nonroot", db_path=db)
        check("② 非权威项目根被拒", False, "没有抛异常")
    except rq.BindingRejected as exc:
        check("② 非权威项目根被拒", exc.reason == "PROJECT_NOT_AUTHORITATIVE",
              f"{exc.status}/{exc.reason}: {exc.message}")

    # ── ④ 服务端签发 ─────────────────────────────────────────────────────
    try:
        rq.bind_record_to_authorized_project(
            item_uid, PROJECT, grant["token"], op_id="op-synth-selfsigned",
            authorized_by="SYNTH-CALLER-SELF-FILLED", db_path=db)
        check("④ 调用方自填 authorized_by 被拒", False, "没有抛异常")
    except rq.BindingRejected as exc:
        check("④ 调用方自填 authorized_by 被拒",
              exc.reason == "CALLER_SUPPLIED_AUTHORIZED_BY",
              f"{exc.status}/{exc.reason}: {exc.message}")

    prod_grant = rq.issue_authorization_grant(PROJECT, AUTHORITY,
                                               scope=rq.SCOPE_PRODUCTION)
    try:
        rq.bind_record_to_authorized_project(
            item_uid, PROJECT, prod_grant["token"], op_id="op-synth-prod", db_path=db)
        check("④ 生产范围凭证被拒（正式入口未开放）", False, "没有抛异常")
    except rq.BindingRejected as exc:
        check("④ 生产范围凭证被拒（正式入口未开放）",
              exc.reason == "PRODUCTION_SCOPE_NOT_ENABLED",
              f"{exc.status}/{exc.reason}: {exc.message}")
    check("④ FORMAL_ENTRY_ENABLED 读数", rq.FORMAL_ENTRY_ENABLED is False,
          f"FORMAL_ENTRY_ENABLED={rq.FORMAL_ENTRY_ENABLED}")

    # ── ③ 幂等 + ⑤ 只读回读 ─────────────────────────────────────────────
    before = rq.bindings_count(db_path=db)
    first = rq.bind_record_to_authorized_project(
        item_uid, PROJECT, grant["token"], op_id="op-synth-main", db_path=db)
    mid = rq.bindings_count(db_path=db)
    second = rq.bind_record_to_authorized_project(
        item_uid, PROJECT, grant["token"], op_id="op-synth-main", db_path=db)
    after = rq.bindings_count(db_path=db)
    check("③ 同一 op_id 重复提交 0 新增", (before, mid, after) == (0, 1, 1),
          f"COUNT 前/中/后 = {before}/{mid}/{after}；created={first['created']}"
          f"/{second['created']}；status={first['status']}→{second['status']}")
    check("③ 库表直读行数", _count_rows(db, "dd_v1_project_bindings") == 1,
          f"SELECT COUNT(*) FROM dd_v1_project_bindings = {_count_rows(db, 'dd_v1_project_bindings')}")

    print("\n=== ⑤ 只读回读（rq.get_binding / get_binding_by_record / list_bindings）===")
    readback = rq.get_binding("op-synth-main", db_path=db)
    print(json.dumps(readback, ensure_ascii=False, indent=2, sort_keys=True))
    by_record = rq.get_binding_by_record(item_uid, db_path=db)
    print(f"get_binding_by_record → project_id={by_record['project_id']} "
          f"source_ref={by_record['source_ref']} "
          f"authorization_grant_id={by_record['authorization_grant_id']} "
          f"fingerprint={by_record['fingerprint']}")
    print(f"list_bindings(LIB) 行数 = {len(rq.list_bindings(LIB, db_path=db))}")
    check("⑤ 回读三件套一致",
          readback["project_id"] == by_record["project_id"] == PROJECT
          and readback["source_ref"] == SOURCE_REF
          and readback["fingerprint"] == by_record["fingerprint"],
          f"project_id={readback['project_id']} / source_ref={readback['source_ref']} "
          f"/ grant_id={readback['authorization_grant_id']} "
          f"/ fingerprint={readback['fingerprint']}")
    check("⑤ 校验指纹自校验通过", rq.verify_binding_fingerprint(readback) is True,
          f"verify_binding_fingerprint({readback['fingerprint'][:16]}…) = True")

    # ── ⑥ 合成隔离自检 ───────────────────────────────────────────────────
    names = [LIB, SOURCE_REF, OTHER_SOURCE_REF, PROJECT, SUBSIDIARY,
             RECORD_TEXT, AUTHORITY, SERVER_KEY]
    non_synth = [n for n in names if not n.startswith("SYNTH-")]
    check("⑥ 全部标识为合成前缀", not non_synth, f"非合成标识={non_synth}")

    # ── ⑦ 不新建第二台账：权威字段只从既有台账读出 ────────────────────────
    conn = sqlite3.connect(str(db))
    tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
    conn.close()
    check("⑦ 权威台账仍是既有三张表",
          {"dd_v1_entities", "dd_v1_checklist_items",
           "dd_v1_project_bindings"}.issubset(set(tables)),
          f"库内表 = {tables}")

    print("\n=== 判据汇总 ===")
    failed = [n for n, ok, _ in RESULTS if not ok]
    for name, ok, detail in RESULTS:
        print(f"{'PASS' if ok else 'FAIL'}\t{name}\t{detail}")
    print(f"\nSUMMARY passed={len(RESULTS) - len(failed)} failed={len(failed)}")
    if failed:
        print("FAILED_CASES=" + ";".join(failed))
        return 1
    shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
