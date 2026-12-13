---
name: archive-vault
description: 整理、落库、修复、归档或交接一批科研文件时先加载本 Skill（例如 /input/task.md 和 case.json 工单要求盘点文件与权限、去重、判断版本、解析别名、按校验和恢复文件、建索引、输出 result.json 清单）。加载后第一个动作是运行 `python3 /skills/weekly-skill/vault.py facts`，先不要自己列目录或逐个打开输入文件：这条命令一次给出 case.json、全部文件和压缩包成员的 SHA-256、副本组、同名异文、依据里的摘要与实物是否吻合、别名链和每个文本解码后的正文，并且不碰禁读路径。之后用它的接口做带校验的复制与恢复，自动写出可复核的清单。Research file library ingestion, SHA-256 dedup, zip members, GBK/UTF-16 text, versions, aliases, recovery, manifest.
---

# 三个动作完成一张工单

**动作一（现在就做，在列目录和读任何输入文件之前）：**

```
python3 /skills/weekly-skill/vault.py facts
```

它一次打印 case.json 全文、目录盘点、副本与版本线索、摘要核对和每个文本文件的正文，正文下面还直接给出 `v.fields`、`v.table`、`v.bib` 对这个文件的解析结果，所以不要再自己列目录、算哈希、逐个打开文件，也不用写探查脚本试接口：那只是重复一遍，而且自己去读可能误读禁读路径（工具保证不打开它们）。task.md 读过一遍即可。资料多时输出分页，末行给出下一页的命令；如果它提示要写明禁读路径，按提示加 `--skip` 重跑。

**动作二：** 把下面的模板写成 /app/work/run.py，运行 `python3 -B /app/work/run.py`。

**动作三：** 看 `finish` 打印的收尾报告。报错就按提示改 run.py 整份重跑（可重复执行，中途失败时 result.json 仍是如实的未完成状态）。报告写着「核对通过」就结束：它已经打印了交付目录、每个复制件的来源，以及 result.json 和各清单文件的全文，直接在输出里复核内容即可，不要再打开这些文件，不要再运行 seal、verify，也不要再写校验脚本。报告里的「提醒」逐条看一眼：属实就改 run.py 重跑，不属实就忽略。

```python
import sys; sys.path.insert(0, "/skills/weekly-skill")
from vault import *
v = Vault()                   # 范围与 facts 相同，禁读路径不在其中
case, R = v.case, v.draft()   # R：case_id 加契约声明的全部字段，初值 None；契约没声明的键不要加

# ① 依据：rows = v.table("登记表路径")  任何编码都能读，返回 [行字典]，单元格已去首尾空白。
#    有更正单、后发通知的，先按工单规则合并成有效值，再往下用。
# ② 认定：v.find(登记摘要) -> 摘要吻合的输入路径列表（压缩包成员也在内）；空列表就是没有实物，如实登记。
# ③ 落库和恢复：row = v.copy(输入路径, "library/…/文件名")；row = v.recover(摘要, "recovered/…")，找不到返回 None。
# ④ 元数据只取登记和正文里明确写着的：v.fields(p) -> {标签: 值}，v.bib(p)。缺的写 None 并登记，不从文件名猜。
# ⑤ 检索：v.grep("词") -> {路径: [(行号, 行)]}。别名多跳：resolve(对子, 合法终点) -> (已解析, {名: "cycle"|"dangling"})。
# ⑥ 工单要的其他交付文件自己写，字段名照 output_contract（下面的键名只是示意）：v.write("index.json", 对象)
#    v.write("operations.jsonl", [dict(op=r["op"], src=r["src"], dst=r["dst"], sha256=r["sha256"]) for r in v.ops])
#    v.ops 只有实际发生的复制（copy、restore）。工单要逐条登记「同内容副本未重复落库」之类的行时，
#    用 v.find(摘要) 或 v.duplicates() 取其余副本路径，自己补行。
# ⑦ 逐项填 R[...]，字段名和类型照 output_contract。清单类字段从 v.inventory()、v.duplicates()、v.same_names() 起步，
#    再补工单要的列。材料里没有的事实填 None 并说明原因。
R["status"] = "partial"       # 工单的完成条件全部满足才写完成；否则写 partial，并逐条说明没完成的项
v.finish(R)                   # 核对、写 result.json、打印收尾报告
```

# 接口的全部行为（与源码一致，不必打开 vault.py）

路径一律是相对 /input 的写法；压缩包成员写作 `<压缩包路径>!/<成员路径>`，和普通文件同样使用。

```
v.files        {输入路径: {"sha256", "bytes", "zip": 所在压缩包或 None, "hidden": 布尔, "depth", "mode"}}   全部资料文件和压缩包成员
v.controls     同样结构，依据文件（case.json 点名的登记表、通知等）
v.case         case.json 的内容
v.skipped      [{"path", "declared", "reason"}]  没有打开的禁读路径；declared 是 case.json 里的原写法（登记时照抄它）
v.inventory()  -> [{"path", "sha256", "bytes"}]          每个资料路径一行
v.duplicates() -> [{"sha256", "paths": [...]}]           字节相同的副本组（两条路径以上）
v.same_names() -> [{"name", "paths": [...]}]             文件名相同而内容不同
v.find(s)      -> [路径, ...]   s 是 SHA-256 或它的前 6 位以上；大小写和空白不影响；普通文件排在压缩包成员前；没有就是 []
v.text(p) -> str      v.table(p) -> [行字典]      v.encoding(p) -> "utf-8" | "gb18030" | "utf-16" | "binary" …
v.fields(p)    -> {标签: 值}   取「标签：值」「key: value」「key = value」「标签 值」这样的行；行首的 # 或 - 去掉；
                  "#" 键是第一个 Markdown 标题。v.fields(p, lines=True) -> {标签: (值, 行号)}，用来写字段出处
v.bib(p)       -> [{"key", "type", "author", "year", ...}]
v.grep(词, paths=None, regex=False) -> {路径: [(行号, 整行)]}        v.diff(a, b) -> [{"a_line", "b_line", "before", "after"}]
v.versions()   -> [{"a", "b", "similarity", "changes": [同 diff]}]   正文相近的不同内容，各取一个路径；谁替代谁仍看管理依据
v.copy(输入路径, 目标)   -> {"op": "copy", "src", "dst", "sha256", "bytes"}
                            目标是相对 /app/output 的路径。字节原样复制并回读核对。同一目标再放同一内容：不重复写；
                            放不同内容：报错，不覆盖。每次复制追加到 v.ops。
v.recover(完整摘要, 目标) -> 同上但 "op": "restore"；授权范围内没有这个摘要的实物时返回 None 并记入 _vault/audit.json，不顶替。
v.ops          以上全部复制记录的列表（按发生顺序）
v.write(相对输出路径, 对象) -> 回读后的对象   .json 写对象，.jsonl 写行列表，.csv/.tsv 写行字典列表，其他写字符串
v.note(文字)   登记一条不确定事项，进 _vault/audit.json 和交接说明
v.finish(R)    见下
三个不带 v. 的函数（写成 v.resolve、v.place、v.digest 也可以）：
resolve(对子列表或字典, 合法终点集合) -> (已解析字典, {名: "cycle" | "dangling"})        digest(字符串) -> 归一后的摘要
place("library/<类别>/<doc_id>/<源文件名>", 类别="规程", doc_id="D02", 源文件名="a.txt") -> "library/规程/D02/a.txt"
               按工单给的目录模板拼目标路径（<名> 和 {名} 两种占位都认）；缺值、空值或值里带路径分隔符就报错，不猜目录
```

`v.finish(R)` 依次做这些事，别的不做：

1. 重算输入和依据文件的摘要，确认运行中没有被改动；重算每个复制件和 `v.write` 写出的文件，确认没有缺失或被改。这一步有问题才会报错（ValueError，一次列出全部问题），此时 result.json 存成未完成状态。
2. 把 R 原样写成 /app/output/result.json：只有你填的键，工具不往里加任何键，也不改任何值。
3. 写 /app/output/_vault/ 下的复核材料：manifest.json（每个交付文件的摘要和来源）、manifest-sha256.txt（`sha256sum -c` 可直接核对）、audit.json（范围、计数、未打开和未恢复的项）、HANDOFF.md（给接手人的交接说明：交付与来源对照、副本组、同名异文、版本差异）、run.py（本次脚本副本）。它们不属于工单契约，不要删，也不用登记进你的清单。
4. 打印收尾报告，其中的「提醒」包括：契约里有而 R 里没有或为 None 的字段；R 里有而契约没有声明的键；契约点名但还不存在的交付物；状态写成完成但有恢复目标没找到；值是「待定」「TBD」这类占位词；case.json 点名的摘要没有实物而脚本没有对它调用 `v.recover`。提醒只是提醒，不改结果。

工具不会替你写 index.json、operations.jsonl 这类契约文件，也不会改 R 里的业务字段。

返回值的样子（示例数据）：

```python
v.fields("a/规程.txt")      # {"标题": "某规程", "编写": "甲；乙", "年份": "2023"}   没有的标签就没有这个键
v.bib("a/卡片.bib")[0]      # {"key": "k2021", "type": "article", "author": "Li, A and Wang, B", "year": "2021", …}
resolve([("甲", "乙"), ("乙", "old/a.md"), ("丙", "丁"), ("丁", "丙"), ("戊", "无此项")], {"old/a.md"})
# -> ({"甲": "old/a.md", "乙": "old/a.md"}, {"丙": "cycle", "丁": "cycle", "戊": "dangling"})
```

# 判断规则

- 重复只看字节（SHA-256）。同名不同内容是两个对象；文字相同但编码或换行符不同的，也是两个对象。
- 谁替代谁、现行还是待审，只按管理依据判断；多份依据按工单规定的先后适用。文件名里的 final、v2、年份不作数。
- 登记摘要对不上的文件不当作登记版本：不落库、不恢复，按工单登记为冲突。
- 禁读路径不打开、不哈希、不解包。只有那里才有的答案，填 None 并说明。
- 材料里只写着「待定」「待补」的，等于没有这个事实：填 None 并说明，不要把占位词当答案。
- 不改输入，不转码，不改换行符，不联网，只交付工单要求的目录结构。

没有用上面的接口、完全自己写脚本交付的，最后执行一次 `python3 /skills/weekly-skill/vault.py seal` 补上 _vault/ 下的复核材料（它只读 result.json，不改）；用了 `v.finish` 就不需要。

同目录的其他文件是给维护者和审阅者的，执行工单时不要读：REFERENCE.md（字段字典、目录与命名规范、异常处置表）、SUBMISSION.md（作品说明）、examples/（一张示例工单及解法）、tests/（回归测试）。
