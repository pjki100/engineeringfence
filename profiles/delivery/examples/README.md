# O01–O10 交付输出清单示例

全部为合成数据，仅用于验证离线判定逻辑。

- `pass-acceptance`：十项齐全、证据存在、独立审核 approved、O10 已提交公开 PR（open，不假装已合并）。
- `fail-pending-pr`：仅本地 patch、未授权公开，O10 标 blocked；不是完成。
- `fail-missing-output`：漏 O10。
- `fail-o10-local-patch-as-pr`：把本地 patch 冒充已提 PR。
- `fail-o07-fabricated-score`：数据不足却填分数。
- `fail-o05-http-only`：用 HTTP 200 代替用户任务完成评估。
- `fail-self-review`：owner 自审。
- `not-applicable`：无交付索引。
