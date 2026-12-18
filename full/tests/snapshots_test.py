"""Calendar cutoffs, revision ties, missing or repeated deliverables and stale bundles."""
import sys,tempfile,contextlib,io,random
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from vault import Vault,save,read,verify
def rejects(fn):
    try:fn()
    except ValueError:return
    raise AssertionError("expected rejection")
def test(root):
    src,out,work=[root/x for x in ("src","out","work")]
    save(src/"case.json",dict(case_id="sample",output_contract={"result.json":dict(case_id="",status="")}))
    (src/"a.txt").write_text("archive",encoding="utf8")
    v=Vault(src,out,work)
    table=[dict(id=name,f="x",start=a,got=b,end=c,seq=seq,val=val) for name,a,b,c,seq,val in [
        ("A","2024-05-01","2024-05-02","",1,0),("A","2024-05-10","2024-06-02","",2,3),
        ("A","2024-05-10","2024-06-01","",1,5),("B","2024-04-01","2024-04-01","2024-05-31",1,9),
        ("C","2024-06-01","2024-04-01","",1,1),("D","2024-06-01","2024-06-01","",2,None)]]
    def at(cut,known):
        return {k:x["val"] for k,x in v.asof(table,("id","f"),"start",cut,recorded="got",known=known,
                end="end",rank=lambda x:(x["start"],x["seq"])).items()}
    for seed in range(12):
        random.Random(seed).shuffle(table)
        assert at("2024-05-30","2024-05-31")=={("A","x"):0,("B","x"):9}
        assert at("2024-05-31","2024-06-01")=={("A","x"):5}
        assert at("2024-06-01","2024-06-02")=={("A","x"):3,("C","x"):1,("D","x"):None}
    rejects(lambda:v.asof(table,"id","start","2024-05-31"))
    rejects(lambda:v.asof(table,"id","start","2024-05-31T00:00"))
    zoned=[dict(k="m",stamp="2025-05-01T00:01+08:00"),dict(k="m",stamp="2025-04-30T16:02Z")]
    assert v.asof(zoned,"k","stamp","2025-04-30T16:02Z")["m"]==zoned[1]
    assert v.cover([(1,"s")],[dict(x=1,y="s")],("x","y"))["ok"]
    rejects(lambda:v.cover(["01","02"],[{"k":"01"},{"k":"01"}],"k"))
    rejects(lambda:v.cover([0],[False]))
    assert not v.cover([1,2],[1,"2"],strict=False)["ok"]
    rejects(lambda:v.cover(["a","a"],["a"]))
    v.copy("a.txt","library/a.txt")
    v.write("info.json",{"batch":1})
    members={"a.txt":"library/a.txt","readme.json":"info.json"}
    rejects(lambda:v.pack("a.zip",members))
    rejects(lambda:v.pack("a.zip",members,generated=True,expected=["a.txt"]))
    rejects(lambda:v.pack("a.zip",{"x":"library/a.txt","x/y":"library/a.txt"}))
    v.pack("a.zip",members,generated=True,expected=["readme.json","a.txt"])
    with contextlib.redirect_stdout(io.StringIO()):
        v.finish(dict(case_id="sample",status="complete"))
    assert verify(out,src)["ok"]
    m=read(out/"_vault/manifest.json");assert len(m["snapshots"])==37
    assert m["packages"]["a.zip"]["a.txt"]["path"]=="library/a.txt"
    v.write("info.json",{"batch":2})
    with contextlib.redirect_stdout(io.StringIO()):
        rejects(lambda:v.finish(dict(case_id="sample",status="complete")))
    assert not verify(out,src)["ok"]
    v.pack("a.zip",members,generated=True)
    with contextlib.redirect_stdout(io.StringIO()):v.finish(dict(case_id="sample",status="complete"))
    assert verify(out,src)["ok"]
    print("37 snapshots, ties, multiset coverage, stale and rebuilt ZIP passed")
if __name__=="__main__":
    with tempfile.TemporaryDirectory() as folder:test(Path(folder))
