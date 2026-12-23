#!/usr/bin/env python3
"""CLEAR-07 · 继承矩阵取证脚本（资产 → 被谁继承 → 等价性证据 → 处置）。

对每个远端资产（PR head）逐文件比对：
  · 该 PR head 里的文件内容指纹（git blob sha），
  · 本席候选分支（``feat/CLEAR-07``）里同一路径的文件内容指纹，
⇒ 给出 **IDENTICAL / DIFFERENT / MISSING** 的逐件等价性证据（不靠文件名、不靠人工判断）。

用法::

    python evidence/CLEAR-07/tools/inheritance_matrix.py --candidate feat/CLEAR-07 \
        --out evidence/CLEAR-07/inheritance_data.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]

ASSETS = [
    # (资产, PR 号, head 引用, base 引用, 该 PR 声称的基线)
    ("PR#80", 80, "origin/spec/71-ddv1-real-engine-integration-20261021", "d9bd8e89c1a3"),
    ("PR#81", 81, "origin/feat/71-player2-p0-fix-20261023", "3781311c4b11"),
    ("PR#82", 82, "origin/fix/71-ci-ocr-toolchain-20261023", "d9bd8e89c1a3"),
    ("PR#83", 83, "origin/fix/71-g5-mixed-type-packaging-20261023", "d1ebe3392fb2"),
    ("PR#86", 86, "origin/feat/71-ddv1-exam-v1-20261028", "abc462747e99"),
    ("PR#87", 87, "origin/feat/dd-v1-auto-test-harness-20261030", "3781311c4b11"),
    ("PR#88", 88, "origin/feat/dd-v1-gate-participation-20261030", "934ec95c2624"),
    ("PR#89", 89, "origin/feat/dd-v1-g8-participation-gate-20261102", "3781311c4b11"),
    ("PR#90", 90, "origin/feat/dd-v1-claims-guard-20261102", "cf4a7fd1dcfc"),
    ("PR#92", 92, "origin/fix/dd-v1-ci-ocr-system-deps-20261113", "3781311c4b11"),
]


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(REPO), *args], check=True,
                          capture_output=True, text=True).stdout


def git_bytes(*args: str) -> bytes:
    return subprocess.run(["git", "-C", str(REPO), *args], check=True,
                          capture_output=True).stdout


def tree_map(ref: str) -> dict[str, str]:
    out = git("ls-tree", "-r", "--format=%(objectname) %(path)", ref)
    m: dict[str, str] = {}
    for line in out.splitlines():
        if not line.strip():
            continue
        sha, _, path = line.partition(" ")
        m[path] = sha
    return m


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidate", default="feat/CLEAR-07")
    ap.add_argument("--baseline", default="f6c57e514ac1d117c8ff2559156c747a4a1ff1cb")
    ap.add_argument("--out", default="evidence/CLEAR-07/inheritance_data.json")
    args = ap.parse_args()

    cand = tree_map(args.candidate)
    base = tree_map(args.baseline)
    cand_sha = git("rev-parse", args.candidate).strip()
    base_sha = git("rev-parse", args.baseline).strip()

    assets_out = []
    for name, pr, head_ref, base_ref in ASSETS:
        head_sha = git("rev-parse", head_ref).strip()
        head = tree_map(head_ref)
        changed = git("diff", "--name-status", base_ref, head_ref).splitlines()
        files = []
        for line in changed:
            parts = line.split("\t")
            status = parts[0]
            path = parts[-1]
            if status.startswith("R"):
                continue
            pr_blob = head.get(path, "")
            cand_blob = cand.get(path, "")
            if not pr_blob:
                state = "ABSENT_IN_ASSET"
            elif not cand_blob:
                state = "MISSING_IN_CANDIDATE"
            elif pr_blob == cand_blob:
                state = "IDENTICAL"
            else:
                state = "DIFFERENT"
            files.append({"path": path, "status": status, "asset_blob": pr_blob[:12],
                          "candidate_blob": cand_blob[:12], "state": state})
        counts: dict[str, int] = {}
        for f in files:
            counts[f["state"]] = counts.get(f["state"], 0) + 1
        # 候选分支相对基线新增的文件里，有多少来自该资产
        added_by_candidate = {p for p in cand if p not in base}
        covered = sum(1 for f in files if f["state"] == "IDENTICAL")
        assets_out.append({
            "asset": name, "pr": pr,
            "asset_head_sha": head_sha, "asset_base_sha": base_ref,
            "asset_changed_files": len(files),
            "candidate_same_blob": covered,
            "identical_rate": round(covered / len(files), 4) if files else None,
            "state_counts": counts,
            "candidate_added_files_total": len(added_by_candidate),
            "candidate_added_identical_to_asset": sum(
                1 for f in files if f["state"] == "IDENTICAL" and f["path"] in added_by_candidate),
            "files": files,
        })

    # 候选分支自身的两个集成提交：逐提交 diff 指纹 + 增删行数
    commits = []
    for c in git("rev-list", "--first-parent", "--reverse", f"{base_sha}..{cand_sha}").split():
        stat = git("diff", "--numstat", f"{c}^1", c)
        adds = dels = 0
        files_touched = 0
        for line in stat.splitlines():
            p = line.split("\t")
            if len(p) == 3 and p[0].isdigit() and p[1].isdigit():
                adds += int(p[0]); dels += int(p[1]); files_touched += 1
        # ★ 候选侧两个提交都是 **merge commit**（`git show` 对 merge 默认不输出 diff）
        #   ⇒ 必须用 `git diff <merge>^1 <merge>` 才能拿到真实集成 diff。
        diff_bytes = git_bytes("diff", "--binary", f"{c}^1", c)
        numstat = git("diff", "--numstat", f"{c}^1", c)
        commits.append({
            "sha": c,
            "subject": git("log", "-1", "--format=%s", c).strip(),
            "files": files_touched, "additions": adds, "deletions": dels,
            "diff_sha256": hashlib.sha256(diff_bytes).hexdigest(),
            "diff_bytes": len(diff_bytes),
            "reproduce": f"git -C <repo> diff --binary {c}^1 {c} | sha256sum",
            "numstat_sha256": hashlib.sha256(numstat.encode("utf-8")).hexdigest(),
            "numstat": numstat,
        })

    out = {
        "schema": "clear07_inheritance_data.v1",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "candidate_ref": args.candidate,
        "candidate_sha": cand_sha,
        "baseline_sha": base_sha,
        "candidate_added_files": len([p for p in cand if p not in base]),
        "integration_commits": commits,
        "assets": assets_out,
    }
    p = REPO / args.out
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=2), "utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "assets"}, ensure_ascii=False, indent=2))
    for a in assets_out:
        print(f"{a['asset']}: changed={a['asset_changed_files']} identical={a['candidate_same_blob']} "
              f"rate={a['identical_rate']} counts={a['state_counts']} "
              f"cand_added_identical={a['candidate_added_identical_to_asset']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
