"""One changed field per run. The input copies themselves remain intact, so hashes alone cannot pass this test."""
import contextlib, io, json, tempfile, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from vault import Vault, read, save, verify, facts

def run(base, problem):
    src,out,work=base/"in",base/"out",base/"work"
    src.mkdir(parents=True)
    for name,value in [("obs","台站中文读数"),("backup","台站中文读数"),("older","先前读数")]:
        (src/name).write_bytes(value.encode())
    shape=lambda *fields: [dict.fromkeys(fields,"string")]
    save(src/"case.json",dict(case_id="quality",output_contract={
        "result.json":{"case_id":"string","status":"string"},
        "operations.jsonl":shape("op","src","dst","sha256"),
        "index.json":shape("id","path","sha256","sources")}))
    v=Vault(src,out,work)
    op=v.copy("obs","lib/obs.txt")
    op.pop("bytes")
    m=[dict(id="S",path=op["dst"],sha256=op["sha256"],sources=["backup","obs"])]
    log=[dict(op)]
    if problem=="wrong_copy_source": log[0]["src"]="older"
    if problem=="wrong_copy_target": log[0]["dst"]="lib/absent.txt"
    if problem=="wrong_copy_hash": log[0]["sha256"]="d"*64
    if problem=="omitted_copy": log=[]
    if problem=="double_copy": log.append(dict(op))
    if problem=="wrong_index_target": m[0]["path"]="lib/absent.txt"
    if problem=="wrong_index_hash": m[0]["sha256"]="f"*64
    if problem=="wrong_index_source": m[0]["sources"].append("older")
    if problem=="missing_index_key": del m[0]["sources"]
    if problem=="missing_operation_key": del log[0]["src"]
    v.write("index.json",m)
    v.write("operations.jsonl",log)
    with contextlib.redirect_stdout(io.StringIO()):
        v.finish(dict(case_id="quality",status="complete"))
    assert verify(out,src)["ok"]
    assert json.loads((out/"index.json").read_bytes())==m
    return read(out/"_vault/audit.json")["warnings"]

if __name__=="__main__":
    cases=["clean","wrong_copy_source","wrong_copy_target","wrong_copy_hash","omitted_copy","double_copy",
           "wrong_index_target","wrong_index_hash","wrong_index_source","missing_index_key","missing_operation_key"]
    with tempfile.TemporaryDirectory() as t:
        result={k:run(Path(t)/k,k) for k in cases}
    assert not result["clean"], result
    for case in cases[1:]:
        assert result[case] and any("operations.jsonl" in m or "index.json" in m for m in result[case]), case
    print("10 discrepancies flagged; clean handover passed")
