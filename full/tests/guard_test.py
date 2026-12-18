"""Regression checks for vault.py. usage: python3 tests/guard_test.py [package-dir]
Fixtures are built in a temporary directory; nothing outside it is written. Also reruns examples/handoff-mini."""
import errno, hashlib, io, json, os, shutil, struct, subprocess, sys, tempfile, zipfile, zlib
from pathlib import Path
from unittest.mock import patch
H = Path(__file__).resolve().parent
PKG = Path(sys.argv[1]) if len(sys.argv) > 1 else H.parent
sys.path.insert(0, str(PKG))
from vault import (Vault, decode, demo, diff, digest, document, facts, fields, one, place, read, resolve, reverse, save, scope, seal, sha,
                   table, text, verify)

passed = []
def reject(test, f, exception=(ValueError, KeyError, OSError)):
    try:
        f()
    except exception:
        passed.append(test)
    else:
        raise AssertionError("unexpected success: " + test)
def ok(test, cond):
    assert cond, test
    passed.append(test)

def rawzip(entries, enc="gbk"):
    """Stored ZIP whose member names are raw `enc` bytes without the UTF-8 flag (as Chinese Windows tools write)."""
    body, central = b"", b""
    for name, data in entries:
        nb, crc, off = name.encode(enc), zlib.crc32(data) & 0xFFFFFFFF, len(body)
        body += struct.pack("<IHHHHHIIIHH", 0x04034B50, 20, 0, 0, 0, 0x5921, crc, len(data), len(data), len(nb), 0) + nb + data
        central += struct.pack("<IHHHHHHIIIHHHHHII", 0x02014B50, 20, 20, 0, 0, 0, 0x5921, crc, len(data), len(data),
                               len(nb), 0, 0, 0, 0, 0x20, off) + nb
    return body + central + struct.pack("<IHHHHIIH", 0x06054B50, 0, 0, len(entries), len(entries), len(central), len(body), 0)


def mkpdf(content, info=None, compress=False, objstm_info=False):
    """A small, valid PDF built by hand: one page drawing `content` (bytes of a content stream)."""
    import zlib as _z
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>"]
    data = _z.compress(content) if compress else content
    objs.append(b"<< /Length %d%s >>\nstream\n" % (len(data), b" /Filter /FlateDecode" if compress else b"") + data + b"\nendstream")
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    info_ref = b""
    if info is not None:
        if objstm_info:
            body = b"%d 0 " % (len(objs) + 2) + info          # the info dictionary is the object after the stream itself
            stm = _z.compress(body)
            objs.append(b"<< /Type /ObjStm /N 1 /First %d /Length %d /Filter /FlateDecode >>\nstream\n" % (len(body) - len(info), len(stm)) + stm + b"\nendstream")
            info_ref = b" /Info %d 0 R" % (len(objs) + 1)
        else:
            objs.append(info)
            info_ref = b" /Info %d 0 R" % len(objs)
    out, offs = bytearray(b"%PDF-1.5\n"), []
    for n, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % n + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offs)
    out += b"trailer\n<< /Size %d /Root 1 0 R%s >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, info_ref, xref)
    return bytes(out)

def document_bytes(raw, ext=".pdf"):
    import archive_engine as _v
    return _v._document(raw, ext, None)

def mkoffice(kind, parts, core=None):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<Types xmlns='http://schemas.openxmlformats.org/package/2006/content-types'/>")
        for name, body in parts.items():
            z.writestr(name, body)
        if core:
            z.writestr("docProps/core.xml", "<cp:coreProperties xmlns:cp='http://schemas.openxmlformats.org/package/2006/metadata/core-properties' "
                       "xmlns:dc='http://purl.org/dc/elements/1.1/' xmlns:dcterms='http://purl.org/dc/terms/'>" + core + "</cp:coreProperties>")
    return buf.getvalue()

W = "xmlns:w='http://schemas.openxmlformats.org/wordprocessingml/2006/main'"
DOCX = mkoffice("docx", {"word/document.xml": f"<w:document {W}><w:body>"
                         "<w:p><w:r><w:t>标题：样窗复测报告</w:t></w:r></w:p>"
                         "<w:p><w:r><w:t>编写：</w:t></w:r><w:r><w:t>林一</w:t></w:r><w:r><w:tab/><w:t>年份：2024</w:t></w:r></w:p>"
                         "<w:tbl><w:tr><w:tc><w:p><w:r><w:t>波长</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>透过率</w:t></w:r></w:p></w:tc></w:tr>"
                         "<w:tr><w:tc><w:p><w:r><w:t>550</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>74.27</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"
                         "</w:body></w:document>"},
                core="<dc:title>样窗复测</dc:title><dc:creator>林一</dc:creator><dcterms:created>2024-03-02T08:00:00Z</dcterms:created>")
S = "xmlns='http://schemas.openxmlformats.org/spreadsheetml/2006/main' xmlns:r='http://schemas.openxmlformats.org/officeDocument/2006/relationships'"
XLSX = mkoffice("xlsx", {
    "xl/workbook.xml": f"<workbook {S}><sheets><sheet name='读数' sheetId='1' r:id='rId1'/><sheet name='备注' sheetId='2' r:id='rId2'/></sheets></workbook>",
    "xl/_rels/workbook.xml.rels": "<Relationships xmlns='http://schemas.openxmlformats.org/package/2006/relationships'>"
                                  "<Relationship Id='rId1' Target='worksheets/sheet1.xml'/><Relationship Id='rId2' Target='worksheets/sheet2.xml'/></Relationships>",
    "xl/sharedStrings.xml": f"<sst {S}><si><t>站位</t></si><si><t>读数</t></si><si><r><t>H</t></r><r><t>1</t></r></si></sst>",
    "xl/worksheets/sheet1.xml": f"<worksheet {S}><sheetData><row r='1'><c r='A1' t='s'><v>0</v></c><c r='B1' t='s'><v>1</v></c></row>"
                                "<row r='2'><c r='A2' t='s'><v>2</v></c><c r='B2'><v>0.42</v></c></row>"
                                "<row r='3'><c r='A3' t='inlineStr'><is><t>H2</t></is></c><c r='C3'><f>SUM(B2)</f><v>9</v></c></row></sheetData></worksheet>",
    "xl/worksheets/sheet2.xml": f"<worksheet {S}><sheetData><row r='1'><c r='A1' t='inlineStr'><is><t>说明</t></is></c></row></sheetData></worksheet>"})
A = "xmlns:a='http://schemas.openxmlformats.org/drawingml/2006/main' xmlns:p='http://schemas.openxmlformats.org/presentationml/2006/main'"
PPTX = mkoffice("pptx", {f"ppt/slides/slide{n}.xml": f"<p:sld {A}><p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>{t}</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>"
                         for n, t in ((2, "第二页：结论"), (1, "第一页：编号 P1"), (10, "第十页"))})

def h(b):
    return hashlib.sha256(b).hexdigest()

def exercise(tmp):
    src, work, out = tmp / "input", tmp / "work", tmp / "output"
    A = "标题：巡测方法\n编号：M1\n停留：30 秒\n".encode()
    B = "标题：巡测方法\n编号：M2\n停留：45 秒\n".encode()
    G = "# 字典 1.0\r\n# 编制：姚澄；Brandt, Kai\r\nfield,max\r\nPb,500\r\n".encode("gbk")
    U = b"\xff\xfe" + "编号：N1\r\n年份：2023\r\n含王水二字\r\n".encode("utf-16-le")
    inner = rawzip([("内层/深.txt", b"deep")])
    Z = rawzip([("回传/读数 表.csv", "站,值\nH1,1\n".encode("gbk")), ("回传/方法.md", A), ("回传/空.txt", b""),
                ("回传/套.zip", inner)])
    files = {"docs/a/方法.md": A, "docs/b/方法.md": B, "docs/备份 #4 [old].md": A, "docs/.hidden/cfg.yaml": b"year: 2024\n",
             "docs/gbk 表.csv": G, "docs/u16.txt": U, "docs/回传.zip": Z, "docs/empty.txt": b"", "docs/part.md": A[:20],
             "docs/报告.docx": rawzip([("word/document.xml", b"<x/>")], "utf-8"),
             "docs/private/notes.txt": b"secret-123", "docs/locked.zip": rawzip([("x.txt", b"secret-456")]),
             "admin/登记.csv": b"\xef\xbb\xbf" + ("id,路径,SHA-256\r\nM1,old/方法.md," + h(A).upper() + " \r\nM2,old/方法2.md," +
                                               h(B) + "\r\nX9,old/无.md," + "0" * 64 + "\r\n").encode(),
             "admin/别名.tsv": "名称\t指向\n甲\t乙\n乙\told/方法.md\n丙\t丁\n丁\t丙\n戊\told/不存在.md\n".encode(),
             "outside.txt": b"out of scope"}
    for name, body in files.items():
        (src / name).parent.mkdir(parents=True, exist_ok=True)
        (src / name).write_bytes(body)
    case = dict(case_id=17, material_root="docs", admin_files=[{"path": "admin/登记.csv", "role": "r"}, {"path": "admin/别名.tsv"}],
                restricted_paths=[{"path": "docs/private/", "rule": "不得读取"}, {"path": "/input/docs/locked.zip"}],
                broken=[{"link_id": "L1", "old_path": "old/读数.csv", "sha256": h("站,值\nH1,1\n".encode("gbk"))}],
                output_contract={"result.json": {"case_id": "number", "status": "complete | partial", "answers": []},
                                 "list.json": "path", "lib/": "objects"})
    save(src / "case.json", case)
    (src / "task.md").write_text("工单：docs/private 不得读取。", encoding="utf8")

    auto = scope(src, case)
    ok("scope from case.json", set(auto["skip"]) == {"docs/private", "docs/locked.zip"} and auto["roots"] == ["docs"]
       and set(auto["control"]) == {"admin/登记.csv", "admin/别名.tsv"})
    report = facts(src, tmp / "f-out", tmp / "f-work")
    ok("facts never opens off-limits paths", "secret-123" not in report and "secret-456" not in report
       and "未打开 docs/private" in report and "未打开 docs/locked.zip" in report
       and "notes.txt" not in (tmp / "f-work/vault_facts.md").read_text(encoding="utf8")
       and sorted(q.name for q in (tmp / "f-work").iterdir() if q.is_file()) == ["vault_facts.md","vault_publication.json"]
       and set(read(tmp/"f-work/vault_publication.json")["files"]) == {"result.json","_vault/","_vault/audit.json"})
    ok("facts leaves an honest placeholder", read(tmp / "f-out/result.json")["status"] == "partial")
    ok("facts decodes member names and text", "回传.zip!/回传/读数 表.csv" in report and "编制：姚澄" in report and "含王水二字" in report)
    ok("facts shows what the parsers return", 'v.fields(路径) -> {"标题": "巡测方法", "编号": "M1", "停留": "30 秒"}' in report
       and 'v.table(路径) -> 1 行，列 ["field", "max"]' in report)
    ok("facts cross-checks digests", "原文为大写" in report and "原文带空白" in report and "没有任何获准读取的实物是这个摘要" in report)
    ok("facts finds truncated copies and chains", "docs/part.md（20 字节" in report and "utf-8（末尾残缺）" in report
       and "丙 ⇒ 循环引用" in report and "戊 ⇒ old/不存在.md  （终点不在" in report and "甲 ⇒ old/方法.md  （admin/登记.csv 的 M1 行）" in report)
    bare = tmp / "bare"
    (bare / "x").mkdir(parents=True)
    (bare / "x/a.txt").write_text("secret-789", encoding="utf8")
    save(bare / "case.json", dict(case_id=1, note="x 目录禁读"))
    (bare / "task.md").write_text("x 目录不得读取", encoding="utf8")
    shy = facts(bare, tmp / "b-out", tmp / "b-work")
    ok("unrecognised restriction: nothing opened, asks for --skip", "--skip" in shy and "secret-789" not in shy
       and not (tmp / "b-work/vault_facts.md").exists())
    ok("explicit --skip proceeds", "未打开 x" in facts(bare, tmp / "b-out", tmp / "b-work", skip=["x"]))

    make = lambda o="output", w="work": Vault(src, tmp / o, tmp / w)
    v = make()
    member = "docs/回传.zip!/回传/读数 表.csv"
    ok("inventory", not v.errors and member in v.files and "docs/回传.zip!/回传/套.zip!/内层/深.txt" in v.files
       and "docs/.hidden/cfg.yaml" in v.files and v.files["docs/.hidden/cfg.yaml"]["hidden"]
       and "outside.txt" not in v.files and [o["path"] for o in v.outside] == ["outside.txt"]
       and "admin/登记.csv" in v.controls and "case.json" in v.controls)
    ok("off-limits paths are absent", not any("private" in p or "locked" in p for p in v.files)
       and {s["path"] for s in v.skipped} == {"docs/private", "docs/locked.zip"})
    ok("off-limits paths keep the spelling the case used", {s["declared"] for s in v.skipped} == {"docs/private/", "/input/docs/locked.zip"})
    ok("helpers are also methods", v.place("lib/<a>/<b>", a="x", b="y") == "lib/x/y" and v.digest(" AB ") == "ab"
       and v.resolve({"甲": "乙"}, {"乙"}) == ({"甲": "乙"}, {}))
    ok("digests named in case.json", [(d["where"], bool(d["matches"])) for d in v.case_digests()] == [("broken[0].sha256", True)])
    ok("office files are not unpacked", not any(p.startswith("docs/报告.docx!") for p in v.files))
    reject("off-limits read", lambda: v.text("docs/private/notes.txt"))
    reject("off-limits copy", lambda: v.copy("docs/private/notes.txt", "lib/x"))
    ok("encodings", v.encoding("docs/gbk 表.csv") == "gb18030" and v.encoding("docs/u16.txt") == "utf-16"
       and v.encoding(member) == "gb18030" and decode(bytes(range(64)) + b"\x00\x01")[1] == "binary")
    ok("fields in any encoding", v.fields("docs/u16.txt") == {"编号": "N1", "年份": "2023"}
       and v.fields("docs/gbk 表.csv")["编制"] == "姚澄；Brandt, Kai" and v.fields("docs/gbk 表.csv")["#"] == "字典 1.0"
       and v.fields("docs/.hidden/cfg.yaml")["year"] == "2024" and v.fields("docs/a/方法.md", lines=True)["编号"] == ("M1", 2))
    reg = v.table("admin/登记.csv")
    ok("table: BOM, CRLF, padded cells, comment lines", list(reg[0]) == ["id", "路径", "SHA-256"] and reg[0]["SHA-256"] == h(A).upper()
       and v.table("docs/gbk 表.csv") == [{"field": "Pb", "max": "500"}] and v.table(member) == [{"站": "H1", "值": "1"}])
    ok("find: case, blanks, prefix, members", v.find(reg[0]["SHA-256"] + " ") == ["docs/a/方法.md", "docs/备份 #4 [old].md", "docs/回传.zip!/回传/方法.md"]
       and v.find(h(B)[:8].upper()) == ["docs/b/方法.md"] and v.find("0" * 64) == [] and digest(" AB\tcd ") == "abcd")
    reject("find needs hex", lambda: v.find("xyz"))
    ok("helpers", {d["sha256"] for d in v.duplicates()} == {h(A), h(b"")} and v.same_names() == [dict(name="方法.md", paths=["docs/a/方法.md", "docs/b/方法.md", "docs/回传.zip!/回传/方法.md"])]
       and len(v.inventory()) == len(v.files))
    ok("grep in decoded text and members", set(v.grep("王水")) == {"docs/u16.txt"} and v.grep("H1")[member] == [(2, "H1,1")]
       and set(v.grep(r"停留：\d+", regex=True)) == {"docs/a/方法.md", "docs/b/方法.md", "docs/备份 #4 [old].md", "docs/回传.zip!/回传/方法.md"})
    ok("version diff", v.diff("docs/a/方法.md", "docs/b/方法.md") == [dict(a_line=2, b_line=2, before="编号：M1", after="编号：M2"),
                                                                dict(a_line=3, b_line=3, before="停留：30 秒", after="停留：45 秒")])
    good, bad = resolve(v.table("admin/别名.tsv") and [(r["名称"], r["指向"]) for r in v.table("admin/别名.tsv")], {"old/方法.md"})
    ok("alias chains", good == {"甲": "old/方法.md", "乙": "old/方法.md"} and bad == {"丙": "cycle", "丁": "cycle", "戊": "dangling"})

    R = v.draft()
    ok("draft has contract fields and is partial", set(R) == {"case_id", "status", "answers"} and read(out / "result.json")["status"] == "partial")
    reject("relative path escape", lambda: v.copy("docs/a/方法.md", "../escape"))
    reject("reserved target", lambda: v.copy("docs/a/方法.md", "_vault/x"))
    def fail(f, g, *args, **kw):
        g.write(b"part")
        raise OSError(errno.ENOSPC, "synthetic failure")
    with patch("shutil.copyfileobj", side_effect=fail):
        reject("mid-copy ENOSPC leaves no fragment", lambda: v.copy("docs/a/方法.md", "lib/M1/方法.md"))
    assert not (out / "lib/M1/方法.md").exists()
    row = v.copy("/input/docs/a/方法.md", "/app/output/lib/M1/方法.md")
    ok("copy verified and logged", row == dict(op="copy", src="docs/a/方法.md", dst="lib/M1/方法.md", sha256=h(A), bytes=len(A)) and v.ops == [row]
       and (out / "lib/M1/方法.md").read_bytes() == A)
    ok("same bytes for one target is not a second write", v.copy("docs/备份 #4 [old].md", "lib/M1/方法.md")["dst"] == "lib/M1/方法.md" and len(v.ops) == 1)
    reject("same target, different bytes: no overwrite", lambda: v.copy("docs/b/方法.md", "lib/M1/方法.md"))
    reject("NFC/case collision", lambda: v.copy("docs/b/方法.md", "LIB/m1/方法.md"))
    reject("target used as folder", lambda: v.copy("docs/b/方法.md", "lib/M1"))
    v.copy("docs/b/方法.md", "lib/M2/方法.md")
    v.copy("docs/gbk 表.csv", "lib/G/gbk 表.csv")
    ok("bytes are never transcoded", (out / "lib/G/gbk 表.csv").read_bytes() == G)
    got = v.recover(case["broken"][0]["sha256"].upper(), "back/读数.csv")
    ok("recover from an archive member", got["src"] == member and got["op"] == "restore" and sha(out / "back/读数.csv") == got["sha256"])
    ok("unknown digest is recorded, never substituted", v.recover("0" * 64, "back/none") is None and not (out / "back/none").exists()
       and v.unrecovered[0]["status"] == "not_found")
    reject("recover needs a full digest", lambda: v.recover(h(A)[:10], "back/x"))
    idx = v.write("list.json", reverse([dict(id="M1", sources=v.find(h(A)), tags=["k"]), dict(id="M2", sources=v.find(h(B)), tags=["k"])], {"甲": "M1"}))
    ok("index", idx["tags"]["k"] == ["M1", "M2"] and idx["aliases"]["甲"] == "M1" and idx["aliases"]["docs/回传.zip!/回传/方法.md"] == "M1")
    ok("write formats", v.write("t/a.tsv", [dict(a=1, b="x")]) == [dict(a="1", b="x")] and v.write("t/a.jsonl", [dict(a=1)]) == [dict(a=1)]
       and v.write("t/a.txt", "hi") == "hi")
    reject("write over a copy target", lambda: v.write("lib/M1/方法.md", "x"))
    reject("ragged table rows", lambda: v.write("bad.csv", [dict(a=1), dict(b=2)]))
    v.pack("bundle.zip", {"方法/M1.md": "lib/M1/方法.md", "方法/M2.md": "lib/M2/方法.md"})
    with zipfile.ZipFile(out / "bundle.zip") as z:
        ok("archive package", sorted(z.namelist()) == ["方法/M1.md", "方法/M2.md"] and z.read("方法/M2.md") == B)
    reject("pack only takes copied objects", lambda: v.pack("b2.zip", {"x": "list.json"}))

    import contextlib
    def quiet(f):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            value = f()
        return value, buf.getvalue()
    R.update(status="complete", answers=[1])
    _, said = quiet(lambda: v.finish(R))
    saved, aud = read(out / "result.json"), read(out / "_vault/audit.json")
    ok("a doubtful status word is pointed out, not rewritten", saved["status"] == "complete" and "!! 有 1 条提醒" in said
       and "恢复目标没有找到实物" in aud["warnings"][0] and aud["complete"] and set(saved) == {"case_id", "status", "answers"})
    v = make()
    R = v.draft()
    for s, d in (("docs/a/方法.md", "lib/M1/方法.md"), ("docs/b/方法.md", "lib/M2/方法.md"), ("docs/gbk 表.csv", "lib/G/gbk 表.csv")):
        v.copy(s, d)
    v.recover(case["broken"][0]["sha256"], "back/读数.csv")
    v.write("list.json", [1])
    (out / "lib/stray.txt").write_text("foreign", encoding="utf8")
    _, said = quiet(lambda: v.finish(dict(R, status="partial", extra_note="x")))
    aud = read(out / "_vault/audit.json")
    ok("contract doubts are reminders only", "契约字段的值是 None：answers" in said and "契约没有声明的键：['extra_note']" in said
       and "unexpected file in lib/" in said and len(aud["warnings"]) == 3 and read(out / "result.json")["extra_note"] == "x")
    (out / "lib/stray.txt").unlink()
    v.note("X9 无实物")
    summary, _ = quiet(lambda: v.finish(dict(R, status="partial", answers=[])))
    final, aud = read(out / "result.json"), read(out / "_vault/audit.json")
    ok("finish", summary["copied"] == 4 and summary["problems"] == 0 and final["status"] == "partial" and aud["complete"]
       and aud["counts"]["archive_members"] == 5 and aud["uncertainty"] == ["X9 无实物"] and aud["warnings"] == []
       and "docs/part.md" in aud["input_paths_without_copy"])
    ok("result.json holds the work order's fields and nothing else", final == dict(case_id=17, status="partial", answers=[]))
    sums = [l.split("  ", 1) for l in (out / "_vault/manifest-sha256.txt").read_text(encoding="utf8").splitlines()]
    ok("checksum list in sha256sum format covers every delivered file", all(sha(out / name) == digest_ for digest_, name in sums)
       and {name for _, name in sums} == {q.relative_to(out).as_posix() for q in out.rglob("*") if q.is_file() and "_vault" not in q.parts}
       and "result.json" in {name for _, name in sums})
    if shutil.which("sha256sum") and os.name != "nt":
        chk = subprocess.run(["sha256sum", "-c", "--quiet", "_vault/manifest-sha256.txt"], cwd=out, capture_output=True)
        ok("stock sha256sum -c accepts the list", chk.returncode == 0)
    man = read(out / "_vault/manifest.json")
    ok("manifest traces outputs to inputs", one(o for o in man["outputs"] if o["path"] == "back/读数.csv")["origin"] == [member]
       and one(i for i in man["inputs"] if i["path"] == "docs/备份 #4 [old].md")["stored_as"] == ["lib/M1/方法.md"]
       and not any("private" in json.dumps(x, ensure_ascii=False) and "notes" in json.dumps(x, ensure_ascii=False) for x in man["inputs"]))
    ok("verify passes", verify(out, src)["ok"])
    (out / "lib/M2/方法.md").write_bytes(B + b" ")
    ok("verify sees an altered object", [p["path"] for p in verify(out)["problems"]] == ["lib/M2/方法.md"])
    (out / "lib/M2/方法.md").write_bytes(B)
    (out / "lib/extra.md").write_bytes(b"x")
    ok("verify sees an added file", verify(out)["problems"][0]["problem"].startswith("not in manifest"))
    (out / "lib/extra.md").unlink()
    (src / "docs/b/方法.md").write_bytes(B + b"!")
    ok("verify sees a changed source", any(p["path"] == "docs/b/方法.md" for p in verify(out, src)["problems"]))
    (src / "docs/b/方法.md").write_bytes(B)

    # rerun: a target moved to a new place is cleaned up; a foreign file is never overwritten
    v = make()
    R = v.draft()
    v.copy("docs/a/方法.md", "lib/M1/巡测方法.md")
    v.copy("docs/b/方法.md", "lib/M2/方法.md")
    v.write("list.json", [1])
    quiet(lambda: v.finish(dict(R, status="partial", answers=[]), optional=["answers"]))
    ok("rerun removes its own stale copies", not (out / "lib/M1/方法.md").exists() and not (out / "lib/G").exists()
       and (out / "lib/M1/巡测方法.md").exists() and "lib/G/gbk 表.csv" in read(out / "_vault/audit.json")["stale_outputs_removed"])
    (out / "lib/M2/方法.md").write_bytes(b"someone else's file")
    v = make()
    reject("foreign bytes at a target are kept", lambda: v.copy("docs/b/方法.md", "lib/M2/方法.md"))
    ok("foreign file untouched", (out / "lib/M2/方法.md").read_bytes() == b"someone else's file")

    # seal: a delivery made without the API still gets a manifest and an audit block
    o2, w2 = tmp / "plain-out", tmp / "plain-work"
    (o2 / "library").mkdir(parents=True)
    shutil.copyfile(src / "docs/a/方法.md", o2 / "library/方法.md")
    (o2 / "library/转码.csv").write_bytes(G.decode("gbk").encode())
    save(o2 / "result.json", dict(case_id=17, status="partial", answers=[]))
    rep = seal(src, o2, w2)
    sealed = read(o2 / "result.json")
    ok("seal adds evidence and leaves result.json byte-for-byte alone", rep["copies"] == 1 and sealed == dict(case_id=17, status="partial", answers=[])
       and read(o2 / "_vault/audit.json")["counts"]["copies_in_output"] == 1 and (o2 / "_vault/manifest-sha256.txt").is_file()
       and any("转码.csv" in p and "not byte-identical" in p for p in rep["problems"])
       and any("list.json" in p for p in rep["problems"]) and verify(o2, src)["ok"])
    cli = subprocess.run([sys.executable, "-B", str(PKG / "vault.py"), "verify", str(o2), "--src", str(src)], capture_output=True, text=True, encoding="utf8")
    ok("verify CLI exit code", cli.returncode == 0)

    # 10.0: closing report, hand-over sheet, and seal after finish keeps the run's records
    v = make("t-out", "t-work")
    R = v.draft(answers=[])
    v.copy("docs/a/方法.md", "lib/M1.md")
    v.copy("docs/b/方法.md", "lib/M2.md")
    got = v.recover(case["broken"][0]["sha256"], "lib/读数.csv")
    miss = v.recover("0" * 64, "lib/none.md")
    v.note("示例不确定项")
    v.write("list.json", [r["dst"] for r in v.ops])
    R["status"] = "partial"
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        v.finish(R)
    said = buf.getvalue()
    t_out = tmp / "t-out"
    ok("finish prints a closing report", "核对通过" in said and "lib/M1.md" in said and "<= docs/a/方法.md" in said
       and 'status="partial"' in said and "不需要再运行 seal" in said
       and "result.json 全文" in said and '"answers": []' in said and "----- list.json 全文 -----" in said and '"audit"' not in said)
    man = read(t_out / "_vault/manifest.json")
    ok("one evidence folder, one log name", sorted(q.name for q in (t_out / "_vault").iterdir()) == ["HANDOFF.md", "REVIEW.html", "audit.json", "manifest-sha256.txt", "manifest.json", "run.py"]
       and not (tmp / "t-work/operations.jsonl").exists() and (tmp / "t-work/vault_copies.log").is_file()
       and man["closed_by"] == "finish" and len(man["operations"]) == 3 and len(man["not_recovered"]) == 1)
    sheet = (t_out / "_vault/HANDOFF.md").read_text(encoding="utf8")
    ok("hand-over sheet", "verify" in sheet and "| lib/M1.md |" in sheet and "docs/private" in sheet and "未恢复 lib/none.md" in sheet
       and "同名但内容不同" in sheet and "示例不确定项" in sheet and "secret" not in sheet)
    before = {q.relative_to(t_out).as_posix(): q.read_bytes() for q in t_out.rglob("*") if q.is_file()}
    again = seal(src, t_out, tmp / "t-work")
    ok("seal after finish changes nothing", again.get("unchanged") is True and again["problems"] == []
       and before == {q.relative_to(t_out).as_posix(): q.read_bytes() for q in t_out.rglob("*") if q.is_file()})
    save(t_out / "list.json", ["edited after finish"])
    again = seal(src, t_out, tmp / "t-work")
    man2, res2, aud2 = read(t_out / "_vault/manifest.json"), read(t_out / "result.json"), read(t_out / "_vault/audit.json")
    ok("seal after a later edit keeps the run's records", "unchanged" not in again and man2["closed_by"] == "seal"
       and len(man2["operations"]) == 3 and len(man2["not_recovered"]) == 1 and man2["notes"] == ["示例不确定项"]
       and aud2["counts"]["recovered"] == 1 and aud2["counts"]["not_recovered"] == 1
       and res2 == dict(case_id=17, status="partial", answers=[]) and "vault.py verify" in aud2["rerun"] and "sha256sum -c" in aud2["rerun"]
       and verify(t_out, src)["ok"])
    pairs = v.versions(floor=0.3)
    ok("versions lists look-alike texts with their differences", any({x["a"], x["b"]} == {"docs/a/方法.md", "docs/b/方法.md"}
       and dict(a_line=2, b_line=2, before="编号：M1", after="编号：M2") in x["changes"] for x in pairs))
    ok("versions marks an interrupted copy instead of diffing it", any({x["a"], x["b"]} == {"docs/a/方法.md", "docs/part.md"}
       and x["cut"] in ("a", "b") and x["changes"] == [] for x in pairs) and "只是另一份开头的一段" in sheet)
    (tmp / "sp.txt").write_text("编号 B11\n记录人 江岑\n", encoding="utf8")
    ok("blank-separated labels are read by default", fields(tmp / "sp.txt") == {"编号": "B11", "记录人": "江岑"}
       and fields(tmp / "sp.txt", space=False) == {})
    (tmp / "prose.txt").write_text("7 月 7 日签收样点订正表 R14，替换 R09。\n入库柜号为东排 6 号，现场借用时登记领用时间，归还时由值班人签字确认并复核。\n", encoding="utf8")
    ok("prose is not mistaken for labelled lines", fields(tmp / "prose.txt") == {})
    vp = make("p-out", "p-work")
    Rp = vp.draft()
    vp.copy("docs/a/方法.md", "lib/a.md")
    vp.write("list.json", [])
    _, said = quiet(lambda: vp.finish(dict(Rp, status="partial", answers=[dict(id="Q1", value="待定"), dict(id="Q2", value="TBD")])))
    ok("placeholder words and unasked digests are pointed out", "占位词" in said and "answers[0].value='待定'" in said and "answers[1].value='TBD'" in said
       and "没有对它们调用 v.recover" not in said and read(tmp / "p-out/result.json")["answers"][0]["value"] == "待定")
    save(tmp / "orph/case.json", dict(case_id=1, lost=[dict(sha256="ab" * 32)], output_contract={"case_id": "n", "status": "s"}))
    (tmp / "orph/m").mkdir()
    (tmp / "orph/m/a.txt").write_text("x", encoding="utf8")
    vo = Vault(tmp / "orph", tmp / "orph-out", tmp / "orph-work")
    _, said = quiet(lambda: vo.finish(dict(vo.draft(), status="partial")))
    ok("a digest the case names but nobody has is pointed out", "没有对它们调用 v.recover" in said and "lost[0].sha256" in said
       and read(tmp / "orph-out/_vault/audit.json")["case_digests_without_file"] == [dict(where="lost[0].sha256", sha256="ab" * 32)])

    ok("layout template", place("library/<类别>/<doc_id>/<源文件名>", 类别="规程", doc_id="D02", 源文件名="a b.txt") == "library/规程/D02/a b.txt"
       and place("lib/{kind}/{id}.md", kind="team", id=7, spare="x") == "lib/team/7.md")
    reject("layout: missing value", lambda: place("library/<类别>/<doc_id>", 类别="规程"))
    reject("layout: value with a separator", lambda: place("library/<类别>", 类别="a/b"))
    reject("layout: empty value", lambda: place("library/<类别>", 类别=" "))

    # crash before finish keeps a partial result
    code = ("import sys; sys.path.insert(0, %r); from vault import *\nv = Vault(%r, %r, %r); R = v.draft()\n"
            "v.copy('docs/a/方法.md', 'lib/a.md'); raise SystemExit(3)") % (str(PKG), str(src), str(tmp / "c-out"), str(tmp / "c-work"))
    run = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, encoding="utf8")
    crashed = read(tmp / "c-out/result.json")
    ok("crash leaves an honest partial", run.returncode == 3 and crashed["status"] == "partial" and "audit" not in crashed
       and "stopped before finish" in read(tmp / "c-out/_vault/audit.json")["problems"][0])

    shapes = {
        "field map": ({"output_contract": {"case_id": "string", "status": "x", "items": []}}, ["case_id", "status", "items"], []),
        "files map": ({"output_contract": {"result.json": {"case_id": "s", "rows": []}, "index.json": {}, "lib/": "d"}}, ["case_id", "rows"], ["index.json", "lib/"]),
        "json schema": ({"output_contract": {"type": "object", "required": ["a"], "properties": {"a": {}, "b": {}}}}, ["a", "b"], []),
        "fields list": ({"output_contract": {"fields": ["a", "b"]}}, ["a", "b"], []),
        "fields map": ({"output_contract": {"fields": {"a": "string", "b": "array"}}}, ["a", "b"], []),
        "list of names": ({"output_contract": ["a", "b", "result.json"]}, ["a", "b"], []),
        "list of objects": ({"output_contract": [{"name": "a"}, {"field": "b"}, {"key": "c"}, 7]}, ["a", "b", "c"], []),
        "camelCase key": ({"outputContract": {"a": 1}}, ["a"], []),
        "nested under task": ({"task": {"output_contract": {"required_fields": ["a", "b"]}}}, ["a", "b"], []),
        "result_fields": ({"output_contract": {"result_fields": {"a": 1, "b": 2}, "files": ["x"]}}, ["a", "b"], []),
        "files here, fields there": ({"output_contract": {"required_outputs": {"result.json": "主结果", "index.json": "索引", "lib/": "实物"},
                                                          "result_fields": {"case_id": "s", "status": "s", "rows": []}, "index_entry_fields": {"id": "s"}}},
                                     ["case_id", "status", "rows"], ["index.json", "lib/"]),
        "one level down": ({"output_contract": {"files": {"result.json": {"a": 1}, "log.jsonl": []}}}, ["a"], ["log.jsonl"]),
        "prose only": ({"output_contract": "见 task.md"}, [], []),
        "absent": ({"case_id": "x"}, [], []),
        "schema noise": ({"output_contract": {"$schema": "x", "additionalProperties": False, "a": 1}}, ["a"], []),
    }
    for label, (case_obj, want_names, want_extra) in shapes.items():
        d = tmp / "shape" / str(abs(hash(label)))
        (d / "in/m").mkdir(parents=True)
        (d / "in/m/a.txt").write_text("编号：A1\n", encoding="utf8")
        (d / "in/case.json").write_bytes(b"\xef\xbb\xbf" + json.dumps(dict(case_obj, case_id=case_obj.get("case_id", "s1")), ensure_ascii=False).encode())
        vv = Vault(d / "in", d / "out", d / "work")
        names_, extra_ = vv.contract()
        R_ = vv.draft()
        vv.copy("m/a.txt", "lib/a.txt")
        _, said = quiet(lambda: vv.finish({k: ([] if v_ is None else v_) for k, v_ in R_.items()}))
        ok("contract shape: " + label, names_ == want_names and extra_ == want_extra and list(R_) == list(dict.fromkeys(["case_id"] + want_names))
           and "核对通过" in said and read(d / "out/result.json")["case_id"] == case_obj.get("case_id", "s1"))
    for label, body in (("no case.json", None), ("case.json is a list", b"[1, 2]"), ("case.json is not JSON", b"{oops")):
        d = tmp / "bare2" / str(abs(hash(label)))
        (d / "in/m").mkdir(parents=True)
        (d / "in/m/a.txt").write_text("x", encoding="utf8")
        if body is not None:
            (d / "in/case.json").write_bytes(body)
        text_ = facts(d / "in", d / "out", d / "work")
        vv = Vault(d / "in", d / "out", d / "work")
        R_ = vv.draft(status="partial")
        vv.copy("m/a.txt", "lib/a.txt")
        _, said = quiet(lambda: vv.finish(R_))
        ok("survives: " + label, "盘点" in text_ and "m/a.txt" in vv.files and "核对通过" in said and read(d / "out/result.json") == {"status": "partial"})

    # 13.0: PDF and Office documents
    simple = mkpdf(b"BT /F1 12 Tf 50 750 Td 14 TL (Report ID: T-079) Tj T* (Run: R431) Tj T* [(T550 per) 120 (cent:) -300 (74.27)] TJ ET")
    flate = mkpdf(b"BT /F1 12 Tf 50 750 Td (\\(nested \\) paren\\) and \\101\\102) Tj 0 -14 Td <48656C6C6F> Tj ET", compress=True,
                  info=b"<< /Title <FEFF6837 7A97 590D 6D4B> /Author (Lin Yi) /CreationDate (D:20240302080000+08'00') /Producer (synthetic) >>")
    packed = mkpdf(b"BT (Packed info) Tj ET", compress=True, info=b"<< /Title (In an object stream) /Author (Zhou Er) >>", objstm_info=True)
    scan = mkpdf(b"q 100 0 0 100 0 0 cm /Im1 Do Q")
    cid = mkpdf(b"BT /F1 12 Tf <0012001F0033> Tj <00450067> Tj ET")
    dd = tmp / "docs"
    dd.mkdir()
    for name, body in (("simple.pdf", simple), ("flate.pdf", flate), ("packed.pdf", packed), ("scan.pdf", scan), ("cid.pdf", cid),
                       ("report.docx", DOCX), ("sheet.xlsx", XLSX), ("talk.pptx", PPTX), ("broken.docx", b"PK\x03\x04 not a zip")):
        (dd / name).write_bytes(body)
    with patch("shutil.which", return_value=None):
        d1, d2, d3 = document(dd / "simple.pdf"), document(dd / "flate.pdf"), document(dd / "packed.pdf")
        ds, dc = document(dd / "scan.pdf"), document(dd / "cid.pdf")
    ok("pdf text with the standard library", d1["text"].splitlines() == ["Report ID: T-079", "Run: R431", "T550 percent: 74.27"]
       and d1["method"].startswith("标准库") and d1["props"] == {"pages": 1})
    ok("pdf: flate stream, escapes, hex strings, info dictionary", "(nested ) paren) and AB" in d2["text"] and "Hello" in d2["text"]
       and d2["props"]["title"] == "样窗复测" and d2["props"]["author"] == "Lin Yi" and d2["props"]["created"] == "2024-03-02 08:00:00 +08:00"
       and d2["props"]["producer"] == "synthetic")
    ok("pdf: info dictionary inside an object stream", d3["props"].get("title") == "In an object stream" and "Packed info" in d3["text"])
    ok("pdf without a text layer says so", ds["text"] == "" and "扫描件" in ds["note"] and dc["text"] == "" and "pdftotext" in dc["note"])
    fake = tmp / "fake-bin"
    fake.mkdir()
    with patch("shutil.which", return_value=str(fake / "pdftotext")), \
            patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, stdout="由外部工具提取\n".encode(), stderr=b"")):
        ok("pdftotext is preferred when installed", document(dd / "cid.pdf")["text"] == "由外部工具提取\n" and document(dd / "cid.pdf")["method"] == "pdftotext")
    dx, dt, dp, db = document(dd / "report.docx"), document(dd / "sheet.xlsx"), document(dd / "talk.pptx"), document(dd / "broken.docx")
    ok("docx paragraphs, runs, tabs, table rows and core properties", dx["text"].splitlines() == ["标题：样窗复测报告", "编写：林一\t年份：2024", "波长\t透过率", "550\t74.27"]
       and dx["props"] == {"title": "样窗复测", "creator": "林一", "created": "2024-03-02T08:00:00Z"} and fields(dd / "report.docx")["编写"] == "林一")
    ok("xlsx sheets in workbook order, shared and inline strings, cached values only",
       dt["text"].splitlines() == ["[工作表 读数]", "站位\t读数", "H1\t0.42", "H2\t\t9", "[工作表 备注]", "说明"]
       and table(dd / "sheet.xlsx", strict=False) == [{"站位": "H1", "读数": "0.42"}, {"站位": "H2", "读数": ""}]
       and table(dd / "sheet.xlsx", sheet="备注") == [])
    reject("xlsx: a cell beyond the header is refused in strict mode", lambda: table(dd / "sheet.xlsx"))
    reject("xlsx: unknown worksheet", lambda: table(dd / "sheet.xlsx", sheet="无"))
    ok("pptx slides in numeric order", dp["text"].splitlines() == ["[第 1 页]", "第一页：编号 P1", "[第 2 页]", "第二页：结论", "[第 10 页]", "第十页"])
    ok("a damaged document is reported, not raised", db["text"] == "" and db["note"].startswith("读取失败"))
    save(dd / "case.json", dict(case_id="docs", output_contract={"case_id": "s", "status": "s"}))
    with patch("shutil.which", return_value=None):
        vd = Vault(dd, tmp / "d-out", tmp / "d-work")
        shown = facts(dd, tmp / "d-out2", tmp / "d-work2")
        ok("Vault reads documents", vd.text("report.docx").startswith("标题：样窗复测报告") and vd.fields("simple.pdf")["Run"] == "R431"
           and set(vd.grep("74.27")) == {"simple.pdf", "report.docx"} and vd.table("sheet.xlsx", strict=False)[0]["站位"] == "H1"
           and vd.docinfo("flate.pdf")["props"]["author"] == "Lin Yi" and vd.docinfo("scan.pdf")["chars"] == 0)
        ok("facts shows document text and properties", "[PDF，正文由标准库 PDF 读取（只认简单字体）提取]" in shown and "Report ID: T-079" in shown
           and 'v.docinfo(路径) -> {"title": "样窗复测"' in shown and "scan.pdf: PDF" in shown and "扫描件" in shown
           and "[DOCX，正文由Office XML（标准库）提取]" in shown and 'v.table(路径) -> 2 行，列 ["站位", "读数"]' in shown
           and "broken.docx: DOCX" in shown and "读取失败" in shown)
        R_ = vd.draft(status="partial")
        row = vd.copy("flate.pdf", "lib/flate.pdf")
        quiet(lambda: vd.finish(R_))
    ok("documents are copied byte for byte", (tmp / "d-out/lib/flate.pdf").read_bytes() == flate and row["sha256"] == h(flate))

    # hostile and unusual documents (from an independent review): bounded, never raising, right text
    import time as _time, zlib as _zlib, archive_engine as _vault
    hd = tmp / "hostile"
    hd.mkdir()
    def timed(f):
        t0 = _time.time()
        value = f()
        return value, _time.time() - t0
    many_dicts = b"%PDF-1.4\n" + b"".join(b"%d 0 obj << /K %d >> endobj\n" % (n, n) for n in range(1, 6000)) + b"%%EOF"
    digits = b"%PDF-1.4\n" + b"7" * 300000 + b"\n%%EOF"
    bomb_stream = _zlib.compress(b"\0" * (80 << 20), 9)
    bomb = b"%%PDF-1.4\n1 0 obj << /Length %d /Filter /FlateDecode >>\nstream\n" % len(bomb_stream) + bomb_stream + b"\nendstream\nendobj\n%%EOF"
    long_content = mkpdf(b"BT " + b"(x) Tj " * 150000 + b"ET")
    for name, body in (("dicts.pdf", many_dicts), ("digits.pdf", digits), ("bomb.pdf", bomb), ("long.pdf", long_content)):
        (hd / name).write_bytes(body)
    with patch("shutil.which", return_value=None):
        res = {n: timed(lambda n=n: document(hd / n)) for n in ("dicts.pdf", "digits.pdf", "bomb.pdf", "long.pdf")}
    ok("hostile PDFs finish quickly and do not raise", all(t < 8 for _, t in res.values())
       and res["bomb.pdf"][0]["text"] == "" and "过大" in res["bomb.pdf"][0]["note"] and res["long.pdf"][0]["text"].startswith("x"))
    odd = mkpdf(b"BT (A\\8B) Tj (C) Tj ET <414243")
    indirect = mkpdf(b"BT (Indirect length) Tj ET").replace(b"/Length 26", b"/Length 9 0 R")
    with patch("shutil.which", return_value=None):
        ok("odd escapes and unterminated hex strings keep the text", "C" in document_bytes(odd)["text"])
        ok("an indirect /Length does not cut the stream", "Indirect length" in document_bytes(indirect)["text"])
        upd = mkpdf(b"BT (v1) Tj ET", info=b"<< /Title (Old) >>")
        upd += b"6 0 obj\n<< /Title (New) >>\nendobj\ntrailer\n<< /Root 1 0 R /Info 6 0 R >>\n%%EOF\n"
        ok("incremental update: the later info dictionary wins", document_bytes(upd)["props"]["title"] == "New")
        enc = mkpdf(b"BT (secret) Tj ET", info=b"<< /Title (garbled) >>").replace(b"/Root 1 0 R", b"/Root 1 0 R /Encrypt 9 0 R")
        de = document_bytes(enc)
        ok("encrypted PDF: no garbled properties, no standard-library text", de["props"].get("encrypted") is True
           and "title" not in de["props"] and de["text"] == "" and "加密" in de["note"])
    with patch("shutil.which", return_value=str(tmp / "pdftotext")), \
            patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, stdout=b"opened by pdftotext\n", stderr=b"")):
        (hd / "enc.pdf").write_bytes(enc)
        ok("encrypted PDF: pdftotext is still tried", document(hd / "enc.pdf")["text"] == "opened by pdftotext\n")
    ok("non-PDF dates are left alone", _vault._pdf_date("1999-12-31T10:00:00") == "1999-12-31T10:00:00"
       and _vault._pdf_date("D:20240302") == "2024-03-02")
    tricky = mkoffice("docx", {"word/document.xml": f"<w:document {W} xmlns:mc='http://schemas.openxmlformats.org/markup-compatibility/2006'><w:body>"
                               "<w:p><w:pPr><w:tabs><w:tab w:val='left' w:pos='720'/></w:tabs></w:pPr><w:r><w:t>编写：林一</w:t></w:r></w:p>"
                               "<w:sdt><w:sdtContent><w:p><w:r><w:t>目录里的段落</w:t></w:r></w:p></w:sdtContent></w:sdt>"
                               "<w:p><w:r><mc:AlternateContent><mc:Choice><w:t>BOX</w:t></mc:Choice><mc:Fallback><w:t>BOX</w:t></mc:Fallback></mc:AlternateContent></w:r></w:p>"
                               "<w:p><w:r><w:delText>删掉的</w:delText><w:t>留下的</w:t></w:r></w:p>"
                               "</w:body></w:document>"})
    ok("docx: tab stops, content controls, alternate content, deletions", _vault._document(tricky, ".docx")["text"].splitlines()
       == ["编写：林一", "目录里的段落", "BOX", "留下的"])
    wide = mkoffice("xlsx", {
        "xl/workbook.xml": f"<workbook {S}><sheets><sheet name='S' sheetId='1' r:id='rId1'/></sheets></workbook>",
        "xl/_rels/workbook.xml.rels": "<Relationships xmlns='http://schemas.openxmlformats.org/package/2006/relationships'><Relationship Id='rId1' Target='worksheets/sheet1.xml'/></Relationships>",
        "xl/sharedStrings.xml": f"<sst {S}><si><t>東京</t><rPh><t>トウキョウ</t></rPh></si></sst>",
        "xl/worksheets/sheet1.xml": f"<worksheet {S}><sheetData><row r='1'><c r='C1'><v>3</v></c><c><v>4</v></c><c r='ZZZZZ1'><v>9</v></c>"
                                    "<c r='A2' t='s'><v>0</v></c><c r='B2' t='s'><v>²</v></c></row></sheetData></worksheet>"})
    dw, tw = timed(lambda: _vault._document(wide, ".xlsx"))
    ok("xlsx: cells without a reference, absurd columns, phonetic runs, odd indexes", tw < 2 and dw["note"] == ""
       and dw["text"].splitlines() == ["[工作表 S]", "東京\t²\t3\t4"])
    (hd / "rows.xlsx").write_bytes(XLSX)
    with patch.object(_vault, "XLSX_ROW_LIMIT", 2):
        reject("a cut worksheet is refused by table()", lambda: table(hd / "rows.xlsx"))
        ok("a cut worksheet is reported", "只读了前 2 行" in document(hd / "rows.xlsx")["note"])
    (hd / "case.json").write_text(json.dumps(dict(case_id="h", output_contract={"case_id": "s"})), encoding="utf8")
    (hd / "fake.xlsx").write_text("a,b\n1,2\n", encoding="utf8")
    with patch("shutil.which", return_value=None):
        shown_h, th = timed(lambda: facts(hd, tmp / "h-out", tmp / "h-work"))
    ok("facts survives a CSV named .xlsx and the hostile PDFs", "fake.xlsx" in shown_h and th < 30)

    # a large batch: folders summarised on screen, every path in the side file, pages filled
    big = tmp / "big"
    for k in range(340):
        f = big / "m" / f"g{k % 7}" / f"f{k}.txt"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(f"编号：B{k}\n" + ("x" * (k % 50)), encoding="utf8")
    save(big / "case.json", dict(case_id="big", material_root="m", output_contract={"case_id": "s"}))
    screen = facts(big, tmp / "big-out", tmp / "big-work")
    side = (tmp / "big-work/vault_facts.md").read_text(encoding="utf8")
    ok("large batch: folder summary on screen, every path in the side file", "按文件夹汇总" in screen and "m/g3/" in screen
       and "m/g3/f10.txt" not in screen.split("===== 内容预览")[0] and all(f"m/g{k % 7}/f{k}.txt" in side for k in range(340))
       and "只预览 120 种内容" in screen and len(screen.encode()) < 28500)

    # V14. Independent permission, metadata, rerun and integrity checks on synthetic material.
    alt = tmp / "check"
    si, so, sw = alt / "i", alt / "o", alt / "w"
    (si / "closed").mkdir(parents=True)
    (si / "closed/unlisted.txt").write_bytes(b"fixture")
    (si / "task.md").write_bytes("closed 目录不得读取".encode())
    save(si / "case.json", dict(case_id="units", register="records.csv"))
    (si / "records.csv").write_bytes("id,title,author,year\nR1,René,待补,2025\nR2,draft,,\nR2,draft,,\n".encode())
    (si / "memo.txt").write_bytes("作者：周一\n年份：2024\n单位：μm\n仪器：甲\n仪器：乙\n".encode())
    (si / "units.csv").write_bytes("α,β\n25 °C,50 μm\n".encode())
    (si / "long.txt").write_bytes(("α" * 20000).encode())
    ok("unknown restriction keeps even file names private", "unlisted.txt" not in facts(si, so, sw))
    reject("no implicit inventory with unresolved permissions", lambda: Vault(si, so, sw))
    first_screen = facts(si, so, sw, skip=["closed"])
    next_screen = facts(si, so, sw, page=2)
    ok("page byte budget includes long Unicode lines", max(len(t.encode()) for t in (first_screen, next_screen)) <= 28000)
    v14 = Vault(si, so, sw)
    ok("manual skip persists across commands", v14.skip == ["closed"] and "closed/unlisted.txt" not in v14.files)
    ok("manual skip adds to, never replaces, declared restrictions",
       set(Vault(src, alt / "o2", alt / "w2", skip=["docs/gbk 表.csv"]).skip) ==
       {"docs/gbk 表.csv", "docs/private", "docs/locked.zip"})
    ok("scientific UTF-8 survives decoding", v14.table("units.csv") == [{"α": "25 °C", "β": "50 μm"}] and
       all(decode(x.encode())[0] == x for x in ("α", "25 °C", "50 μm", "René", "e\u0301")))
    rule = {"author": ["author", "作者"], "year": ["year", "年份"], "title": "title", "unit": "单位",
            "device": "仪器", "other": "unlisted"}
    vals, refs = v14.metadata(rule, ("records.csv", "id", "R1"), "memo.txt")
    ok("metadata priority, fallback, placeholders and unknowns", vals ==
       dict(title="René", author="周一", year="2025", unit="μm", device=None, other=None))
    ok("table record and text provenance", refs["year"] ==
       dict(path="records.csv", column="id", id="R1", label="year", data_row=1) and
       refs["author"] == dict(path="memo.txt", label="作者", line=1) and refs["device"] is None)
    reject("duplicate registration requires a choice", lambda: v14.metadata(rule, ("records.csv","id","R2")))
    reject("absent registration requires a choice", lambda: v14.metadata(rule, ("records.csv","id","R3")))
    reject("metadata cannot cross scope", lambda: v14.metadata(rule, "closed/unlisted.txt"))
    v14.copy("memo.txt", "lib/n.txt")
    reject("archive cannot overwrite copy", lambda: v14.pack("lib/n.txt", {"n.txt": "lib/n.txt"}))
    (so / "foreign.md").write_bytes(b"foreign")
    reject("foreign generated file preserved", lambda: v14.write("foreign.md", "replace"))
    v14.write("catalog.json", vals)
    reject("case collision between generated names", lambda: v14.write("Catalog.json", vals))
    quiet(lambda: v14.finish(dict(case_id="units", status="partial")))
    proof = read(so / "_vault/manifest.json")["field_evidence"][0]["fields"]
    ok("both sides of a disagreement kept", [x["value"] for x in proof["year"]["candidates"]] == ["2025","2024"]
       and proof["device"]["state"] == "ambiguous" and proof["other"]["state"] == "missing"
       and len(read(so / "_vault/audit.json")["warnings"]) == 2)
    ok("intact verified after manual scope", verify(so, si)["ok"])
    for changed in (so / "result.json", si / "task.md", si / "case.json", si / "records.csv"):
        data = changed.read_bytes()
        changed.write_bytes(data + b" ")
        ok("altered " + changed.name, not verify(so, si)["ok"])
        changed.write_bytes(data)
    (si / "extra.txt").write_bytes(b"extra")
    ok("new source reported", not verify(so, si)["ok"])
    (si / "extra.txt").unlink()
    (so / "result.json").unlink()
    ok("missing result reported", not verify(so, si)["ok"])
    save(so / "result.json", dict(case_id="units", status="partial", corrected=True))
    ok("reseal notices changed result", not seal(si, so, sw).get("unchanged") and verify(so, si)["ok"])
    # Failed replacement must leave the last usable copy, including on simulated disk exhaustion.
    retry = Vault(si, so, sw)
    with patch("shutil.copyfileobj", side_effect=fail):
        reject("full disk while replacing", lambda: retry.copy("units.csv", "lib/n.txt"))
    ok("old bytes survive a failed replacement", sha(so / "lib/n.txt") == sha(si / "memo.txt"))
    retry.copy("units.csv", "lib/n.txt")
    ok("replacement succeeds on retry", sha(so / "lib/n.txt") == sha(si / "units.csv"))
    (so / "lib/already.txt").write_bytes((si / "units.csv").read_bytes())
    retry.copy("units.csv", "lib/already.txt")
    retry.write("foreign.md", "foreign")
    quiet(lambda: retry.finish(dict(case_id="units", status="partial")))
    rerun = Vault(si, so, sw)
    reject("equal foreign copy never becomes replaceable", lambda: rerun.copy("memo.txt", "lib/already.txt"))
    reject("equal foreign artifact never becomes replaceable", lambda: rerun.write("foreign.md", "changed"))
    (si / "task.md").write_bytes(b"changed")
    reject("no stale manual permission", lambda: Vault(si, so, sw))

    # Registration, effective amendments and conflicting paths are independent of row ordering.
    ledger = tmp / "edition"
    ledger.mkdir()
    def write_table(name, body):
        (ledger / name).write_bytes(body.encode())
    write_table("main.tsv", "code\ttitle\tyear\tsource\nZ\tOld\t2024\tunknown\nK\tTwo\t2023\tB\n")
    header = "item,field,revision,priority,approved\n"
    revisions = ["Z,title,First,2,Y", "Z,title,Second,11,Y", "Z,title,Denied,25,N", "Z,year,CANCEL,4,Y",
                 "Z,title,Stale,2,Y", "Z,title,Second,11,Y", "unknown,title,Ignore,30,N"]
    write_table("notes.txt", "author: X\nwriter: X\nyear: 2001\nsource: book\n")
    write_table("updates.csv", header + "\n".join(revisions))
    write_table("reverse.csv", header + "\n".join(reversed(revisions)))
    write_table("tie.csv", header + "Z,title,A,6,Y\nZ,title,B,6,Y")
    write_table("bad.csv", header + "K,code,new,6,Y")
    write_table("repeated.csv", "code,title\nX,one\nX,two\n")
    write_table("map.csv", "a,b\none,two\ntwo,A\ntwo,B\n")
    save(ledger/"case.json",dict(register="main.tsv",aliases="map.csv"))
    vg = Vault(ledger, tmp/"eg-out", tmp/"eg-work")
    def apply(name):
        return vg.register("main.tsv", "code", patches=(name,"item","field","revision"),
                           keep=lambda r:r["approved"]=="Y", order=lambda r:int(r["priority"]), clear="CANCEL")
    amended = apply("updates.csv")
    ok("per-cell numeric ordering, approval, ties and stable order", amended==apply("reverse.csv")
       and amended["Z"]["title"]=="Second" and amended["Z"]["year"] is None and amended["K"]["year"]=="2023")
    ok("correction and original row provenance", amended["Z"].origins["title"]["data_row"]==2
       and amended["Z"].origins["title"]["previous"]["data_row"]==1)
    m, rr = vg.metadata({"writer":["writer","author"],"year":"year","src":"source","title":"title"},amended["Z"],"notes.txt")
    ok("clearing a cell prevents text fallback", m["year"] is None and rr["year"]["cleared"] and rr["year"]["data_row"]==4
       and vg.evidence[-1]["fields"]["year"]["state"]=="cleared")
    ok("earliest matching label rather than first label in mapping", rr["writer"]["line"]==1 and rr["writer"]["label"]=="author")
    ok("known placeholder falls through", m["src"]=="book" and rr["src"]["line"]==4 and rr["title"]["path"]=="updates.csv")
    ok("case-specific placeholders", vg.metadata({"src":"source"},amended["Z"],"notes.txt",missing=[]) [0]["src"]=="unknown")
    reject("reject equally authoritative conflicting changes",lambda:apply("tie.csv"))
    reject("prevent primary key changes",lambda:apply("bad.csv"))
    reject("no silent overwrite of duplicate primary key",lambda:vg.register("repeated.csv","code"))
    edges=[("A","B"),("B","x"),("B","y"),("C","z"),("C","z"),("D","missing"),("E","A")]
    want=({"C":"z"},{"A":"ambiguous","B":"ambiguous","D":"dangling","E":"ambiguous"})
    ok("alias fanout, repeated edges and propagation", resolve(edges,"xyz")==resolve(reversed(edges),"xyz")==want)
    ok("table preview catches fanout", "一名多指向" in facts(ledger,tmp/"alt-out",tmp/"alt-work"))
    ok("long chain resolves without recursion",resolve([(k,k+1) for k in range(6000)],{6000})[0][0]==6000)
    restore = make("restore-out", "restore-work")
    restore.copy("docs/a/方法.md","direct.md",op="restore")
    least = restore.recover(h(A),"first.md",key=str)
    last = restore.recover(h(A),"last.md",key=lambda p:-len(p))
    ok("custom recovery source priority", least["src"]==min(restore.find(h(A))) and
       last["src"]==max(restore.find(h(A)),key=len))
    ok("restore via copy is logged once like recover", len(restore.recovered)==3 and
       restore._audit([])["counts"]["recovered"]==3)

    # V16. Referencing an object is not a declaration that it is an instruction.
    case16 = tmp/"case16"
    s16, w16, o16 = case16/"in",case16/"work",case16/"out"
    (s16/"batch"/"private").mkdir(parents=True)
    (s16/"batch/private/inside.txt").write_bytes(b"excluded-marker")
    (s16/"batch/paper.txt").write_bytes("题名：光路校准\n作者：岑文\n".encode())
    (s16/"batch/note.txt").write_bytes("初版应保留\n".encode())
    (s16/"batch/older.txt").write_bytes(b"earlier")
    (s16/"batch/alias.csv").write_bytes("alias,uid\n value ,K\n".encode())
    (s16/"batch/log.zip").write_bytes(rawzip([("表.txt",b"row1")]))
    c16 = dict(case_id="sample", queries=[dict(source="batch/paper.txt")], broken_links=[dict(old_path="batch/older.txt")],
               aliases="batch/alias.csv", admin_files=[{"path":"batch/note.txt"}],
               material_root="batch",restricted_paths=["batch/private/"],output_contract={"case_id":"s","status":"s"})
    save(s16/"case.json",c16)
    header=facts(s16,o16,w16,brief=True)
    test16=Vault(s16,o16,w16)
    ok("mentions stay in inventory independent of key order", {"batch/paper.txt","batch/older.txt"} <= test16.files.keys())
    ok("explicit controls under material root still recognized", {"batch/note.txt","batch/alias.csv"} <= test16.controls.keys())
    ok("compact instructions plus exact data available locally", "初版应保留" in header and "alias|uid" in header and
       "题名：光路校准" in (w16/"vault_facts.md").read_text(encoding="utf8"))
    ok("no private filename in either mode", all("inside.txt" not in b and "excluded-marker" not in b
       for b in [header,(w16/"vault_facts.md").read_text(encoding="utf8")]))
    ok("preserve alias whitespace when requested", test16.table("batch/alias.csv",strip=False)[0]["alias"]==" value "
       and test16.table("batch/alias.csv")[0]["alias"]=="value")
    hs=test16.files["batch/log.zip"]["sha256"]
    ok("digest index can exclude containers", hs not in test16.sources(containers=False) and hs in test16.sources() and
       test16.sources(containers=False)[h(b"row1")]==["batch/log.zip!/表.txt"])
    ok("recovery scope agrees with material index", test16.recover(hs,"lib/box.zip",containers=False) is None and
       not (o16/"lib/box.zip").exists())
    ok("effective versions retain unaffected keys",test16.current(["U","V","W","X"],[("U","X"),("U","V"),("V","W")])
       =={"U":"W","V":"W","W":"W","X":"X"})
    reject("unknown registration in version chain",lambda:test16.current(["U"],[("U","V")]))
    reject("cyclic version chain",lambda:test16.current(["U","V"],[("U","V"),("V","U")]))
    test16.copy("batch/paper.txt","lib/paper.txt")
    _,small=quiet(lambda:test16.finish(dict(case_id="sample",status="partial")))
    ok("brief preserves audit and scope",len(small.encode())<=2000 and "未恢复 1" in small and
       verify(o16,s16)["ok"] and read(o16/"_vault/audit.json")["counts"]["not_recovered"]==1)
    shortcase=dict(c16,description="字"*9000)
    save(s16/"case.json",shortcase)
    clipped=facts(s16,case16/"new-out",case16/"new-work",brief=True)
    ok("brief explicit when case is clipped", "须读 /input/case.json" in clipped and len(clipped.encode())<=11500)
    help_run=subprocess.run([sys.executable,"-B",str(PKG/"vault.py"),"api","register,current,table"],capture_output=True)
    ok("api is usable without an input directory",help_run.returncode==0 and b"strip=True" in help_run.stdout
       and b"patches=None" in help_run.stdout)

    if hasattr(os, "symlink"):
        try:
            os.symlink(src / "outside.txt", src / "docs/link.txt")
            v = make("l-out", "l-work")
            ok("symlinks in the input are reported, not followed", any(e["path"] == "docs/link.txt" for e in v.errors) and "docs/link.txt" not in v.files)
            (src / "docs/link.txt").unlink()
        except OSError:
            pass
    (src / "docs/坏.zip").write_bytes(b"PK\x03\x04 not really a zip")
    v = make("z-out", "z-work")
    ok("a broken archive is still inventoried as a file", "docs/坏.zip" in v.files and not any(p.startswith("docs/坏.zip!") for p in v.files))
    reject("text of a binary file is refused", lambda: text(src / "docs/回传.zip"))
    ok("demo", demo()["verify"] is True)

    # the worked example in the package reproduces its stored example output and verifies
    ex = PKG / "examples/handoff-mini"
    run = subprocess.run([sys.executable, "-B", str(ex / "run.py"), str(ex / "input"), str(tmp / "ex-out"), str(tmp / "ex-work")],
                         capture_output=True, text=True, encoding="utf8")
    got = read(tmp / "ex-out/result.json")
    ok("worked example reproduces its example output", run.returncode == 0 and "核对通过" in run.stdout
       and got == read(ex / "expected/result.json") and verify(tmp / "ex-out", ex / "input")["ok"]
       and not any("private" in r["path"] for r in read(tmp / "ex-out/_vault/manifest.json")["inputs"]))

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        exercise(Path(d))
    print(len(passed), "checks passed")
