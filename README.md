# archive-vault：科研资料库入库与修复 Skill

北大接招学术效率赛第六期，「科研资料库与文件管理」一题（The Playground，`challenge-2bfd9194`）的参赛作品。

它处理这样一类工单：给定一批只读资料、几份管理依据（登记表、别名表、换版通知）和一份输出契约，把资料按约定目录实际落库，建索引，按校验和恢复失联文件，回答检索问题，并交出别人能独立复核的清单和交接说明。

## 文件

| 文件 | 用途 |
|---|---|
| [SKILL.md](SKILL.md) | Skill 入口：三个动作、脚本模板、接口的全部行为 |
| [vault.py](vault.py) | 全部实现。Python 3.9 及以上，只用标准库，不联网 |
| [REFERENCE.md](REFERENCE.md) | 命令行、接口表、输出字段字典、目录与命名规范、异常处置表、限制 |
| [SUBMISSION.md](SUBMISSION.md) | 作品说明：好任务、好作品、好效果，含与基础 Agent 的对照数据和局限 |
| [examples/handoff-mini](examples/handoff-mini) | 一张示例工单：输入、解题脚本、示例输出 |
| [tests/guard_test.py](tests/guard_test.py) | 回归测试 |

## 试一下

```sh
python3 vault.py demo
python3 examples/handoff-mini/run.py examples/handoff-mini/input /tmp/mini/out /tmp/mini/work
cd /tmp/mini/out && sha256sum -c _vault/manifest-sha256.txt
python3 tests/guard_test.py
```

`demo` 和示例工单用的都是合成材料，输出是示例，不是比赛正式案例的结果。

## 作为 Skill 使用

把本目录放到 Agent 的 Skill 目录下（比赛环境是 `/skills/weekly-skill`），Agent 读 `SKILL.md` 后按三个动作执行：先运行 `vault.py facts`，再按模板写一个脚本，最后看 `finish` 打印的收尾报告。

## 说明

- 对照数据、适用范围和已知局限见 [SUBMISSION.md](SUBMISSION.md)。本地对照里没有测出结果正确性上的增益，测出的是模型请求数更少、交付可独立复核。
- 平台成绩以比赛平台公布的为准，本仓库不自报分数。
