"""R67-A1-01 合成隔离扫描器（真实企业名/租户/凭据命中数 = 0，**带正向对照**）。

用法（在 FOS 仓根目录）：
    /opt/homebrew/bin/python3.11 a1-synthetic-isolation-scan.py <file> [<file> ...]

口径（与 A1-WP-A1-BINDING-EVIDENCE.md ⑥ 同款 deny-list，并扩展租户/凭据）：
- **命中数必须为 0**：被扫文件里不得出现真实企业名 / 真实租户标识 / 明文凭据。
- **正向对照必须 > 0**：扫描器本身必须被证明**有效**（能命中已知真实串），
  否则「命中数=0」只是扫描器坏了的假阴性。**没有正向对照的 0 读数不算证据。**
- 合成隔离另查：所有库/项目/来源标识必须以 ``SYNTH-`` 前缀开头。

退出码：0 = 全部通过；1 = 有命中或对照失败。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

# ── 真实企业名 deny-list（沿用 A1 既件口径，扩展租户与机构类）────────────
REAL_ENTITY_NAMES = [
    "民生证券", "新川基金", "真格基金", "泽天科技", "深圳市创新投资集团",
    "华为", "腾讯", "阿里巴巴", "比亚迪", "宁德时代", "隆基",
    "招商银行", "中国平安", "三一重工", "格力电器", "海康威视", "京东方",
    "药明康德", "小米", "蔚来", "理想汽车", "顺丰", "美的集团", "万科",
    "保利", "中信证券", "中金公司", "国泰君安", "招商证券", "平安银行",
    "工商银行", "建设银行", "农业银行", "中国银行", "交通银行", "邮储银行",
    "兴业银行", "民生银行", "浦发银行", "光大银行", "华夏银行", "中信银行",
    "广发证券", "海通证券", "华泰证券", "易方达", "南方基金", "嘉实基金",
    "富国基金", "银华基金", "示例科技", "样板贸易", "测试公司",
    # 扩展：机构 / 上市公司 / 常见真实名
    "阿里巴巴集团", "腾讯科技", "百度", "京东", "美团", "拼多多", "网易",
    "字节跳动", "蚂蚁集团", "招商局", "中远海运", "国泰航空", "南方航空",
    "中国石油", "中国石化", "国家电网", "中国移动", "中国电信", "中国联通",
    "申万宏源", "中信建投", "光大证券", "方正证券", "长江证券", "东方财富",
]
# 真实租户标识（tenant / 实例名 / 库名等）
REAL_TENANT_PATTERNS = [
    r"tenant[_-]?(?:prod|real|corp|acme)[_-]?[A-Za-z0-9]+",
    r"\b[\w.+-]+@[\w-]+\.(?:com|cn|net|org|io)\b",
]
# URL 单独处理：只排除 RFC 2606 **保留名**（example.com/.net/.org 及子域），
# 不能用「含 example 就放过」这种宽口径——那会让真实域名被漏掉（假阴性）。
RESERVED_HOSTS = {"example.com", "example.net", "example.org"}
URL_HOST = re.compile(r"https?://([A-Za-z0-9.-]+)(?::\d+)?(?:/[^\s'\"<>]*)?")
# 明文凭据 / 私钥 / token
CRED_PATTERNS = [
    r"sk-[A-Za-z0-9]{20,}",
    r"AKIA[0-9A-Z]{16}",
    r"ghp_[A-Za-z0-9]{30,}",
    r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
    r"\b(?:api[_-]?key|secret|password|passwd|token)\s*[=:]\s*['\"][^'\"\s]{8,}",
]
# 大小写不敏感只用于「凭据赋值」这一条（独立编译，避免全局 flag 位置错误）
CRED_ASSIGN = re.compile(
    r"\b(?:api[_-]?key|secret|password|passwd|token)\s*[=:]\s*['\"][^'\"\s]{8,}",
    re.IGNORECASE,
)

DENY = re.compile("|".join(re.escape(n) for n in REAL_ENTITY_NAMES))
TENANT = re.compile("|".join(REAL_TENANT_PATTERNS))
CRED = re.compile("|".join(CRED_PATTERNS))
# 合成隔离标识：本仓合成标识一律 `SYNTH-` 前缀 + **短横线**分隔；
# 拒绝码/状态码一律 **下划线**分隔（如 PROJECT_NOT_REGISTERED）。
# 用分隔符区分二者，避免把拒绝码误判成「非合成数据标识」。
STRING_LITERAL = re.compile(r"""(?:'([^'\n]*)'|"([^"\n]*)")""")
# 合成数据标识：含 ASCII 短横线、且形如 PREFIX-分段（分段可含下划线）
DATA_ID = re.compile(r"^[A-Z][A-Z0-9]*(?:-[A-Za-z0-9_]+)+$")

# ── 正向对照：扫描器**必须**能命中这些（证明扫描器没坏）──────────────────
POSITIVE_CONTROL = [
    ("真实企业名", "民生证券"),
    ("真实企业名", "宁德时代"),
    ("真实租户URL", "https://www.realcorp-demo.cn/api/v1"),
    ("真实租户邮箱", "zhangsan@realcompany.cn"),
    ("明文凭据", "sk-abcdefghijklmnopqrstuvwxyz1234"),
]
# 反向对照：RFC 2606 保留名**不得**被判成真实租户（否则扫描器过宽 ⇒ 假阴性）
NEGATIVE_CONTROL = [
    ("保留名URL(example.com)", "https://example.com/api"),
    ("保留名URL(example.org子域)", "https://api.example.org/v1"),
]


def _real_urls(text: str) -> list[str]:
    """真实租户 URL：非 RFC 2606 保留名的 http(s) 主机。"""
    hits = []
    for m in URL_HOST.finditer(text):
        host = m.group(1).lower().rstrip(".")
        if any(host == r or host.endswith("." + r) for r in RESERVED_HOSTS):
            continue
        hits.append(m.group(0))
    return sorted(set(hits))


def _non_synth_ids(text: str) -> list[str]:
    """非合成数据标识：字符串字面量里形如 ``PREFIX-SEG-…`` 但**不以 SYNTH- 开头**。

    拒绝码（``PROJECT_NOT_REGISTERED``）用下划线分隔 ⇒ 不匹配 ``DATA_ID``，
    因此不会被误判。扫描器自身文件**豁免**本项（它按定义装着 deny-list 字面量）。
    """
    out = set()
    for m in STRING_LITERAL.finditer(text):
        val = m.group(1) if m.group(1) is not None else (m.group(2) or "")
        if DATA_ID.match(val) and not val.startswith("SYNTH-"):
            out.add(val)
    return sorted(out)


def scan_text(text: str) -> dict[str, list[str]]:
    creds = sorted(set(CRED.findall(text))) + sorted(set(CRED_ASSIGN.findall(text)))
    return {
        "real_entity_name": sorted(set(DENY.findall(text))),
        "real_tenant": sorted(set(TENANT.findall(text))) + _real_urls(text),
        "plaintext_credential": sorted(set(creds)),
    }


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: a1-synthetic-isolation-scan.py <file> [...]", file=sys.stderr)
        return 2

    # ① 正向对照（扫描器有效性）——先跑，扫描器坏了就当场暴露
    print("=== 正向对照（扫描器有效性；每类都必须命中 >0）===")
    ctl_ok = True
    for kind, probe in POSITIVE_CONTROL:
        hit = scan_text(f"前置上下文 {probe} 后置上下文")
        n = sum(len(v) for v in hit.values())
        ok = n > 0
        ctl_ok &= ok
        print(f"  [{'PASS' if ok else 'FAIL'}] {kind} 探针={probe!r} 命中={n}")
    if not ctl_ok:
        print("!! 正向对照失败 ⇒ 扫描器无效，后续 0 命中读数一律不作证据")
        return 1
    print("  => 扫描器有效（每类均有命中）\n")

    # ①b 反向对照：扫描器**不得**过宽（保留名不算真实租户）
    print("=== 反向对照（扫描器不得过宽；保留名必须不命中）===")
    neg_ok = True
    for kind, probe in NEGATIVE_CONTROL:
        hit = scan_text(f"前置上下文 {probe} 后置上下文")
        n = sum(len(v) for v in hit.values())
        ok = n == 0
        neg_ok &= ok
        print(f"  [{'PASS' if ok else 'FAIL'}] {kind} 探针={probe!r} 命中={n}（应为 0）")
    if not neg_ok:
        print("!! 反向对照失败 ⇒ 扫描器过宽（真实名 0 命中同样不作证据）")
        return 1
    print("  => 扫描器未过宽\n")

    # ② 被扫文件
    print("=== 被扫文件（真实名/租户/凭据命中数必须全为 0）===")
    all_clean = True
    for p in argv:
        path = Path(p)
        if not path.is_file():
            print(f"  [FAIL] 文件不存在: {p}")
            all_clean = False
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        is_scanner_self = path.name == Path(__file__).name
        hit = scan_text(text)
        if is_scanner_self:
            # 扫描器自身按定义装着 deny-list / 探针字面量 ⇒ 这两类命中是**仪器**，
            # 不是泄漏。对扫描器自身改查「非合成数据标识」这一项。
            hit = {
                "real_entity_name": [],
                "real_tenant": [],
                "plaintext_credential": [],
            }
        total = sum(len(v) for v in hit.values())
        non_synth = _non_synth_ids(text)
        status = "PASS" if total == 0 and not non_synth else "FAIL"
        all_clean &= (status == "PASS")
        note = "（扫描器自身：真实名/凭据项按定义豁免，只查非合成标识）" if is_scanner_self else ""
        print(f"  [{status}] {p} {note}")
        print(f"        真实企业名={hit['real_entity_name']} "
              f"真实租户={hit['real_tenant']} 明文凭据={hit['plaintext_credential']}")
        if non_synth:
            print(f"        非合成标识（应为空）={non_synth}")
    print()
    print(f"# 结论：{'全部通过（命中数=0 且扫描器有正向对照）' if all_clean else '存在命中'}")
    return 0 if all_clean else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
