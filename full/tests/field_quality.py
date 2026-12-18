"""In-memory record review with independent changes, no source or output file tampering."""
from pathlib import Path
import sys,tempfile,copy,json,hashlib,contextlib,io
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from vault import Vault,facts,save,read,verify
def test(root):
    s,o,w=[root/p for p in ("input","output","work")]
    save(s/"case.json",{"case_id":"test","material_root":"store","output_contract":{"result.json":{"rows":[],"status":""}}})
    (s/"task.md").write_text("Only use authorized records. Some are catalog only.",encoding="utf8")
    (s/"store").mkdir()
    for name in ("x","a","b","y","blocked"):
        (s/"store"/name).write_bytes(b"owner: Alice\n")
    (s/"store/b").write_bytes(b"old")
    # The same bytes here belong to two IDs. Never allow one ID to inherit the other's copies.
    expected=hashlib.sha256(b"owner: Alice\n").hexdigest()
    data={k:dict(h=expected) for k in ("M","N","P")}
    with patch("archive_engine.Vault.__init__",side_effect=AssertionError("premature scan")):
        assert "尚未盘点" in facts(s,o,w,brief=True)
    try:Vault(s,o,w)
    except ValueError as ex:assert "permissions" in str(ex)
    else:raise AssertionError("conditional access was not reviewed")
    v=Vault(s,o,w,skip=["store/blocked"])
    assert "store/blocked" not in v.files
    b=v.bind(data,"h",eligible={"M":["store/x","store/b","store/a","store/a"],
               "N":["store/y"],"P":[]},aliases=[("go","M"),("next","N")],replacements=[("go","next")])
    assert b.paths==dict(M=["store/x","store/a"],N=["store/y"],P=[])
    assert b.rejected["M"]=={"store/b":"checksum_or_container"}
    assert b.spare("M")=="store/a" and not b.spare("N") and not b.spare("P")
    assert b.locate("go",latest=True)["paths"]==["store/y"]
    rows=[]
    for k in data:
        ps=b.paths[k];p=ps[0] if ps else None
        path=f"docs/{k}.txt" if p else None
        if p:v.copy(p,path)
        values,sources=b.describe(k,{"owner":[] if p is None else [(1,"Alice",dict(path=p,line=1))]})
        rows.append(dict(id=k,path=path,sha256=expected,origin=p,all=ps,version=b.current[k],
                         backup=b.spare(k),metadata=values,refs=sources))
    kw=dict(source="origin",sources="all",latest="version",expected=data,metadata="metadata",evidence="refs",backup="backup")
    assert b.search({"owner":"Alice"})==["N"]
    assert not b.check(rows,**kw)
    mutations=[(0,"version","M"),(0,"all",["store/x"]),(0,"origin","store/a"),(0,"path","docs/N.txt"),
               (0,"backup","store/x"),(1,"backup","store/a"),(1,"metadata",{"owner":"Bob"}),
               (1,"refs",{"owner":"store/a"}),(2,"metadata",{"owner":"Alice"}),(2,"all",["store/x"]),
               (2,"origin","store/x"),(0,"sha256","a"*64)]
    for n,col,value in mutations:
        draft=copy.deepcopy(rows)
        draft[n][col]=value
        assert b.check(draft,strict=False,**kw),(n,col)
        try:b.check(draft,**kw)
        except ValueError:pass
        else:raise AssertionError("unexpectedly passed: "+col)
        assert draft[n][col]==value
    rev=copy.deepcopy(rows);rev[0]["all"].reverse()
    assert not b.check(rev,**kw)
    assert b.check(rev,ordered=True,strict=False,**kw)
    lost={"store/x","store/y"}
    assert v.recover(expected,"backup/M.txt",eligible=b.paths["M"],lost=lost)["src"]=="store/a"
    assert v.recover(expected,"backup/N.txt",eligible=b.paths["N"],lost=lost) is None
    assert not (o/"backup/N.txt").exists()
    assert not b.check(rows,**kw)
    with contextlib.redirect_stdout(io.StringIO()):v.finish(dict(case_id="test",rows=rows,status="partial"))
    assert verify(o,s)["ok"] and read(o/"_vault/manifest.json")["bindings"][0]["fields"]["N"]["owner"]["refs"][0]["path"]=="store/y"
    print("12 record discrepancies detected; ranked sources, permissions, evidence, recovery and control passed")
if __name__=="__main__":
    with tempfile.TemporaryDirectory() as t:test(Path(t))
