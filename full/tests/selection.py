"""Minimal quality-control faults. Run with python3 -B tests/selection.py."""
from pathlib import Path
import sys, tempfile, contextlib,io
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from vault import Vault, save, read, verify

# A, B and C are deliberately different despite sharing a numeric reading.
SCENARIOS=[
    ("same value wrong code", "007",5,0.45),
    ("different code", "7",3,0.45),
    ("impossible code", "0007",3,0.45),
    ("same value repeated", "B",6,1.2),
    ("missing marker", "C",8,-999.0),
    ("marker before zero", "D",9,-999.0),
    ("omitted true zero", "D",None,None),
    ("omitted valid", "007",None,None),
    ("nearby whitespace","7",11,0.45),
]
CLEAN=[
    ("correct id","007",3,0.45),
    ("correct zero","D",10,0.0),
    ("correct ambiguous","B",None,None),
    ("correct no row","NONE",None,None),
    ("correct missing","C",None,None),
    ("correct leading space"," 7",11,0.45),
]
def run(root):
    src=root/"in"
    cases=SCENARIOS+CLEAN
    qs=[dict(query=str(i),kind="sample",where=dict(channel=x,year=2024),value_column="reading",missing=["-999"]) for i,(_,x,_,_) in enumerate(cases)]
    save(src/"case.json",dict(case_id="typed",queries=qs,restricted_paths=["off/"]))
    body='# synthetic\nchannel,year,reading,remark\n007,2024.0,0.45,"first\nsecond"\n7,2024,0.45,short\nB,2024,1.2,one\nB,2024,1.2,two\nC,2024,-999,none\nD,2024,-999,retry\nD,2024,0,actual\n 7,2024,0.45,space\nE,2024,NaN,invalid\n'
    (src/"sample.csv").write_bytes(body.encode())
    v=Vault(src,root/"out",root/"work")
    submitted={str(i):dict(id="S" if line else None,line=line,value=val) for i,(_,ch,line,val) in enumerate(cases)}
    rec=v.copy("sample.csv","data/S.csv")
    v.write("index.json",[dict(id="S",kind="sample",path=rec["dst"],sha256=rec["sha256"],sources=["sample.csv"])])
    result=dict(case_id="typed",status="partial",answers=submitted,current={"S":"S"})
    with contextlib.redirect_stdout(io.StringIO()):
        v.finish(result)
    assert read(root/"out/result.json")==result and verify(root/"out",src)["ok"]
    claims=read(root/"out/_vault/manifest.json")["citations"]
    states={cases[int(x["query"])][0]:x["status"] for x in claims}
    if hasattr(v,"lookup"):
        for i,(name,ch,line,value) in enumerate(cases[len(SCENARIOS):],len(SCENARIOS)):
            hit,reason=v.lookup({"S":"sample.csv"},"reading",qs[i]["where"],missing=["-999"],number=True)
            if line:
                assert hit==submitted[str(i)] and reason=="unique"
            else:
                assert hit is None and reason=={"B":"ambiguous","NONE":"no_match","C":"missing"}[ch]
        assert v.lookup({"S":"sample.csv"},"reading",{"channel":"E"},number=True)==(None,"invalid")
        assert v.lookup({"S":"sample.csv"},"reading",{"channel":"D"},missing=[-999])[0]["value"]=="0"
        try:
            v.lookup({"S":"off/hidden.csv"},"reading",{"channel":"D"})
        except ValueError:
            pass
        else:
            raise AssertionError("unlisted table was accepted")
    return states
if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        states=run(Path(tmp))
        assert all(states[x[0]]=="review" for x in SCENARIOS),states
        assert all(states[x[0]]==("matched" if x[2] else "no_claim") for x in CLEAN),states
        print("9 selection faults detected; 6 controls passed")
