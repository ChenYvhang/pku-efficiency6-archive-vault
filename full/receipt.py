"""Evidence checks and offline handover rendering for archive-vault. No requests, path lookups or evaluation of input text."""
import json
import re
import csv
from collections import defaultdict
from pathlib import Path


def index_evidence(entries):
    """Match declared sources only. Never associate metadata using row order or similar names."""
    lookup = defaultdict(list)
    for entry in entries:
        for ref in entry["sources"]:
            lookup[ref["path"]].append(entry)
    return lookup


def same_value(raw, value):
    if raw is None:
        return value is None or value == [] or value == ""
    if isinstance(value, list):
        return [str(x).strip() for x in value] == [x.strip() for x in re.split(r"\s+and\s+|[；;、]",raw)]
    return str(value).strip() == raw.strip()


def check_fields(lookup, row, source, where):
    """Only flag direct contradictions in mapped fields. Other transformations remain the author's decision."""
    ident = row.get("id",row.get("doc_id"))
    candidates = lookup.get(source,[])
    if len(candidates)>1 and ident is not None:
        candidates = [entry for entry in candidates if any(
            str(ref["id"])==str(ident) for ref in entry["sources"] if ref.get("id") is not None)]
    if len(candidates)!=1:
        return []
    claim = candidates[0]
    ids = {str(r["id"]) for r in claim["sources"] if r.get("id") is not None}
    errors = []
    if len(ids)==1 and ident is not None and str(ident) not in ids:
        errors.append(f"{where} 编号 {ident} 与该实物的登记主键 {next(iter(ids))} 不同")
    fields = row["fields"] if isinstance(row.get("fields"),dict) else row
    refs = row.get("refs") if isinstance(row.get("refs"),dict) else {}
    for name,group in claim["fields"].items():
        if name not in fields:
            continue
        state = group["state"]
        selected = group["candidates"][0] if group["candidates"] and state not in ("ambiguous","missing") else None
        value = None if selected is None else selected["value"]
        if not same_value(value,fields[name]):
            errors.append(f"{where} 字段 {name} 与取证结果不同（{state}），请核对转换规则")
        origin = selected["origin"] if selected else None
        ref = refs.get(name)
        if origin and isinstance(ref,dict):
            for provenance in ("path","line","data_row"):
                if provenance in ref and provenance in origin and ref[provenance]!=origin[provenance]:
                    errors.append(f"{where} 字段 {name} 的 {provenance} 与出处不符")
        if origin and isinstance(ref,str) and re.fullmatch(r"(?:reg|fix|text):[0-9]+",ref):
            actual = ("text:"+str(origin["line"]) if "line" in origin else
                      ("fix:" if "previous" in origin else "reg:")+str(origin["data_row"]))
            if ref!=actual:
                errors.append(f"{where} 字段 {name} 的出处是 {actual}，请检查 {ref}")
    return errors


def _direct_checks(vault, queries, answers, index, receipts, current, cache):
    """Independently enumerate current eligible records. Keep count and a few positions, never whole rows."""
    from cells import excluded, equal_cell, is_missing
    evidence, notes = [], []
    remaining = 16 << 20
    for q in queries:
        if not isinstance(q,dict) or "where" not in q or not isinstance(q.get("value_column"),str):
            continue
        key=str(q.get("query",q.get("id","")))
        a=answers.get(key)
        if not isinstance(a,dict) or not {"id","line","value"}<=a.keys():
            continue
        column, selectors=q["value_column"],q["where"]
        proof=dict(query=key,column=column,id=a["id"],line=a["line"],status="unverified")
        evidence.append(proof)
        def issue(reason):
            proof.setdefault("problems",[]).append(reason)
            proof["status"]="review"
            notes.append(f"引文 {key} {reason}")
        if not isinstance(selectors,dict) or not selectors or not all(
                type(x) in (int,float,str) for x in selectors.values()):
            proof["reason"]="需要非空的等值筛选条件"
            continue
        try:
            omitted=excluded(q.get("missing",[]))
        except ValueError:
            proof["reason"]="缺测标记不是数组"
            continue
        proof["criteria"]=selectors
        route=getattr(vault,"_query_routes",{}).get(key)
        if "via" in q and route is None:
            proof["reason"]="尚未核对别名及指定版本"
            continue
        if route:
            proof["route"]=route
            if route["issue"]:
                proof.update(status="no_claim",reason=route["issue"])
                if any(a[k] is not None for k in ("id","line","value")):issue("版本或实物不可用")
                continue
        sample=[]
        found=excluded_count=scanned=0
        valid=True
        only=None
        doc_ids=set()
        for item in index:
            if not isinstance(item,dict):
                valid=False
                continue
            if "kind" in q:
                if "kind" not in item:
                    valid=False
                    continue
                if q["kind"]!=item["kind"]:
                    continue
            ident=item.get("id",item.get("doc_id"))
            if ident is None or str(ident) in doc_ids:
                valid=False
                continue
            doc_ids.add(str(ident))
            if route and ident!=route["id"]:
                continue
            if not route and isinstance(current,dict) and str(ident) in current and str(current[str(ident)])!=str(ident):
                continue
            dest=item.get("library_path",item.get("path"))
            op=receipts.get(dest) if isinstance(dest,str) else None
            if not op or not op["src"].lower().endswith((".csv",".tsv")):
                valid=False
                continue
            src=op["src"]
            if src not in cache:
                if op["bytes"]>remaining:
                    valid=False
                    continue
                remaining-=op["bytes"]
                try:
                    cache[src]=dict(vault.table(src,lines=True,strip=False))
                except (OSError,ValueError,KeyError,csv.Error):
                    cache[src]={}
            rows=cache[src]
            if not rows or not (set(selectors)|{column})<=next(iter(rows.values())).keys():
                valid=False
                continue
            scanned+=1
            for line,row in rows.items():
                if not all(equal_cell(row.get(k),v) for k,v in selectors.items()):
                    continue
                if is_missing(row[column],omitted):
                    excluded_count+=1
                    continue
                found+=1
                if len(sample)<5:
                    sample.append(dict(id=ident,line=line))
                if found==1:
                    only=(ident,op,item,line,row)
        proof.update(valid_rows=found,skipped_cells=excluded_count,tables=scanned,locations=sample)
        if not valid or not scanned:
            proof["reason"]="未完整核对相关表、列、版本或来源，请人工检查"
            continue
        empty=all(a[k] is None for k in ("id","line","value"))
        if found!=1:
            proof["status"]="no_claim"
            proof["reason"]="多条有效记录，不能确认唯一出处" if found>1 else (
                "命中的读数都是缺测标记" if excluded_count else "已查索引中没有符合条件的记录")
            if not empty:
                issue(proof["reason"])
            continue
        ident,op,item,line,row=only
        proof.update(expected_id=ident,expected_line=line,raw=row[column],src=op["src"],dst=op["dst"],
                     sha256=op["sha256"],selectors={k:row[k] for k in selectors})
        if "unit" in item:
            proof["unit"]=item["unit"]
        proof["status"]="matched"
        if empty:
            issue(f"留空但存在唯一有效记录 {ident} 第 {line} 行")
            continue
        if str(a["id"])!=str(ident) or type(a["line"]) is not int or a["line"]!=line:
            issue(f"定位与唯一记录 {ident} 第 {line} 行不符")
        if not equal_cell(row[column],a["value"]):
            issue("回答与唯一记录的原始值不同")
    return evidence,notes


def query_evidence(vault, index, result):
    """Check direct, column-based citations only. No extra lookups outside the inventory."""
    from decimal import Decimal, InvalidOperation
    answers = result.get("answers")
    if not isinstance(answers,dict) or not isinstance(index,list):
        return [],[]
    def same(a,b):
        if str(a)==str(b):
            return True
        try:
            x,y=Decimal(str(a)),Decimal(str(b))
            return x.is_finite() and y.is_finite() and x==y
        except (InvalidOperation,ValueError):
            return False
    registered=defaultdict(list)
    for row in index:
        if isinstance(row,dict) and ("id" in row or "doc_id" in row):
            registered[str(row.get("id",row.get("doc_id")))].append(row)
    queries=vault.case.get("queries")
    if not isinstance(queries,list):
        return [],[]
    receipts={o["dst"]:o for o in vault.ops}
    current=result.get("current",{})
    cache={}
    proofs,notes=_direct_checks(vault,queries,answers,index,receipts,current,cache)
    budget=(16 << 20)-sum({op["src"]:op["bytes"] for op in vault.ops if op["src"] in cache}.values())
    for q in queries:
        if not isinstance(q,dict) or "where" in q or not isinstance(q.get("value_column"),str):
            continue
        name=str(q.get("query",q.get("id","")))
        a=answers.get(name)
        if not isinstance(a,dict) or not {"id","line","value"} <= a.keys():
            continue
        proof=dict(query=name,column=q["value_column"],id=a["id"],line=a["line"],status="unverified")
        proofs.append(proof)
        if all(a[k] is None for k in ("value","id","line")):
            proof["status"]="no_claim"
            continue
        doc=str(a["id"])
        def flag(reason):
            proof.setdefault("problems",[]).append(reason)
            notes.append("引文 "+name+" "+reason)
        if a["value"] is None or a["id"] is None or type(a["line"]) is not int or a["line"]<1:
            flag("数值、编号和物理行号不完整")
            continue
        if len(registered[doc])!=1:
            flag("资料编号没有唯一的索引条目")
            continue
        item=registered[doc][0]
        dest=item.get("library_path",item.get("path"))
        op=receipts.get(dest) if isinstance(dest,str) else None
        if not op:
            flag("索引目标无法对应实际复制记录")
            continue
        p=op["src"]
        proof.update(src=p,dst=dest,sha256=op["sha256"])
        if isinstance(current,dict) and doc in current and str(current[doc])!=doc:
            flag("引用的是旧版，请核对查询是否指定历史版本")
        if not p.lower().endswith((".csv",".tsv")):
            proof["reason"]="仅支持 CSV 和 TSV 原表直接取值"
            continue
        if p not in cache:
            if op["bytes"]>budget:
                proof["reason"]="本次引文复读总量超过 16 MiB"
                continue
            budget-=op["bytes"]
            try:
                cache[p]=dict(vault.table(p,lines=True))
            except (ValueError,OSError,KeyError,csv.Error):
                proof["reason"]="表格无法按标准列结构复读"
                continue
        row=cache[p].get(a["line"])
        if not row:
            flag("行号不是该表的数据记录起始行")
            continue
        column=q["value_column"]
        if column not in row:
            flag("数据行缺少指定列 "+column)
            continue
        # Keep only query selectors and the cited cell, not unrelated columns.
        proof.update(raw=row[column],selectors={})
        if "unit" in item:
            proof["unit"]=item["unit"]
        for k,val in q.items():
            if k in ("id","query","value_column",column) or val is None or isinstance(val,(list,dict)):
                continue
            if k in row or k in item:
                found=row.get(k,item.get(k))
                proof["selectors"][k]=found
                if not same(found,val):
                    flag("定位条件不符 "+k)
        if not same(row[column],a["value"]):
            flag("回答数值与该行原始单元格不符")
        proof["status"]="review" if proof.get("problems") else "matched"
    return proofs,notes


def render(manifest, audit, result, index, size):
    """Generate one self-contained page. Embed as inert JSON with all HTML-significant characters escaped."""
    view = {k:manifest[k] for k in ("case_id","tool","result_sha256","outputs","operations","field_evidence")}
    out_hashes = {r["sha256"] for r in manifest["outputs"]}
    origins = defaultdict(list)
    for r in manifest["inputs"]:
        if r["sha256"] in out_hashes:
            origins[r["sha256"]].append(r["path"])
    view.update(origins=dict(origins),audit=audit,index=index,result_bytes=size,citations=manifest.get("citations",[]))
    if isinstance(result,dict):
        for k in ("status","current","versions","issues","missing","unmatched","uncertainties","answers","recovery","skipped"):
            if k in result:
                view[k]=result[k]
    data=json.dumps(view,ensure_ascii=False,separators=(",",":"),allow_nan=False)
    if len(data.encode())>12*1024*1024:
        raise ValueError("HTML 复核材料超过 12 MiB，使用 manifest.json 和 audit.json")
    data=data.replace("&","\\u0026").replace("<","\\u003c").replace(">","\\u003e")
    template=Path(__file__).with_name("review.html").read_text(encoding="utf8")
    return template.replace("{{ARCHIVE_DATA}}",data).encode()
