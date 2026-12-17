"""Physical citations for CSV/TSV. No network or persistent inputs."""
from pathlib import Path
import tempfile, sys, contextlib, io, json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from vault import Vault,save,read,verify,table
def fixture(t, fault):
    src,out,w=t/"input",t/"out",t/"work"
    sample=dict(query="Q",year=2011,value_column="reading")
    if fault=="column": sample["value_column"]="bad"
    if fault=="selector": sample["year"]=2021
    save(src/"case.json",dict(case_id="</script><b>demo</b>",queries=[sample]))
    content='# note\r\n\r\nyear,desc,reading\r\n2010,"one\r\ntwo",0.35\r\n\r\n2011,"end",0.35\r\n'
    (src/"x.csv").write_bytes(content.encode("utf-8-sig"))
    v=Vault(src,out,w)
    where=v.table("x.csv",lines=True)
    assert [l for l,row in where]==[4,7] and where[0][1]["desc"]=="one\ntwo"
    assert v.table("x.csv")==[row for _,row in where]
    rec=v.copy("x.csv","store/x.csv")
    v.write("index.json",[dict(id="C",path=rec["dst"],sha256=rec["sha256"],sources=["x.csv"])])
    answer=dict(value=0.35,id="C",line=7)
    if fault=="cell":answer["value"]=3.5
    if fault=="unknown":answer["id"]="Y"
    if fault=="line":answer["line"]=5
    if fault=="equal_cell_wrong_row":answer["line"]=4
    if fault=="absent":answer=dict(value=None,id=None,line=None)
    if fault=="missing_value":answer["value"]=None
    result=dict(answers={"Q":answer},current={"C":"D" if fault=="version" else "C"},case_id=v.case["case_id"])
    with contextlib.redirect_stdout(io.StringIO()):
        v.finish(result)
    assert read(out/"result.json")==result and verify(out,src)["ok"]
    page=(out/"_vault/REVIEW.html").read_text(encoding="utf8")
    assert "</script><b>demo" not in page and "{{ARCHIVE_DATA}}" not in page
    proof=read(out/"_vault/manifest.json")["citations"][0]
    warnings=read(out/"_vault/audit.json")["warnings"]
    if fault in ("clean","absent"):
        assert not warnings and proof["status"]==("matched" if fault=="clean" else "no_claim")
    else:
        assert any("引文 Q" in w for w in warnings), (fault,warnings)
if __name__=="__main__":
    with tempfile.TemporaryDirectory() as root:
        for k in ("clean","absent","cell","column","unknown","line","equal_cell_wrong_row","selector","missing_value","version"):
            fixture(Path(root)/k,k)
    print("8 incorrect citations detected; 2 controls passed")
