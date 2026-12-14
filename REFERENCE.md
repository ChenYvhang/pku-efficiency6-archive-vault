# archive-vault 12.0 参考手册

执行工单只需 SKILL.md。本页供维护、复用和审阅时查阅：接口、输出字段字典、目录与命名规范、异常处置表、限制。

## 1. 依赖与安装

- Python 3.9 及以上，只用标准库。无需安装，不联网。
- 文件：`SKILL.md`（入口）、`vault.py`（全部实现，可直接运行也可 import）、`REFERENCE.md`、`SUBMISSION.md`、`examples/handoff-mini/`（示例工单、解题脚本、示例输出）、`tests/guard_test.py`（回归测试）。
- 评测环境路径：Skill 在 `/skills/weekly-skill`，输入 `/input`，工作区 `/app/work`，交付 `/app/output`。三个根目录互不嵌套；别处使用时传 `Vault(src, out, work)` 或命令行 `--src --out --work`。
- 自查：`python3 vault.py demo` 在临时目录生成一组合成材料并走完整流程，打印的是示例输出，不是任何正式案例的结果。

## 2. 命令行

| 命令 | 作用 | 是否打开资料内容 |
|---|---|---|
| `vault.py facts [--skip P…] [--only P…] [--control P…] [--page N]` | 打印 case.json 和全部事实（见下），写占位 result.json，全文另存 `work/vault_facts.md` | 是；禁读路径不打开 |
| `vault.py seal [输出目录]` | 给没有用 `finish` 的交付补 `_vault/` 下的复核材料；result.json 只读不写。交付已由 `finish` 封存且之后没有变化时不做任何改动；有变化时重新封存，并保留那次运行的复制记录、未恢复项和不确定项 | 重新盘点输入 |
| `vault.py verify [输出目录] [--src 输入目录]` | 按 `_vault/manifest.json` 重算全部交付物和来源的 SHA-256，退出码 0/1 | 只读 |
| `vault.py demo [目录]` | 合成示例端到端自检 | 仅示例 |

**范围怎么定。** 不带参数时，范围由 case.json 的键名推出：键名含 restrict、forbid、deny、private、exclude、禁、无权 等字样的，其下的路径不打开；case.json 里写到的、实际存在的文件算依据文件；键名含 root 且指向目录的算资料根，根外的文件只列名。工单正文提到禁读而 case.json 里识别不出路径时，`facts` 不打开任何资料，只列清单并要求用 `--skip` 写明。`--skip` 不带参数表示确认没有禁读路径。

**`facts` 输出的事实。**

| 小节 | 内容 |
|---|---|
| 盘点 | 每个资料路径的摘要、字节数和标记：隐藏、空文件、二进制、编码（gb18030、utf-16、utf-8-sig）、CRLF；压缩包及其成员名编码 |
| 副本组 | 字节相同的路径分组，压缩包成员一并计入 |
| 同名异文 | 文件名相同而内容不止一种 |
| 文字相同但字节不同 | 解码并统一换行后相同、字节不同的文件，标出各自的编码和换行符 |
| 残缺件 | 一个文件是另一个文件开头的一段 |
| 相近文件 | 相似度 0.5 以上的文本对及其差异行 |
| 摘要核对 | 依据文件和 case.json 里出现的每个 SHA-256：有无实物吻合、原文是否大写或带空白、同一行提到的文件名是否另有摘要不同的实物 |
| 摘要前缀 | 依据文件里 8 位以上的十六进制前缀对应哪些实物 |
| 映射表 | 两列表逐跳解析到终点，标出循环引用和悬空，并指出终点在其他依据表的哪一行 |
| 内容预览 | 依据文件全文、每种资料内容的前若干行，已按各自编码解码，带行号；每个文件下面附 `v.fields`、`v.table` 或 `v.bib` 对它的解析结果 |

## 3. Python 接口

| 接口 | 说明 |
|---|---|
| `Vault(src, out, work, only=None, skip=None, control=None)` | 盘点。三个范围参数缺省时按 case.json 推出，与 `facts` 一致。属性：`case`、`files{路径:{sha256,bytes,mode,depth,zip,hidden}}`、`controls`、`groups{sha256:[路径]}`、`names{文件名:[路径]}`、`archives`、`skipped[{path,declared,reason}]`（`declared` 是 case.json 里的原写法）、`errors`、`outside`、`ops` |
| `v.inventory()`、`v.duplicates()`、`v.same_names()` | 清单、副本组、同名异文，行结构分别是 `{path,sha256,bytes}`、`{sha256,paths}`、`{name,paths}` |
| `v.find(摘要或前缀)` | 吻合的输入路径。大小写和空白不敏感；6 位以上按前缀匹配；普通文件排在成员之前 |
| `v.text / table / fields / bib / diff / encoding` | 读输入文件或成员。自动识别 UTF-8（含 BOM）、UTF-16、GB18030；`table` 跳过开头的 `#` 注释行并去掉单元格首尾空白；`fields` 认「标签：值」「key = value」「标签 值」三种写法；最后一种只认不超过 30 个字符、不含句号、标签不以数字开头的行，免得把正文当成字段（`space=False` 可关掉），`lines=True` 时每个值带行号 |
| `v.case_digests()` | case.json 里写到的每个 SHA-256 及吻合的输入路径：`[{where, sha256, matches}]` |
| `v.versions(floor=0.5, limit=12)` | 正文相近的不同内容两两成对，带相似度和逐行差异；每种内容取一个路径。只给线索，不判断谁替代谁 |
| `v.grep(词, paths=None, regex=False)` | 解码后的逐行检索，返回 `{路径: [(行号, 行)]}` |
| `v.blob(路径)`、`v.source(路径)` | 取字节；取真实 Path（成员会先解到工作区） |
| `v.copy(输入路径, 目标)` | 字节原样复制并回读核对。同一目标两种内容报错，不覆盖。返回 `{op,src,dst,sha256,bytes}`，`op` 为 copy |
| `place(模板, **值)` | 按目录模板拼目标路径，`<名>` 和 `{名}` 两种占位都认；缺值、空值、值里带路径分隔符时报错。`place`、`resolve`、`digest` 是模块级函数，也可以写成 `v.place`、`v.resolve`、`v.digest` |
| `v.recover(完整摘要, 目标)` | 找到就复制并返回同样的一行（`op` 为 restore）；找不到返回 None 并登记，不顶替 |
| `v.write(名称, 对象)` | 写 JSON、JSONL、CSV/TSV 或文本并回读 |
| `v.pack(名称, {包内名: 已复制的输出路径})` | 生成 ZIP 归档包，成员名用 UTF-8，逐成员回读核对 |
| `v.draft(**初值)` | 按契约生成结果骨架并立即保存为未完成状态；脚本异常退出时自动再存一次 |
| `v.contract()` | `(result.json 字段名列表, 契约点名的其他交付物)`。契约可以放在 `output_contract`、`outputContract`、`output_schema`、`result_schema`、`contract` 任一键下，也可以在 `task` 等子对象里；认字段映射、按文件分组、JSON Schema、`{fields: …}`、名称列表和对象列表几种形状。认不出时返回空，不臆造字段 |
| `v.note(文字)` | 登记不确定项 |
| `v.finish(R, optional=())` | 核对完整性后把 R 原样写成 result.json（不加键），写 `_vault/`，打印收尾报告（核对结果、交付目录及来源、result.json 与各清单文件全文、提醒）。输入或交付被改动时保存为未完成并报错；契约字段和状态用词的疑点只作提醒 |
| `resolve(对子, 终点集合)` | 多跳解析，返回 `(已解析, {名: "cycle" 或 "dangling"})` |
| `reverse(文档列表, 别名对, multi=False)` | 别名表和关键词倒排表 |
| `decode(bytes)`、`digest(字符串)`、`sha(文件)`、`one(序列)`、`save(文件, 对象)` | 解码、摘要写法归一、文件摘要、唯一性断言、原子写 JSON |

`finish` 的两类检查。会报错的（交付不可信）：输入或 case.json 在运行期间被改动；`copy`、`write` 写出的文件缺失或摘要变了；输出里有链接。只提醒的（判断留给执行者）：复制目标所在的目录里有本次运行之外的文件；case_id 与 case.json 不同；契约字段缺失或为 None；result.json 里有契约没声明的键；契约点名的其他交付物不存在；状态写成完成但有未恢复项或读取失败；某个值是「待定」「TBD」之类的占位词；case.json 点名的摘要没有实物而脚本没有对它调用 `v.recover`。提醒打印在收尾报告里，并记入 `_vault/audit.json` 的 `warnings`。

## 4. 输出字段字典

`result.json` 的字段完全由工单的契约决定：工具把脚本填的 R 原样写出，不改名、不增删、不追加任何键。审计信息单独写在 `_vault/audit.json`：

| 字段 | 类型 | 含义 | 出处 |
|---|---|---|---|
| `complete` | bool | 完整性检查是否全部通过 | finish 或 seal |
| `problems` | 字符串数组 | 未通过的完整性检查，逐条 | 同上 |
| `warnings` | 字符串数组 | 契约字段、状态用词等疑点，仅提醒 | finish |
| `stale_outputs_removed` | 数组 | 重跑时清掉的、上次运行留下的复制件 | finish |
| `scope` | 对象 | 资料根、未打开的路径、依据文件 | 盘点范围 |
| `counts` | 对象 | 输入路径数、不同内容数、压缩包成员数、隐藏路径数、副本组数、交付中的复制件数、其他交付物数、没有复制件的输入路径数、未打开数、读取失败数、恢复数、未恢复数 | 实测 |
| `coverage` | 对象 | 文件类型分布、最大目录深度、压缩包及成员名编码、同名异文的文件名 | 实测 |
| `input_paths_without_copy` | 数组 | 内容没有出现在交付里的输入路径（最多 200 条） | 按摘要比对 |
| `not_opened` / `read_errors` | 数组 | 未打开的路径及原因；读取失败的路径及原因 | 盘点 |
| `case_digests_without_file` | 数组 | case.json 里写到、但授权范围内没有实物的摘要及其位置 | 盘点 |
| `recoveries` | 数组 | 每次恢复的摘要、来源、目标、状态 restored 或 not_found | `v.recover` |
| `uncertainty` | 字符串数组 | 不确定项 | `v.note` |
| `rerun` | 字符串 | 复跑和复核命令 | 工具 |

`_vault/manifest.json`：`scope`、`inputs[]`（path、sha256、bytes、archive、stored_as）、`controls[]`、`outputs[]`（path、sha256、bytes、origin、kind）、`operations[]`、`not_opened[]`、`read_errors[]`、`not_recovered[]`。`outputs[].origin` 是与该交付文件摘要相同的全部输入路径；`kind` 为 copy（与某个输入逐字节相同）或 deliverable（生成的清单、索引等）。另有 `closed_by`（finish 或 seal）和 `notes[]`。

`_vault/manifest-sha256.txt`：每行「SHA-256、两个空格、相对输出根的路径」，覆盖 `_vault/` 以外的全部交付文件（含 result.json）。这是 `sha256sum` 和 BagIt（RFC 8493）清单用的格式，在输出目录里执行 `sha256sum -c _vault/manifest-sha256.txt` 就能复核，不需要本工具。

`_vault/HANDOFF.md`：给接手人看的交接说明，由同一批事实生成：输入概况（路径数、不同内容数、文件类型、目录深度）、复核命令、交付文件与来源对照表、副本组、同名异文、内容相近的文本及逐行差异、未打开的路径、读取失败、按摘要恢复的结果、内容没有出现在交付里的输入路径、不确定项。`_vault/run.py`：本次执行的脚本副本。

## 5. 目录与命名规范

- 目标路径一律是相对输出根的 POSIX 路径，由工单的目录模板决定，例如 `library/<类别>/<编号>/<源文件名>`。工具不自创分类目录。
- 目标名禁止绝对路径、`..`、反斜线、冒号和空段；大小写折叠和 Unicode NFC 归一后相同的两个目标视为冲突。
- 一个目标路径只对应一种字节内容。再次复制相同字节不重复写；字节不同则报错，不覆盖。
- 一个路径不能同时是文件和目录前缀。`result.json` 与 `_vault/` 为保留名（`v.copy`、`v.write` 不能写到这两处）。
- 输入路径原样保留中文、空格、括号、`#`、`$` 等字符。压缩包成员写作 `<压缩包路径>!/<成员路径>`，成员名还原为可读名称；嵌套压缩包逐层用 `!/` 连接，最多展开三层。

目录模板写法示例（放在 run.py 里）。模板取自工单，`place` 负责填值和检查：

```python
dst = place(case["library_layout"], 类别=reg["类别"], doc_id=reg["doc_id"], 源文件名=src.rsplit("/", 1)[-1])
row = v.copy(src, dst)        # "library/<类别>/<doc_id>/<源文件名>" -> library/规程/D02/消解规程.txt
```

字段映射表写法示例（原文标签到契约字段，保留出处行号）：

```python
MAP = {"标题": "title", "记录人": "author", "日期": "date"}
meta = v.fields(p, lines=True)
item = {new: (meta[old][0] if old in meta else None) for old, new in MAP.items()}
origin = {new: {"path": p, "line": meta[old][1]} for old, new in MAP.items() if old in meta}
```

## 6. 异常处置表

| 情况 | 工具行为 | 结果中的记录 |
|---|---|---|
| 声明禁读的目录或文件 | 不打开、不哈希、不解包，只列路径 | `audit.json` 的 `not_opened` |
| 工单提到禁读但识别不出路径 | `facts` 不打开任何资料，要求用 `--skip` 写明 | 无 |
| 读不了的文件、符号链接、特殊文件 | 记录错误，继续盘点其余文件 | `audit.json` 的 `read_errors` |
| 压缩包损坏、加密、过大 | 压缩包本身照常登记，成员不展开并记录原因 | `audit.json` 的 `read_errors` |
| 成员名不是 UTF-8 | 依次按 UTF-8、GB18030 还原 | `audit.json` 的 `coverage.archives` |
| 非 UTF-8 文本 | 识别 BOM、UTF-16、GB18030 后解码；复制时字节不变 | `facts` 的标记 |
| 文字相同但字节不同 | 当作不同实物，`facts` 单独列出 | 由脚本按工单登记 |
| 被截断的残缺件 | `facts` 指出它是哪个文件的前多少字节 | 由脚本按工单登记 |
| 登记摘要写成大写或带空白 | 比对前归一 | `facts` 注明原文写法 |
| 登记摘要与实物不符 | `facts` 标出同名而摘要不同的实物 | 由脚本按工单登记为冲突 |
| 按摘要找不到失联文件 | `recover` 返回 None，不替代 | `audit.json` 的 `recoveries` 状态 not_found |
| 别名循环或悬空 | `resolve` 和 `facts` 标出 | 由脚本按工单登记 |
| 复制中断或磁盘写满 | 删除半成品，抛出错误 | 草稿保持 partial |
| 复制后回读摘要不符 | 删除目标并报错 | 同上 |
| 目标已有不同内容的外来文件 | 不覆盖，报冲突 | 需改目标或移走外来文件 |
| 上次运行留下的旧复制件 | 摘要仍是工具所写时替换或清理 | `audit.json` 的 `stale_outputs_removed` |
| 元数据缺失 | `fields` 不返回该键 | 由脚本写 null 并登记 |
| 运行中输入被改动 | `finish` 重算摘要发现后判为 partial | `audit.json` 的 `problems` |
| 有未恢复项却写了完成 | `finish` 在报告里提醒，不改状态 | `warnings` |
| 契约的键名或形状少见 | 多种键名和形状都认；认不出时不要求任何字段 | 无 |
| case.json 缺失、带 BOM、不是对象或不是合法 JSON | 照常盘点；没有契约可依时不生成字段 | 无 |
| 脚本异常退出 | 自动保存当前草稿为 partial 并写明异常 | `audit.json` 的 `problems` |
| 没有用接口、自己写脚本 | 收尾执行 `seal`，按摘要把交付追溯到来源 | `_vault/manifest.json` |
| `finish` 之后又执行了 `seal` | 交付没有变化时什么都不改；有变化时重新封存并保留原来的复制记录和未恢复项 | `manifest.closed_by` |

## 7. 限制

- 只判断字节是否相同，不做近似去重；相近文件、转码件、残缺件只给线索。
- 版本的先后与效力要由管理依据确定，工具不从文件名、修改时间或相似度推断。
- 只展开 `.zip`。tar、7z、rar 按普通文件管理；Office 文档（本身也是 zip）不展开。
- 不解析 PDF、Office、图像等格式的内容，这类文件按字节管理。
- 编码识别限于 UTF-8、UTF-16、UTF-32、GB18030。很短的 GBK 文本如果恰好也是合法的 UTF-8，按「非 ASCII 字符是否都是汉字」来选，可能判错；Big5、Shift-JIS 等不识别，会被当作二进制。
- 范围自动识别依赖 case.json 的键名，键名不常见时要用 `--skip`、`--only`、`--control` 指明。
- 读取禁读路径的行为只能由工具自身保证；脚本里另用 `open()` 去读，工具管不到。
- `fields` 和 `bib` 是轻量解析，遇到多行值或嵌套结构请直接读原文。
- 转码件、残缺件、相近文件的比较只覆盖不超过 2 MB 的文件。
- 不改变文件系统权限，不处理需要口令的资料。

## 8. 维护

- 版本号在 `vault.py` 的 `VERSION`。改动后跑 `python3 tests/guard_test.py`（近百项检查，含十五种契约形状，全部在临时目录里进行，并重跑 `examples/handoff-mini`）和 `python3 vault.py demo`，再用自己的工单和评分器回归。
- `examples/handoff-mini/` 可以当模板改成自己的题目：换掉 `input/`，改 `run.py`，把新结果存成 `expected/result.json`。
- 行为约定的优先级：工单规则高于本手册，本手册高于工具默认值。
- 新增能力前先在一份没见过的工单上，用同一输入对比「不用工具」和「用工具」的首次交付，再决定是否保留。
