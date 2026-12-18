import csv,io,json,sys,zipfile
from collections import Counter
from hashlib import sha256
from pathlib import Path

def sha(b):return sha256(b).hexdigest()
def cover(a,b):
    if Counter(iter(a))!=Counter(iter(b)):raise ValueError("key coverage")
def group(rows,key):
    groups={}
    for r in rows:groups.setdefault(key(r) if callable(key) else r[key],[]).append(r)
    return groups
def index(rows,key,rank=None):
    out={}
    for k,rs in group(rows,key).items():
        if rank is not None:
            best=max(map(rank,rs))
            rs=[r for r in rs if rank(r)==best]
        if len(rs)!=1:raise ValueError(("non-unique",k))
        out[k]=rs[0]
    return out
def path(root,p):
    for k in p.split("/"):
        if k in ("",".","..") or "\\" in k or ":" in k:raise ValueError(p)
        root=root/k
        if root.is_symlink():raise ValueError(p)
    return root

class Job:
    def __init__(self):
        self.src,self.out=Path("/input"),Path("/app/output")
        self.seen,self.files,self.refs={},{},{}
        self.skip,self.cache,self.used=[],{},0
        self.case=json.loads(self.raw("case.json"))
        self.skip=list(self.case.get("forbidden",[]))

    def raw(self,p,member=""):
        key=p+"!/"+member if member else p
        for f in self.skip:
            f=f.rstrip("/")
            if p==f or key==f or key.startswith(f+"/"):raise PermissionError(key)
        if key in self.refs and self.refs[key]!=(p,member or ""):raise ValueError(key)
        if key in self.cache:return self.cache[key]
        src=path(self.src,p)
        if member:
            with zipfile.ZipFile(src) as z:
                if z.namelist().count(member)>1:raise ValueError(key)
                b=z.read(member)
        else:b=src.read_bytes()
        h=sha(b)
        if key not in self.seen and self.used+len(b)<=8<<20:
            self.cache[key]=b; self.used+=len(b)
        self.refs[key]=(p,member or "")
        if self.seen.setdefault(key,h)!=h:raise ValueError(key)
        return b

    def json(self,p):return json.loads(self.raw(p))

    def rows(self,p,enc="utf-8-sig"):
        r=csv.DictReader(io.StringIO(self.raw(p).decode(enc),newline=""),
                         delimiter="\t" if p.endswith(".tsv") else ",",strict=True)
        head=r.fieldnames or []
        if not head or not all(head) or len(set(head))!=len(head):raise ValueError(p)
        rows=list(r)
        if any(None in x or None in x.values() for x in rows):raise ValueError(p)
        return rows

    def put(self,p,data,want=None):
        b=data if isinstance(data,bytes) else json.dumps(data,ensure_ascii=False,allow_nan=False).encode()
        h=sha(b)
        if want is not None and h!=want.lower().strip():raise ValueError(("digest",p))
        f=path(self.out,p)
        f.parent.mkdir(parents=True,exist_ok=True)
        if not f.exists():
            with f.open("xb") as w:w.write(b)
        if f.stat().st_nlink!=1 or f.read_bytes()!=b:raise ValueError(p)
        self.files[p]=h
        return h

    def finish(self,result,expected=None,audit=True):
        if expected is not None:cover(expected,set(self.files)|{"result.json"})
        self.cache.clear()
        for pair in list(self.refs.values()):self.raw(*pair)
        self.put("result.json",result)
        if audit:
            for p in (Path(sys.argv[0]),Path(__file__)):
                self.put("_vault/"+p.name,p.read_bytes())
        actual={}
        for f in self.out.rglob("*"):
            if f.is_symlink():raise ValueError(f)
            if f.is_file():actual[f.relative_to(self.out).as_posix()]=sha(f.read_bytes())
        if audit:actual.pop("_vault/check.json",None)
        if actual!=self.files:raise ValueError("untracked or modified output")
        same=group(self.seen,self.seen.get)
        matches={p:sorted(same[h]) for p,h in actual.items() if h in same}
        checks=dict(files=actual,inputs=self.seen,skip=self.skip,matches=matches,refs=self.refs)
        if audit:self.put("_vault/check.json",checks)
        else:Path("/app/work/check.json").write_text(json.dumps(checks),encoding="utf8")
        print(len(actual)-2*int(audit),"verified,",len(matches),"source matches")
