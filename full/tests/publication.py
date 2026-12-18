"""Retry, late failure, external change and recovery simulations. No network or arbitrary input."""
import os,sys,tempfile,shutil,errno,json,contextlib,io,subprocess
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"examples/reconciliation")]
from run import fixture,settings
from vault import facts,save,read,verify,sha
import publish_batch as pb

def refuses(fn,msg):
    try:fn()
    except (OSError,ValueError,RuntimeError,KeyError):return
    raise AssertionError(msg)

def test(root):
    s,o,w=(root/name for name in ("input","output","work"))
    fixture(s)
    (s/"private").mkdir()
    (s/"private/x.txt").write_text("forbidden fixture",encoding="utf8")
    c=read(s/"case.json")
    c["output_contract"]["result.json"]["skipped"]=[]
    save(s/"case.json",c)
    opts=dict(layout="docs/{id}.csv",**settings())
    facts(s,o,w,skip=["private/"],brief=True)
    preview=pb.inventory(o)
    assert read(o/"result.json")["status"]=="partial"
    assert not pb.deliver(s,o,w,opts,dry_run=True)["published"] and preview==pb.inventory(o)
    pb.deliver(s,o,w,opts)
    before=pb.inventory(o)
    assert read(o/"result.json")["skipped"]==["private"]
    assert verify(o,s)["ok"] and "private/x.txt" not in str(read(o/"_vault/manifest.json"))
    assert read(o/"_vault/plan.json")["layout"]==opts["layout"]
    plan=o/"_vault/plan.json"
    original=plan.read_bytes()
    plan.write_bytes(b"{}")
    assert not verify(o,s)["ok"]
    plan.write_bytes(original)
    assert pb.deliver(s,o,w,opts)["published"] and before==pb.inventory(o)
    refuses(lambda:pb.deliver(s,o,w,dict(opts,layout="same.csv")),"duplicate destination")
    assert before==pb.inventory(o)
    refuses(lambda:pb.deliver(s,o,w,dict(opts,changes=["old","new","date_missing","state","yes"])),"bad heading")
    assert before==pb.inventory(o)
    notice=s/"notice.csv"; text=notice.read_bytes()
    notice.write_bytes(text+b"A,A,2024-02-02,yes\n")
    refuses(lambda:pb.deliver(s,o,w,opts),"ambiguous rule accepted")
    notice.write_bytes(text)
    assert before==pb.inventory(o)
    fake_space=shutil.disk_usage(o)._replace(free=0)
    with patch("ingest.shutil.disk_usage",return_value=fake_space):
        refuses(lambda:pb.deliver(s,o,w,opts),"disk full")
    assert before==pb.inventory(o)
    with patch("archive_engine.Vault._stamp",side_effect=OSError(errno.ENOSPC,"test disk full")):
        refuses(lambda:pb.deliver(s,o,w,opts),"failed seal")
    assert before==pb.inventory(o)
    replace=os.replace
    alt=dict(opts,layout="new/{id}.csv")
    for phase in ("old","new","state"):
        injected=[]
        def fail(a,b):
            a,b=Path(a),Path(b)
            tests={"old":b.parent.name=="previous" and b.name=="index.json",
                   "new":a.parent.name=="ready" and b.name=="index.json",
                   "state":b.name==pb.STATE}
            if tests[phase] and not injected:
                injected.append(phase)
                raise OSError("deliberate "+phase)
            return replace(a,b)
        with patch("os.replace",side_effect=fail):
            refuses(lambda:pb.deliver(s,o,w,alt),"commit succeeded")
        assert injected and before==pb.inventory(o) and verify(o,s)["ok"]
    assert pb.deliver(s,o,w,alt)["published"] and not (o/"docs").exists() and (o/"new/B.csv").exists()
    assert verify(o,s)["ok"]
    for head in ["_vault/REVIEW.html","result.json","new/B.csv","index.json"]:
        p=o/head; prev=p.read_bytes()
        p.write_bytes(b"external")
        refuses(lambda:pb.deliver(s,o,w,alt),"manual file not protected")
        assert p.read_bytes()==b"external"
        p.write_bytes(prev)
    (o/"unrelated.txt").write_bytes(b"foreign")
    refuses(lambda:pb.deliver(s,o,w,alt),"foreign addition")
    assert (o/"unrelated.txt").read_bytes()==b"foreign"
    (o/"unrelated.txt").unlink()
    (o/pb.STAGE).mkdir()
    refuses(lambda:pb.deliver(s,o,w,opts),"stale transaction")
    assert (o/pb.STAGE).is_dir()
    (o/pb.STAGE).rmdir()
    (w/"duplicate.json").write_bytes(b'{"layout":"a","layout":"b"}')
    refuses(lambda:pb.read_plan("duplicate.json",w),"ambiguous key")
    refuses(lambda:pb.read_plan(s/"case.json",w),"plan escaped work")
    save(w/"plan.json",opts)
    for flags in (["--dry-run"],[]):
        res=subprocess.run([sys.executable,"-B",str(ROOT/"vault.py"),"run","plan.json","--src",str(s),"--out",str(o),"--work",str(w)]+flags,capture_output=True)
        assert res.returncode==0,res.stderr
        assert json.loads(res.stdout)["published"]==bool(not flags)
    assert verify(o,s)["ok"]
    # If the rollback itself fails, preserve both the old and staged files and block later retries.
    old=pb.inventory(o)
    def interrupted(a,b):
        if (Path(a).parent.name=="ready" and Path(a).name=="index.json") or Path(a).parent.name=="previous":
            raise OSError("simulated unavailable media")
        return replace(a,b)
    with patch("os.replace",side_effect=interrupted):
        try:pb.deliver(s,o,w,opts)
        except RuntimeError as e:assert "manual recovery" in str(e)
        else:raise AssertionError("lost rollback failure")
    journal=read(o/pb.STAGE/"journal.json")
    assert journal["previous"]==old==pb.inventory(o/pb.STAGE/"previous")
    pending=pb.inventory(o)
    refuses(lambda:pb.deliver(s,o,w,opts),"did not block pending recovery")
    assert pb.inventory(o)==pending

def limits(root):
    s,o,w=(root/name for name in ("input","output","work"))
    fixture(s)
    c=read(s/"case.json")
    shape=c["output_contract"]
    shape["result.json"].update(skipped=[],missing=[],unmatched=[],checked={})
    c["output_contract"]=dict(required_outputs=list(shape)+["docs/","back/"],
        result_fields=shape["result.json"],index_entry_fields=shape["index.json"][0],
        operation_fields=shape["operations.jsonl"][0])
    save(s/"case.json",c)
    opts=dict(layout="docs/{id}.csv",**settings())
    (s/"data/private").mkdir()
    (s/"data/private/unread.csv").write_bytes(b"excluded")
    pb.deliver(s,o,w,opts,skip=["data/private/"])
    assert read(o/"result.json")["skipped"]==["data/private"]
    assert pb.deliver(s,o,w,opts)["published"]
    assert "unread.csv" not in (o/"_vault/manifest.json").read_text(encoding="utf8")
    for k,x in [("number","false"),("missing","none"),("meta",{"title":[]}),("changes","abcde")]:
        before=pb.inventory(o)
        refuses(lambda:pb.deliver(s,o,w,{**opts,k:x}),"invalid mapping published")
        assert before==pb.inventory(o)
    for f in ("a.csv","b.csv","spare.csv"):(s/"data"/f).unlink()
    status=pb.deliver(s,o,w,opts)
    result=read(o/"result.json")
    assert status["status"]=="partial" and result["missing"]==["A","B"] and result["recovery"][0]["src"] is None
    assert result["answers"]["Query"]=={"id":None,"line":None,"value":None}
    assert (o/"docs").is_dir() and (o/"back").is_dir() and read(o/"index.json")==[] and not (o/"operations.jsonl").read_bytes()
    assert verify(o,s)["ok"]
    (w/"vault_scope.json").unlink()
    refuses(lambda:pb.deliver(s,o,w,opts),"lost scope")
if __name__=="__main__":
    with tempfile.TemporaryDirectory() as folder:
        test(Path(folder))
        limits(Path(folder)/"limits")
    print("publication checks passed: preview, dry run, three commit faults, recovery hold, scope, all missing, foreign changes, replay and CLI")
