"""A control sheet with quoted CRLF, an archive-only recovery and a package-only manifest."""
import sys,io,tempfile,hashlib,contextlib,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from vault import Vault,save,read,verify
from unittest.mock import patch

def rejects(fn):
    try:fn()
    except (ValueError,OSError):return
    raise AssertionError("expected refusal")

def test(root):
    s,o,w=(root/x for x in ("s","o","w"))
    save(s/"case.json",dict(case_id="local",register="admin.csv",output_contract={"result.json":dict(status="",case_id="")}))
    ctl=b'\xef\xbb\xbfid,notes\r\ns1," x\r\ny "\r\ns2,last\r\n'
    (s/"admin.csv").write_bytes(ctl)
    data="测量原件".encode("utf8")
    (s/"sample.txt").write_bytes(data)
    h=hashlib.sha256(data).hexdigest()
    for repeat in range(2):
        v=Vault(s,o,w)
        rows=v.table("admin.csv",strip=False,lines=True)
        assert rows==[(2,dict(id="s1",notes=" x\r\ny ")),(4,dict(id="s2",notes="last"))]
        assert v.table("admin.csv")[0]["notes"]=="x\ny"
        passages=[dict(pid="001",text="A\u2028B\u2029C\u0085D"),dict(pid="002",text="second")]
        assert v.write("excerpt.jsonl",passages)==passages
        v.copy_control("admin.csv","control/reference.csv")
        assert (o/"control/reference.csv").read_bytes()==ctl
        rejects(lambda:v.copy_control("case.json","docs/other.json"))
        v.copy("sample.txt","internal/x")
        rejects(lambda:v.restore("internal/x","back/mismatch","0"*64))
        with patch.object(v,"source",side_effect=AssertionError("read original instead of archive")):
            receipt=v.restore("internal/x","back/first",h)
            v.restore("internal/x","back/second",h)
            assert receipt["from_archive"]=="internal/x" and receipt["src"]=="sample.txt"
        assert (o/"back/first").read_bytes()==(o/"back/second").read_bytes()==data
        index="name,digest\r\nA.txt,"+h+"\r\n"
        rejects(lambda:v.pack("bad.zip",{"index.csv":"internal/x"},inline={"index.csv":index}))
        rejects(lambda:v.pack("bad.zip",{"A.txt":"internal/x"},inline={"INDEX.CSV":index},expected=["A.txt","index.csv"]))
        assert not (o/"bad.zip").exists()
        v.pack("packet.zip",{"A.txt":"internal/x"},inline={"index.csv":index},expected=["index.csv","A.txt"])
        assert not (o/"index.csv").exists()
        with zipfile.ZipFile(o/"packet.zip") as z:
            assert z.read("index.csv")==index.encode() and z.read("A.txt")==data
        with contextlib.redirect_stdout(io.StringIO()):v.finish(dict(case_id="local",status="complete"))
        assert verify(o,s)["ok"]
        m=read(o/"_vault/manifest.json")
        assert m["packages"]["packet.zip"]["index.csv"]["inline"] and m["operations"][2]["from_archive"]=="internal/x"
    p=o/"internal/x"
    p.write_bytes(b"changed")
    rejects(lambda:v.restore("internal/x","back/third",h))
    assert not (o/"back/third").exists() and not verify(o,s)["ok"]
    print("verbatim table, control copy, two restores, inline index, rerun and tamper tests passed")

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as t:test(Path(t))
