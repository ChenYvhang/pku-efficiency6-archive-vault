"""Execution side of the optional table-driven handover. Decisions are supplied by the caller."""
from datetime import date
from archive_engine import need,place,resolve
from ledger import profile,normalize
import re
import shutil
from archive_engine import _path, _key, sha


def preflight(v, reservations, log):
    """Validate the whole destination namespace before creating a copy or restoration."""
    files,parents=set(),set()
    required=0
    targets=list(reservations)+[("index.json",None)]
    if log:
        targets.append(("operations.jsonl",None))
    for dest,source in targets:
        name,k=v._target(dest)
        parts=k.split("/")
        prefixes={"/".join(parts[:i]) for i in range(1,len(parts))}
        need(k not in files and k not in parents and not files.intersection(prefixes),
             "duplicate target or file/folder conflict: "+name)
        files.add(k)
        parents.update(prefixes)
        dst=_path(v.out,name)
        for parent in dst.parents:
            if parent==v.out:
                break
            need(not parent.exists() or parent.is_dir(),"file blocks target: "+name)
        if dst.exists():
            need(dst.is_file() and dst.stat().st_nlink==1,"occupied target: "+name)
            h=sha(dst)
            if source is None:
                need(v._previous_artifacts.get(name)==h, "foreign deliverable kept: "+name)
            elif h==v.files[source]["sha256"]:
                continue
            else:
                need(v._owned.get(name)==h,"foreign copy kept: "+name)
        if source is not None:
            required+=v.files[source]["bytes"]
    need(required<=shutil.disk_usage(v.out).free,"insufficient free space for copies")
    v.preflight=dict(planned_targets=len(reservations),copy_bytes=required)


def populate(v,layout,settings):
    rules=v.declare(layout,**settings)
    spec=profile(v)
    c=v.case
    # A failed plan on retry must not replace a previously completed result with an empty draft.
    result=None if (v.out/"result.json").exists() else v.draft()
    copies, restores, reservations=[],[],[]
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
    latest_edges=dict(edges)
    pairs=[]
    if rules["aliases"]:
        a,b=rules["aliases"]
        pairs=[(r[a],r[b]) for r in v.table(c["aliases"],strip=False)]
    links=v.bind(register,rules["checksum"],aliases=pairs,replacements=latest_edges,containers=rules["containers"])
    current=v.current(register,edges)
    need(links.current==current and not links.version_issues,"check version endpoints")
    groups=v.sources(containers=rules["containers"])
    claimed,missing,items,tables={},[],[],{}
    for ident,record in register.items():
        h=normalize(record[rules["checksum"]])
        need(re.fullmatch("[0-9a-f]{64}",h),"invalid register checksum for "+ident)
        paths=links.paths[ident]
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
            attrs,refs=v.metadata(rules["meta"],record,src,missing=rules["missing"],header_only=rules["header_only"])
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
        reservations.append((target,src))
        copies.append((src,target))
        items.append({k:data[k] for k in shape})
        tables[ident]=(category,src)
    outputs=dict(current=current,missing=missing,
                 unmatched=sorted(p for group in groups.values() for p in group if p not in claimed),
                 skipped=v.exclusions(),
                 checked={p:claimed[p][0] if len(claimed.get(p,()))==1 else None for p in c.get("spot_checks",[])})
    for p,owners in claimed.items():
        if len(owners)>1 and p in outputs["checked"]:
            issues.append(f"{p} 同一实物对应多个编号，需确认抽查对象")
    if rules["aliases"]:
        outputs["aliases"],outputs["alias_issues"]=links.aliases,links.alias_issues
        issues.extend(f"{name} 别名 {reason}" for name,reason in outputs["alias_issues"].items())
    recovery=[]
    for item in c.get("recover",[]):
        h,dst=normalize(item["sha256"]),item["target"]
        need(re.fullmatch("[0-9a-f]{64}",h),"invalid recovery checksum for "+dst)
        source=groups[h][0] if h in groups else None
        reservations.append((dst,source))
        restores.append((h,dst))
        recovery.append(dict(target=dst,src=source))
        if source is None:
            issues.append(f"{dst} 无原摘要匹配件，未恢复")
    outputs["recovery"]=recovery
    answers={}
    if "answers" in keys and isinstance(c.get("queries",[]),list):
        for q in c.get("queries",[]):
            if not isinstance(q,dict) or not {"query","where","value_column"}<=q.keys():
                continue
            name=str(q["query"])
            need(name not in answers,"duplicate question "+name)
            if "via" in q:
                need(q.get("revision","current") in ("current","original"),"revision must be current or original")
                route=links.locate(q["via"],latest=q.get("revision","current")=="current")
                v.__dict__.setdefault("_query_routes",{})[name]=route
                if route["issue"]:
                    issues.append(name+" "+q["via"]+" "+route["issue"])
                    answers[name]=dict(id=None,line=None,value=None)
                    continue
                ids=[route["id"]]
            else:
                need("revision" not in q,"revision requires via")
                ids=[k for k in tables if current[k]==k]
            selected={k:tables[k][1] for k in ids if "kind" not in q or q["kind"]==tables[k][0]}
            answer,_=v.lookup(selected,q["value_column"],q["where"],missing=q.get("missing",()),number=rules["number"])
            if answer is None:
                issues.append(name+" "+v.last_lookup["explanation"])
            answers[name]=answer or dict(id=None,line=None,value=None)
        if len(answers)==len(c.get("queries",[])):
            outputs["answers"]=answers
    if "operations.jsonl" in spec:
        action=spec["operations.jsonl"]
        need(isinstance(action,list) and len(action)==1 and isinstance(action[0],dict) and
             set(action[0]) in ({"op","src","dst","sha256"},{"op","src","dst","sha256","bytes"}),
             "custom log requires a manual adapter")
    preflight(v,reservations,"operations.jsonl" in spec)
    if result is None:
        result=v.draft()
    for src,dest in copies:
        v.copy(src,dest)
    for h,dest in restores:
        v.recover(h,dest,key=str,containers=rules["containers"])
    links.check(items)
    v.write("index.json",items)
    if "operations.jsonl" in spec:
        v.write("operations.jsonl",[{k:op[k] for k in action[0]} for op in v.ops])
    issues.extend(f"{f['path']} 无法读取，{f['reason']}" for f in v.errors)
    outputs["issues"]=issues
    for k in keys:
        if k in outputs:
            result[k]=outputs[k]
    if "status" in keys:
        result["status"]="partial" if issues or any(v is None for k,v in result.items() if k!="status") else "complete"
    return result
