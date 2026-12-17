"""示例脚本：用 vault.py 完成 examples/handoff-mini 这张工单。
用法：python3 run.py [输入目录] [输出目录] [工作目录]   （缺省：本目录的 input，以及临时目录）"""
import sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))          # 评测环境里写 "/skills/weekly-skill"
from vault import *

tmp = Path(tempfile.mkdtemp())
src, out, work = (sys.argv[1:4] + [None] * 3)[:3]
v = Vault(src or HERE / "input", out or tmp / "output", work or tmp / "work")
case, R = v.case, v.draft()

register = v.table("admin/register.csv")
R["catalog"], R["issues"], aliases = [], [], {}
for row in register:
    found = v.find(row["sha256"])                 # 大写、空白都不影响；没有实物就是 []
    if not found:
        R["issues"].append(f"{row['id']} 登记摘要没有吻合的实物，未落库")
        continue
    name = found[0].rsplit("/", 1)[-1]
    done = v.copy(found[0], place(case["library_layout"], 类别=row["类别"], id=row["id"], 源文件名=name))
    meta, origin = v.metadata({"authors": "编写", "year": "年份"}, found[0])
    R["catalog"].append(dict(id=row["id"], library_path=done["dst"], sha256=done["sha256"], source_paths=found,
                             authors=[a for a in (meta["authors"] or "").split("；") if a], year=meta["year"]))
    aliases.update({p: row["id"] for p in found})

notice = "admin/notice.md"                        # 版本关系只按通知：M2 取代 M1
ids = {c["id"] for c in R["catalog"]}
R["versions"] = [dict(id=i, state="superseded" if i == "M1" else "current",
                      superseded_by="M2" if i == "M1" else None, basis=notice if i in ("M1", "M2") else None)
                 for i in sorted(ids)]

R["recovery"] = []
for link in case["broken_links"]:
    got = v.recover(link["sha256"], "recovered/" + link["old_path"])
    R["recovery"].append(dict(link_id=link["link_id"], status="recovered" if got else "not_found",
                              restored_to=got["dst"] if got else None))
    if got:
        aliases[link["old_path"]] = next(c["id"] for c in R["catalog"] if c["sha256"] == got["sha256"])
    else:
        R["issues"].append(f"{link['link_id']} 按摘要找不到实物，未恢复，未用其他文件顶替")

R["skipped"] = [dict(path=s["path"], reason="工单声明禁读，未打开") for s in v.skipped]
v.write("index.json", dict(aliases=dict(sorted(aliases.items()))))
v.write("operations.jsonl", [dict(op=r["op"], src=r["src"], dst=r["dst"], sha256=r["sha256"]) for r in v.ops])
R["status"] = "partial" if R["issues"] else "complete"
v.finish(R)
