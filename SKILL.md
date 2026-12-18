---
name: archive-vault
description: 科研资料交接、内容去重、归档、版本和证据核对。Offline file handover with verified copies.
---

先用 `python3 -B /skills/weekly-skill/open_case.py --code` 一次读取工单原文、清册结构与独立模块源码。只读输入，先按权限排除禁读项。格式已知直接写脚本，确有缺列时一次取全必要表头。

在 /app/work/run.py 实现工单规则。

```python
import sys
sys.path.insert(0,"/skills/weekly-skill")
from kit import Job,sha,cover,group,index
j=Job() # j.case 为完整工单，先补全 j.skip
# j.rows(表路径)、j.json(p)、j.raw(p,可选成员)
# group(行,列名或函数) 分组。index(行,键,排序函数) 取唯一最大行
# j.put(路径,字节或对象) 回读并返回摘要
j.finish(结果字典) # 不许附加文件或 _vault/ 另有用途时传 audit=False
```

用 cover(预期键,实交键) 对账。运行 python3 -B /app/work/run.py。文件已自动核验，汇报关键统计和异常。
