---
name: archive-vault
description: 科研资料交接、文献和数据归档、登记更正、版本追踪、别名、按摘要恢复、查询与核验。Research file library, provenance and recovery.
---

# 科研资料交接

先读 /input/task.md、case.json 和权限依据。输入只读，不联网。盘点会打开文件，须先确定禁读路径。按需查签名、返回值和例子

```sh
python3 -B /skills/weekly-skill/full/vault.py api asof,cover,copy_control,restore,pack
```

一般工单在 /app/work/run.py 写适配。仅当清册按完整摘要认件、交付 result.json 与 index.json 标准模板时另见 BATCH.md。

```python
import sys
sys.path.insert(0,"/skills/weekly-skill/full")
from vault import Vault, resolve, place, verify
# 先定义输入相对路径列表 blocked、admin。管理依据单独盘点。
v=Vault(skip=blocked,control=admin)
r=v.draft()
# 按题意逐件落库、填原契约、独立复核后再收尾
v.finish(r)
assert verify(v.out,v.src)["ok"]
```

- 核对 v.files、controls、skipped、outside、errors。v.sources(containers=False) 按 SHA-256 列全来源。ZIP 成员路径为 包.zip!/成员。v.table(p,strip=False) 保留 CSV 字段空白及引号内换行。lines=True 得物理起始行，记录序号用 enumerate(rows,1)。另有 v.text、blob、fields、docinfo、diff。
- 先判截点，再选版本，最后判可用性。v.asof(rows,key,生效列,t,recorded=到达列,known=k) 按键选当时可知的有效行。end 为不含的失效日，rank 替代排序。撤回若覆盖旧值，须参与排序。先按内容确认身份，再追别名和换版，分别保留原件与现行件。字段逐格取证，冲突、撤回、缺值和零值分开处理。查 v.bind、metadata、decide、current。
- v.copy(src,dst) 归档，v.copy_control 复制要求留存的管理表。v.restore(库内输出路径,dst,完整摘要) 从库中恢复。v.recover 从获准输入找回。v.ops 记操作。v.write 写清单。v.pack 可传 inline={包内名:文本或字节}，只加入包内。
- 从原始工单另列应有编号、问题号、恢复项与许可文件。用 v.cover(预期编号,实际行,"id") 查漏项、额外项和重复数。执行 `python3 -B /app/work/run.py` 后回读结果和 _vault/audit.json，说明未完成项。
