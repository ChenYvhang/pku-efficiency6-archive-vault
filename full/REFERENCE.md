# archive-vault 23.1 参考手册

执行工单只需 GUIDE.md。本页供维护、复用和审阅时查阅：接口、输出字段字典、目录与命名规范、异常处置表、限制。

## 1. 依赖与安装

- Python 3.9 及以上，只用标准库。无需安装，不联网。
- 文件：`GUIDE.md`（入口）、`vault.py`（命令行与公共导入）、`archive_engine.py`（盘点与交付）、`ingest.py`（表驱动归档）、`bindings.py`（身份、路径与字段核对）、`publish_batch.py`（暂存与发布）、`ledger.py`（重建预期清单和修复）、`cells.py`（多条件取值）、`receipt.py`（出处复核与页面生成）、`review.html`（离线页面模板）、`REFERENCE.md`、`examples/handoff-mini/`（示例工单、解题脚本、示例输出）、`tests/guard_test.py`（回归测试）、`tests/portability.py`（跨编码自查）、`tests/records.py`（索引、日志对照检查）、`tests/provenance.py`（字段证据）、`tests/citations.py`（原始行定位）和 `tests/selection.py`（多条件取值与空答）。
- 评测环境路径：Skill 在 `/skills/weekly-skill/full`，输入 `/input`，工作区 `/app/work`，交付 `/app/output`。三个根目录互不嵌套；别处使用时传 `Vault(src, out, work)` 或命令行 `--src --out --work`。
- 自查：`python3 vault.py demo` 在临时目录生成一组合成材料并走完整流程，打印的是示例输出，不是任何正式案例的结果。

## 2. 命令行

| 命令 | 作用 | 是否打开资料内容 |
|---|---|---|
| `vault.py brief [--skip P…] [--only P…] [--control P…]` | 盘点、保留详细记录，只显示工单、范围、异常、依据表结构和文字依据预览，后续 finish 也采用简报 | 是，跳过禁读项 |
| `vault.py run plan.json [--dry-run]` | 按映射生成、核验并发布一批交接物。配置路径相对工作目录。加 --dry-run 时不发布 | 是，跳过禁读项 |
| `vault.py api [register,metadata]` | 不带名称时列出全部公开签名。查询多个名称用逗号分隔，打印安装版本的签名和对应说明 | 否 |
| `vault.py facts [--skip P…] [--only P…] [--control P…] [--page N]` | 预览 case.json 和已授权资料，写占位 result.json，全文另存 `work/vault_facts.md` | 是；禁读路径不打开 |
| `vault.py seal [输出目录]` | 给没有用 `finish` 的交付补 `_vault/` 下的复核材料；result.json 只读不写。交付已由 `finish` 封存且之后没有变化时不做任何改动；有变化时重新封存，并保留那次运行的复制记录、未恢复项和不确定项 | 重新盘点输入 |
| `vault.py verify [输出目录] [--src 输入目录]` | 按 `_vault/manifest.json` 重算全部交付物的 SHA-256，提供输入目录时也核对来源，退出码 0/1 | 只读 |
| `vault.py demo [目录]` | 合成示例端到端自检 | 仅示例 |

**范围怎么定。** 不带参数时，范围由 case.json 的键名推出：键名含 restrict、forbid、deny、private、exclude、禁、无权 等字样的，其下的路径不打开；键名含 root 且指向目录的算资料根。显式登记、管理、别名、更正等字段点名的文件作为依据。其余在资料根内的路径按实物盘点，查询和断链等提到文件时保留其资料身份。根外实际存在且被工单点名的其他文件可能作为依据，未纳入的文件只列名。自动分类依赖键名，核对 v.controls、v.files 和 v.outside。可用 Vault(control=[...]) 指明全部依据。工单正文提到禁读而 case.json 里识别不出路径时，`facts` 不打开任何资料，不展开目录，要求用 `--skip` 写明。`--skip` 不带参数表示确认没有额外禁读路径。显式排除项与 case.json 声明合并，手动范围保存在工作目录的 `vault_scope.json`，分页和同一工作目录中的脚本会继承。更换工单时使用新的工作目录。

**简报与详细模式**　`brief` 与 `facts` 都将详细盘点和分行预览存入工作目录的 vault_facts.md，输入范围不变。两者只影响展示，工作目录也会记住简报设置。同一工作目录切换回 `facts` 可恢复详细收尾报告。正常简报上限 11,500 个 UTF-8 字节，case.json 的简报段最多 5,800 字节，截断会提示补读。简报展示管理表结构与部分资料表的首条样本，须在脚本中按规则处理所有行。收尾简报上限 2,000 字节，完整提醒见 _vault/audit.json。权限不明时优先显示权限确认提示。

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
| 内容预览 | 依据文件的前 200 行和每种资料的前若干行，已按各自编码解码，带行号；每个文件下面附 `v.fields`、`v.table` 或 `v.bib` 对它的解析结果 |

## 3. Python 接口

| 接口 | 说明 |
|---|---|
| `Vault(src, out, work, only=None, skip=None, control=None)` | 盘点。缺省时继承工作目录的手动设置并按 case.json 确定范围，与 `facts` 一致。属性：`case`、`files{路径:{sha256,bytes,mode,depth,zip,hidden}}`、`controls`、`groups{sha256:[路径]}`、`names{文件名:[路径]}`、`archives`、`skipped[{path,declared,reason}]`（`declared` 是 case.json 里的原写法）、`errors`、`outside`、`ops` |
| `v.lookup(编号到实物路径的字典, 值列, 条件字典, missing=(), number=False)` | 只对调用者选定的 CSV 或 TSV 实物取值。唯一时返回 (含 id、value、line 的字典, "unique")。否则返回 (None, 原因码)，详见下节 |
| `v.sources(containers=True)` | 完整摘要到排序路径列表。False 排除已展开的 ZIP 外壳，保留压缩成员。无法展开的文件需单独核查 |
| `v.current(编号列表, 已生效换版对)` | 按给定顺序取每个旧号的最后一个有效去向，追到最终编号，含未替换者。须先按工单筛选有效通知并排序。遇到环或未知编号报错 |
| `v.inventory()`、`v.duplicates()`、`v.same_names()` | 清单、副本组、同名异文，行结构分别是 `{path,sha256,bytes}`、`{sha256,paths}`、`{name,paths}` |
| `v.find(摘要或前缀)` | 吻合的输入路径。大小写和空白不敏感；6 位以上按前缀匹配；普通文件排在成员之前 |
| `v.text / table / fields / bib / diff / encoding` | 读输入文件或成员。自动识别 UTF-8（含 BOM）、UTF-16、GB18030；`table` 跳过开头的 `#` 注释行并去掉单元格首尾空白；`fields` 认「标签：值」「key = value」「标签 值」三种写法；最后一种只认不超过 30 个字符、不含句号、标签不以数字开头的行，免得把正文当成字段（`space=False` 可关掉），`lines=True` 时每个值带行号 |
| `document(路径)`、`v.docinfo(路径)` | PDF/Office 文件的正文和属性：`{kind, text, props, method, note}`（`docinfo` 不含正文，另给 `chars`）。读不出时 `note` 写明原因，不抛异常 |
| `v.table(路径, sheet=None, strip=True, lines=False)` | 也读 .xlsx：指定工作表或第一个有数据的工作表，首个非空行作表头。strip=False 保留数据单元格外侧空白，表头仍去空白。CSV/TSV 用 lines=True 返回 (物理起始行号, 字典) 列表 |
| `v.batch(layout, **settings)` | 声明标准表格规则，按契约落库并生成索引、操作日志，返回待确认的结果字典。请调用 finish 收尾 |
| `v.declare(layout, **settings)` | 仅绑定核对规则。适用于手写脚本需要独立核对或修复的情况 |
| `v.register(表, 主键, patches=None, keep=None, order=None, clear=None)` | 返回按主键索引的登记行字典。可传更正表，对每个字段选择优先级最高的有效记录。详见第 5 节 |
| `v.metadata(映射, *来源, missing=None)` | 按给出的来源先后顺序从登记表和正文取值，返回值与出处两个字典。详见第 5 节 |
| `v.case_digests()` | case.json 里写到的每个 SHA-256 及吻合的输入路径：`[{where, sha256, matches}]` |
| `v.versions(floor=0.5, limit=12)` | 正文相近的不同内容两两成对，带相似度和逐行差异；每种内容取一个路径。只给线索，不判断谁替代谁 |
| `v.grep(词, paths=None, regex=False)` | 解码后的逐行检索，返回 `{路径: [(行号, 行)]}` |
| `v.blob(路径)`、`v.source(路径)` | 取字节；取真实 Path（成员会先解到工作区） |
| `v.copy(输入路径, 目标)` | 字节原样复制并回读核对。同一目标两种内容报错，不覆盖。返回 `{op,src,dst,sha256,bytes}`，`op` 为 copy |
| `place(模板, **值)` | 按目录模板拼目标路径，`<名>` 和 `{名}` 两种占位都认；缺值、空值、值里带路径分隔符时报错。`place`、`resolve`、`digest` 是模块级函数，也可以写成 `v.place`、`v.resolve`、`v.digest` |
| `v.recover(完整摘要, 目标, key=None, containers=True)` | 默认采用 v.find 的首项。containers=False 排除已展开的 ZIP 外壳。可用 `key=str` 选字典序第一项。找到就复制并返回记录，找不到返回 None 并登记。`v.copy` 指定 `op="restore"` 时也计入成功恢复 |
| `v.write(名称, 对象)` | 写 JSON、JSONL、CSV/TSV 或文本并回读 |
| `v.pack(名称, {包内名: 已复制的输出路径})` | 生成 ZIP 归档包，成员名用 UTF-8，逐成员回读核对 |
| `v.draft(**初值)` | 按契约生成结果骨架并立即保存为未完成状态；脚本异常退出时自动再存一次 |
| `v.contract()` | `(result.json 字段名列表, 契约点名的其他交付物)`。契约可以放在 `output_contract`、`outputContract`、`output_schema`、`result_schema`、`contract` 任一键下，也可以在 `task` 等子对象里；认字段映射、按文件分组、JSON Schema、`{fields: …}`、名称列表和对象列表几种形状。认不出时返回空，不臆造字段 |
| `v.note(文字)` | 登记不确定项 |
| `v.finish(R, optional=(), repair=False)` | 默认核对完整性后把 R 原样写成 result.json（不加键），写 `_vault/`，打印收尾报告（核对结果、交付目录及来源、主结果和短清单的预览、提醒）。输入或交付被改动时保存为未完成并报错；契约字段和状态用词的疑点只作提醒 |
| `resolve(对子, 终点集合)` | 多跳解析，返回 `(已解析, 问题)`。合法终点优先，完全相同的边合并，一名多指向标 ambiguous，循环标 cycle，悬空标 dangling，问题传给上游。传原始二元组列表以保留冲突 |
| `reverse(文档列表, 别名对, multi=False)` | 别名表和关键词倒排表 |
| `decode(bytes)`、`digest(字符串)`、`sha(文件)`、`one(序列)`、`save(文件, 对象)` | 解码、摘要写法归一、文件摘要、唯一性断言、原子写 JSON |

`finish` 的两类检查。会报错的（交付不可信）：输入或 case.json 在运行期间被改动；`copy`、`write` 写出的文件缺失或摘要变了；输出里有链接。只提醒的（判断留给执行者）：复制目标所在的目录里有本次运行之外的文件；case_id 与 case.json 不同；契约字段缺失或为 None；result.json 里有契约没声明的键；契约点名的其他交付物不存在；状态写成完成但有未恢复项或读取失败；某个值是「待定」「TBD」之类的占位词；case.json 点名的摘要没有实物而脚本没有对它调用 `v.recover`。提醒打印在收尾报告里，并记入 `_vault/audit.json` 的 `warnings`。

### 表驱动交接

`v.batch` 使用以下工单字段。register 为清册路径，amendments、versions 和 aliases 可选，as_of 为 ISO 日期截止日。清册及修订、换版和别名为 CSV 或 TSV，使用各自首行表头。工具按声明的规则处理，不能从任意自然语言通知自动判断效力。

```python
r = v.batch(
    "store/{kind}/{id}.md",
    key="编号", checksum="摘要", category="类别",
    fixes=("文档号","列名","新内容","生效日","通过","是"),
    changes=("原编号","替换为","时间","效力","有效"),
    aliases=("旧名","指向"),
    meta={"title":"题名","author":["作者","撰写人"]},
    missing=["待补"], clear="删除"
)
v.finish(r)
```

| 参数 | 意义 |
|---|---|
| layout | 按规则替换 {id}、{kind}、{name}。name 取选中来源的文件名 |
| key、checksum、category | 清册主键、完整 SHA-256、目录分类列。默认 id、SHA256、类别 |
| fixes | 更正对照表的编号、字段、新值、日期、批准列与采纳值。先筛批准和截止日，再逐格取最新值 |
| changes | 换版表旧号、新号、日期、效力列和采纳值。按生效日沿替换链追到终点，保留旧件 |
| aliases | 指定别名和指向两列。合法终点为清册主键。声明此项才解析 |
| meta、missing、clear | 字段到标签映射、占位符和明确清除标记。顺序为更正后的登记、正文。结果为字符串或 None。refs 标记 reg:N、fix:N、text:N、none 或 conflict |
| containers | 默认为 False，按完整 SHA-256 取全部获准来源，忽略已展开 ZIP 的外壳，按字符串排序并选首项 |
| extent、number | 指定首末年列（默认 year）、查询值是否转换为数字（默认 True） |

支持 output_contract 中的 result.json 字段对象、index.json 单行模板列表（最少 id、path、sha256、sources），以及 operations.jsonl 的 op、src、dst、sha256，可另带 bytes。索引可带 kind、bytes、rows、years、元数据字段或嵌套 fields、refs。结果可要求 current、aliases、alias_issues、missing、unmatched、skipped、checked、recovery、answers、issues、status。spot_checks 用原路径数组；recover 用含 target 与 sha256 的列表；查询使用下节 where 规则。默认缺件、未解决问题或缺值写 partial。其他契约用逐件 API，按实际工单确认字段类型、权限、状态和版本。

### 配置运行和安全重试

标准表格工单先读 GUIDE.md。最小配置为 `{"layout":"docs/{id}.csv"}`，其余字段默认值见 ledger.defaults。JSON 仅放规则，使用不大于 64 KiB 的 UTF-8 普通文件。header_only 默认为 false，启用后仅把开头连续的空行和 # 注释行作为标签区，正文不参与补缺。number 与 containers 使用布尔值。列名和截止日以工单为准。

除了按文件组织的契约，也接受把文件清单和字段分开给出。required_outputs 或 files 使用文件名到说明的对象，或文件名数组。目录以 / 收尾。result_fields、index_entry_fields、operation_fields 分别使用字段到说明的对象。工单要求额外说明文件、自然语言字段、自定义的状态规则，或输出不允许 _vault/ 时须改用专门适配。

1. 使用分开的输入、工作和输出目录。命令示例为 `python3 -B vault.py run plan.json --src INPUT --work WORK --out OUT --dry-run`。预检完整生成并核验暂存文件，保留权限记录，可能生成工作区诊断文件。核对后去掉 --dry-run 重新运行。正式运行 published 为 true 表示已经发布，status 可以为 partial。检查未解决项、warnings 和 audit.json。
2. run 在输出盘的 .av-publish/ready 暂存。先检查目标、重名、摘要与复制所需空间，复核生成的文档并重算实物与来源摘要。遇到人工复核项或读错会停止，业务复核未通过时查看工作目录 vault_rejected.json。成功后 _vault/plan.json 存放本次映射，verify 检查其摘要。每次重试都要独立确认工单，校验和无法证明映射正确。
3. 同一工作目录会保留 vault_scope.json 和 vault_publication.json。若工作记录丢失、发布物被人编辑或出现额外文件，保留已有交付并换新目录检查。首次 brief 生成的占位文件可由相同工单的 run 接管。改用新批次时使用新的空工作和输出目录。
4. 发布逐个切换顶层目录项。切换失败会尝试恢复旧内容。若恢复也失败或运行突然中断，保留整个输出和工作目录的副本，检查 .av-publish 下的 journal.json、previous、ready 及顶层文件。对照 journal 中的摘要在另一空目录重组上一版或下一版，运行 verify 和必要的业务复核。切勿直接删除暂存目录。只适用于单写者，读取者也应避开切换时间。没有并发隔离、断电原子性或外部签名保证。逐件 Python 接口和 repair=True 没有整批切换保护。
5. 本地回归命令为 `python3 -B tests/publication.py` 和 `python3 -B tests/ledger_test.py`。两者在临时目录生成合成材料，涵盖权限、重名、外部修改、空批、故障回退和修复。

### 自定义资料库与字段核对

用 `b=v.bind(rows,"SHA256",aliases=pairs,replacements=active)` 结合清册和权限内的内容。rows 是按编号索引的表，摘要参数也可以传入取值函数。传入的关系是二元组列表，必须先按业务规则筛选有效换版记录。冲突保留全部并报告，无默认日期推断。b.paths[编号] 为摘要完全相同的来源列表，b.owners[路径] 为全部登记编号，b.invalid 记录无效摘要，b.absent 记录有效摘要但无实物，b.missing 包含两者。b.unmatched 是未认领实物。手动适配时自行决定哪些文件是材料和依据。执行中会记录这批映射，不会自动复制。

- b.locate(name) 按编号优先、别名其次查原件，latest=True 再追到现行终点，source=True 从实物路径开始。结果含 original、id、alias_path、versions、paths、issue。缺件保留编号和空路径。unknown_source、multiple_owners、unmatched、alias_ambiguous、version_cycle 等须按工单处理。b.current 和 b.aliases 仅包含可解析项，问题见 version_issues 和 alias_issues。
- 实际调用 v.copy 后，b.check(items,key="id",path="path",sources="sources",checksum="sha256") 核对一条匹配登记对应一条索引、完整来源及写入回执。expected 可指定期望编号集合，非主键列传 None 可跳过。默认发现错误抛出异常，strict=False 返回问题数组，不自动改写。核实修订后请再检查。
- v.decide({字段:[(整数优先级,值,出处),...]},missing=["待补"]) 使用数字最小的有效优先级。出处包含 path，以及 line、data_row、pointer、key 或 cell 中的一个定位符。明确撤回用 cleared=True。空白与 None 跳过。在同级，数值和字符串有别，冲突不向下补，原样并列相同值保留全部出处。每格返回 value、state、refs、rank。脚本须自己核实出处与输入值一致，工具只验证路径和定位符格式。manifest.json 保存 bindings 和 decisions。
- v.fields(p,occurrences=True) 保留所有标签和物理行。header_only=True 仅读取开头的 # 标签，冒号或等号后的值仅去外侧空白，保留引号、逗号和花括号。标准表格查询如带 via，依据该编号或别名限定现行件。revision 为 original 时限定原件。查询时仍按 where 和 kind 过滤。沿用自定义语义的工单应编写适配脚本。
- 验证命令为 `python3 -B tests/quality.py`。来源、换版和检索都以输入的授权规则为准。

### 逐件权限、来源优先级与独立恢复

有逐件授权时先只读任务和行政依据。对于卷宗层或副本层禁止读取的路径，在创建 Vault 前加入 skip。用 only 限定许可文件或根路径，用 control 明确依据文件。空 only 列表不会限制读取。若所有实物都无授权，明确跳过全部实物根。检测到部分逐条授权表述且未显式提供排除列表时，brief 会先提示核对。这个提示无法理解任意自然语言，不会代替授权判断。

- b=v.bind(rows,摘要列,aliases=别名对列表,replacements=生效换版对列表,eligible=路径表)。路径表是编号到允许路径列表的字典。提前按工单优先级排序，候选与完整摘要求交，保持去重后的原次序。未列编号得到空列表。b.rejected 记录未在盘点中或不匹配的候选。eligible 仅用于从已盘点内容中选源，不能替代 skip。换版对的两端可用无歧义的原件别名。
- `values,refs=b.describe(ident,candidates,missing=["待补"])`。每个编号调用一次，候选格式同 v.decide。返回字段到值、字段到第一条获选出处路径的两个字典。原始决策保存在 manifest.json 的 bindings 中，包括未决原因和同级并列出处。b.values(ident) 再取一次。b.search(where,latest=True,available=True) 返回排序的编号，默认只查现行且有获准实物者，字段类型和值都要相同，冲突和空白不算命中。
- b.spare(编号) 假定本组所有编号的首份来源同时丢失，可传 lost 覆盖。v.recover(摘要,dst,eligible=可用路径列表,lost=丢失路径集合) 限制选源。默认按列表次序，额外传 key 才重排。无候选不创建恢复文件。
- b.check 可用 source、latest、metadata、evidence、backup 指定要核对的列。metadata 与 evidence 对应 b.describe 的两份字典。自定义状态不自动裁定。sources 默认比较全部来源，不限顺序，ordered=True 要求顺序一致。明确传 expected=登记表 才逐个核对缺件和仅编目记录。可分别核对索引和恢复表。这些检查比对登记决定、来源与回执，不会再次解读外部业务规则。用 `python3 -B tests/field_quality.py` 复现 12 种记录错误与干净对照。

### 历史截点与交付范围

`v.asof(rows,key,effective,cutoff,recorded=None,known=None,end=None,keep=None,rank=None,label="")` 按键返回获选行的字典。rows 是表路径或行迭代器。key 可为单列、组合列元组或函数。effective、recorded 和 end 传列名或函数。先按 keep 过滤，再按接收时间不晚于 known、生效时间不晚于 cutoff 且失效时间晚于 cutoff 选择。日期与时间戳不可混用，带时区的时间戳按 UTC 比较。同一键默认取生效时间最大者，自定义 rank 完全替代默认排序，冲突须明确优先级。撤回若阻断旧记录，需作为一个事件进入排序。manifest.json 的 snapshots 记录候选数、筛除统计和前 500 个胜出位置，位置按传入数据行从 1 开始，原表的物理行另用 table(lines=True) 取证。

`v.cover(expected,actual,key=None,label="",strict=True)` 把两组预期与观察值按 JSON 内容和次数对照，忽略外层顺序。key 仅作用于实际条目，可为列名、列名元组或函数。默认不符抛出 ValueError。strict=False 时只返回诊断信息，缺失与额外各取最多 10 种示例。预期集合由执行者从原始任务推导，用同一份交付反推预期无法发现漏项。记录写入 manifest.json 的 checks。

`v.pack(name,members,generated=True,expected=names)` 在复制件之外接纳本次 v.write 的文件。若包内外版本有变化，必须重新生成 ZIP 并检查。包内成员与外部文件的对应关系见 manifest.json 的 packages。verify 同时重读归档成员并核对摘要。工具不会决定外发许可。大包需要足够磁盘与内存。复现见 tests/snapshots_test.py，标准清册配置见 BATCH.md。

### 保留原始字段，区分取件途径

- CSV、TSV 的 `v.table(p,strip=False)` 保留解码后字段内的 CRLF、首尾空白和前导零。默认 strip=True 仍去除单元格外侧空白且换行统一为 LF。表头两种模式都会去除外侧空白。要保留文件字节用 copy 或 copy_control。JSONL 以实际换行分隔，Unicode 段落分隔符仍保留在字段中。
- `v.copy_control(src,dst)` 仅当工单要求原样留存管理表时使用，记录 control 动作，不改变输入分类。不能复制 task.md 或 case.json。按动作统计时筛选 v.ops 中的 op。
- `v.restore(stored,dst,checksum)` 仅从本次 v.copy 已落库的路径取件，按明确的完整摘要核对，恢复操作保留 from_archive 和原始来源 src。需先按业务规则确认登记号、版本、授权及当次任务要求。按输入副本恢复用 v.recover。
- `v.pack("send.zip",members,inline={"index.csv":csv_text},expected=all_names)` 可在不生成额外散件的情况下加入仅包内使用的清单。字符串按 UTF-8 编码，字节直接保留。自定义清单需先核对字段与允许范围。verify 同时复核 inline 的摘要及成员字节数。例子及负例见 tests/handoff_test.py。

### 独立复核及修复

在支持的契约下，finish 校验实物和来源后，通过 ledger.py 另行读取原表、重算有效登记、换版链、清单覆盖和应答。CSV 行解析、版本解析、查询候选枚举与执行侧分开。两侧共享底层文件读取、输入盘点、标签解析、别名解析与声明的业务规则。错误的规则选择可能使两侧同时出错。命令行 verify 针对字节一致性，不能单独证明业务完成。

* 未显式声明时，仅对可识别的标准表头及字段做提示。完整业务核对需使用 batch 或 declare。未约定的业务字段不做推断。依据不全、输入读取异常、版本环、同优先级冲突或表合计超出 32 MiB 的复核预算时，查看 review、unverified、reason、warnings 或执行错误，按原工单处理。
* 默认只检查。若规则及权限明确，使用 `v.finish(r,repair=True)`。仅当源文件及写入回执均通过校验、规则已声明、相关字段可确定时，才尝试重建当前运行产生的结果记录、索引和日志。不能补造缺件，不能改原文件。冲突索引、陌生列、未授权字段或被外部修改的清单须人工复核。修复不代替对 status、issues、自由文本和额外业务要求的复查。
* `_vault/audit.json` 中 reconciliation 为 consistent、review、repaired 或 unverified，检查范围见 fields；没有识别出标准契约时本段可能不存在。findings 为修复前差异，repairs 中的摘要针对规范化 JSON 内容。工作目录 revisions/ 保存本次修复的前后记录。请按数据权限保管工作目录。单文件写入使用原子替换，多文件更新不保证断电时的事务原子性。
* 用 `python3 -B examples/reconciliation/run.py /tmp/av21-review` 在新目录建立演示，打开 after/output/_vault/REVIEW.html 看六条差异。页面也能按编号查看版本去向。用 `python3 -B tests/ledger_test.py` 验证差错、拒绝覆盖及冲突处置。

### 交付记录交叉核对

`finish` 在实物一致性核验通过后，尝试把 `v.write` 产生的 index.json 和 operations.jsonl 与 v.ops 比较。单个文件超过 8 MB 时提示跳过。只读取指定输出，不追读日志中的路径，不改写业务字段。最多保留 30 条此类提醒。

* 列表索引须含 sha256 和 library_path，或含 path 与 sources 或 source_paths。核对目标、摘要及列出来源的字节一致性。result.json 中同形的 catalog 列表也会检查。
* 日志认 op、src、dst、sha256 或 action、source、target、sha256。对 copy 和 restore 比较动作与实际复制路径。识别到标准契约时，也对已识别复制记录或空日志核对目标出现次数。其他动作按工单判断。
* 字段检查依据列表中的单条对象模板，或 index_entry_fields、operation_fields 的字典键。非标准名称、动态字典、自行写入的文件和自由文本规则无法保证覆盖。提醒可能需要人工判断。核对通过不证明来源列表完整或换版结论正确。

### 数值和行号如何核对

```python
for line, row in v.table(p, lines=True):
    if row["year"] == "2019":
        print(line, row)
```

行号从 1 起，计入开头的井号注释、空行和表头。CSV 引号中的换行属于同一条记录。读表时用记录起始行，登记与更正的 data_row 仍按数据记录从 1 开始计数。XLSX 不提供文本物理行号。

对使用 `v.metadata` 取证且来源唯一匹配的标准索引，工具核对同名字段、关键出处和清除项。值经单位换算、格式化等处理后可能收到提示，应核实业务规则。注册行以同一主键定位。序号字符串支持 reg:3、fix:2、text:8 等位置。上游字段名重新映射、来源无法唯一定位或脚本直接读文件时，检查可能不覆盖。

若 case.json 的 queries 是对象列表，每条用 query 或 id 标识问题并给出 value_column，result.json 的 answers 按问题标识记录 value、id、line，且 index.json 提供相应 id 与 path，可对 CSV/TSV 直接读数进行复核。工具先按复制回执找到原件，重新核对起始行、列、数值和能匹配的同名定位条件。对已被替代的版本会提醒核对。证据记入 manifest.json 的 citations，状态包括 matched（对应位置核对一致）、no_claim（未给出数值）、review（有疑点）和 unverified（未核验）。不适合推导或换算值。查询复读总上限为 16 MiB，未提供 where 的单项引用仅核对指定单元格。复合筛选的适用范围如下。

### 复合条件下如何判断答案是否唯一

先按工单确定资料类别、日期和生效版本。selected 的键为资料编号，值为同一口径下选定的实物路径，每个编号只放一条路径，不把备份当作第二次观测。

```python
hit, reason = v.lookup(selected, "reading",
                       {"station": "002", "year": 2023}, missing=["NA"], number=True)
```

where 的全部条件需要同时成立，字符串保留首尾空白和前导零，数字按数值比较。表头去除外侧空白。关键值留空或命中 missing 中指定的标记时排除，合法的零保留。多行即使读数相同也不能自动选第一条。查询返回 no_match 表示找不到相应记录，missing 表示值均缺测，ambiguous 表示至少两条有效记录，invalid 表示唯一值无法转换为有限浮点数。number=False 保留原始字符串。缺列或文件损坏应另外处理。复杂表达式、单位换算和跨表聚合由调用者完成。

对明确声明非空 where 的直接查询，工具会在收尾时根据 index.json、复制回执、current 和可选的 kind 重新枚举候选行，使用同一套类型比较规则。只有在相关表均被识别和读完时才检查唯一性。检查仅覆盖索引中声明的候选范围，登记和版本决策本身还需按原工单核实。当前表不可读、索引不完整、超出复读预算时可能无法核验。结论不替代对数据质量的科学判断。索引使用 id 或 doc_id、path 或 library_path，并指向工具记录的复制目标。

在检索结果详情中，valid_rows 给出有效候选数，skipped_cells 给出排除的缺测单元格数，locations 最多列出五处位置。条件 dict 下出现重复却仍选一条、唯一有据却留空、缺测标记当读数、值对但行号错都会提示。没有明确 where 的旧式查询仍按原版做指定行检查，无法据此断言只有一个候选。

请只在确认文件为可解码的文本或支持的文档时调用 v.text。v.sources() 默认包含 ZIP 外壳。需要只读成员时使用 v.sources(containers=False)，不要直接把每种实物都当作文本。

查询后立即读取 `v.last_lookup`。reason 为原因码，explanation 含简短中文说明。valid_rows 和 skipped_cells 分别记录有效行和被排除的行数，locations 和 excluded 各保留前五个编号与物理起始行号。下一次查询会更新它。需要多次查询的记录时请逐次保留。

同一 Vault 对象会在查询时复用已解析的小表，按文件路径缓存。总计最多 4 MiB 源字节、4 万行、20 万单元格，超过限额的新表照常读取但不缓存。缓存仅供 lookup 使用。v.table 独立返回新对象。finish 先查输入有无变动，随后独立复读相关表核查引用。查询期间必须保持输入只读。

### 交接人怎么使用浏览器

打开输出目录里的 `_vault/REVIEW.html`。页面模板须随 Skill 安装，生成的页面独立运行，离线可用。筛选编号、标题、输入路径或摘要，在检索结果中核对来源。模拟功能只改动内存中的对照清单，返回封存记录即可退出。实际复核时选择有权查看的**交付目录**，使用支持目录选择和 Web Crypto 的浏览器。核对读取目录中除 _vault 外的文件，在浏览器计算 SHA-256，单文件超过 64 MiB 时标未核验。请勿选择原始资料或混有私密文件的上级目录。清单外文件一并列出。页面无法替代可信签名，分发前请核对其中的路径、问题及引用值是否允许共享。页面数据超过 12 MiB 会跳过生成并记录提醒。命令行 verify 仍可独立使用。

## 4. 输出字段字典

`result.json` 的字段由工单契约决定。只核对模式保留脚本提交的业务值，显式修复见上节。审计信息单独写在 `_vault/audit.json`：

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

`_vault/manifest.json`：`scope`、`inputs[]`（path、sha256、bytes、archive、stored_as）、`controls[]`、`outputs[]`（path、sha256、bytes、origin、kind）、`operations[]`、`not_opened[]`、`read_errors[]`、`not_recovered[]`。`outputs[].origin` 最多展示 20 条同摘要路径，完整反查用 `inputs[].stored_as`；`kind` 为 copy（与某个输入逐字节相同）或 deliverable（生成的清单、索引等）。另有 `closed_by`（finish 或 seal）和 `notes[]`。`result_sha256` 记录主结果摘要，`field_evidence[]` 保留字段取值、候选出处及冲突。`verify` 核对主结果和其他业务文件。指定 `--src` 时还核对任务说明、登记表等依据及范围内的来源文件。它核对字节一致性，无法判断业务结论，也无法发现有人同时重写了文件和对应的校验记录。

`_vault/manifest-sha256.txt`：每行「SHA-256、两个空格、相对输出根的路径」，覆盖 `_vault/` 以外的全部交付文件（含 result.json，路径含换行或反斜线时不列）。这是 `sha256sum` 和 BagIt（RFC 8493）清单用的格式，在输出目录里执行 `sha256sum -c _vault/manifest-sha256.txt` 就能复核，不需要本工具。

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

### 字段来源与冲突

先确定哪几份材料有权更改哪几个字段。下例适用于工单规定按生效日期覆盖台账、只从正文补缺的情况。表格中一行修改一个单元格。

```python
rows = v.register(
    "登记.csv", "编号",
    patches=("更正表.tsv", "代码", "对应列", "新值"),
    keep=lambda r: r["签批"] == "通过" and r["日期"] <= cutoff,
    order="日期", clear="删除"
)
row = rows[doc_id]
vals, refs = v.metadata({"author": ["作者", "撰稿"]}, row, p, missing=["待核", "TBD"])
```

`keep` 决定采用哪些更正行。`order` 可填列名或函数，按单元格选最大优先级。日期用格式统一的 YYYY-MM-DD，数值序号要传 `order=lambda r: int(r["批次"])`。未给 `order` 时所有保留行同级。最高优先级并列且值不同时会拒绝写入，避免依赖表格行序。重复登记主键、未知编号或字段、修改主键也会报错。未指定 `keep` 时默认使用全部更正。空白更正沿用缺项逻辑，工单要求忽略空白更正时在 `keep` 中排除。若列名不同或同日需要多级裁决，请按原工单显式指定或另行处理。

`row.origins[列名]` 指向选中值，采用更正时含原登记位置 `previous`。将行对象本身传给 metadata 才能保留更正出处。显式清除值须由调用者通过 `clear` 定义，清除后值为 None，保留来源，禁止下级补回。指定 `missing` 会替换默认占位词集合。

只有登记表和正文时也可以直接查询。

```python
rule = {"year": ["年份", "year"], "authors": ["作者", "编写", "author"]}
vals, refs = v.metadata(rule, ("登记.csv", "编号", doc_id), p)
```

* 每个来源可为登记行对象、文本路径，或由表格路径、主键列名、主键值组成的三元组。表格通过 `v.table` 读取，必须只匹配一条记录。正文读取冒号或等号标记的单行字段，`#` 表示 Markdown 标题。对复杂 BibTeX 请用 `v.bib` 并核对原文。
* `vals` 保存字符串或 None。空白和已知占位词跳过。取值来源顺序由调用者指定，同一来源多个不同有效值时留空并提醒。多来源不同时按次序取值，同时提醒。表格位置中的 `data_row` 从 1 开始计数，跳过表头和空行。正文位置中的 `line` 指提取文本的行号。位置保存在 `refs` 和清单中，缺证时 `refs` 对应键为空。
* `field_evidence` 的每一组包含来源和字段。字段状态有 `selected`、`missing`、`ambiguous`、`priority_conflict` 和 `cleared`。候选值按来源顺序排列。只把工单要求的证据填回业务 JSON。字段转型、作者拆分、换版决策、冲突处置仍须按工单执行。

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
| 别名冲突、循环或悬空 | `resolve` 和 `facts` 标出 | 由脚本按工单登记 |
| 复制中断或磁盘写满 | 删除半成品，抛出错误 | 草稿保持 partial |
| 复制后回读摘要不符 | 删除目标并报错 | 同上 |
| 目标已有不同内容的外来文件 | 不覆盖，报冲突 | 需改目标或移走外来文件 |
| 上次运行留下的旧复制件 | 摘要仍是工具所写时替换或清理 | `audit.json` 的 `stale_outputs_removed` |
| 元数据缺失 | `fields` 不返回该键 | 由脚本写 null 并登记 |
| PDF 没有文字层（扫描件）或用了读不出的嵌入字体 | `facts` 和 `docinfo` 的 note 写明，正文为空 | 由脚本按工单登记，不从文件名猜 |
| PDF 加密、Office 文件损坏 | 照常盘点和复制，正文为空，note 写明原因 | 同上 |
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
- 只展开 `.zip`。tar、7z、rar 按普通文件管理；Office 文档（本身也是 zip）不当作压缩包展开，而是读出正文。
- PDF：装了 `pdftotext` 时用它提取正文；没有时用标准库读取，只认简单字体画出的文字，扫描件和多数中文嵌入字体读不出（会写明原因）。不做 OCR。文档属性取自信息字典（含对象流里的）。
- Word、Excel、PowerPoint（.docx、.xlsx、.pptx）：读段落、表格行、工作表的缓存值和幻灯片文字，以及 docProps 里的属性。不计算公式，不读宏、批注和修订记录。旧的 .doc、.xls、.ppt 按字节管理。
- 图像、音视频、数据库文件按字节管理，不解析内容。
- 文档读取有上限，防止畸形或恶意文件拖垮盘点：标准库只解析 8 MB 以内的 PDF，单个内容流解压到 16 MB、一份 PDF 合计 64 MB 为止；Office 的单个 XML 部件超过 16 MB 不解析；一个工作表最多读 10 万行，超出时 `docinfo` 的 note 写明，`table()` 报错。标准库每个 PDF 内容流最多分析前 4 MB，可能漏掉后段。
- 编码识别限于 UTF-8、UTF-16、UTF-32、GB18030。很短的 GBK 文本如果恰好也是合法的 UTF-8，通常优先 UTF-8，表格单元格以孤立组合符号开头时尝试 GB18030。两者均合法时仍可能判错；Big5、Shift-JIS 等不识别，会被当作二进制。
- 范围自动识别依赖 case.json 的键名，键名不常见时要用 `--skip`、`--only`、`--control` 指明。
- 读取禁读路径的行为只能由工具自身保证；脚本里另用 `open()` 去读，工具管不到。
- `fields` 和 `bib` 是轻量解析，遇到多行值或嵌套结构请直接读原文。
- 转码件、残缺件、相近文件的比较只覆盖不超过 2 MB 的文件。
- 不改变文件系统权限，不处理需要口令的资料。

## 8. 维护

- 版本号在 `archive_engine.py` 的 `VERSION`。改动后跑 `python3 tests/guard_test.py`（183 项检查，含十五种契约形状，全部在临时目录里进行，并重跑 `examples/handoff-mini`）和 `python3 vault.py demo`，再运行 `python3 tests/portability.py` 检验同一示例的六种编码组合。用 `python3 tests/records.py` 验证 10 个交付记录差错和一份正常对照。再执行 tests/provenance.py、tests/citations.py、tests/selection.py 核对字段、数值引用和多条件查询。tests/cache.py 检查缓存、隔离及收尾独立复读。最后用自己的工单和评分器回归。
- `examples/handoff-mini/` 可以当模板改成自己的题目：换掉 `input/`，改 `run.py`，把新结果存成 `expected/result.json`。
- 行为约定的优先级：工单规则高于本手册，本手册高于工具默认值。
- 新增能力前先在一份没见过的工单上，用同一输入对比「不用工具」和「用工具」的首次交付，再决定是否保留。
