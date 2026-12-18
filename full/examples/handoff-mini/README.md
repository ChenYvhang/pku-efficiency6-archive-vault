# 示例工单 handoff-mini

一张很小的合成工单，用来演示完整流程，也可以当作回归用的题目。它不是比赛的正式案例。

- `input/`：工单（task.md、case.json）、依据（admin/）和资料（materials/）。里面有一份改名副本、一组同名不同内容的文件、一个大写的登记摘要、一个没有实物的登记条目、一条能找回和一条找不回的断链、一个禁读目录。
- `run.py`：用 `vault.py` 完成这张工单的脚本，四十行左右。
- `expected/result.json`：这个脚本产生的业务字段（示例输出）。

```sh
python3 ../../vault.py facts --src input --out /tmp/mini/out --work /tmp/mini/work   # 看全部事实
python3 run.py input /tmp/mini/out /tmp/mini/work                                    # 落库并打印收尾报告
python3 ../../vault.py verify /tmp/mini/out --src input                              # 独立复核
```

`tests/guard_test.py` 会重跑这个示例，并把结果和 `expected/result.json` 逐字段比较。
