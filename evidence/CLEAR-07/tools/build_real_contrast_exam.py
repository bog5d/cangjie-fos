#!/usr/bin/env python3
"""CLEAR-07 · 真实历史标准答案 × 授权材料 · 自动组包对照考试（构建器）。

**定位**：本脚本**不新造组包系统**、不改评分口径、不改任何阈值。它只做三件事：

1. 把**历史人工交付包**摊平成一份「授权材料库」（副本落在仓库外的考试数据面）；
2. 从**同一份历史交付包**抽出「历史人工标准答案」（条目 → 文件，逐件 SHA256）；
3. 调用**既有产品能力**（``tools/dd_team_channel.py`` 的 ``run`` / ``answer`` / ``grade``）
   跑一次真实组包 ⇒ 出机器答卷 ⇒ 与历史标准答案隔离阅卷 ⇒ 出四项指标。

**脱敏**：本脚本与它落盘的产物**只出现代号**（``INST01`` / ``HIST-PKG-2026-03`` /
``CASE-D`` 等），不出现真实机构名、真实材料文件名、真实绝对路径。
真实路径由调用方用环境变量或参数传入（默认 ``~`` 展开）。

**用法**::

    python evidence/CLEAR-07/tools/build_real_contrast_exam.py --stage prepare
    python evidence/CLEAR-07/tools/build_real_contrast_exam.py --stage run
    python evidence/CLEAR-07/tools/build_real_contrast_exam.py --stage gold
    python evidence/CLEAR-07/tools/build_real_contrast_exam.py --stage grade
    python evidence/CLEAR-07/tools/build_real_contrast_exam.py --stage metrics
    python evidence/CLEAR-07/tools/build_real_contrast_exam.py --stage all
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[3]
SKIP_EXT = {".md", ".ds_store", ".json", ".txt"}


# ── 小工具 ────────────────────────────────────────────────────────────────────

def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def jdump(obj: Any, p: Path) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2), "utf-8")


def jload(p: Path) -> Any:
    return json.loads(p.read_text("utf-8"))


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


# ── 参数 ──────────────────────────────────────────────────────────────────────

def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="CLEAR-07 真实历史标准答案对照考试构建器")
    ap.add_argument("--stage", default="all",
                    choices=["prepare", "run", "entities", "gold", "grade", "metrics", "all"])
    ap.add_argument("--pkg", default=os.environ.get("CLEAR07_HIST_PKG", ""),
                    help="历史人工交付包目录（真实路径，不落盘到公开证据）")
    ap.add_argument("--plane", default=os.environ.get("CLEAR07_PLANE", ""),
                    help="考试数据面目录（仓库外）")
    ap.add_argument("--library", default=os.environ.get("CLEAR07_LIBRARY", "CASE-D-INST01"),
                    help="材料库标识（代号）")
    ap.add_argument("--institution", default=os.environ.get("CLEAR07_INSTITUTION", "INST01"),
                    help="机构代号")
    ap.add_argument("--by", default=os.environ.get("CLEAR07_AUTHORIZED_BY", "mac"),
                    help="材料授权人")
    ap.add_argument("--cap", type=int, default=20, help="每条义务候选上限")
    ap.add_argument("--parse-limit", type=int, default=0, help="本次最多抽取正文份数（0=不限）")
    ap.add_argument("--exam-id", default="CLEAR-07-REAL-CONTRAST-20261223")
    ap.add_argument("--force", action="store_true", help="prepare 阶段强制重铺材料")
    ap.add_argument("--entity-split", action="store_true",
                    help="按**文件名**里的主体关键词把材料分目录（不读历史交付包的条目分组）")
    ap.add_argument("--entity-map", default=os.environ.get("CLEAR07_ENTITY_MAP", ""),
                    help="主体关键词 → 目录代号 的 JSON（仓外文件；仓内脚本不含真实主体名）")
    ap.add_argument("--entity-registry", default=os.environ.get("CLEAR07_ENTITY_REGISTRY", ""),
                    help="权威主体名单 JSON（仓外文件；{entities:[{id,name,relation,aliases,source_ref}]}）")
    ap.add_argument("--out-name", default=os.environ.get("CLEAR07_OUT_NAME", "out"),
                    help="本次运行的输出子目录名（默认 out）")
    ap.add_argument("--python", default=os.environ.get("CLEAR07_PYTHON", ""),
                    help="跑产品 CLI 用的解释器（默认用当前解释器）")
    return ap.parse_args()


def py_exe(args: argparse.Namespace) -> str:
    """跑既有产品 CLI 用的解释器（须带齐后端依赖：langchain_core / markitdown …）。"""
    return str(args.python or sys.executable)


def _entity_from_filename(name: str, keyword_map: dict[str, str]) -> str:
    """**只看文件名**里的主体关键词 → 材料分目录（不使用历史交付包的条目分组）。

    规则（可复核、无 gold 参与）：文件名里出现哪个主体关键词就归哪个主体；
    一个都没出现的 ⇒ 归入「主体待确认」（真实世界常见：材料自身不带主体线索）。

    ★ 关键词表由**调用方**从仓外文件传入（``--entity-map``）⇒ 仓内脚本不含任何真实主体名。
    """
    for kw, ent in keyword_map.items():
        if kw in name:
            return ent
    return "ENT-UNKNOWN"
def plane_dir(args: argparse.Namespace) -> Path:
    if args.plane:
        return Path(args.plane).expanduser().resolve()
    return (Path.home() / ".cangjie-ddv1-exams" / "CLEAR-07" / "real-contrast-20261223").resolve()


# ── 阶段 1：铺材料 + 出考卷 + 抽历史标准答案 ─────────────────────────────────

def scan_hist_pkg(pkg: Path) -> list[dict[str, Any]]:
    """历史交付包 → 条目清单（模块/条目号/条目名/文件列表）。"""
    items: list[dict[str, Any]] = []
    for module in sorted([d for d in pkg.iterdir() if d.is_dir()]):
        for it in sorted([d for d in module.iterdir() if d.is_dir()]):
            stem = it.name
            no, _, name = stem.partition("_")
            no = no.strip()
            name = (name or stem).strip()
            files = []
            for f in sorted(it.rglob("*")):
                if not f.is_file():
                    continue
                if f.suffix.lower() in SKIP_EXT or f.name.startswith("."):
                    continue
                files.append(f)
            items.append({"module": module.name, "item_no": no, "item_text": name,
                          "dir": it, "files": files})
    return items


def prepare(args: argparse.Namespace, plane: Path) -> dict[str, Any]:
    pkg = Path(args.pkg).expanduser().resolve()
    if not pkg.is_dir():
        raise SystemExit(f"历史交付包不存在：{pkg}")
    mats = plane / "materials"
    items = scan_hist_pkg(pkg)
    # 条目号去重（同号多目录 ⇒ 加后缀，保证 obligation_key 唯一）
    seen: dict[str, int] = {}
    for it in items:
        no = it["item_no"]
        if no in seen:
            seen[no] += 1
            it["item_no"] = f"{no}-{seen[no]}"
        else:
            seen[no] = 0
    if args.force and mats.exists():
        shutil.rmtree(mats)
    mats.mkdir(parents=True, exist_ok=True)

    used: dict[str, int] = {}
    gold_items: list[dict[str, Any]] = []
    n_copied = 0
    entity_dirs: dict[str, int] = {}
    keyword_map: dict[str, str] = {}
    if args.entity_map:
        keyword_map = {str(k): str(v) for k, v in (jload(Path(args.entity_map).expanduser()) or {}).items()}
    for it in items:
        files_out = []
        for f in it["files"]:
            flat = f.name
            if flat in used:
                used[flat] += 1
                flat = f"{f.stem}__{used[flat]}{f.suffix}"
            else:
                used[flat] = 0
            sub = ""
            if args.entity_split:
                sub = _entity_from_filename(f.name, keyword_map)
                entity_dirs[sub] = entity_dirs.get(sub, 0) + 1
                dest = mats / sub / flat
                dest.parent.mkdir(parents=True, exist_ok=True)
            else:
                dest = mats / flat
            if not dest.exists():
                shutil.copy2(f, dest)
                n_copied += 1
            files_out.append({
                "flat_name": flat,
                "sha256": sha256_file(dest),
                "size": dest.stat().st_size,
                "hist_relpath": f.relative_to(pkg).as_posix(),
            })
        gold_items.append({
            "module": it["module"], "item_no": it["item_no"], "item_text": it["item_text"],
            "files": files_out,
        })

    checklist = plane / "checklist.tsv"
    checklist.write_text(
        "".join(f"{g['item_no']}\t{g['item_text']}\n" for g in gold_items), "utf-8")

    hist_pkg_sha = sha256_file(pkg / "文件包说明.md") if (pkg / "文件包说明.md").is_file() else ""
    src = {
        "schema": "clear07_hist_gold_source.v1",
        "generated_at": now_iso(),
        "exam_id": args.exam_id,
        "library": args.library,
        "institution": args.institution,
        "hist_pkg_readme_sha256": hist_pkg_sha,
        "items": gold_items,
    }
    jdump(src, plane / "gold_source.json")
    manifest = {
        "stage": "prepare",
        "at": now_iso(),
        "materials_dir": str(mats),
        "materials_count": len(list(mats.iterdir())),
        "files_copied_this_run": n_copied,
        "checklist": str(checklist),
        "checklist_sha256": sha256_file(checklist),
        "items_total": len(gold_items),
        "items_with_files": sum(1 for g in gold_items if g["files"]),
        "gold_files_total": sum(len(g["files"]) for g in gold_items),
        "entity_split": bool(args.entity_split),
        "entity_dir_counts": entity_dirs,
    }
    jdump(manifest, plane / "prepare_manifest.json")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return manifest


# ── 阶段 2：跑真实组包（既有产品能力） ───────────────────────────────────────

def run_exam(args: argparse.Namespace, plane: Path) -> dict[str, Any]:
    env = os.environ.copy()
    env["CANGJIE_DD_V1_DATA_DIR"] = str(plane / "data")
    cmd = [py_exe(args), str(REPO / "tools" / "dd_team_channel.py"), "run",
           "--library", args.library,
           "--root", str(plane / "materials"),
           "--checklist", str(plane / "checklist.tsv"),
           "--institution", args.institution,
           "--name", args.library,
           "--by", args.by,
           "--cap", str(args.cap),
           "--allow-real-material",
           "--out", str(plane / args.out_name)]
    if args.parse_limit:
        cmd += ["--parse-limit", str(args.parse_limit)]
    logs = plane / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with open(logs / f"run-{args.out_name}.log", "w", encoding="utf-8") as fh:
        fh.write(f"# command: {' '.join(cmd)}\n# started_at: {now_iso()}\n")
        fh.flush()
        proc = subprocess.run(cmd, cwd=str(REPO), env=env, stdout=fh,
                              stderr=subprocess.STDOUT, text=True)
    dt = time.time() - t0
    res = {"stage": "run", "rc": proc.returncode, "elapsed_sec": round(dt, 3),
           "log": str(logs / f"run-{args.out_name}.log"), "at": now_iso()}
    jdump(res, plane / f"run_manifest-{args.out_name}.json")
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if proc.returncode != 0:
        print("★ 组包运行非零退出 ⇒ 后续阶段无意义（不继续出分）", file=sys.stderr)
    return res


# ── 阶段 2b：登记权威主体名单（用产品函数，不手写 SQL） ───────────────────────

def register_entities(args: argparse.Namespace, plane: Path) -> dict[str, Any]:
    """把**权威主体名单**登记进材料库（走产品函数 ``rq.register_entity``）。

    ★ 名单文件在**仓外**（``--entity-registry``）⇒ 仓内脚本不含真实主体名。
    ★ 不读取历史交付包的**条目分组** ⇒ 不构成“用标准答案帮机器”。
    """
    os.environ["CANGJIE_DD_V1_DATA_DIR"] = str(plane / "data")
    sys.path.insert(0, str(REPO / "backend" / "src"))
    from cangjie_fos.services import dd_v1_entity_service as es  # noqa: E402
    from cangjie_fos.services import dd_v1_requirement_service as rq  # noqa: E402

    reg = jload(Path(args.entity_registry).expanduser())
    ents = reg.get("entities") if isinstance(reg, dict) else reg
    out = []
    for e in ents or []:
        eid = str(e.get("id") or "")
        name = str(e.get("name") or "")
        rq.register_entity(args.library, eid, name, relation=str(e.get("relation") or "other"),
                           source_ref=str(e.get("source_ref") or ""))
        aliases = e.get("aliases") or []
        for al in aliases:
            try:
                es.register_entity_alias(args.library, eid, str(al),
                                         source_ref=str(e.get("source_ref") or ""),
                                         alias_kind="LEGAL")
            except Exception as exc:  # noqa: BLE001
                out.append({"entity": eid, "alias": str(al), "error": f"{type(exc).__name__}: {exc}"})
        out.append({"entity": eid, "name_registered": name, "aliases": len(aliases)})
    res = {"stage": "entities", "registered": out, "at": now_iso()}
    jdump(res, plane / "entities_manifest.json")
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return res


# ── 阶段 3：出历史标准答案包（Gold Manifest） ─────────────────────────────────

def build_gold(args: argparse.Namespace, plane: Path) -> dict[str, Any]:
    os.environ["CANGJIE_DD_V1_DATA_DIR"] = str(plane / "data")
    sys.path.insert(0, str(REPO / "backend" / "src"))
    from cangjie_fos.services import dd_v1_requirement_service as rq  # noqa: E402

    contract = rq.export_obligation_contract(args.library)
    obl_rows = contract.get("obligations") or []
    src = jload(plane / "gold_source.json")
    by_item: dict[str, dict[str, Any]] = {g["item_no"]: g for g in src["items"]}

    items: list[dict[str, Any]] = []
    unbound: list[str] = []
    for o in obl_rows:
        item_no = str(o.get("item_no") or "")
        g = by_item.get(item_no)
        if g is None:
            unbound.append(str(o.get("obligation_id") or ""))
            continue
        files = g["files"]
        items.append({
            "obligation_id": str(o.get("obligation_id") or ""),
            "obligation_key": str(o.get("obligation_key") or ""),
            "item_no": item_no,
            "expected_verdict": "MATCH" if files else "MISSING",
            "expected_files": [
                {"relative_path": f["hist_relpath"], "sha256": f["sha256"],
                 "flat_name": f["flat_name"]} for f in files
            ],
            "confirmed_by": "历史人工交付包 HIST-PKG-2026-03（2026-03-11 交付给投融资团队）",
            "confirmed_at": "2026-03-11T23:34:55+08:00",
            "note": ("历史交付包按条目分组 ⇒ 条目→文件为该包的真实分组关系；"
                     "本机现行材料库与该包同源（本次逐件按 SHA256 内容寻址核验）"),
        })
    manifest = {
        "schema_version": "dd_v1_gold_manifest.v1",
        "gold_pack_id": "HIST-PKG-2026-03",
        "exam_id": args.exam_id,
        "generated_at": now_iso(),
        "checklist": {"sha256": sha256_file(plane / "checklist.tsv"), "source": "HIST-PKG-2026-03 条目清单"},
        "library": {"library_id": args.library},
        "items": items,
    }
    out = plane / "gold" / "gold_manifest.json"
    jdump(manifest, out)
    res = {"stage": "gold", "manifest": str(out), "gold_items": len(items),
           "unbound_obligations": len(unbound),
           "gold_files": sum(len(i["expected_files"]) for i in items),
           "sha256": sha256_file(out), "at": now_iso()}
    jdump(res, plane / "gold_manifest_meta.json")
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return res


# ── 阶段 4：出机器答卷 + 隔离阅卷 ─────────────────────────────────────────────

def _latest(directory: Path, pattern: str) -> Path | None:
    cands = sorted(directory.glob(pattern), key=lambda p: p.stat().st_mtime)
    return cands[-1] if cands else None


def grade_exam(args: argparse.Namespace, plane: Path) -> dict[str, Any]:
    env = os.environ.copy()
    env["CANGJIE_DD_V1_DATA_DIR"] = str(plane / "data")
    exam_dir = plane / "exam"
    exam_dir.mkdir(parents=True, exist_ok=True)
    logs = plane / "logs"

    out_dir = plane / args.out_name
    bridge = _latest(out_dir, "尽调结果-*.json")
    if bridge is None:
        raise SystemExit("找不到 尽调结果-*.json ⇒ 先跑 run 阶段")
    t0 = time.time()
    with open(logs / "answer.log", "w", encoding="utf-8") as fh:
        fh.write(f"# answer --bridge-json {bridge}\n")
        fh.flush()
        p = subprocess.run([py_exe(args), str(REPO / "tools" / "dd_team_channel.py"),
                            "answer", "--bridge-json", str(bridge),
                            "--exam-id", args.exam_id, "--run-mode", "RULE_ONLY",
                            "--out", str(exam_dir)],
                           cwd=str(REPO), env=env, stdout=fh, stderr=subprocess.STDOUT, text=True)
    sheet = _latest(exam_dir, "答卷-*.json") or _latest(exam_dir, "*答卷*.json")
    if p.returncode != 0 or sheet is None:
        raise SystemExit(f"answer 阶段失败 rc={p.returncode} sheet={sheet}")
    t1 = time.time()
    with open(logs / "grade.log", "w", encoding="utf-8") as fh:
        fh.write(f"# grade --answer {sheet} --gold {plane/'gold'/'gold_manifest.json'}\n")
        fh.flush()
        p2 = subprocess.run([py_exe(args), str(REPO / "tools" / "dd_team_channel.py"),
                             "grade", "--answer", str(sheet),
                             "--gold", str(plane / "gold" / "gold_manifest.json"),
                             "--library", args.library,
                             "--out", str(exam_dir)],
                            cwd=str(REPO), env=env, stdout=fh, stderr=subprocess.STDOUT, text=True)
    t2 = time.time()
    card = _latest(exam_dir, "成绩单-*.json")
    res = {"stage": "grade", "answer_rc": p.returncode, "grade_rc": p2.returncode,
           "answer_sec": round(t1 - t0, 3), "grade_sec": round(t2 - t1, 3),
           "answer_sheet": str(sheet), "scorecard": str(card) if card else "",
           "at": now_iso()}
    jdump(res, plane / "grade_manifest.json")
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return res


# ── 阶段 5：四项指标 + 人工干预证据 ──────────────────────────────────────────

def _db_rows(plane: Path, sql: str) -> list[tuple]:
    db = plane / "data" / "manifest.sqlite"
    if not db.is_file():
        return []
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


def metrics(args: argparse.Namespace, plane: Path) -> dict[str, Any]:
    card_p = _latest(plane / "exam", "成绩单-*.json")
    if card_p is None:
        raise SystemExit("找不到 成绩单-*.json ⇒ 先跑 grade 阶段")
    card = jload(card_p)
    gs = card.get("gold_scorable") or {}
    sc = card.get("scores") or {}
    rows = card.get("per_obligation") or card.get("obligation_rows") or []
    # 逐题明细的键名在不同版本可能不同 ⇒ 兜底再找一次
    if not rows:
        for k, v in card.items():
            if isinstance(v, list) and v and isinstance(v[0], dict) and "outcome" in v[0]:
                rows = v
                break

    # 逐条耗时：来自真实运行留下的匹配时间戳（库内 created_at）
    per_obl_sec: dict[str, float] = {}
    for oid, tmin, tmax in _db_rows(
            plane,
            "select obligation_id, min(created_at), max(created_at) from dd_v1_matches "
            "group by obligation_id"):
        try:
            per_obl_sec[str(oid)] = round(float(tmax) - float(tmin), 3)
        except (TypeError, ValueError):
            continue

    # 人工干预分类（来自桥接产物的逐条诊断）
    bridge_p = _latest(plane / args.out_name, "尽调结果-*.json")
    intervention: list[dict[str, Any]] = []
    if bridge_p is not None:
        raw = jload(bridge_p)
        br = raw.get("semantic_bridge") or {}
        for o in br.get("obligations") or []:
            reasons: list[str] = []
            if not o.get("subject_verified"):
                reasons.append("主体未核实(subject_verified=false)")
            basis = str(o.get("entity_basis") or "")
            if basis in ("CARD_INFERRED", "UNKNOWN", ""):
                reasons.append(f"主体依据={basis or 'EMPTY'}(非权威登记)")
            if str(o.get("doc_type") or "") in ("", "unknown"):
                reasons.append("材料类型未定(doc_type=unknown)")
            if o.get("no_candidate_reason"):
                reasons.append(f"无候选:{o.get('no_candidate_reason')}")
            st = str(o.get("evidence_status") or "")
            if st and st not in ("ok", "OK", "matched"):
                reasons.append(f"证据状态={st}")
            if reasons:
                intervention.append({
                    "obligation_id": str(o.get("obligation_id") or ""),
                    "item_no": str(o.get("item_no") or ""),
                    "reasons": reasons,
                })

    hit = sum(len(r.get("hit") or []) for r in rows)
    missed = sum(len(r.get("missed") or []) for r in rows)
    extra = sum(len(r.get("extra") or []) for r in rows)
    exp_total = sum(len(r.get("expected_files") or []) for r in rows)
    sel_total = sum(len(r.get("selected_files") or []) for r in rows)
    outcome_counts: dict[str, int] = {}
    for r in rows:
        outcome_counts[str(r.get("outcome"))] = outcome_counts.get(str(r.get("outcome")), 0) + 1

    m = {
        "stage": "metrics",
        "exam_id": args.exam_id,
        "at": now_iso(),
        "scorecard_path": str(card_p),
        "scorecard_sha256": sha256_file(card_p),
        "status": card.get("status"),
        "safety_gate": card.get("safety_gate"),
        "four_metrics": {
            "accuracy_item_level": {
                "scorable_obligations": gs.get("scorable_obligations"),
                "correct": gs.get("correct"), "wrong": gs.get("wrong"),
                "score_ratio": gs.get("score_ratio"),
                "note": "逐条义务口径：正确=选中集合与历史标准答案完全一致",
            },
            "miss_selection": {
                "missed_files": missed,
                "missed_rate": round(missed / exp_total, 6) if exp_total else None,
                "note": "漏选＝历史标准答案里的文件，本机没选进该条目",
            },
            "wrong_selection": {
                "extra_files": extra,
                "wrong_rate": round(extra / sel_total, 6) if sel_total else None,
                "note": "错选＝本机选进该条目、但历史标准答案里没有的文件",
            },
            "elapsed": {
                "per_obligation_sec": per_obl_sec,
                "run_manifest": jload(plane / f"run_manifest-{args.out_name}.json")
                if (plane / f"run_manifest-{args.out_name}.json").is_file() else {},
                "grade_manifest": jload(plane / "grade_manifest.json") if (plane / "grade_manifest.json").is_file() else {},
            },
        },
        "file_level": {
            "expected_files": exp_total, "selected_files": sel_total,
            "hit": hit, "missed": missed, "extra": extra,
            "material_recall": sc.get("material_recall"),
            "selection_precision": sc.get("selection_precision"),
            "total_score": sc.get("total_score"),
        },
        "outcome_counts": outcome_counts,
        "human_intervention": {
            "obligations_total": len(rows),
            "obligations_needing_human": len(intervention),
            "ratio": round(len(intervention) / len(rows), 4) if rows else None,
            "detail": intervention,
        },
        "counts": card.get("counts"),
        "exam_coverage": card.get("exam_coverage"),
    }
    jdump(m, plane / "metrics.json")
    print(json.dumps({k: v for k, v in m.items() if k != "human_intervention"},
                     ensure_ascii=False, indent=2)[:4000])
    return m


# ── main ──────────────────────────────────────────────────────────────────────

def main() -> int:
    args = parse_args()
    # ★ 产品依赖（langchain_core / markitdown …）只在后端环境里 ⇒
    #   指定了 --python 就**用那个解释器重跑本脚本**（保证所有阶段同一环境）。
    if args.python and str(args.python) != sys.executable:
        os.execv(str(args.python), [str(args.python), str(Path(__file__).resolve()), *sys.argv[1:]])
    plane = plane_dir(args)
    plane.mkdir(parents=True, exist_ok=True)
    stages = ["prepare", "run", "gold", "grade", "metrics"] if args.stage == "all" else [args.stage]
    for st in stages:
        if st == "prepare":
            prepare(args, plane)
        elif st == "run":
            r = run_exam(args, plane)
            if r["rc"] != 0:
                return 3
        elif st == "entities":
            register_entities(args, plane)
        elif st == "gold":
            build_gold(args, plane)
        elif st == "grade":
            grade_exam(args, plane)
        elif st == "metrics":
            metrics(args, plane)
    return 0


if __name__ == "__main__":
    sys.exit(main())
