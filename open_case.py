"""Read only the two instruction files. Show a schema and one example for repetitive data."""
import json,sys
from pathlib import Path
root=Path("/input")
for name in ["task.md","case.json"]:
    if (root/name).is_symlink():raise ValueError(name)
case=json.loads((root/"case.json").read_bytes())
print((root/"task.md").read_text(encoding="utf-8-sig"))
def render(data):return json.dumps(data,ensure_ascii=False,separators=(",",":"))
print("case.json · 完整对象在 Job().case。表格只展示首条，必须用脚本遍历全表并逐项核对权限。")
def controlled(obj):
    if isinstance(obj,list):return any(map(controlled,obj))
    if isinstance(obj,dict):
        return any(k.casefold() in {"access","permission","permissions","clearance","forbidden","sealed","restricted","deny","grant","grants","rights","授权","许可","权限","禁读","封存"} or controlled(x) for k,x in obj.items())
    return False

for key,value in case.items():
    if ("--full" not in sys.argv and isinstance(value,list) and len(value)>2 and all(isinstance(r,dict) for r in value)
        and not controlled(value)
        and not any(x in key.casefold() for x in ("rights","access","grant","clearance","restrict","forbid","skip","sealed","deny","permission","auth","policy","rule","control","contract","schema","权限","禁","规则"))):
        print(key,len(value),"rows",render(value[0]),"extra keys",render(sorted(set().union(*value)-value[0].keys())))
    elif (isinstance(value,list) and value and all(isinstance(r,dict) for r in value)
          and controlled(value) and "--full" not in sys.argv):
        # Keep every key and value including nested path descriptors and exact permission changes.
        print(key,"完整记录",render(value))
    else:print(key,render(value))
if "--code" in sys.argv:
    print("kit.py")
    print(Path(__file__).with_name("kit.py").read_text(encoding="utf8"))
