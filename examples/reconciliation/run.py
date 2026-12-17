"""Synthetic, reproducible demonstration. Run in a fresh directory. Never touches real research files."""
import contextlib,hashlib,io,json,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
from vault import Vault,save,read,verify
def fixture(s,conflict=False):
    first=b"# title: Run A\nchannel,reading\n007,0.50\n"
    second=b"# title: Run B\nchannel,reading\n7,0.50\n007,0.57\n"
    h=lambda x:hashlib.sha256(x).hexdigest()
    (s/"data").mkdir(parents=True)
    for name,raw in [("a.csv",first),("b.csv",second),("spare.csv",second)]:
        (s/"data"/name).write_bytes(raw)
    (s/"ledger.csv").write_text(f"id,type,hash,title\nA,obs,{h(first)},\nB,obs,{h(second)},\n",encoding="utf8")
    (s/"notice.csv").write_text("old,new,when,state\nA,B,2024-02-02,yes\n"+("A,A,2024-02-02,yes\n" if conflict else ""),encoding="utf8")
    save(s/"case.json",dict(case_id="Demo / 复检档案",register="ledger.csv",material_root="data",versions="notice.csv",
        as_of="2024-03-31",recover=[dict(target="back/reading.csv",sha256=h(second))],
        queries=[dict(query="Query",kind="obs",where={"channel":"007"},value_column="reading")],
        output_contract={"result.json":dict(case_id="",status="complete|partial",current={},answers={},issues=[],recovery=[]),
          "index.json":[dict(id="",kind="",path="",title="",refs={},sha256="",sources=[])],
          "operations.jsonl":[dict(op="",src="",dst="",sha256="")]}))
def settings():
    return dict(key="id",category="type",checksum="hash",meta={"title":"title"},changes=("old","new","when","state","yes"))
def run(folder,repair,inject):
    s=folder/"input"
    fixture(s)
    v=Vault(s,folder/"output",folder/"work")
    r=v.batch("docs/{id}.csv",**settings())
    if inject:
        # Simulate a tabular export losing rows and a user selecting the old version.
        r["current"]={"A":"A","B":"A"}
        r["answers"]["Query"]=dict(id="A",line=3,value=0.50)
        r["recovery"][0]["src"]=None
        v.write("index.json",read(v.out/"index.json")[:1])
        log=[json.loads(x) for x in (v.out/"operations.jsonl").read_text(encoding="utf8").splitlines()]
        v.write("operations.jsonl",log[:1])
    with contextlib.redirect_stdout(io.StringIO()):
        v.finish(r,repair=repair)
    assert verify(v.out,s)["ok"]
    info=read(v.out/"_vault/audit.json")["reconciliation"]
    checks={p.relative_to(v.out).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in v.out.rglob("*.csv")}
    return info,checks
def demo(target):
    target.mkdir(parents=True,exist_ok=False)
    a,h=run(target/"reference",False,False)
    b,k=run(target/"before",False,True)
    c,l=run(target/"after",True,True)
    assert a["status"]=="consistent" and b["status"]=="review" and c["status"]=="repaired"
    assert len(b["findings"])==len(c["findings"]) and len(c["repairs"])==3 and h==k==l
    for file in ("result.json","operations.jsonl","index.json"):
        assert (target/"reference/output"/file).read_bytes()==(target/"after/output"/file).read_bytes()
    print("All copies intact.",len(c["findings"]),"differences.",len(c["repairs"]),"records rebuilt.")
    print("Open",target/"after/output/_vault/REVIEW.html")
if __name__=="__main__":
    if len(sys.argv)==2:
        demo(Path(sys.argv[1]))
    else:
        with tempfile.TemporaryDirectory() as t:demo(Path(t)/"demo")
