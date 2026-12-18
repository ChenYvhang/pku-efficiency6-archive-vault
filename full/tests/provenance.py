"""Contradictions in bibliographic metadata or citations with intact files. Stdlib only."""
import contextlib,io,json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from vault import Vault, save, read, verify, VERSION

FAULTS=["wrong_title","wrong_year","wrong_id","cleared_value","absent_fact","conflict_filled","wrong_text_line",
        "wrong_table_row","wrong_kind","wrong_structured_ref"]
def test(t,scenario):
    src,out,work=t/"input",t/"output",t/"work"
    save(src/"case.json",dict(case_id="local-proof",register="ledger.csv",amendments="edit.csv",
         output_contract={"result.json":{"case_id":"string","status":"string"},"index.json":"index"}))
    (src/"ledger.csv").write_bytes(b"id,title,author,year,serial\nR1,Before,,2020,withdrawn\n")
    (src/"edit.csv").write_bytes(b"id,key,value\nR1,title,Released\nR1,serial,REMOVE\n")
    (src/"entry.txt").write_bytes(b"author: Doe; Qi\nserial: hidden\nowner: X\nowner: Y\n")
    v=Vault(src,out,work)
    ledger=v.register("ledger.csv","id",patches=("edit.csv","id","key","value"),clear="REMOVE")
    values,refs=v.metadata({k:k for k in ("author","title","serial","year","owner","amount")},ledger["R1"],"entry.txt")
    assert values==dict(author="Doe; Qi",title="Released",serial=None,year="2020",owner=None,amount=None)
    op=v.copy("entry.txt","docs/record.txt")
    row=dict(id="R1",sources=["entry.txt"],path=op["dst"],sha256=op["sha256"],fields=values,refs=refs)
    values.update(year=2020,author=["Doe","Qi"])
    if scenario=="wrong_title":values["title"]="Before"
    if scenario=="wrong_year":values["year"]=2021
    if scenario=="wrong_id":row["id"]="R2"
    if scenario=="cleared_value":values["serial"]="withdrawn"
    if scenario=="absent_fact":values["amount"]="0"
    if scenario=="conflict_filled":values["owner"]="Y"
    if scenario=="wrong_text_line":refs["author"]="text:2"
    if scenario=="wrong_table_row":refs["year"]="reg:9"
    if scenario=="wrong_kind":refs["title"]="reg:1"
    if scenario=="wrong_structured_ref":refs["title"]={"path":"ledger.csv","data_row":1}
    v.write("index.json",[row])
    with contextlib.redirect_stdout(io.StringIO()):
        v.finish(dict(case_id="local-proof",status="partial"))
    assert read(out/"index.json")==[row] and verify(out,src)["ok"]
    return [s for s in read(out/"_vault/audit.json")["warnings"] if "index.json" in s]
if __name__=="__main__":
    with tempfile.TemporaryDirectory() as d:
        results={k:test(Path(d)/k,k) for k in ["control"]+FAULTS}
        assert not results["control"] and all(results[k] for k in FAULTS),results
        print(VERSION,"10 field discrepancies flagged; control passed")
