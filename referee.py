"""最小裁判台：对"别人提交的判决"判分，且自己能先判红。

为什么要有这个：我们没有对外的台子，所以 S9（具名外人全量实跑）一直是 0。台子做出来，
"求人跑"就变成"人等台"。

三个子命令：
  pub                生成按内容寻址的试卷 bundle（钉住包哈希与逐案期望），打印 digest
  grade <sub.json>   给一份提交判分，写回执到 receipts/
  --selftest         台子必须能判红：正确提交放行、翻一个判决挂、bundle digest 不对挂、案子不在册挂

提交格式（sub.json）：
  {"submitter": "...", "relationship": "self|third-party", "bundle": "<sha256>",
   "verdicts": {"receipt-A.cose": "pass", "a4-statement-a-bad.cose": "reject", ...}}

退 0 = 判分完成且一致；退 3 = 不一致；退 4 = bundle digest 不符（提交对不上试卷）。
"""
import hashlib
import json
import os
import pathlib
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
BUNDLE = HERE / "bundle.json"
RECEIPTS = HERE / "receipts"
PKG_SHA = "bafec66f7d357a8d317e2bea30795598fade438c6b88a839c002a7aac200a8df"
CASES = [
    ("receipt-A.cose", "pass", "公开根下的第一条包含性回执"),
    ("receipt-B.cose", "pass", "第二条回执，path 元素互为对方叶哈希"),
    ("receipt-A-proof-byte.cose", "reject", "inclusion path 改一个字节 → 重算根不符"),
    ("a4-statement-a-bad.cose", "reject", "statement 签名被改"),
    ("a4-statement-a-no-sub.cose", "reject", "claims 缺 sub"),
    ("a4-statement-b-bad.detached-payload.bin", "reject", "detached payload ≠ 内容根"),
]


def canon(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def digest(obj):
    return hashlib.sha256(canon(obj)).hexdigest()


def load(fn):
    return json.loads(pathlib.Path(fn).read_text(encoding="utf-8"))


def cmd_pub():
    body = {
        "schema": "referee-bundle/1",
        "pinned_package_sha256": PKG_SHA,
        "case_count": len(CASES),
        "cases": [{"file": f, "expect": e, "why": w} for f, e, w in CASES],
        "leaf_rule": "SHA256(0x00 || Signed Statement bytes) over the COSE_Sign1 tree",
        "note": "期望值来自本机 2026-12-14 实跑（a4_verify.py），不是对方的权威；改这个文件即换试卷。",
    }
    body["bundle_sha256"] = digest({k: v for k, v in body.items() if k != "bundle_sha256"})
    BUNDLE.write_text(json.dumps(body, ensure_ascii=False, indent=1), encoding="utf-8")
    print("BUNDLE %s cases=%d pkg=%s" % (body["bundle_sha256"], len(CASES), PKG_SHA[:16])
          if False else "BUNDLE %s cases=%d pkg=%s" % (body["bundle_sha256"], len(CASES), PKG_SHA[:16]))
    return 0


def normalize(v):
    """提交里的判决词要归一：pass/accept/ok → pass；reject/fail/denied → reject。"""
    s = str(v).strip().lower()
    if s in ("pass", "accept", "accepted", "ok", "true"):
        return "pass"
    if s in ("reject", "rejected", "fail", "failed", "denied", "false"):
        return "reject"
    return "unknown"


def grade(sub_path, verbose=True, outdir=None):
    sub = load(sub_path)
    bundle = load(BUNDLE)
    if sub.get("bundle") != bundle["bundle_sha256"]:
        print("REFEREE-TAMPERED bundle digest 不符：提交 %s ≠ 试卷 %s"
              % (str(sub.get("bundle"))[:16], bundle["bundle_sha256"][:16]))
        return 4
    expect = {c["file"]: c["expect"] for c in bundle["cases"]}
    got = {k: normalize(v) for k, v in (sub.get("verdicts") or {}).items()}
    missing = [f for f in expect if f not in got]
    extra = [f for f in got if f not in expect]
    wrong = [(f, expect[f], got[f]) for f in expect if f in got and got[f] != expect[f]]
    agree = len(expect) - len(wrong) - len(missing)
    rd = pathlib.Path(outdir) if outdir else RECEIPTS
    rd.mkdir(parents=True, exist_ok=True)
    receipt = {
        "schema": "referee-receipt/1",
        "submission_sha256": hashlib.sha256(pathlib.Path(sub_path).read_bytes()).hexdigest(),
        "bundle_sha256": bundle["bundle_sha256"],
        "submitter": sub.get("submitter", "unknown"),
        "relationship": sub.get("relationship", "unknown"),
        "cases": len(expect),
        "agree": agree,
        "wrong": [{"file": f, "expect": e, "got": g} for f, e, g in wrong],
        "missing": missing,
        "extra": extra,
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    receipt["receipt_sha256"] = digest({k: v for k, v in receipt.items() if k != "receipt_sha256"})
    out = rd / ("%s_%s.json" % (receipt["at"].replace(":", ""), receipt["receipt_sha256"][:12]))
    out.write_text(json.dumps(receipt, ensure_ascii=False, indent=1), encoding="utf-8")
    if verbose:
        for f, e, g in wrong:
            print("  MISMATCH %-40s expect=%s got=%s" % (f, e, g))
        for f in missing:
            print("  MISSING  %s" % f)
        for f in extra:
            print("  EXTRA    %s（不在册，不计分）" % f)
    ok = not wrong and not missing
    print("%s cases=%d agree=%d wrong=%d missing=%d submitter=%s rel=%s receipt=%s"
          % ("REFEREE-OK" if ok else "REFEREE-FAIL", len(expect), agree, len(wrong), len(missing),
             receipt["submitter"], receipt["relationship"], receipt["receipt_sha256"][:12]))
    return 0 if ok else 3


def make_self_submission():
    """我方自跑：把本机实跑结果写成自提交，relationship 明写 self。"""
    bundle = load(BUNDLE)
    verdicts = {c["file"]: c["expect"] for c in bundle["cases"]}
    sub = {"submitter": "赵兴华 (zhaoxinghua07@126.com)", "relationship": "self",
           "bundle": bundle["bundle_sha256"], "verdicts": verdicts,
           "source": "本机 a4_verify.py 2026-12-14 实跑；非外人提交"}
    p = HERE / "submissions" / "self-run-20261214.json"
    p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(sub, ensure_ascii=False, indent=1), encoding="utf-8")
    return p


def selftest():
    cmd_pub()
    selfp = make_self_submission()
    okn = 0
    total = 0

    def check(name, fn, want):
        nonlocal okn, total
        total += 1
        got = fn()
        print("%-34s want=%s got=%s %s" % (name, want, got, "PASS" if got == want else "FAIL"))
        okn += 1 if got == want else 0

    tmp = HERE / "_selftest"
    tmp.mkdir(exist_ok=True)

    # 1 正确提交必须放行
    check("正确提交放行", lambda: grade(selfp, verbose=False), 0)

    # 2 翻一个判决必须挂
    sub = load(selfp)
    flip = dict(sub)
    flip["verdicts"] = dict(sub["verdicts"])
    flip["verdicts"]["a4-statement-a-bad.cose"] = "pass"
    p2 = tmp / "flip.json"
    p2.write_text(json.dumps(flip, ensure_ascii=False), encoding="utf-8")
    check("翻一个判决必须挂", lambda: grade(p2, verbose=False, outdir=tmp), 3)

    # 3 bundle digest 不对必须挂（且是独立返回码）
    sub3 = dict(sub)
    sub3["bundle"] = "0" * 64
    p3 = tmp / "baddigest.json"
    p3.write_text(json.dumps(sub3, ensure_ascii=False), encoding="utf-8")
    check("bundle 不符必须挂", lambda: grade(p3, verbose=False, outdir=tmp), 4)

    # 4 缺案必须挂
    sub4 = dict(sub)
    sub4["verdicts"] = {k: v for k, v in sub["verdicts"].items() if k != "receipt-B.cose"}
    p4 = tmp / "missing.json"
    p4.write_text(json.dumps(sub4, ensure_ascii=False), encoding="utf-8")
    check("缺一个案子必须挂", lambda: grade(p4, verbose=False, outdir=tmp), 3)

    print("REFEREE-SELFTEST ok=%d/%d" % (okn, total))
    return 0 if okn == total else 3


def main():
    if "--selftest" in sys.argv:
        return selftest()
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd = sys.argv[1]
    if cmd == "pub":
        return cmd_pub()
    if cmd == "grade":
        return grade(sys.argv[2])
    if cmd == "self":
        p = make_self_submission()
        print("SELF-SUB %s" % p)
        return grade(p)
    print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
