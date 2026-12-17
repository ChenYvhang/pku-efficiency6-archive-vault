"""Execution side of the optional table-driven handover. Decisions are supplied by the caller."""
from datetime import date
from archive_engine import need,place,resolve
from ledger import profile,normalize


def populate(v,layout,settings):
    rules=v.declare(layout,**settings)
    spec=profile(v)
    c=v.case
    result=v.draft()
    keys=spec["result.json"]
    shape=spec["index.json"][0]
    issues=[]
    cutoff=date.fromisoformat(c["as_of"]) if c.get("as_of") else date.max
    opt={}
    if c.get("amendments"):
        col,field,value,day,state,yes=rules["fixes"]
        opt=dict(patches=(c["amendments"],col,field,value),
                 keep=lambda a:a[state]==yes and date.fromisoformat(a[day])<=cutoff,
                 order=day,clear=rules["clear"])
    register=v.register(c["register"],rules["key"],**opt)
    edges=[]
    if c.get("versions"):
        old,new,day,state,yes=rules["changes"]
        changes=[r for r in v.table(c["versions"]) if r[state]==yes and date.fromisoformat(r[day])<=cutoff]
        accepted={}
        for row in sorted(changes,key=lambda x:date.fromisoformat(x[day])):
            k=(row[old],row[day])
            need(accepted.setdefault(k,row[new])==row[new],"conflicting replacement on "+row[day])
            edges.append((row[old],row[new]))
    current=v.current(register,edges)
    groups=v.sources(containers=rules["containers"])
    claimed,missing,items,tables={},[],[],{}
    for ident,record in register.items():
        h=normalize(record[rules["checksum"]])
        paths=groups.get(h,[])
        if not paths:
            missing.append(ident)
            issues.append(f"{ident} 登记摘要未命中获准读取的实物")
            continue
        src=paths[0]
        for p in paths:
            claimed.setdefault(p,[]).append(ident)
        category=record.get(rules["category"]) or ""
        target=place(layout,id=ident,kind=category,name=src.rsplit("/",1)[-1])
        data=dict(id=ident,kind=category,sha256=h,sources=paths,path=target,bytes=v.files[src]["bytes"])
        if rules["meta"]:
            attrs,refs=v.metadata(rules["meta"],record,src,missing=rules["missing"])
            if "fields" in shape:
                data["fields"]=attrs
            else:
                need(not set(attrs).intersection(data),"mapped field overlaps material identity")
                data.update(attrs)
            citations={}
            for k,x in refs.items():
                if x is None:
                    state=v.evidence[-1]["fields"][k]["state"]
                    citations[k]="conflict" if state=="ambiguous" else "none"
                elif "line" in x:
                    citations[k]="text:"+str(x["line"])
                else:
                    citations[k]=("fix:" if "previous" in x else "reg:")+str(x["data_row"])
                if attrs[k] is None:
                    issues.append(f"{ident} {k} 留空，依据 {citations[k]}")
            data["refs"]=citations
        if {"rows","years"} & shape.keys():
            rows=v.table(src)
            data["rows"]=len(rows)
            if "years" in shape:
                data["years"]=[int(rows[i][rules["extent"]]) for i in (0,-1)] if rows else []
        need(not set(shape)-data.keys(),"custom index columns require a manual adapter: "+str(set(shape)-data.keys()))
        v.copy(src,target)
        items.append({k:data[k] for k in shape})
        if current[ident]==ident:
            tables[ident]=(category,src)
    outputs=dict(current=current,missing=missing,
                 unmatched=sorted(p for group in groups.values() for p in group if p not in claimed),
                 skipped=list(c.get("restricted_paths",v.skip)),
                 checked={p:claimed[p][0] if len(claimed.get(p,()))==1 else None for p in c.get("spot_checks",[])})
    for p,owners in claimed.items():
        if len(owners)>1 and p in outputs["checked"]:
            issues.append(f"{p} 同一实物对应多个编号，需确认抽查对象")
    if rules["aliases"]:
        a,b=rules["aliases"]
        pairs=[(r[a],r[b]) for r in v.table(c["aliases"],strip=False)]
        outputs["aliases"],outputs["alias_issues"]=resolve(pairs,register)
        issues.extend(f"{name} 别名 {reason}" for name,reason in outputs["alias_issues"].items())
    recovery=[]
    for item in c.get("recover",[]):
        h,dst=normalize(item["sha256"]),item["target"]
        got=v.recover(h,dst,key=str,containers=rules["containers"])
        recovery.append(dict(target=dst,src=got["src"] if got else None))
        if got is None:
            issues.append(f"{dst} 无原摘要匹配件，未恢复")
    outputs["recovery"]=recovery
    answers={}
    if "answers" in keys and isinstance(c.get("queries"),list):
        for q in c["queries"]:
            if not isinstance(q,dict) or not {"query","where","value_column"}<=q.keys():
                continue
            name=str(q["query"])
            need(name not in answers,"duplicate question "+name)
            selected={k:p for k,(kind,p) in tables.items() if "kind" not in q or q["kind"]==kind}
            answer,_=v.lookup(selected,q["value_column"],q["where"],missing=q.get("missing",()),number=rules["number"])
            if answer is None:
                issues.append(name+" "+v.last_lookup["explanation"])
            answers[name]=answer or dict(id=None,line=None,value=None)
        if len(answers)==len(c["queries"]):
            outputs["answers"]=answers
    v.write("index.json",items)
    if "operations.jsonl" in spec:
        action=spec["operations.jsonl"]
        need(isinstance(action,list) and len(action)==1 and isinstance(action[0],dict) and
             set(action[0]) in ({"op","src","dst","sha256"},{"op","src","dst","sha256","bytes"}),
             "custom log requires a manual adapter")
        v.write("operations.jsonl",[{k:op[k] for k in action[0]} for op in v.ops])
    issues.extend(f"{f['path']} 无法读取，{f['reason']}" for f in v.errors)
    outputs["issues"]=issues
    for k in keys:
        if k in outputs:
            result[k]=outputs[k]
    if "status" in keys:
        result["status"]="partial" if issues or any(v is None for k,v in result.items() if k!="status") else "complete"
    return result
