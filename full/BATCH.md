# 标准表格工单

case.json 用 register 指向清册，可带 amendments、versions、aliases、as_of、queries、recover、spot_checks。output_contract 按文件名给出 result.json 字段、index.json 条目（至少 id/path/sha256/sources）、可选 operations.jsonl 条目（op/src/dst/sha256，可加 bytes）。也接受 required_outputs 与 result_fields、index_entry_fields、operation_fields 分列。

若工单符合以下规则，在 /app/work/plan.json 写映射，换成实际列名和模板。只填规则。没有相应表就删去对应行。

```json
{
  "layout":"library/{kind}/{id}.txt",
  "key":"编号","checksum":"摘要","category":"类别",
  "meta":{"title":"题名","author":["撰写人","作者"]},
  "missing":["待补"],"clear":"撤回","header_only":true,
  "fixes":["id","字段","值","日期","批准","Y"],
  "changes":["旧号","新号","日期","状态","生效"],
  "aliases":["名称","指向"]
}
```

- 完整 SHA-256 匹配，列全来源，复制与恢复取字典序首项，忽略展开的 ZIP 外壳。模板支持 {id}、{kind}、{name}。
- fixes、changes 末两项是状态列及采纳值。截止日内每格取最新更正，撤回不补。登记优先，缺失才取标签。header_only 为 true 仅查文首 # 行并保留值中标点，全文查找用 false。refs 用 reg:N、fix:N、text:N、none 或 conflict。版本追到终点，别名追到登记编号。
- 自动计算 rows 和首末 years（extent 默认 year）。现行表按 kind、where 查 value_column，排除 missing 后唯一才答，保留物理行号。指定 via 只查该编号或别名的现行件，revision 为 original 时查原件。默认数字，文本用 "number":false。

```sh
python3 -B /skills/weekly-skill/full/vault.py run plan.json
```

可加 --dry-run 预检。正式运行核对 published、status、issues。失败先查列名和工单，保留旧结果，每批独立目录。_vault/REVIEW.html 可离线复核。
