# Archive Vault · 科研资料交接

[Skill 入口](SKILL.md) · [完整说明与合成示例](SUBMISSION.md) · [V27 实测记录](validation/README.md) · [版本审计与批量操作](full/GUIDE.md)

**v27.0.0**　把多处登记的资料交给下一位研究者。按工单确定版本与权限，按实际字节查找相同副本。保留每个登记号，交付后能复核原件、压缩成员和恢复件。

## 本地试用

下载此版本并进入仓库根目录。Python 3.9+，仅用标准库，无需联网。

```sh
python3 -B validation/quick_demo.py
```

演示在临时目录生成两个同内容文件和一个 ZIP 成员，检查错误版本是否在写入前被拦截。随后故意从核验单删去一条来源。即使归档对象完好，复核也应报出漏记。示例映射两个沙箱路径，无需配置真实资料库。

## 处理一批材料

1. 阅读 [SKILL.md](SKILL.md)，按 [最小调用示例](SUBMISSION.md#好作品) 指定只读输入、任务工作区及空输出目录。用 [open_case.py](open_case.py) 查看工单，不预读材料。
2. 用 [kit.py](kit.py) 对照本批实际签发记录、清册与授权。重复登记和同字节实物分开处理。所有原件与交付物按 SHA-256 核对。
3. 用 [recheck.py](recheck.py) 复核可信清单和交付目录，重新授权后才加 `--src`。权限、证据优先级与无法判断的情形需在任务结果中写清。不要公开真实资料路径和核验单。

| 按需选择 | 说明 |
|---|---|
| 工单适配 | [主模块](kit.py) 与 [实测对比](validation/README.md) |
| 旧版小工具 | [兼容接口说明](VAULT.md)，自检用 `python3 -B vault.py --test` |
| 多批次维护 | [方案](full/GUIDE.md)、[字段字典](full/REFERENCE.md)、[模板](full/BATCH.md)、[小型交接样例](full/examples/handoff-mini/README.md) |

从 v20 升级时，高级工具的导入目录移到 [full/](full/)，请独立调用。旧版本仍在 [v20.0.0](https://github.com/ChenYvhang/pku-efficiency6-archive-vault/tree/v20.0.0)。提交问题时请提供最小合成例、预期与实际行为，不要附真实受限资料。
