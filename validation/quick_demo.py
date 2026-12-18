"""Self-contained exercise for a local checkout. Only the two sandbox mount points are redirected."""
import json
import sys
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kit import Job, cover, sha
from recheck import verify


def demo(root):
    src, out = root / "input", root / "output"
    src.mkdir()
    out.mkdir()
    (src / "case.json").write_bytes(b'{"case_id":"example","forbidden":["private"]}')
    data = b"abc"
    (src / "a.txt").write_bytes(data)
    (src / "alias.txt").write_bytes(data)
    with zipfile.ZipFile(src / "data.zip", "w") as z:
        z.writestr("copy.txt", data)
    mounts = {"/input": src, "/app/output": out}
    with patch("kit.Path", side_effect=lambda p: mounts.get(p, Path(p))):
        job = Job()
    candidates = [("a.txt", ""), ("alias.txt", ""), ("data.zip", "copy.txt")]
    files = [job.raw(*pair) for pair in candidates]
    cover([sha(data)] * len(candidates), map(sha, files))
    try:
        job.put("wrong.txt", b"xyz", want=sha(data))
    except ValueError:
        assert not (out / "wrong.txt").exists()
    else:
        raise AssertionError("wrong version written")
    job.put("objects/a.txt", files[0], want=sha(data))
    job.finish({"case_id": job.case["case_id"], "source": "a.txt", "status": "ok"},
               {"result.json", "objects/a.txt"})
    receipt = out / "_vault/check.json"
    obj = json.loads(receipt.read_bytes())
    matches = obj["matches"]["objects/a.txt"]
    assert matches == ["a.txt", "alias.txt", "data.zip!/copy.txt"]
    print("Sources", matches)
    print("Verified", verify(out, src))
    matches.pop()
    receipt.write_bytes(json.dumps(obj).encode())
    try:
        verify(out, src)
    except ValueError as reason:
        assert str(reason) == "incomplete or wrong byte matches"
        print("Caught an omitted source with unchanged object bytes.")
    else:
        raise AssertionError("missing source accepted")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        demo(Path(directory))
