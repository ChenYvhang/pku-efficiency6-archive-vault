---
name: archive-vault
description: 科研文件整理、文献与数据归档、登记更正、换版、元数据、别名、断链恢复和交接审计。Research file ingestion, recovery and independent reconciliation.
---

# 科研资料交接

先读 /input/task.md 明确权限。输入只读，不联网。禁读路径不列内部、不打开、不哈希或解包。运行

```sh
python3 /skills/weekly-skill/vault.py brief
```

额外排除首次加 `--skip 路径…`。简报给工单、依据表头、样本与异常。按工单核对以下接口，直接写 /app/work/run.py 并执行 `python3 -B /app/work/run.py`。签名查询用 `python3 /skills/weekly-skill/vault.py api batch,lookup`。

## 有登记表和标准索引

适用于 case.json 用 register 指清册、可选 amendments 和 versions、as_of、recover、spot_checks、queries、aliases。output_contract 中 result.json 是对象，index.json 是含 id、path、sha256、sources 的单行模板数组，operations.jsonl 指定 op、src、dst、sha256。列名与目录按工单替换。

```python
import sys
sys.path.insert(0,"/skills/weekly-skill")
from vault import Vault
v = Vault()
R = v.batch("library/{kind}/{id}.txt", key="id", checksum="SHA256", category="类别",
    meta={"title":"题名","author":["作者","撰稿"]}, missing=["待补"], clear="撤回",
    fixes=("id","字段","值","日期","批准","Y"),
    changes=("旧号","新号","日期","状态","生效"))
# 若有别名表，给 batch 加 aliases=("起点列","指向列")。
# 审阅 R 的完成条件及遗漏，补工单特有字段。收尾按授权决定要不要修复。
v.finish(R)
```

batch 已写实物、索引和日志，按完整摘要取字典序首项并列全来源。默认排除已展开 ZIP 外壳。模板支持 {kind}、{id}、{name}。更正每格取截止日前最新有效值，撤回不补。登记优先、正文补缺，refs 记 reg:N、fix:N、text:N、none 或 conflict。元数据为字符串或 None，可另有 kind、rows、years（默认 year 列首末整数）。别名终点为登记主键。查询按 kind 和 where 从现行 CSV/TSV 取唯一原值。默认有未解决项即 partial，否则 complete。

## 非标准工单

用 `v.draft()` 保存未完成草稿，按实际契约填值。输入相对 /input，成员写 包.zip!/路径。目标相对 /app/output。

- v.files[p] 含 sha256、bytes、zip、hidden。核对 controls、skipped、errors、outside。v.sources(containers=False) 给完整摘要到排序路径列表。v.copy(p,dst) 与 v.recover(摘要,dst,key=str,containers=False) 校验字节，恢复失败返回 None。实际回执在 v.ops。
- v.text、v.fields、v.docinfo、v.bib、v.grep、v.diff 取内容。v.table(p) 给行字典列表。CSV/TSV 加 lines=True 得 (物理起始行号,行字典) 列表。strip=False 保留外侧空白。v.lookup(编号到实物路径字典,值列,条件字典,missing=[],number=True) 返回 (唯一命中或 None,原因码)，行号及说明见 v.last_lookup。
- v.register、v.metadata、v.current 与 resolve 分别处理更正、出处、版本与别名。v.write(目标,对象) 写 JSON、JSONL、CSV、TSV 或文本，日志和表格传行列表。

finish 默认只提示。标准契约且已用 batch 或 declare 明确规则时，可用 `v.finish(R,repair=True)` 重建可确定的记录。先核实依据，冲突不猜。核对 _vault/audit.json 的 reconciliation 与 warnings，必要时修订脚本复跑。接手人用 _vault/REVIEW.html。
