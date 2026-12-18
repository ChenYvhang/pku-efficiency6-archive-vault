"""Offline re-check for kit.py. Supply --src only with a trusted receipt and renewed read permission."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

def require(value, label):
    if not value:
        raise ValueError(str(label))

def locate(root, key):
    p = Path(root)
    for part in key.split("/"):
        require(part not in ("", ".", "..") and not set("\\:\x00").intersection(part), key)
        p = p / part
        require(not p.is_symlink(), key)
    require(p.is_file(), key)
    return p

def digest(stream):
    h = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1048576), b""):
        h.update(chunk)
    return h.hexdigest()

def verify(out, src=None, receipt=None):
    out = Path(out)
    require(out.is_dir() and not out.is_symlink(), "not an output directory")
    internal = receipt is None
    file = locate(out, "_vault/check.json") if internal else Path(receipt)
    require(file.is_file() and not file.is_symlink(), "missing receipt")
    def unique(pairs):
        d = dict(pairs)
        require(len(d)==len(pairs), "duplicate receipt key")
        return d
    obj = json.loads(file.read_bytes(), object_pairs_hook=unique)
    seen, outputs, inputs = set(), obj["files"], obj["inputs"]
    for p in out.rglob("*"):
        require(not p.is_symlink(), p)
        if p.is_dir() or (internal and p==file):
            continue
        rel = p.relative_to(out).as_posix()
        require(p.is_file() and p.stat().st_nlink==1 and rel in outputs, rel)
        with p.open("rb") as f:
            require(digest(f)==outputs[rel], rel)
        seen.add(rel)
    require("result.json" in outputs and seen==outputs.keys(), "missing outputs")
    reverse = {}
    for name,h in inputs.items():
        reverse.setdefault(h,[]).append(name)
    same = {p:sorted(reverse[h]) for p,h in outputs.items() if h in reverse}
    require(same==obj["matches"], "incomplete or wrong byte matches")
    require(obj["refs"].keys()==inputs.keys(), "input coverage")
    blocked = [x.rstrip("/") for x in obj["skip"]]
    for key in sorted(inputs,key=lambda k:(k!="case.json",k)):
        path,member=obj["refs"][key]
        require(key==(path+"!/"+member if member else path), key)
        require(not any(path==b or key==b or key.startswith(b+"/") for b in blocked),key)
        if src is None:
            continue
        original = locate(src,path)
        if member:
            with zipfile.ZipFile(original) as archive:
                require(archive.namelist().count(member)==1, key)
                with archive.open(member) as f:
                    require(digest(f)==inputs[key], key)
        else:
            with original.open("rb") as f:
                require(digest(f)==inputs[key], key)
    return {"outputs":len(outputs),"matched_outputs":len(same),
            "inputs_checked":len(inputs) if src is not None else 0}

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out")
    parser.add_argument("--src")
    parser.add_argument("--receipt",help="work/check.json for strict output contracts")
    print(json.dumps(verify(**vars(parser.parse_args()))))
