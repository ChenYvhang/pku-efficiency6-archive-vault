"""Compact intake without opening materials or dropping any record."""
import json,sys
from pathlib import Path
root=Path("/input")
for name in ["task.md","case.json"]:
    if (root/name).is_symlink():raise ValueError(name)
case=json.loads((root/"case.json").read_bytes())
print((root/"task.md").read_text(encoding="utf-8-sig"))
def render(data):return json.dumps(data,ensure_ascii=False,separators=(",",":"))
print("case.json · 表格行依列名排列。Job().case 是原始对象。")
def compact(schema):
    if isinstance(schema,list):return [compact(s) for s in schema]
    if not isinstance(schema,dict):return schema
    if set(schema)=={"type","required","properties","additionalProperties"} and schema["type"]=="object" and schema["additionalProperties"] is False and isinstance(schema["properties"],dict) and isinstance(schema["required"],list) and all(isinstance(k,str) for k in schema["required"]) and set(schema["required"])==schema["properties"].keys():
        return {"全部必填且无额外键":{k:compact(v) for k,v in schema["properties"].items()}}
    return {k:compact(v) for k,v in schema.items()}

for key,value in case.items():
    if key=="output_contract" and "--full" not in sys.argv:
        value=compact(value)
    if ("--full" not in sys.argv and isinstance(value,list) and len(value)>2
        and isinstance(value[0],dict) and value[0] and all(isinstance(row,dict) and row.keys()==value[0].keys() for row in value)):
        columns=list(value[0])
        matrix=[[row[k] for k in columns] for row in value]
        small=render({"columns":columns,"rows":matrix})
        print(key,small if len(small)<len(render(value)) else render(value))
    else:print(key,render(value))
if "--code" in sys.argv:
    print("kit.py")
    print(Path(__file__).with_name("kit.py").read_text(encoding="utf8"))
