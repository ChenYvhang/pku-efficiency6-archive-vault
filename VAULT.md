---
name: archive-vault
description: 科研资料交接、内容去重、归档、版本和证据核对。Offline file handover with verified copies.
---

先读工单和权限。禁读项不遍历、不打开。只读输入。一次查看独立模块完整源码、自测及所有获准控制表的开头，包括 XML、JSONL。换成实际输入相对路径。

```sh
python3 -B /skills/weekly-skill/vault.py --source 表1 表2
```

在 /app/work/run.py 处理全量资料，按原契约交付。表头已明确时在脚本内按列核对，保留编号和证据。按内容归并，先选版本再判可用性，恢复与共享分开裁决。

```python
import sys
sys.path.insert(0,"/skills/weekly-skill")
from vault import Vault,sha,cover
v=Vault(skip=禁读路径列表)
# v.rows(p,enc="gb18030",lines=True) 返回物理行号和行字典，默认 UTF-8
# v.raw(p)、v.member(zip路径,成员) 取字节。v.copy、v.put 原样回读并返回摘要
v.finish(结果字典) # 自动核验全部写入并保存校验单和脚本
```

运行 `python3 -B /app/work/run.py`。用 cover(预期键,实际键) 与工单对应，检查缺项和重复。每批独立空目录。复杂跨批回退见 full/GUIDE.md。
