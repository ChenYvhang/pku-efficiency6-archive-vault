"""Rebuild file identities from the permitted inputs and administrative tables.

The checker never treats the delivered index, version map or answer set as ground truth.
It accepts standard output contracts. Unrecognised policies are left for human review.
"""
import csv
import io
import json
import hashlib
import math
import re
from collections import defaultdict, Counter
from decimal import Decimal,InvalidOperation
from datetime import date
from pathlib import Path


def require(ok, message):
    if not ok:
        raise ValueError(message)


def profile(v):
    spec=v._spec()
    if not isinstance(spec,dict):
        return None
    if "result.json" not in spec:
        # Some tickets name the files separately from the field dictionaries.
        output=spec.get("required_outputs",spec.get("files"))
        if isinstance(output,list) and all(isinstance(x,str) and x for x in output) and len(output)==len(set(output)):
            output=dict.fromkeys(output)
        if not (isinstance(output,dict) and {"result.json","index.json"}<=output.keys()
                and isinstance(spec.get("result_fields"),dict)
                and isinstance(spec.get("index_entry_fields"),dict)):
            return None
        expanded=dict(output)
        expanded["result.json"]=spec["result_fields"]
        expanded["index.json"]=[spec["index_entry_fields"]]
        if "operations.jsonl" in expanded and isinstance(spec.get("operation_fields"),dict):
            expanded["operations.jsonl"]=[spec["operation_fields"]]
        spec=expanded
    idx=spec.get("index.json")
    if not (isinstance(idx,list) and len(idx)==1 and isinstance(idx[0],dict)
            and {"id","sha256","path","sources"}<=idx[0].keys()
            and isinstance(spec.get("result.json"),dict)):
        return None
    if not isinstance(v.case.get("register"),str):
        return None
    return spec


def defaults():
    return dict(key="id",checksum="SHA256",category="类别",layout=None,extent="year",
                fixes=("id","字段","值","日期","批准","Y"),
                changes=("旧号","新号","日期","状态","生效"),clear=None,
                containers=False,meta={},missing=None,aliases=None,number=True,header_only=False)


def declare(v,layout,settings):
    """Bind the decisions supplied by the work order, not an answer key."""
    import copy
    r=defaults()
    require(profile(v) is not None,"batch requires a result.json map and index.json row template with id, sha256, path, sources")
    require(isinstance(layout,str) and layout.strip(),"layout template required")
    require(not set(settings).difference(r), "unknown policy key "+str(set(settings).difference(r)))
    r.update(copy.deepcopy(settings))
    r["layout"]=layout
    require(isinstance(r["meta"],dict),"meta must map output keys to labels")
    require(all(isinstance(r[k],bool) for k in ("number","containers","header_only")),
            "use JSON booleans for number, containers and header_only")
    require(all(isinstance(r[k],str) and r[k].strip() for k in ("key","checksum","category","extent")),
            "column names must be non-empty strings")
    def labels(xs):
        return isinstance(xs,(list,tuple)) and all(isinstance(x,str) and x.strip() for x in xs)
    for key,size in (("fixes",6),("changes",5),("aliases",2)):
        if key=="aliases" and r[key] is None:
            continue
        require(labels(r[key]) and len(r[key])==size,f"{key} requires {size} strings")
    require(all(isinstance(k,str) and k.strip() and vv and labels([vv] if isinstance(vv,str) else vv)
                for k,vv in r["meta"].items()),"meta requires a label or list of labels per field")
    require(r["missing"] is None or (isinstance(r["missing"],(list,tuple,set,frozenset))
            and all(isinstance(x,str) for x in r["missing"])),"missing must be an array of strings")
    require(r["clear"] is None or isinstance(r["clear"],str),"clear must be a string")
    json.dumps(r,ensure_ascii=False,allow_nan=False)
    v._rules=r
    return r


def decode_rows(v,p):
    """Read from the inventory, independently of the adapter's parsed dicts and table cache."""
    require(isinstance(p,str) and p.lower().endswith((".csv",".tsv")),"只支持 CSV、TSV 规则表")
    raw=v.text(p)
    rows=io.StringIO(raw,newline="")
    start=0
    for line in rows:
        if line.strip() and not line.lstrip().startswith("#"):
            break
        start+=1
    else:
        raise ValueError("表头为空 "+p)
    from itertools import chain
    reader=csv.reader(chain([line],rows),delimiter="\t" if p.lower().endswith(".tsv") or
                      ("\t" in line and "," not in line) else ",",strict=True)
    header=[s.strip() for s in next(reader)]
    require(all(header) and len(header)==len(set(header)), "表头不唯一 "+p)
    contents=[]
    while True:
        pos=start+reader.line_num+1
        row=next(reader,None)
        if row is None:
            break
        if not row:
            continue
        require(len(header)==len(row),f"{p} 第 {pos} 行列数不符")
        contents.append((pos,dict(zip(header,row))))
    return header,contents


def admin(v,p):
    return [{k:x.replace("\r\n","\n").replace("\r","\n").strip() for k,x in r.items()} for _,r in decode_rows(v,p)[1]]


def effective(v,c,r):
    records,origins={},{}
    key=r["key"]
    for i,row in enumerate(admin(v,c["register"]),1):
        ident=row[key]
        require(ident and ident not in records,"登记主键为空或重复 "+ident)
        records[ident]=row
        origins[ident]={k:("reg",i) for k in row}
    cutoff=c.get("as_of")
    if c.get("amendments") or c.get("versions"):
        end=date.fromisoformat(cutoff) if cutoff else date.max
    if c.get("amendments"):
        ident_col,col_name,new_val,when,state,wanted=r["fixes"]
        amendments=defaultdict(list)
        for n,edit in enumerate(admin(v,c["amendments"]),1):
            if edit[state]!=wanted:
                continue
            stamp=date.fromisoformat(edit[when])
            if stamp>end:
                continue
            ident,col=edit[ident_col],edit[col_name]
            require(ident in records and col in records[ident] and col!=key,"更正对象不明确")
            amendments[ident,col].append((stamp,n,edit[new_val]))
        for (ident,col),edits in amendments.items():
            last=max(t for t,_,_ in edits)
            selected=[(n,x) for t,n,x in edits if t==last]
            require(len({x for n,x in selected})==1,f"同日更正冲突 {ident} {col}")
            n,value=selected[0]
            records[ident][col]=None if value==r["clear"] else value
            origins[ident][col]=("fix",n)
    edges={}
    if c.get("versions"):
        old,new,when,status,wanted=r["changes"]
        events=defaultdict(list)
        for row in admin(v,c["versions"]):
            if row[status]!=wanted:
                continue
            day=date.fromisoformat(row[when])
            if day>end:
                continue
            require(row[old] in records and row[new] in records,"换版引用未知登记编号")
            events[row[old]].append((day,row[new]))
        for before,items in events.items():
            last=max(t for t,_ in items)
            targets={to for t,to in items if t==last}
            require(len(targets)==1,"同日换版冲突 "+before)
            edges[before]=next(iter(targets))
    final={}
    for ident in records:
        route=set()
        node=ident
        while node in edges:
            require(node not in route,"换版关系成环 "+ident)
            route.add(node)
            node=edges[node]
        final[ident]=node
    return records,origins,final


def match(got,want):
    if type(want)==str:
        return got==want
    if isinstance(want,bool) or want is None:
        return False
    try:
        x,y=Decimal(str(got)),Decimal(str(want))
        return x.is_finite() and y.is_finite() and x==y
    except (ValueError,InvalidOperation):
        return False


def lookup(query,tables,number):
    filters=query["where"]
    require(isinstance(filters,dict) and filters and all(type(x) in (int,str,float) for x in filters.values()),
            "需要非空的直接相等条件")
    hits=[]
    col=query["value_column"]
    markers=query.get("missing",[])
    require(isinstance(markers,(list,tuple)),"缺测标记格式不明")
    for ident,(kind,header,rows) in tables.items():
        if "kind" in query and kind!=query["kind"]:
            continue
        require(set(filters).union([col])<=set(header),"缺少查询列 "+ident)
        for line,row in rows:
            if any(not match(row[k],x) for k,x in filters.items()):
                continue
            raw=row[col]
            if not raw.strip() or any(match(raw,x) for x in markers):
                continue
            hits.append((ident,line,raw))
            if len(hits)>1:
                break
        if len(hits)>1:
            break
    if len(hits)!=1:
        return dict(id=None,line=None,value=None)
    ident,line,raw=hits[0]
    if number:
        d=Decimal(raw)
        require(d.is_finite() and abs(d.adjusted())<309,"数值需要人工确认")
        raw=float(d)
        require(math.isfinite(raw),"数值超出可表示范围")
    return dict(id=ident,line=line,value=raw)


def normalize(value):
    return str(value).lower().strip()


def attributes(v,ident,record,origins,src,settings):
    """Re-read labelled content. Do not select a value when one source has conflicting entries."""
    from archive_engine import _fields, PLACEHOLDERS
    fields=settings["meta"]
    missing=settings["missing"]
    blanks=PLACEHOLDERS if missing is None else {x.strip().casefold() for x in missing}
    raw=v.text(src)
    if settings["header_only"]:
        body={}
        for n,txt in enumerate(raw.replace("\r\n","\n").replace("\r","\n").split("\n"),1):
            txt=txt.strip()
            if not txt:continue
            if not txt.startswith("#"):break
            for piece in txt.lstrip("#").strip().split("\t"):
                parts=re.split("[:：=]",piece,maxsplit=1)
                if len(parts)==2 and parts[0].strip():
                    body.setdefault(parts[0].strip(),[]).append((parts[1].strip(),n))
    else:
        body=_fields(raw,space=False,occurrences=True)
    values,refs={},{}
    for k,labels in fields.items():
        labels=[labels] if isinstance(labels,str) else labels
        require(isinstance(labels,(list,tuple)) and labels,"no label for "+k)
        values[k],refs[k]=None,"none"
        rows=[(record[x],origins[x][0]+":"+str(origins[x][1])) for x in labels if x in record]
        lines=sorted([(n,x) for label in labels for x,n in body.get(label,[])])
        for group in (rows,[(x,"text:"+str(n)) for n,x in lines]):
            cleared=[ref for x,ref in group if x is None]
            if cleared:
                refs[k]=cleared[0]
                break
            good=[(x,ref) for x,ref in group if x and (x.strip("。.（）()") if missing is None else x).casefold() not in blanks]
            if good:
                if len({x for x,_ in good})>1:
                    refs[k]="conflict"
                else:
                    values[k],refs[k]=good[0]
                break
    return values,refs


def build(v,spec,r):
    c=v.case
    records,origins,current=effective(v,c,r)
    require(bool(records),"无有效登记行")
    by_hash=defaultdict(list)
    for p,entry in v.files.items():
        if not r["containers"] and p in v.archives:
            continue
        by_hash[entry["sha256"]].append(p)
    for paths in by_hash.values():
        paths.sort()
    copies=defaultdict(list)
    restored={}
    for op in v.ops:
        if op["op"]=="copy":
            copies[op["sha256"]].append(op)
        if op["op"]=="restore":
            restored[op["dst"]]=op
    wanted=spec["index.json"][0]
    ids,owners,missing,tables,manual={},defaultdict(list),[],{},[]
    planned=set()
    budget=32<<20
    from archive_engine import place
    for ident,row in records.items():
        h=normalize(row[r["checksum"]])
        require(re.fullmatch(r"[0-9a-f]{64}",h),"无效登记摘要 "+ident)
        matches=by_hash[h]
        if not matches:
            missing.append(ident)
            continue
        for p in matches:
            owners[p].append(ident)
        kind=row.get(r["category"])
        expected=dict(id=ident,sha256=h,sources=list(matches))
        if kind is not None:
            expected["kind"]=kind
        path=None
        if r["layout"]:
            path=place(r["layout"],id=ident,kind=kind or "",name=matches[0].rsplit("/",1)[-1])
        elif len(copies[h])==1:
            path=copies[h][0]["dst"]
        if not path or not any(x["dst"]==path for x in copies[h]):
            manual.append(f"{ident} 有登记原件，但缺少唯一可核对的归档回执")
        if path:
            if path in planned:
                manual.append("多个登记项共用同一目标 "+path)
            planned.add(path)
            expected["path"]=path
        expected["bytes"]=v.files[matches[0]]["bytes"]
        if r["meta"]:
            attrs,refs=attributes(v,ident,row,origins[ident],matches[0],r)
            if "conflict" in refs.values():
                manual.append(ident+" 同一来源存在多个有效值")
            if "fields" in wanted:
                expected["fields"]=attrs
            else:
                require(not set(attrs).intersection(expected),"元数据键不能覆盖实物信息")
                expected.update(attrs)
            expected["refs"]=refs
        if "rows" in wanted or "years" in wanted or c.get("queries"):
            if matches[0].lower().endswith((".csv",".tsv")):
                budget-=expected["bytes"]
                require(budget>=0,"复读表格合计超过 32 MiB")
                cols,rows=decode_rows(v,matches[0])
                expected["rows"]=len(rows)
                if r["extent"] in cols:
                    expected["years"]=[int(rows[i][1][r["extent"]]) for i in (0,-1)] if rows else []
                tables[ident]=(kind,cols,rows)
        ids[ident]={k:x for k,x in expected.items() if k in wanted}
    results=dict(current=current,missing=missing,unmatched=sorted(p for ps in by_hash.values() for p in ps if p not in owners))
    if isinstance(c.get("restricted_paths",[]),list) and all(isinstance(x,str) for x in c.get("restricted_paths",[])):
        results["skipped"]=v.exclusions()
    if isinstance(c.get("spot_checks",[]),list):
        results["checked"]={p:owners[p][0] if len(owners[p])==1 else None for p in c.get("spot_checks",[])}
    if isinstance(c.get("recover",[]),list):
        rec=[]
        for req in c.get("recover",[]):
            target,h=req["target"],normalize(req["sha256"])
            require(re.fullmatch("[0-9a-f]{64}",h),"无效恢复摘要 "+target)
            if target in planned:
                manual.append("目标重复 "+target)
            planned.add(target)
            op=restored.get(target)
            paths=by_hash[h]
            if op and op["sha256"]!=h or paths and not op or op and not paths:
                manual.append(f"{target} 恢复请求与实物回执不符")
            rec.append(dict(target=target,src=op["src"] if op and op["sha256"]==h else None))
        results["recovery"]=rec
    if r["layout"]:
        for event in v.ops:
            if event["dst"] not in planned:
                manual.append("发现计划之外的写入 "+event["dst"])
    if "queries" not in c and getattr(v,"_rules",None):
        results["answers"]={}
    if r["aliases"]:
        from archive_engine import resolve
        left,right=r["aliases"]
        links=[(x[left],x[right]) for _,x in decode_rows(v,c["aliases"])[1]]
        results["aliases"],results["alias_issues"]=resolve(links,set(records))
    if isinstance(c.get("queries"),list):
        answers={}
        for q in c["queries"]:
            if not isinstance(q,dict) or not {"query","value_column","where"}<=q.keys():
                continue
            name=str(q["query"])
            require(name not in answers,"重复的问题编号 "+name)
            kind=q.get("kind")
            if "via" in q:
                require(q.get("revision","current") in ("current","original"),"不支持的版本要求")
                k=q["via"]
                ident=k if k in records else results.get("aliases",{}).get(k)
                if ident is not None and q.get("revision","current")=="current":ident=current[ident]
                candidates=[ident] if ident in ids else []
            else:
                require("revision" not in q,"revision 必须指定 via")
                candidates=[k for k in ids if current[k]==k]
            chosen=[k for k in candidates if kind is None or records[k].get(r["category"])==kind]
            if all(k in tables for k in chosen):
                answers[name]=lookup(q,{k:tables[k] for k in chosen},r["number"])
        if answers and len(answers)==len(c["queries"]):
            results["answers"]=answers
        elif c["queries"] and "answers" in spec["result.json"]:
            manual.append("部分查询不支持独立取值核验，保留原记录")
        elif not c["queries"]:
            results["answers"]={}
    return ids,results,manual,records,origins


def read_artifact(v,name):
    if name not in v.artifacts:
        return None
    p=v.out/name
    require(p.stat().st_size<=8<<20,"交付清单超过 8 MiB")
    body=p.read_text(encoding="utf-8-sig")
    return [json.loads(s) for s in body.split("\n") if s.strip()] if name.endswith(".jsonl") else json.loads(body)


def compare(v,result,spec,expected,document):
    required=spec["result.json"]
    rows,values,manual,_,_=expected
    findings=[]
    def add(path,code,old=None,new=None):
        findings.append(dict(path=path,code=code,before=old,after=new))
    for note in manual:
        add("files",note)
    items=document.get("index.json")
    if not isinstance(items,list):
        add("index.json","缺少可核对的索引")
    else:
        groups=defaultdict(list)
        for x in items:
            if not isinstance(x,dict) or not isinstance(x.get("id"),str):
                add("index.json","无效索引行")
            else:
                groups[x["id"]].append(x)
        for k,row in rows.items():
            key=f"index.json[{k}]"
            if not groups[k]:
                add(key,"索引漏项",None,k)
            elif len(groups[k])>1:
                add(key,"索引重复",len(groups[k]),1)
            else:
                for f,target in row.items():
                    old=groups[k][0].get(f)
                    if f=="sources" and isinstance(old,list) and not getattr(v,"_rules",None):
                        old=sorted(old,key=str)
                    if f not in groups[k][0] or not exact(old,target):
                        add(key+"."+f,"索引字段不符",old,target)
        for k in groups.keys()-rows.keys():
            add(f"index.json[{k}]","无登记实物的索引行")
    for field,value in values.items():
        if field not in required:
            continue
        actual=result.get(field)
        key="result.json."+field
        if isinstance(value,dict) and isinstance(actual,dict):
            for k,x in value.items():
                if k not in actual or not exact(actual[k],x):
                    add(key+"."+k,"必需项目缺失" if k not in actual else "与原始依据不符",actual.get(k),x)
            for k in actual.keys()-value.keys():
                add(key+"."+str(k),"多余项目")
        elif isinstance(value,list) and isinstance(actual,list):
            canon=lambda xs:Counter(json.dumps(x,ensure_ascii=False,sort_keys=True) for x in xs)
            if canon(value)!=canon(actual):
                add(key,"与原始依据不符",actual,value)
        elif not exact(actual,value):
            add(key,"与原始依据不符",actual,value)
    expected_log=log_rows(v,spec)
    if expected_log is not None:
        actual_log=document.get("operations.jsonl")
        if not isinstance(actual_log,list) or Counter(map(checksum,expected_log))!=Counter(map(checksum,actual_log)):
            add("operations.jsonl","与复制回执不符")
    return findings


def exact(a,b):
    if isinstance(a,bool) or isinstance(b,bool):
        return type(a)==type(b) and a==b
    if isinstance(a,dict) and isinstance(b,dict):
        return a.keys()==b.keys() and all(exact(a[k],v) for k,v in b.items())
    if isinstance(a,list) and isinstance(b,list):
        return len(a)==len(b) and all(exact(x,y) for x,y in zip(a,b))
    return a==b


def log_rows(v,spec):
    rows=spec.get("operations.jsonl")
    if not (isinstance(rows,list) and len(rows)==1 and isinstance(rows[0],dict)
            and set(rows[0]) in ({"op","src","dst","sha256"},{"op","src","dst","sha256","bytes"})):
        return None
    return [{k:op[k] for k in rows[0]} for op in v.ops]


def checksum(x):
    return hashlib.sha256(json.dumps(x,ensure_ascii=False,allow_nan=False,sort_keys=True).encode()).hexdigest()


def repair_records(v,result,spec,expected,documents):
    """Rebuild only complete, declared fields. Never infer missing business decisions from filenames."""
    import copy
    from archive_engine import save, _path
    rows,values,manual,_,_=expected
    require(getattr(v,"_rules",None),"自动改写前须用 declare 确认规则")
    require(not manual,"缺件或存在歧义，保留原交付")
    before={"result.json":copy.deepcopy(result),**documents}
    after=copy.deepcopy(before)
    old=before["index.json"]
    require(isinstance(old,list) and all(isinstance(x,dict) and isinstance(x.get("id"),str) for x in old),
            "索引格式不明确")
    seen={}
    shape=set(spec["index.json"][0])
    for item in old:
        key=item["id"]
        require(key in rows and set(item)<=shape,"有未识别条目或扩展字段")
        require(key not in seen or exact(seen[key],item),"同一编号的索引内容冲突")
        seen[key]=item
    full=[]
    for ident,row in rows.items():
        for k,val in row.items():
            original=seen.get(ident,{}).get(k)
            if isinstance(original,dict):
                require(isinstance(val,dict) and not original.keys()-val.keys(),
                        "含未识别的索引子字段 "+ident+"."+k)
                require(all(not isinstance(x,(list,dict)) for x in original.values()),
                        "嵌套来源须人工核对 "+ident+"."+k)
            if isinstance(original,list):
                require(isinstance(val,list) and not any(isinstance(x,(dict,list)) for x in original),
                        "复合索引记录需要人工核对 "+ident+"."+k)
        merged={**seen.get(ident,{}),**row}
        require(set(merged)==shape,"重建所需字段没有充分依据 "+ident)
        full.append({k:merged[k] for k in spec["index.json"][0]})
    if len(seen)!=len(old) or set(seen)!=set(rows) or any(not exact(seen.get(x["id"]),x) for x in full):
        after["index.json"]=full
    for field,value in values.items():
        if field not in spec["result.json"]:
            continue
        stale=result.get(field)
        if exact(stale,value) and field in result:
            continue
        if field=="current":
            require(v.case.get("versions") or not stale or (isinstance(stale,dict)
                    and all(k==x for k,x in stale.items())),"没有可复读的换版表，原版关系保留")
        if field=="recovery" and stale is not None:
            require(isinstance(stale,list) and all(isinstance(x,dict) and not set(x)-{"target","src"}
                and all(v is None or isinstance(v,str) for v in x.values()) for x in stale),
                "恢复记录包含额外信息，保留原值")
        elif isinstance(stale,list):
            require(isinstance(value,list) and all(isinstance(x,str) for x in stale),"非标准列表需要人工核对 "+field)
        if isinstance(stale,dict):
            require(isinstance(value,dict),"字段类型需要人工核对 "+field)
        if isinstance(value,dict) and isinstance(stale,dict):
            require(not stale.keys()-value.keys(),"含未识别的额外记录 "+field)
            if field=="answers":
                require(all(isinstance(a,dict) and not set(a)-{"id","line","value"} and
                        not any(isinstance(z,(dict,list)) for z in a.values()) for a in stale.values()),
                        "自定义答案字段需要人工核查")
            else:
                require(all(not isinstance(x,(dict,list)) for x in stale.values()),"自定义子记录需要人工核对 "+field)
        after["result.json"][field]=value
    log=log_rows(v,spec)
    if log is not None:
        require(isinstance(documents.get("operations.jsonl"),list) and
                all(isinstance(x,dict) and x.get("op") in ("copy","restore") and set(x)<=set(spec["operations.jsonl"][0])
                    for x in documents["operations.jsonl"]),"外部日志动作或字段需要人工复核")
        if Counter(map(checksum,documents["operations.jsonl"]))!=Counter(map(checksum,log)):
            after["operations.jsonl"]=log
    changes=[]
    for name,value in after.items():
        if exact(before[name],value):
            continue
        if name!="result.json":
            require(name in v.artifacts and name not in v._adopted,"不会覆盖外来清单")
        changes.append(dict(file=name,previous=checksum(before[name]),corrected=checksum(value)))
    if not changes:
        return []
    path=_path(v.work,"revisions/"+checksum(before)+".json")
    save(path,dict(before=before,after=after,changes=changes))
    done=[]
    try:
        for event in changes:
            name=event["file"]
            if name!="result.json":
                done.append(name)
                require(exact(v.write(name,after[name]),after[name]),"清单回读不一致")
        result.update(after["result.json"])
        require(not compare(v,result,spec,expected,after),"修复后仍有差异")
    except Exception:
        result.clear()
        result.update(before["result.json"])
        for name in done:
            v.write(name,before[name])
        raise
    return changes


def inspect(v,result,repair=False):
    spec=profile(v)
    if not spec:
        return None
    r=getattr(v,"_rules",None) or defaults()
    try:
        if v.errors:
            raise ValueError("输入存在读取错误")
        expected=build(v,spec,r)
        documents={f:read_artifact(v,f) for f in ("index.json","operations.jsonl")}
        findings=compare(v,result,spec,expected,documents)
        evaluated=sorted(set(expected[1])&set(spec["result.json"]))
        unsupported=sorted(set(spec["result.json"])-set(evaluated)-{"case_id","status","issues"})
        if unsupported:
            findings.append(dict(path="result.json",code="自定义字段须人工核对",before=unsupported,after=None))
        if result.get("status") in ("complete","completed","done") and (
                result.get("issues") or expected[1]["missing"] or expected[1].get("alias_issues") or
                any(x["src"] is None for x in expected[1].get("recovery",[])) or
                any(x["value"] is None for x in expected[1].get("answers",{}).values()) or
                any(val is None for row in expected[0].values() for val in row.values()) or
                any(val is None for row in expected[0].values() for val in row.get("fields",{}).values())):
            findings.append(dict(path="result.json.status",code="存在未完成项，请核对状态",before=result["status"],after=None))
        if unsupported or any(x["path"]=="result.json.status" for x in findings):
            return dict(status="review",fields=evaluated,findings=findings,repairs=[],reason="存在须人工判断的内容")
        changes=[]
        if repair and findings:
            try:
                changes=repair_records(v,result,spec,expected,documents)
            except ValueError as error:
                return dict(status="review",reason=str(error),findings=findings,repairs=[])
        if changes:
            return dict(status="repaired",findings=findings,repairs=changes,rules=r,
                        fields=sorted(set(expected[1])&set(spec["result.json"])),expected_records=len(expected[0]))
        return dict(status="review" if findings else "consistent",findings=findings,
                    fields=sorted(set(expected[1])&set(spec["result.json"])),expected_records=len(expected[0]),
                    rules=r,repairs=[])
    except (OSError,ValueError,KeyError,IndexError,TypeError,InvalidOperation,csv.Error,OverflowError) as e:
        return dict(status="unverified",reason=str(e),findings=[],repairs=[])
