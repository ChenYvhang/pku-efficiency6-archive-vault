# Archive Vault 26.1 · 科研资料库与文件管理

[Skill 入口](SKILL.md) · [使用方法、最小示例与实测](SUBMISSION.md) · [高级归档指南](full/GUIDE.md)

这是第六期第一题的 V26.1 独立版本，保留原版清册预览、字段分组、版本选择和交付回读逻辑。根目录下的参赛文件与该版本提交包一一对应。仓库主分支保留 [V27](https://github.com/ChenYvhang/pku-efficiency6-archive-vault/tree/v27.0.0)。

## 离线使用

在仓库根目录以 Python 3.9 或以上运行 `python3 -B vault.py --test`。示例在临时目录中处理合成资料，成功时输出 ok。主入口按工单从 /input 读取任务，以 /app/work 为工作目录。最终结果交付到 /app/output。

- [open_case.py](open_case.py) 预览工单与清册。普通长表只展示样例和补充列，脚本须逐行处理原始数据，权限检查须先于材料读取。
- [kit.py](kit.py) 提供分组、唯一性检查、选版、归档、复读和结果对账。业务依据仍由具体工单决定。
- [兼容工具](VAULT.md) 和 [高级接口](full/REFERENCE.md) 分别用于独立小批次任务和多阶段交接。脚本与核验单可能包含内部路径，分享前先检查权限。
