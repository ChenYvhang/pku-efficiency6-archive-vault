"""Six equivalent handovers: CSV encoding × ZIP name encoding. Only local synthetic files."""
import contextlib
import io
import itertools
import zipfile
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vault import Vault, verify, save, sha
from guard_test import rawzip, h


def exercise(base, table_codec, name_codec):
    src, out, work = base/"in", base/"out", base/"work"
    (src/"docs").mkdir(parents=True)
    save(src/"case.json", dict(case_id="portable", register="register.csv", amendments="changes.csv",
                               material_root="docs", output_contract={"case_id":"string","catalog":[],"status":"string"}))
    content = "编制：宋白\n年份：2012\n仪器：表面温度计\n".encode("utf-16")
    name = "交付/记录 #7.txt"
    if name_codec=="utf-8":
        with zipfile.ZipFile(src/"docs/in.zip","w") as z:
            z.writestr(name,content)
    else:
        (src/"docs/in.zip").write_bytes(rawzip([(name,content)], name_codec))
    ledger = "id,author,year,device,sha\nP7,待补,2011,保留," + h(content) + "\n"
    patch = ("code,field,new,revision,approved\nP7,year,2014,11,Y\nP7,device,取消,4,Y\n"
             "P7,year,2013,2,Y\nP7,author,未签字,30,N\n")
    (src/"register.csv").write_bytes(ledger.encode(table_codec))
    (src/"changes.csv").write_bytes(patch.encode(table_codec))
    v = Vault(src,out,work)
    row = v.register("register.csv","id",patches=("changes.csv","code","field","new"),
                     keep=lambda r:r["approved"]=="Y",order=lambda r:int(r["revision"]),clear="取消")["P7"]
    p, = v.find(row["sha"])
    assert p=="docs/in.zip!/"+name
    values, refs = v.metadata({"author":["author","编制"],"year":["year","年份"],"device":["device","仪器"]},row,p)
    assert values==dict(author="宋白",year="2014",device=None)
    assert refs["author"]["line"]==1 and refs["year"]["data_row"]==1 and refs["device"]["cleared"]
    v.copy(p,"objects/report.txt")
    with contextlib.redirect_stdout(io.StringIO()):
        v.finish(dict(case_id="portable",catalog=[dict(values=values,sources=refs)],status="partial"))
    assert verify(out,src)["ok"] and sha(out/"objects/report.txt")==h(content)
    return sha(out/"result.json")


if __name__ == "__main__":
    results = []
    with tempfile.TemporaryDirectory() as root:
        for i,(a,b) in enumerate(itertools.product(("utf-8","utf-16","gb18030"),("utf-8","gbk"))):
            results.append(exercise(Path(root)/str(i),a,b))
    assert len(set(results))==1
    print("6 equivalent handovers passed. Consistent result:",results[0])
