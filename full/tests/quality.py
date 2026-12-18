"""Quality controls. CLI standard batch, evidence and alternate index keys, including non-unique registrations."""
from pathlib import Path
import tempfile,sys,shutil,hashlib
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"examples/reconciliation")]
from vault import Vault,save,read,verify,sha
from publish_batch import deliver,inventory
from run import fixture,settings

def fixture2(root):
    src=root/"input";fixture(src)
    c=read(src/"case.json")
    c["aliases"]="alias.csv"
    (src/"alias.csv").write_text("key,ref\nold,A\nother,old\nloop,loop\nmany,A\nmany,B\n",encoding="utf8")
    c["output_contract"]["result.json"].update(aliases={},alias_issues={},missing=[])
    q=c["queries"][0]
    c["queries"].extend(dict(q,query=key,via=alias,revision=mode) for key,alias,mode in [
        ("hist","other","original"),("latest","other","current"),("direct","A","original"),
        ("loop","loop","current"),("two","many","current"),("lost","none","original")])
    save(src/"case.json",c)
    return src,root/"output",root/"work"

def standard(base):
    s,o,w=fixture2(base)
    plan=dict(layout="files/{id}.csv",aliases=["key","ref"],header_only=True,**settings())
    assert deliver(s,o,w,plan)["status"]=="partial"
    result=read(o/"result.json")
    old=dict(id="A",value=0.5,line=3);new=dict(id="B",value=0.57,line=4)
    empty=dict(id=None,value=None,line=None)
    assert result["answers"]==dict(Query=new,hist=old,latest=new,direct=old,loop=empty,two=empty,lost=empty)
    evidence=read(o/"_vault/manifest.json")
    assert {x["query"]:x["status"] for x in evidence["citations"]}==dict(
        Query="matched",hist="matched",latest="matched",direct="matched",loop="no_claim",two="no_claim",lost="no_claim")
    assert evidence["bindings"][0]["lookups"][1]["versions"]==["A","B"]
    assert result["aliases"]["other"]=="A"
    (s/"data/b.csv").unlink();(s/"data/spare.csv").unlink()
    assert deliver(s,o,w,plan)["published"]
    updated=read(o/"result.json")
    assert updated["answers"]["hist"]==old and updated["answers"]["latest"]==empty
    assert updated["missing"]==["B"] and verify(o,s)["ok"]
    before=inventory(o)
    assert deliver(s,o,w,plan)["published"] and before==inventory(o)
    print("Historical and current references, unavailable latest, ambiguous and cyclic aliases verified")

def custom(base):
    s,o,w=fixture2(base)
    p="data/labels.md"
    (s/p).write_text('\n# title: "Run, A"\n# owner: one\n# owner: two\n# formula: {a,b},\nintro\n# code: other\n',encoding="utf8")
    v=Vault(s,o,w)
    rows=v.register("ledger.csv","id")
    rows.update(C=rows["B"],D={"hash":"abc"})
    b=v.bind(rows,"hash",aliases=[("t","r"),("r","A"),("A","B")],replacements=[("A","B"),("B","C")])
    assert b.locate("t")["id"]=="A" and b.locate("t",latest=True)["versions"]==["A","B","C"]
    assert b.locate("data/spare.csv",source=True)["issue"]=="multiple_owners"
    assert b.locate(p,source=True)["issue"]=="unmatched"
    assert b.locate("D")["issue"]=="invalid_digest"
    assert b.owners["data/b.csv"]==["B","C"] and b.unmatched==[p]
    c=v.bind(rows,"hash",replacements=[("A","B"),("A","C"),("B","C"),("C","B")])
    assert c.locate("A",latest=True)["issue"]=="version_ambiguous"
    assert c.locate("B",latest=True)["issue"]=="version_cycle"
    tags=v.fields(p,occurrences=True,header_only=True)
    assert tags["owner"]==[("one",3),("two",4)] and tags["formula"][0][0]=="{a,b}," and "code" not in tags
    attrs,refs=v.metadata({"title":"title","owner":"owner","code":"code"},p,header_only=True)
    assert attrs==dict(title='"Run, A"',owner=None,code=None)
    facts=v.decide(dict(owner=[(2,x,dict(path=p,line=n)) for x,n in tags["owner"]]+[(4,"backup",dict(path=p,line=7))],
              clear=[(1,None,dict(path=p,line=2,cleared=True)),(2,"backfill",dict(path=p,line=4))],
              title=[(0,"TBD",dict(path=p,line=5)),(1,"Run",dict(path=p,line=2)),(1,"Run",dict(path=p,line=3))],
              code=[(1,0,dict(path=p,line=2))],flag=[(2,False,dict(path=p,line=3))],nothing=[]),missing=["TBD"])
    assert facts["owner"]["state"]=="conflict" and facts["owner"]["value"] is None
    assert facts["clear"]["state"]=="cleared" and facts["clear"]["value"] is None
    assert facts["title"]["value"]=="Run" and len(facts["title"]["refs"])==2
    assert facts["code"]["value"]==0 and facts["flag"]["value"] is False and facts["nothing"]["state"]=="missing"
    index=[]
    for i in ("A","B","C"):
        op=v.copy(b.paths[i][0],f"docs/{i}.csv")
        index.append(dict(id=i,sha256=op["sha256"],path=op["dst"],sources=b.paths[i]))
    assert not b.check(index)
    for fault in [index[:2],index+[index[0]],[dict(index[0],path="x")]+index[1:],
                  [dict(index[0],sha256="0"*64)]+index[1:],index[:2]+[dict(index[2],sources=["data/b.csv"])]]:
        assert b.check(fault,strict=False)
    print("Shared hashes, source coverage, priority conflicts, withdrawals, labels and five index faults verified")
if __name__=="__main__":
    with tempfile.TemporaryDirectory() as folder:
        standard(Path(folder)/"a");custom(Path(folder)/"b")
