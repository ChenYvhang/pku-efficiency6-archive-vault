"""Local publication of a checked table-driven handover. No remote service.

Files are prepared on the destination volume. This directory must be for a single
writer. Ordinary commit failures are rolled back. A power failure can require
manual recovery; a leftover transaction directory is never silently discarded.
"""
from pathlib import Path
import json
import os
import shutil
import tempfile
import contextlib
import io
from archive_engine import Vault, _path, _saved_scope, _scope_id, _key, sha, save, read, verify, need

STAGE=".av-publish"
STATE="vault_publication.json"


def inventory(root, omit=None):
    files={}
    def walk(d):
        for p in sorted(d.iterdir()):
            if p==omit:
                continue
            rel=p.relative_to(root).as_posix()
            need(not p.is_symlink(), "link in delivery: "+rel)
            if p.is_dir():
                files[rel+"/"]=None
                walk(p)
            else:
                need(p.is_file() and p.stat().st_nlink==1,"not an independent file: "+rel)
                files[rel]=sha(p)
    walk(root)
    return files


def preview_state(v):
    # A previous delivery (even one with a missing result) must never be claimed
    # by a new preview. Only the two freshly created placeholders belong to us.
    expected={"result.json","_vault/","_vault/audit.json"}
    if not (v.work/STATE).exists() and set(x.relative_to(v.out).as_posix()+("/" if x.is_dir() else "")
                                          for x in v.out.rglob("*"))==expected:
        save(_path(v.work,STATE),dict(source=str(v.src),target=str(v.out),case_id=v.case.get("case_id"),
                                      files=inventory(v.out),phase="preview"))


def swap(root,slot,prior,desired,write_state):
    """Switch top-level entries; never overwrite a path outside this transaction."""
    ready=slot/"ready"
    backup=slot/"previous"
    backup.mkdir()
    moved=[]
    installed=[]
    need(inventory(root,slot)==prior,"output changed while staging")
    need(inventory(ready)==desired,"staged files changed before publication")
    save(slot/"journal.json",{"previous":prior,"new":desired})
    try:
        for item in sorted(root.iterdir()):
            if item!=slot:
                os.replace(item,backup/item.name)
                moved.append(item.name)
        for item in sorted(ready.iterdir()):
            need(not (root/item.name).exists(),"concurrent write in output")
            os.replace(item,root/item.name)
            installed.append(item.name)
        need(inventory(root,slot)==desired,"post-publication verification failed")
        write_state()
    except BaseException as exc:
        try:
            for name in reversed(installed):
                os.replace(root/name,ready/name)
            for name in reversed(moved):
                need(not (root/name).exists(),"foreign entry blocks rollback")
                os.replace(backup/name,root/name)
            need(inventory(root,slot)==prior,"restored delivery does not match previous delivery")
        except BaseException as failed:
            raise RuntimeError(f"manual recovery required: preserve {slot} ({failed})") from exc
        raise


def deliver(src, out, work, config, *, dry_run=False, only=None, skip=None, control=None):
    """Build and verify all declared records. Refuse foreign output or an unresolved review."""
    src,out,work=(Path(x).resolve() for x in (src,out,work))
    for a,b in ((src,out),(src,work),(out,work)):
        need(a!=b and a not in b.parents and b not in a.parents,"separate the input, work and output")
    need(src.is_dir(),"missing input")
    need(isinstance(config,dict) and isinstance(config.get("layout"),str),"a JSON object containing layout is required")
    need("repair" not in config, "run checks before publishing; it does not modify a previous record")
    work.mkdir(parents=True,exist_ok=True)
    saved=_saved_scope(src,work)
    state_path=_path(work,STATE)
    need(not (out/STAGE).exists() and not (out/STAGE).is_symlink(),"unfinished run; preserve "+str(out/STAGE))
    prior=inventory(out) if out.exists() else {}
    previous=read(state_path) if state_path.is_file() else {}
    if prior:
        need(previous.get("source")==str(src) and previous.get("target")==str(out)
             and previous.get("files")==prior,"output is foreign, missing files or has been changed; preserved")
        need(saved,"missing permission record; keep this output and use fresh directories")
    for setting in (only,skip,control):
        need(setting is None or (isinstance(setting,(list,tuple)) and
             all(isinstance(p,str) and p.strip() for p in setting)),"expected a list of paths")
    # Repeating 'run' without CLI flags must not expand the scope of a previous invocation.
    blocked=list(dict.fromkeys((saved.get("skip") or [])+list(skip or [])))
    scope_record=dict(id=_scope_id(src),brief=True,skip=blocked if skip is not None else saved.get("skip"),
                      only=only if only is not None else saved.get("only"),
                      control=control if control is not None else saved.get("control"))
    save(_path(work,"vault_scope.json"),scope_record)
    out.mkdir(parents=True,exist_ok=True)
    slot=out/STAGE
    slot.mkdir()
    ready=slot/"ready"
    v=None
    committed=False
    preserve=False
    try:
        ready.mkdir()
        with tempfile.TemporaryDirectory(dir=work) as temp:
            save(Path(temp)/"vault_scope.json",scope_record)
            v=Vault(src,ready,temp,only=only,skip=skip,control=control)
            v._brief=True
            v.shown["out"]=str(out)
            if prior:
                need(previous.get("case_id")==v.case.get("case_id"),"different case; use a new workspace")
            from ledger import profile
            spec=profile(v)
            need(spec is not None,"unsupported contract; use the Python adapter for custom fields")
            files={"index.json","operations.jsonl","result.json"}
            need(all(k in files or k.endswith("/") for k in spec),"custom deliverables require a Python adapter")
            need(not any(k.endswith("/") and _key(k.split("/")[0]) in files|{"_vault",STAGE}
                         for k in spec),"reserved output directory")
            expected=set(spec["result.json"])
            need(set(v.contract()[0])==expected,"conflicting or nonstandard result field definitions")
            v._recipe=config
            result=v.batch(**config)
            need(set(result)==expected,"result fields do not match contract; use a custom adapter")
            need(not v.errors,"input read failed")
            for name in v.contract()[1]:
                if name.endswith("/"):
                    _path(ready,name.rstrip("/")).mkdir(parents=True,exist_ok=True)
            with contextlib.redirect_stdout(io.StringIO()):
                summary=v.finish(result)
            audit=read(ready/"_vault/audit.json")
            review=audit.get("reconciliation",{})
            objections=list(audit.get("warnings",[]))
            hard=[w for w in objections if not w.startswith("元数据 ")]
            if not audit.get("complete") or review.get("status")!="consistent" or hard:
                save(_path(work,"vault_rejected.json"),dict(review=review,warnings=objections))
                raise ValueError("unresolved review, previous output preserved; inspect work/vault_rejected.json: "+
                                 str(hard[:2] or review.get("reason","review")))
            report=verify(ready,src)
            need(report["ok"],"input or output changed before publication")
            desired=inventory(ready)
            need(not any(_key(x.split("/")[0])==_key(STAGE) for x in desired),"reserved transaction path")
            status=dict(published=not dry_run,case_id=result.get("case_id"),status=result.get("status"),
                        review=review["status"],index=review["expected_records"],copies=summary["copied"],
                        recovered=summary["recover_found"],not_recovered=summary["recover_not_found"],
                        issues=result.get("issues",[]),warnings=objections)
            if not dry_run:
                def remember():
                    save(state_path,dict(source=str(src),target=str(out),case_id=v.case.get("case_id"),
                                         phase="published",files=desired))
                try:
                    swap(out,slot,prior,desired,remember)
                    committed=True
                except RuntimeError:
                    preserve=True
                    raise
            return status
    finally:
        if v is not None:
            v._done=True  # never let an atexit draft recreate the discarded staging folder
        if slot.exists() and not preserve:
            backup=slot/"previous"
            if committed or not backup.is_dir() or not any(backup.iterdir()):
                shutil.rmtree(slot)


def read_plan(path,work):
    path=Path(path)
    work=Path(work).resolve()
    if not path.is_absolute():
        path=work/path
    need(work in path.resolve().parents and not path.is_symlink() and path.is_file() and path.stat().st_nlink==1,
         "plan must be an ordinary file inside work")
    need(path.resolve().parent!=work or _key(path.name) not in {STATE,"vault_rejected.json","vault_scope.json","vault_facts.md"},
         "reserved work name; use plan.json")
    need(path.stat().st_size<=65536,"plan is larger than 64 KiB")
    def unique(pairs):
        obj={}
        for key,value in pairs:
            need(key not in obj,"duplicate recipe key: "+key)
            obj[key]=value
        return obj
    def invalid(value):
        raise ValueError("invalid JSON number: "+value)
    return json.loads(path.read_text(encoding="utf-8-sig"),object_pairs_hook=unique,parse_constant=invalid)
