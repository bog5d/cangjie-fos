#!/usr/bin/env python3
"""CLEAR-07 · 证据脱敏器（把本机绝对路径换成占位符；原文留仓外）。

**不是**改写事实：只做**路径占位替换**（`/Users/<名字>/...` → `<home>/...`），
并在文件头写明替换规则与原文 SHA-256；原文原件留在仓外 artifacts 目录。

用法::

    python evidence/CLEAR-07/tools/redact_paths.py --in <raw.log> --out <redacted.log> \
        [--home /Users/xxx] [--repo <worktree>]
"""
from __future__ import annotations

import argparse
import hashlib
import re
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", required=True)
    ap.add_argument("--out", dest="dst", required=True)
    ap.add_argument("--home", default=str(Path.home()))
    ap.add_argument("--repo", default="")
    ap.add_argument("--note", default="")
    args = ap.parse_args()

    src = Path(args.src)
    raw = src.read_bytes()
    text = raw.decode("utf-8", errors="replace")
    home = args.home.rstrip("/")
    n_home = text.count(home)
    text = text.replace(home, "<home>")
    n_repo = 0
    if args.repo:
        repo = args.repo.rstrip("/")
        n_repo = text.count(repo)
        text = text.replace(repo, "<worktree>")
    text = re.sub(r"/private/var/folders/[^\s\"']+", "<tmpdir>", text)
    header = (
        "<!-- CLEAR-07 证据脱敏说明（仅路径占位替换，未改任何读数） -->\n"
        f"<!-- 原文 SHA-256: {hashlib.sha256(raw).hexdigest()} -->\n"
        f"<!-- 原文字节数: {len(raw)} ｜ 替换 家目录出现次数: {n_home} ｜ 替换 工作树出现次数: {n_repo} -->\n"
        f"<!-- {args.note or '原文留在仓外 artifacts 目录（路径见司仓私有回执）'} -->\n"
    )
    dst = Path(args.dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(header + text, "utf-8")
    print(f"[redact] {src} -> {dst} raw_sha256={hashlib.sha256(raw).hexdigest()} "
          f"home_hits={n_home} repo_hits={n_repo}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
