---
name: archive-vault
description: 科研资料交接、内容去重、归档、版本和证据核对。Offline file handover with verified copies.
---

先运行 `python3 -B /skills/weekly-skill/open_case.py --code` 读原题、紧凑工单和完整模块。清单已按列展开，脚本从 j.case 取全部行。只读输入，授权后取件。缺样本才一次查必要的表头。

```python
import sys
sys.path.insert(0,"/skills/weekly-skill")
from kit import Job,sha,cover,group,index
j=Job() # 先补全 j.skip
# j.rows(p)、j.json(p)、j.raw(p,成员)、j.put(目标,内容,want=摘要)
# group(行,键) 分组，index(行,键,排名函数) 取唯一最大行
j.finish(结果) # 禁附加文件时传 audit=False
```

在 /app/work/run.py 只写业务逻辑。先定版本再判授权，逐字段取证。用 cover 对账。执行 python3 -B /app/work/run.py，已自动回读核验。
