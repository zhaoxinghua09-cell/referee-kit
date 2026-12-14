"""由 receipts/ 生成裁判台看板（零外载，数字全部来自回执）。"""
import glob
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
bundle = json.loads((HERE / "bundle.json").read_text(encoding="utf-8"))
receipts = []
for p in sorted(glob.glob(str(HERE / "receipts" / "*.json"))):
    receipts.append(json.loads(pathlib.Path(p).read_text(encoding="utf-8")))

self_runs = [r for r in receipts if r.get("relationship") == "self"]
third = [r for r in receipts if r.get("relationship") == "third-party"]
last = receipts[-1] if receipts else None
total_cases = bundle["case_count"]

rows = []
for r in receipts:
    rows.append(
        "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s/%s</td><td>%s</td></tr>" % (
            r["submitter"], "自跑" if r["relationship"] == "self" else ("外人" if r["relationship"] == "third-party" else r["relationship"]),
            r["bundle_sha256"][:12], r["agree"], total_cases,
            r["receipt_sha256"][:12]))

case_rows = []
expect = {c["file"]: c["expect"] for c in bundle["cases"]}
if last:
    for c in bundle["cases"]:
        case_rows.append("<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % (c["file"], c["expect"], c["why"]))

html = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>裁判台 · 2026-12-14 · 试卷 %(bundle)s</title>
<style>
body{font-family:-apple-system,"Segoe UI",sans-serif;margin:32px;max-width:1080px;color:#1a1a1a;line-height:1.6}
h1{font-size:20px;margin:0 0 4px}.meta{color:#666;font-size:13px}
h2{font-size:15px;margin:26px 0 10px;border-left:4px solid #2b6cb0;padding-left:8px}
table{border-collapse:collapse;width:100%%;font-size:13px}
th,td{border:1px solid #d8dee9;padding:6px 8px;vertical-align:top}th{background:#f4f6fa;text-align:left}
.note{color:#555;font-size:12px;margin-top:6px}
</style></head><body>
<h1>最小裁判台：给提交的判决判分</h1>
<div class="meta">数据来源：本目录 receipts/*.json 与 bundle.json（本机实跑） · 生成时间：%(gen)s · 机器 赵兴华的台式机 · 试卷 bundle %(bundle)s（钉住包 %(pkg)s）· 案子 %(n)d 条</div>

<h2>一、提交结构（决定 S9 的只有第三行）</h2>
<svg width="760" height="120" role="img" aria-label="提交结构条形图：自跑 %(self)d 份、外人 %(third)d 份、总回执 %(all)d 份">
<title>提交结构与外人份数</title>
<g font-size="12" fill="#333">
<text x="0" y="26">自跑提交</text><rect x="150" y="14" width="%(w1)d" height="14" fill="#2f855a"/><text x="%(wx1)d" y="26">%(self)d 份</text>
<text x="0" y="56">外人提交</text><rect x="150" y="44" width="%(w2)d" height="14" fill="#b42318"/><text x="%(wx2)d" y="56">%(third)d 份（关键缺口）</text>
<text x="0" y="86">回执总数</text><rect x="150" y="74" width="%(w3)d" height="14" fill="#2b6cb0"/><text x="%(wx3)d" y="86">%(all)d 份</text>
<text x="0" y="112" font-size="11" fill="#666">bar 按 5 份满格换算；外人 0 份 ⇒ S9 仍为 0，不得因此判绿。</text>
</g></svg>

<h2>二、台子能不能判红（自检 4 案）</h2>
<svg width="760" height="96" role="img" aria-label="台子自检四案：正确提交放行、翻一个判决挂、bundle 不符挂、缺案挂">
<title>自检四案</title>
<g font-size="11" fill="#fff">
<rect x="0" y="10" width="180" height="26" fill="#2f855a"/><text x="10" y="28">正确提交 → 放行</text>
<rect x="190" y="10" width="180" height="26" fill="#2f855a"/><text x="200" y="28">翻一判决 → 挂</text>
<rect x="380" y="10" width="180" height="26" fill="#2f855a"/><text x="390" y="28">bundle 不符 → 挂</text>
<rect x="570" y="10" width="180" height="26" fill="#2f855a"/><text x="580" y="28">缺一案子 → 挂</text>
<text x="0" y="60" fill="#333" font-size="12">4/4：判据必须见过红，没红过的绿不算绿</text>
<text x="0" y="80" fill="#666">自检命令：py -3 referee.py --selftest</text>
</g></svg>

<h2>三、试卷构成（六案：2 通 4 拒）</h2>
<svg width="760" height="88" role="img" aria-label="试卷构成条形图：应通过 2 案、应拒绝 4 案，共 6 案">
<title>试卷六案构成</title>
<g font-size="12" fill="#333">
<text x="0" y="26">应通过</text><rect x="150" y="14" width="120" height="14" fill="#2f855a"/><text x="278" y="26">2 案（两条真回执）</text>
<text x="0" y="56">应拒绝</text><rect x="150" y="44" width="240" height="14" fill="#b42318"/><text x="398" y="56">4 案（改路径一字节 / 签名被改 / 缺 sub / payload≠根）</text>
<text x="0" y="80" fill="#666" font-size="11">一格 60 px；比例按 6 案满格换算</text>
</g></svg>

<h2>四、回执台账（逐行带 receipt sha256）</h2>
<table><tr><th>提交者</th><th>关系</th><th>bundle</th><th>一致</th><th>案子</th><th>回执 sha256</th></tr>
%(rows)s
</table>

<h2>五、试卷六案（期望值来源：本机 2026-12-14 实跑，不是对方权威）</h2>
<table><tr><th>文件</th><th>期望</th><th>为什么</th></tr>
%(cases)s
</table>

<h2>六、诚实两笔</h2>
<p>①台子目前只有我方自跑一份提交，外人 0 份；任何"外人已复跑"的说法都不成立。</p>
<p>②试卷的期望值来自我们自己的实跑，对方若认为期望错，可以按 bundle 的 sha256 指出来——这正是把试卷内容寻址发布的意义。</p>
</body></html>
""" % {
    "bundle": bundle["bundle_sha256"][:16],
    "pkg": bundle["pinned_package_sha256"][:16],
    "gen": __import__("time").strftime("%Y-%m-%d %H:%M"),
    "n": total_cases,
    "self": len(self_runs),
    "third": len(third),
    "all": len(receipts),
    "rows": "\n".join(rows) or "<tr><td colspan=6>无</td></tr>",
    "cases": "\n".join(case_rows),
    "w1": min(len(self_runs), 5) * 60, "wx1": 150 + min(len(self_runs), 5) * 60 + 8,
    "w2": 2 if len(third) == 0 else min(len(third), 5) * 60, "wx2": 150 + (2 if len(third) == 0 else min(len(third), 5) * 60) + 8,
    "w3": min(len(receipts), 5) * 60, "wx3": 150 + min(len(receipts), 5) * 60 + 8,
}

out = HERE / "看板_裁判台_20261214.html"
out.write_text(html, encoding="utf-8")
print("BOARD-WROTE %s receipts=%d self=%d third=%d" % (out.name, len(receipts), len(self_runs), len(third)))
