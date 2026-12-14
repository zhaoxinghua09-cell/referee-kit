# 最小裁判台（referee-kit）

公开地址：https://github.com/zhaoxinghua09-cell/referee-kit （2026-12-14 匿名复核 6/6 均 200）

目的：让别人不必信我们的话，也能对我们的试卷判分；同时让"外人复跑"从求人变成人等。

## 试卷是什么

`bundle.json` 钉住三样东西：
- 被检包的包哈希 `pinned_package_sha256`（Konrad `-13` 测试向量包）
- 六个案子的期望判决（2 通 4 拒）
- 计算口径（`leaf_rule`）

整个 bundle 的 `bundle_sha256` 由内容算出：改一个字，试卷就换号，旧的提交立即对不上（台子会判 `REFEREE-TAMPERED`）。

## 怎么提交（外人步骤）

1. 自己跑被测包的六个案子，得到每条判决 `pass` / `reject`。
2. 写一份 `sub.json`：

```json
{"submitter": "你的名字 / 邮箱", "relationship": "third-party",
 "bundle": "<bundle.json 里的 bundle_sha256>",
 "verdicts": {"receipt-A.cose": "pass", "receipt-B.cose": "pass",
              "receipt-A-proof-byte.cose": "reject", "a4-statement-a-bad.cose": "reject",
              "a4-statement-a-no-sub.cose": "reject", "a4-statement-b-bad.detached-payload.bin": "reject"}}
```

3. `py -3 referee.py grade sub.json`
4. 台子写一张回执到 `receipts/`，含提交哈希、试卷哈希、逐案一致性、`receipt_sha256`。

`relationship` 必须如实填：填 `third-party` 才算外人复跑；`self` 不进 S9。

## 台子会不会只会给绿灯

`py -3 referee.py --selftest` 跑四案：正确提交→放行（rc 0）、翻一个判决→挂（rc 3）、把 bundle 改成别的哈希→挂（rc 4）、缺一个案子→挂（rc 3）。四案全过才叫"见过红"。

## 现状（截至 2026-12-14）

- 试卷 `bundle_sha256`：见 `bundle.json`
- 提交：**1 份，relationship=self**；外人 **0 份**
- 因此：本台子已能接收外人提交，但**还没有任何外人提交过**。任何"外人已复跑"的说法都不成立。

## 期望值的地位

六案期望值来自我们 2026-12-14 的实跑（`a4_verify.py`），不是对方的权威。若认为期望错，按 `bundle_sha256` 指出来——这正是把试卷内容寻址发布的意义。

## 第四个子命令：`consistency`（2026-12-14 加）

从对手 ZTIP 学来的一格：它会报 `SUCCESS_CONTRADICTS_RESULTS`，我们原来只会判“判决词对不对”。现在台子也会判“回执自己跟自己对不上”。

    py -3 referee.py consistency sub.json

- 退 0 = 无矛盾（声称与逐项检查一致）
- 退 5 = 语义自相矛盾（声称 `pass`/`succeeded`，但声明的 checks 全失败；或反向）
- 退 6 = 提交里没声明 `checks`，不硬判（不把“没数据”当结论）

自检 7/7（原来 4 项，加 3 项：矛盾判红、一致放行、没 checks 不硬判）。这里也要说清：这一格只判“自己跟自己对不上”，不判证据是否为真。

