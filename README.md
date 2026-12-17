# archive-vault 20.0

科研资料库入库、版本管理与归档 Skill。给一批文件、登记清册和交接规则，工具可以按内容归档、重建索引、恢复失联文件，再按原始依据检查交付中的遗漏。

[北大专场学术效率赛第六期，科研资料库与文件管理](https://play.bohrium.com/challenge/challenge-2bfd9194)

版本 [v20.0.0](https://github.com/ChenYvhang/pku-efficiency6-archive-vault/tree/v20.0.0)

Attempt ID 待分配。本版本尚未取得平台成绩。

## 先看一个错误的交付

假设交接时把旧表 A 列为现行，漏掉新表 B 的索引，读数也跟着从 B 的 0.57 变成 A 的 0.50。所有实物字节都完好，校验和能通过。谁来发现记录错了？

只需 Python 3.9 以上，不需要联网、模型凭据或第三方 Python 依赖。以下示例自行生成模拟数据，目标目录须尚不存在。

```sh
python3 -B examples/reconciliation/run.py demo-output
python3 -B vault.py verify demo-output/after/output --src demo-output/after/input
```

打开 `demo-output/after/output/_vault/REVIEW.html`，在“核对差异”中检查六条差异，再看“版本去向”和“检索结果”。也可下载[此次演练的独立交接页](validation/REPAIR.html)后离线打开。

| 目录 | 可验证的内容 |
|---|---|
| reference | 正确对照 |
| before | 索引、版本、答案、恢复来源、日志中存在差异，实物摘要仍通过 |
| after | 按声明的规则重建三份记录文件，结果与干净对照逐字节相同。修订前后内容保存在工作目录 revisions/ |

## 安装与使用

把整个仓库作为一个 Skill 目录加载。按 [SKILL.md](SKILL.md) 确认工单权限，再运行 `python3 vault.py brief`。默认使用 /input、/app/work 和 /app/output，其他环境可分别传 --src、--work 与 --out。独立批次使用独立的工作目录和输出目录。

* [批量执行](ingest.py) 按用户给出的模板、字段和有效期解析登记、更正、换版与别名。非标准工单可逐件调用。
* [业务复核](ledger.py) 重新读取管理表，核对索引、版本、覆盖、查询与回执。默认只提醒，声明规则并显式指定 repair=True 后才尝试修复。不会找同名文件替代丢失的原件。
* [参考手册](REFERENCE.md) 包含输入范围、权限、格式、调用方式、故障处置及限制。[作品说明](SUBMISSION.md) 包含实测结果、比较与不足。
* [最小工单](examples/handoff-mini) 展示原始任务、资料、参考脚本和示例输出。压缩包只支持 ZIP，扫描件不提供 OCR。独立核对和执行共享文件读取及部分解析代码，规则选错时仍可能出现共同错误。

## 如何复核测试结果

```sh
python3 -B tests/ledger_test.py
python3 -B tests/guard_test.py
python3 -B tests/selection.py
```

随包合成测试可重现 15 次错误检测、15 次确定性修复及 7 个保护对照。三类交接工单中，普通标准库组与加载组的脚本都通过九批复跑。加载组的现场脚本合计少 80.4%，各次终端输出波动很大。不能据此声称模型速度或首次正确率领先。详见[脱敏测试记录](validation/measurements.json)和[案例、方法与限制](validation/README.md)。

交接页、日志和工作记录可能含有授权路径与资料值。只向有权限的人分享自己的交付。仓库中的示例、姓名和测量值均为模拟材料。
