"""Single-process, explicit-file handover. No third-party or project imports."""
import csv, hashlib, io, json, sys, tempfile, zipfile
from pathlib import Path
from collections import Counter

def sha(data):
    return hashlib.sha256(data).hexdigest()

def encode(x):
    if isinstance(x,bytes): return x
    if isinstance(x,str): return x.encode()
    return (json.dumps(x,ensure_ascii=False,allow_nan=False)+"\n").encode()

def path(base,name):
    p=Path(base)
    for k in str(name).split("/"):
        if k in ("",".","..") or "\\" in k or ":" in k: raise ValueError(name)
        p=p/k
        if p.is_symlink(): raise ValueError(name)
    return p

def cover(expected,actual):
    a,b=Counter(iter(expected)),Counter(iter(actual))
    if a!=b: raise ValueError("missing,extra",list((a-b).items())[:4],list((b-a).items())[:4])

def inventory(root):
    files={}
    for p in sorted(root.rglob("*")):
        if p.is_symlink(): raise ValueError(p)
        if p.is_file(): files[p.relative_to(root).as_posix()]=sha(p.read_bytes())
    files.pop("_vault/check.json",None)
    return files

class Vault:
    def __init__(self,skip=(),src="/input",out="/app/output"):
        self.src,self.out=Path(src).resolve(),Path(out).resolve()
        if self.src==self.out or self.src in self.out.parents or self.out in self.src.parents:
            raise ValueError("separate input and output")
        if isinstance(skip,str): raise TypeError("pass skip as a list")
        self.skip=[str(p).rstrip("/") for p in skip]
        self.seen,self.written,self.ops={},{},[]

    def allowed(self,p):
        p=str(p)
        if any(p==x or p.startswith(x+"/") for x in self.skip): raise PermissionError(p)
        return path(self.src,p)

    def member(self,p,name):
        with zipfile.ZipFile(self.allowed(p)) as z:
            if z.namelist().count(name)>1:raise ValueError("ambiguous ZIP name")
            return z.read(name)

    def raw(self,p):
        p=str(p)
        b=self.allowed(p).read_bytes()
        h=sha(b)
        if self.seen.setdefault(p,h)!=h: raise ValueError("source changed: "+p)
        return b

    def rows(self,p,enc="utf-8-sig",lines=False):
        text=self.raw(p).decode(enc)
        delim="\t" if str(p).lower().endswith(".tsv") else ","
        r=csv.reader(io.StringIO(text,newline=""),delimiter=delim,strict=True)
        head=next(r,[])
        if not head or not all(head) or len(set(head))!=len(head):raise ValueError(p)
        rows=[]
        while True:
            n=r.line_num+1
            cells=next(r,None)
            if cells is None:return rows
            if not cells:continue
            if len(cells)!=len(head):raise ValueError((p,n))
            x=dict(zip(head,cells))
            rows.append((n,x) if lines else x)

    def put(self,dst,data,source=None):
        dst=str(dst)
        p,b=path(self.out,dst),encode(data)
        h=sha(b)
        if dst in self.written and self.written[dst]!=h: raise ValueError("collision: "+dst)
        p.parent.mkdir(exist_ok=True,parents=True)
        if not p.exists():
            with p.open("xb") as f:
                try:f.write(b); f.flush()
                except OSError:
                    f.close()
                    p.unlink()
                    raise
        if p.stat().st_nlink!=1 or p.read_bytes()!=b: raise ValueError("different output: "+dst)
        self.written[dst]=h
        if source is not None:self.ops.append([str(source),dst,h])
        return h

    def copy(self,src,dst):
        return self.put(dst,self.raw(src),src)

    def finish(self,result,expected=None):
        if expected is not None:cover(expected,set(self.written)|{"result.json"})
        for p in self.seen:self.raw(p)
        self.put("result.json",result)
        script=Path(sys.argv[0])
        if script.name=="run.py":self.put("_vault/run.py",script.read_bytes())
        self.put("_vault/vault.py",Path(__file__).read_bytes())
        files=inventory(self.out)
        for p,h in self.written.items():
            if files.get(p)!=h:raise ValueError(p)
        self.put("_vault/check.json",dict(files=files,inputs=self.seen,skip=self.skip,copies=self.ops))
        verify(self.out)
        print(len(files),"files verified")

def verify(out):
    data=json.loads(path(out,"_vault/check.json").read_bytes())
    if inventory(Path(out))!=data["files"]:raise ValueError("delivery changed")
    return True

def test():
    with tempfile.TemporaryDirectory() as t:
        root=Path(t)
        s=root/"src"; s.mkdir()
        (s/"a").write_bytes(b"id\n01\n")
        v=Vault(["closed"],s,root/"out")
        assert v.rows("a")==[{"id":"01"}]
        cover(["01"],{"01":"result"})
        h=v.copy("a","files/a")
        v.finish({"hash":h})
        assert verify(v.out)
        try:v.raw("closed/x")
        except PermissionError:return
        raise AssertionError()

if __name__=="__main__":
    args=sys.argv[1:]
    if args==["--test"]:test(); print("ok")
    elif args[:1]==["--verify"]:print(verify(args[1]))
    else:
        if "--source" in args:print(Path(__file__).read_text(encoding="utf8"))
        for name in args:
            if name=="--source":continue
            p=path("/input",name)
            with p.open("rb") as f:sample=f.read(196)
            print(name,sample.decode("utf-8-sig","ignore"))
