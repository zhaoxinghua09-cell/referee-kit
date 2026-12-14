# 怎么提交（外人三分钟版）

这份台子不要你信任何人的话。你只要跑一遍，把你的判决贴进来；红绿由 GitHub 上的 CI 判，不由我们判。

## 三步

1. **拿试卷**：`bundle.json` 里有 6 个案子、每条期望判决、以及被检包的 `pinned_package_sha256`。你自己去跑那 6 条，得到 `pass` / `reject`。
2. **写你的提交**：在 `submissions/` 下放一个 `你的名字.json`：

```json
{
  "submitter": "你的名字 <你的邮箱>",
  "relationship": "third-party",
  "bundle": "<抄 bundle.json 里的 bundle_sha256>",
  "verdicts": {
    "receipt-A.cose": "pass",
    "receipt-B.cose": "pass",
    "receipt-A-proof-byte.cose": "reject",
    "a4-statement-a-bad.cose": "reject",
    "a4-statement-a-no-sub.cose": "reject",
    "a4-statement-b-bad.detached-payload.bin": "reject"
  }
}
```

3. **开 PR**。CI 会跑 `python referee.py grade submissions/你的名字.json`：
   - 绿 = 你和试卷一致（不是说你支持我们，只说你跑出的判决和我们钉住的一致）
   - 红 = 有不一致，且会逐条打出是哪一条、期望什么、你给了什么

## 两条要说明的

- `relationship` 请如实写：你自己跑写 `third-party`，替我们跑写 `self`。我们不会把 `self` 当外人证据。
- 案子在册外的判决词会被标 `EXTRA`，不计分；缺案会判红并列出缺哪条。

自检（台子自己必须能判红）也在 CI 里跑：`python referee.py --selftest`，应得 `ok=7/7`。
