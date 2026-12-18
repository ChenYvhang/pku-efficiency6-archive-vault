"""Test the query cache, independent audit, and honest explanations."""
import contextlib,io,sys,tempfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from vault import Vault,read,save,verify

with tempfile.TemporaryDirectory() as t:
    root=Path(t)
    src=root/"in"
    save(src/"case.json",dict(case_id="retest",queries=[dict(query="Q",where={"station":"01"},value_column="t",missing=["-99"])]))
    (src/"obs.csv").write_bytes(b"station,t\n01,-99\n01,0\n02,3\n02,3\n03,-99\n")
    v=Vault(src,root/"out",root/"work")
    def ask(x):
        return v.lookup({"a":"obs.csv"},"t",{"station":x},missing=["-99"],number=True)
    with patch.object(v,"table",wraps=v.table) as calls:
        hit,why=ask("01")
        assert hit==dict(id="a",value=0.0,line=3) and why=="unique"
        assert v.last_lookup["excluded"]==[dict(id="a",line=2)]
        assert ask("02")== (None,"ambiguous") and v.last_lookup["valid_rows"]==2
        assert [x["line"] for x in v.last_lookup["locations"]]==[4,5]
        assert ask("03")== (None,"missing") and "第 6 行" in v.last_lookup["explanation"]
        assert ask("1")== (None,"no_match") and not v.last_lookup["locations"]
        assert calls.call_count==1
        v.table("obs.csv")[1]["t"]="123"
        assert ask("01")[0]==hit
        copy=v.copy("obs.csv","data/obs.csv")
        v.write("index.json",[dict(id="a",path=copy["dst"],sha256=copy["sha256"],sources=["obs.csv"])])
        # Persisted receipt in this fixture also uses the same explicitly stated missing code.
        with contextlib.redirect_stdout(io.StringIO()):
            v.finish(dict(case_id="retest",answers=dict(Q=hit)))
        assert calls.call_count==3
        assert read(v.out/"_vault/manifest.json")["citations"][0]["status"]=="matched"
        assert verify(v.out,src)["ok"]
    print("lookup cache, explanations, isolation and independent check passed")
