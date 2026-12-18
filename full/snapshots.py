"""Time-aware per-key decisions and multiset checks for the Python adapter. Standard library only."""
from collections import Counter
from datetime import date,datetime,timezone
import hashlib,json,math
from archive_engine import need

def get(row,spec):
    if callable(spec):return spec(row)
    if isinstance(spec,(list,tuple)):
        need(spec,"no grouping columns")
        return tuple(get(row,x) for x in spec)
    return row[spec]

def moment(raw):
    """No guessing of month/day order or time zone. Date and timestamp cutoffs have different precision."""
    if isinstance(raw,datetime):x=raw
    elif isinstance(raw,date):return "day",raw
    elif isinstance(raw,str):
        raw=raw.strip()
        if len(raw)==10:return "day",date.fromisoformat(raw)
        need(len(raw)>10 and raw[10] in ("T"," "),"need ISO date or timestamp")
        x=datetime.fromisoformat(raw[:-1]+"+00:00" if raw.endswith("Z") else raw)
    else:raise ValueError("need date, timestamp or ISO string")
    if x.utcoffset() is None:return "local",x
    return "utc",x.astimezone(timezone.utc)

def at(raw,cut):
    kind,point=moment(raw)
    need(kind==cut[0],"do not mix date-only, local and zoned timestamps within a cutoff")
    return point

def valid(x):
    if isinstance(x,tuple):return bool(x) and all(valid(k) for k in x)
    return (isinstance(x,str) and bool(x.strip())) or type(x) is int or (type(x) is float and math.isfinite(x))

def scalar(x):
    if isinstance(x,tuple):return [scalar(k) for k in x]
    if isinstance(x,(datetime,date)):return x.isoformat()
    if isinstance(x,(int,float,str,bool)) or x is None:return x
    return str(x)

def select(v,rows,key,effective,cutoff,recorded,known,end,keep,rank,label):
    dated=moment(cutoff)
    need((recorded is None)==(known is None),"supply recorded and known together")
    receipt=moment(known) if recorded is not None else None
    picked={}
    ties={}
    counts=Counter()
    if isinstance(rows,str):
        if not label:label=rows
        rows=v.table(rows)
    for i,row in enumerate(rows,1):
        counts["rows"]+=1
        if keep is not None and not keep(row):
            counts["excluded"]+=1
            continue
        if recorded is not None and at(get(row,recorded),receipt)>receipt[1]:
            counts["not_known"]+=1
            continue
        when=at(get(row,effective),dated)
        if when>dated[1]:
            counts["not_effective"]+=1
            continue
        if end is not None:
            until=get(row,end)
            if until is not None and not (isinstance(until,str) and not until.strip()):
                expiry=at(until,dated)
                need(expiry>when,"empty or reversed validity interval at input "+str(i))
                if expiry<=dated[1]:
                    counts["expired"]+=1
                    continue
        k=get(row,key)
        need(valid(k),f"empty or invalid group at input {i}")
        score=get(row,rank) if rank is not None else when
        need(score is not None and score!="","empty rank at input "+str(i))
        if isinstance(score,float):need(math.isfinite(score),"non-finite rank")
        old=picked.get(k)
        if old is None or score>old[0]:
            picked[k]=(score,row,i)
            ties.pop(k,None)
        elif score==old[0]:
            if old[1]!=row:ties.setdefault(k,[old[2]]).append(i)
            else:counts["repeats"]+=1
    need(not ties,"inconsistent top-ranked rows; define a tie rule: "+repr(list(ties.items())[:5]))
    winners=[dict(key=scalar(k),position=i,rank=scalar(r)) for k,(r,_,i) in picked.items()]
    trace=dict(label=label,cutoff=scalar(cutoff),known=scalar(known),counts=dict(counts),selected=len(winners),
               winners=winners[:500],truncated=len(winners)>500)
    v.__dict__.setdefault("_snapshots",[]).append(trace)
    return {k:t[1] for k,t in picked.items()}

def encode(value):
    if isinstance(value,tuple):value=list(value)
    return json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(",",":"))

def compare(v,expected,actual,key,label,strict):
    a=Counter(map(encode,expected))
    b=Counter(encode(x if key is None else get(x,key)) for x in actual)
    def sample(c):
        return [dict(item=json.loads(x),count=n) for x,n in sorted(c.items())[:10]]
    def stamp(c):return hashlib.sha256(encode(dict(c)).encode("utf8")).hexdigest()
    note=dict(label=label,ok=a==b,expected=sum(a.values()),observed=sum(b.values()),
              missing=sample(a-b),extra=sample(b-a),expected_sha256=stamp(a),observed_sha256=stamp(b))
    v.__dict__.setdefault("_checks",[]).append(note)
    if strict and a!=b:
        raise ValueError(f"{label} missing={note['missing']} extra={note['extra']}")
    return note
