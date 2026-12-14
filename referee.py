"""最小裁判台：对"别人提交的判决"判分，且自己能先判红。

为什么要有这个：我们没有对外的台子，所以 S9（具名外人全量实跑）一直是 0。台子做出来，
"求人跑"就变成"人等台"。

三个子命令：
  pub                生成按内容寻址的试卷 bundle（钉住包哈希与逐案期望），打印 digest
  grade <sub.json>   给一份提交判分，写回执到 receipts/
  consistency <sub.json>  判“回执自己跟自己对不上”（声称成功但逐项检查全失败），退 5 = 矛盾
  --selftest         台子必须能判红：正确提交放行、翻一个判决挂、bundle digest 不对挂、案子不在册挂、
                     语义矛盾挂、一致的自称放行、没 checks 不硬判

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
    if s in ("pass", "accept", "accepted", "ok", "true", "succeeded", "success", "safe"):
        return "pass"
    if s in ("reject", "rejected", "fail", "failed", "denied", "false", "failure", "error"):
        return "reject"
    return "unknown"


def check_bundle(bundle):
    """试卷自洽性：期望值取值、案子数、哈希形态、以及 bundle_sha256 能否由内容重算出来。

    加这一步是因为外部 AI 评审指出：判分器只核对"提交与试卷一致"，不核对"试卷本身自洽"——
    把 2 通 4 拒改成 3 通 3 拒，原版判分器不会喊停。这里补上。
    """
    bad = []
    cases = bundle.get("cases")
    if not isinstance(cases, list) or not cases:
        bad.append("cases 缺失或为空")
        return bad
    if bundle.get("case_count") != len(cases):
        bad.append("case_count=%r 与 cases 条数 %d 不符" % (bundle.get("case_count"), len(cases)))
    for c in cases:
        if not isinstance(c, dict):
            bad.append("case 非对象：%r" % (c,))
            continue
        if c.get("expect") not in ("pass", "reject"):
            bad.append("%s 的 expect=%r 不在 {pass,reject}" % (c.get("file"), c.get("expect")))
        if not c.get("file"):
            bad.append("有条目缺 file")
    files = [c.get("file") for c in cases if isinstance(c, dict)]
    if len(files) != len(set(files)):
        bad.append("案子文件名重复")
    pkg = bundle.get("pinned_package_sha256") or ""
    if not (len(pkg) == 64 and all(ch in "0123456789abcdef" for ch in pkg.lower())):
        bad.append("pinned_package_sha256 不是 64 位十六进制")
    body = {k: v for k, v in bundle.items() if k != "bundle_sha256"}
    if bundle.get("bundle_sha256") != digest(body):
        bad.append("bundle_sha256 与内容重算不符（试卷被改过）")
    return bad


def grade(sub_path, verbose=True, outdir=None):
    sub = load(sub_path)
    bundle = load(BUNDLE)
    problems = check_bundle(bundle)
    if problems:
        print("REFEREE-BUNDLE-BROKEN 试卷不自洽：" + "; ".join(problems[:4]))
        return 7
    rel = str(sub.get("relationship", "unknown")).strip().lower()
    actor = os.environ.get("GITHUB_ACTOR", "").strip()
    if rel == "third-party" and not actor:
        print("REFEREE-REFUSED-UNATTRIBUTED 自称第三方但拿不到提交账号："
              "third-party 只能由 CI 带着 GITHUB_ACTOR 记，不能只靠一个字符串")
        return 8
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
        "github_actor": os.environ.get("GITHUB_ACTOR", "").strip() or None,
        "attribution": ("ci-account" if os.environ.get("GITHUB_ACTOR", "").strip() else "unattributed"),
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


def consistency(sub_path, verbose=True):
    """判“回执自己跟自己对不上”：判决词说成功，但逐项检查全失败。

    这一格是从对手 ZTIP 学来的：它会报 SUCCESS_CONTRADICTS_RESULTS，我们原来不会。
    只看提交里声明的 checks，不需要额外输入；没声明 checks 就判 NOT-APPLICABLE（不硬编结论）。
    退 0 = 无矛盾；退 5 = 语义自相矛盾；退 6 = 无可判字段。
    """
    sub = load(sub_path)
    checks = sub.get("checks")
    if not isinstance(checks, list) or not checks:
        if verbose:
            print("REFEREE-NOT-APPLICABLE 提交里没有 checks 列表，不判矛盾")
        return 6
    claimed = normalize(sub.get("status", sub.get("verdict", "")))
    failed = [c for c in checks if not bool(c.get("ok"))]
    passed = [c for c in checks if bool(c.get("ok"))]
    if claimed == "pass" and failed and not passed:
        if verbose:
            print("REFEREE-SEMANTIC-CONTRADICTION 声称 pass，但 %d 项检查全失败" % len(failed))
        return 5
    if claimed == "reject" and passed and not failed:
        if verbose:
            print("REFEREE-SEMANTIC-CONTRADICTION 声称 reject，但 %d 项检查全通过" % len(passed))
        return 5
    if verbose:
        print("REFEREE-CONSISTENT 声称 %s，检查 %d 通过 / %d 失败" % (claimed, len(passed), len(failed)))
    return 0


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

    # 5 语义自相矛盾：自称 pass，但逐项检查全 false（沿用 ZTIP 的 SUCCESS_CONTRADICTS_RESULTS 判据）
    contra = {"submitter": "probe", "relationship": "third-party",
              "status": "succeeded",
              "checks": [{"id": "c1", "ok": False}, {"id": "c2", "ok": False}]}
    p5 = tmp / "contradiction.json"
    p5.write_text(json.dumps(contra, ensure_ascii=False), encoding="utf-8")
    check("语义矛盾必须判红", lambda: consistency(p5, verbose=False), 5)

    # 6 同内容但自称与检查一致 → 必须放行（防误红）
    good = {"submitter": "probe", "relationship": "third-party",
            "status": "failed",
            "checks": [{"id": "c1", "ok": False}, {"id": "c2", "ok": False}]}
    p6 = tmp / "consistent.json"
    p6.write_text(json.dumps(good, ensure_ascii=False), encoding="utf-8")
    check("一致的自称必须放行", lambda: consistency(p6, verbose=False), 0)

    # 7 没声明 checks → 不硬编结论
    p7 = tmp / "nochecks.json"
    p7.write_text(json.dumps({"submitter": "probe"}, ensure_ascii=False), encoding="utf-8")
    check("没有 checks 不硬判", lambda: consistency(p7, verbose=False), 6)

    # 8 试卷被改（期望值非法 → 判分器必须拒跑，而不是照着错试卷判）
    broken = load(BUNDLE)
    broken["cases"][0]["expect"] = "maybe"
    p8 = tmp / "bundle_broken.json"
    p8.write_text(json.dumps(broken, ensure_ascii=False), encoding="utf-8")
    check("坏试卷必须拒跑", lambda: check_bundle(broken) != [], True)

    # 9 试卷被改数字（bundle_sha256 与内容不符）
    tampered = load(BUNDLE)
    tampered["case_count"] = 99
    check("改过数字的试卷必须被认出", lambda: any("case_count" in b for b in check_bundle(tampered)), True)

    # 10 自称第三方却没有账号 → 必须拒
    tp = {"submitter": "someone", "relationship": "third-party",
          "bundle": load(BUNDLE)["bundle_sha256"],
          "verdicts": {c["file"]: c["expect"] for c in load(BUNDLE)["cases"]}}
    p10 = tmp / "third_party_no_actor.json"
    p10.write_text(json.dumps(tp, ensure_ascii=False), encoding="utf-8")
    os.environ.pop("GITHUB_ACTOR", None)
    check("无账号的第三方声明必须拒", lambda: grade(p10, verbose=False, outdir=tmp), 8)

    # 11 带账号的第三方声明 → 放行，且回执里落账号
    os.environ["GITHUB_ACTOR"] = "outsider-test"
    check("带账号的第三方放行", lambda: grade(p10, verbose=False, outdir=tmp), 0)
    last = sorted((tmp).glob("*.json"))[-1]
    os.environ.pop("GITHUB_ACTOR", None)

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
    if cmd == "consistency":
        return consistency(sys.argv[2])
    if cmd == "self":
        p = make_self_submission()
        print("SELF-SUB %s" % p)
        return grade(p)
    print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
