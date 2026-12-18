"""Independent reconciliation and repair controls. No download or pre-existing work order needed."""
import tempfile,sys,contextlib,io,json,hashlib,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"examples/reconciliation")]
from vault import Vault,save,read,verify,sha
from run import fixture,settings

def quiet(fn):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn()

def check(t, fault,repair):
    s=t/"input";o=t/"output";w=t/"work"
    fixture(s)
    c=read(s/"case.json")
    c.update(spot_checks=["data/b.csv","data/partial.txt"],restricted_paths=["blocked/"])
    c["output_contract"]["result.json"].update(skipped=[],unmatched=[],checked={})
    c["output_contract"]["index.json"][0]["rows"]="integer"
    save(s/"case.json",c)
    (s/"blocked").mkdir()
    (s/"blocked/no.txt").write_bytes(b"not authorized")
    (s/"data/partial.txt").write_bytes(b"partial")
    if fault=="tied_notice":
        with (s/"notice.csv").open("a",encoding="utf8") as f:
            f.write("A,A,2024-02-02,yes\n")
    original={p:sha(p) for p in [s/"ledger.csv",s/"notice.csv",s/"case.json",*list((s/"data").iterdir())]}
    v=Vault(s,o,w)
    assert "blocked/no.txt" not in v.files
    if fault=="tied_notice":
        try:
            v.batch("docs/{id}.csv",**settings())
        except ValueError:
            assert not v.ops and read(o/"result.json")["status"]=="partial"
            v._done=True
            return
        raise AssertionError("competing notices silently accepted")
    R=v.batch("docs/{id}.csv",**settings())
    ix=read(o/"index.json")
    ops=[json.loads(l) for l in (o/"operations.jsonl").read_text().splitlines()]
    expected=json.loads(json.dumps([R,ix,ops]))
    assert R["current"]==dict(A="B",B="B") and R["answers"]["Query"]==dict(value=0.57,id="B",line=4)
    if fault=="omit":ix.pop()
    if fault=="duplicate":ix.append(dict(ix[0]))
    if fault=="alias":ix[-1]["sources"].pop()
    if fault=="count":ix[0]["rows"]=27
    if fault=="spot":R["checked"]["data/b.csv"]="A"
    if fault=="unclaimed":R["unmatched"]=[]
    if fault=="version":R["current"]["A"]="A"
    if fault=="restore":R["recovery"][0]["src"]=None
    if fault=="question":R["answers"].clear()
    if fault=="restricted":R["skipped"]=[]
    if fault=="version_blank":
        R["current"]={"A":"A","B":"A"}
        R["answers"]["Query"]=dict(value=None,id=None,line=None)
    if fault=="index_blank":
        ix.pop()
        R["answers"]["Query"]=dict(value=None,id=None,line=None)
    if fault=="answers_missing":R.pop("answers")
    if fault=="wrong_cell":R["answers"]["Query"]["value"]=8.5
    if fault=="log":ops[0]["sha256"]="0"*64
    if fault=="unknown_field":
        ix[0]["custom"]="retain me"
        ix[-1]["rows"]=50
    if fault=="competing":
        ix.append(dict(ix[-1],title="other"))
    if fault=="ambiguous":
        # A second destination is not a licence to silently invent the missing registration.
        ix.append(dict(ix[0],id="external"))
    if fault=="manual":
        del v._rules
        R["current"]["A"]="A"
    if fault=="foreign":
        ix[0]["rows"]=99
    v.write("index.json",ix)
    v.write("operations.jsonl",ops)
    if fault=="foreign":
        (o/"index.json").write_bytes(b"outside edit\n")
        try:
            quiet(lambda:v.finish(R,repair=True))
        except ValueError:
            assert (o/"index.json").read_bytes()==b"outside edit\n" and not (w/"revisions").exists()
            return
        raise AssertionError("external edit not detected")
    before=json.loads(json.dumps([R,ix,ops]))
    quiet(lambda:v.finish(R,repair=repair))
    actual=[read(o/"result.json"),read(o/"index.json"),[json.loads(l) for l in (o/"operations.jsonl").read_text().splitlines()]]
    assert verify(o,s)["ok"] and all(sha(p)==d for p,d in original.items())
    audit=read(o/"_vault/audit.json")["reconciliation"]
    if fault=="clean":
        assert audit["status"]=="consistent" and actual==expected and not audit["findings"]
    elif fault in ("unknown_field","competing","ambiguous","manual"):
        assert actual==before and not audit["repairs"] and audit["status"] in {"unverified","review"}
    elif repair:
        assert audit["status"]=="repaired" and audit["repairs"] and actual==expected, (fault,audit)
        path,=list((w/"revisions").glob("*.json"))
        history=read(path)
        assert history["before"]["index.json"]==before[1] and history["after"]["result.json"]==actual[0]
    else:
        assert audit["findings"] and audit["status"]=="review" and actual==before
if __name__=="__main__":
    errors="omit duplicate alias count spot unclaimed version restore question restricted version_blank index_blank answers_missing wrong_cell log".split()
    with tempfile.TemporaryDirectory() as t:
        for item in errors:
            for mode in (False,True):check(Path(t)/(item+str(mode)),item,mode)
        for item in ("clean","unknown_field","competing","ambiguous","manual","tied_notice","foreign"):
            check(Path(t)/item,item,True)
    print("15 detected, 15 repaired, 7 preservation controls passed")
