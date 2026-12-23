#!/usr/bin/env python3
"""CLEAR-07 · 证据泄漏门禁（推送前必过）。

检查 `evidence/CLEAR-07/**` 里是否出现：

1. **本机绝对路径**（家目录绝对路径、临时目录绝对路径、外接卷绝对路径）；
2. **凭据样式**（GitHub token / 模型 key / 云厂商 AK / PEM 私钥头 / 明文口令赋值）；
3. **敏感词**（由仓外词表 `--words` 传入；仓内脚本**不写死**真实机构名/客户名）。

退出码：0＝干净；1＝发现泄漏（逐条打印文件与行号）。

用法::

    python evidence/CLEAR-07/tools/check_evidence_leaks.py \
        --root evidence/CLEAR-07 --words <仓外词表.json>
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("ABS_PATH_USER", re.compile(r"/Users/[A-Za-z0-9._-]+")),
    ("ABS_PATH_PRIVATE", re.compile(r"/private/var/folders")),
    ("ABS_PATH_HOME", re.compile(r"/home/[A-Za-z0-9._-]+")),
    ("ABS_PATH_VOLUMES", re.compile(r"/Volumes/[A-Za-z0-9._-]+")),
    ("CRED_GH", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}")),
    ("CRED_SK", re.compile(r"\bsk-[A-Za-z0-9]{20,}")),
    ("CRED_AWS", re.compile(r"\bAKIA[0-9A-Z]{16}")),
    ("CRED_PEM", re.compile(r"BEGIN [A-Z ]*PRIVATE KEY")),
    ("CRED_URL", re.compile(r"(?i)(api[_-]?key|secret|password|token)\s*[:=]\s*['\"][A-Za-z0-9/+_-]{16,}['\"]")),
]

TEXT_SUFFIX = {".md", ".json", ".txt", ".log", ".py", ".xml", ".yaml", ".yml", ".tsv", ".csv", ".sh"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="evidence/CLEAR-07")
    ap.add_argument("--words", default="", help="仓外敏感词表 JSON（字符串数组）")
    ap.add_argument("--allow", default="", help="允许出现的路径前缀（逗号分隔，如 ./)")
    ap.add_argument("--exclude", default="tools",
                    help="不扫描的子目录（逗号分隔；默认排除 tools/：那里放的是**门禁脚本本身**，"
                         "其正则样例会自我命中，不属于证据内容）")
    args = ap.parse_args()

    root = Path(args.root).resolve()
    words: list[str] = []
    if args.words and Path(args.words).is_file():
        words = [str(w) for w in json.loads(Path(args.words).read_text("utf-8"))]

    allow = tuple(a for a in args.allow.split(",") if a)
    exclude = tuple(e for e in args.exclude.split(",") if e)
    findings: list[tuple[str, int, str, str]] = []
    n_files = 0
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in TEXT_SUFFIX:
            continue
        rel = p.relative_to(root)
        if exclude and rel.parts and rel.parts[0] in exclude:
            continue
        n_files += 1
        try:
            text = p.read_text("utf-8", errors="replace")
        except OSError:
            continue
        for i, line in enumerate(text.splitlines(), 1):
            for name, pat in PATTERNS:
                for m in pat.finditer(line):
                    frag = m.group(0)
                    if any(frag.startswith(a) for a in allow):
                        continue
                    findings.append((str(p.relative_to(root)), i, name, frag[:60]))
            for w in words:
                if w and w in line:
                    findings.append((str(p.relative_to(root)), i, "SENSITIVE_WORD", w))
    out = {
        "root": str(root),
        "files_scanned": n_files,
        "excluded_dirs": list(exclude),
        "wordlist_size": len(words),
        "findings": len(findings),
        "detail": [{"file": f, "line": ln, "kind": k, "fragment": frag} for f, ln, k, frag in findings[:200]],
        "status": "PASS" if not findings else "FAIL",
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if not findings else 1


if __name__ == "__main__":
    raise SystemExit(main())
