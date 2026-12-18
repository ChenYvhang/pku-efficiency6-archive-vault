"""archive-vault 23.1 · offline research file handover.

Public CLI and Python imports. Use `python3 vault.py api name,name` for signatures and return formats.
Inventory, register, metadata, copies and finishing are in archive_engine.py.
Batch workflows: ingest.py. Independent reconciliation: ledger.py. Citations: receipt.py and cells.py.
"""
from archive_engine import *
from archive_engine import _json, _document, _pdf_date

def main(argv=None):
    import argparse
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("command", nargs="?", default="facts", choices=["facts", "brief", "scan", "seal", "verify", "demo", "api","run"])
    a.add_argument("path", nargs="?")
    a.add_argument("--src")
    a.add_argument("--out", default="/app/output")
    a.add_argument("--work", default="/app/work")
    a.add_argument("--only", nargs="*")
    a.add_argument("--skip", nargs="*")
    a.add_argument("--control", nargs="*")
    a.add_argument("--page", type=int, default=1)
    a.add_argument("--dry-run", action="store_true",help="run plan.json through the checks without publishing")
    ns = a.parse_args(argv)
    if ns.command == "api":
        print(api(ns.path))
        return 0
    if ns.src is not None and not Path(ns.src).is_dir():
        a.error("--src directory does not exist")
    ns.src = ns.src or "/input"
    if ns.dry_run and ns.command!="run":
        a.error("--dry-run applies to run only")
    if ns.command=="run":
        from publish_batch import deliver,read_plan
        try:
            config=read_plan(ns.path or "plan.json",ns.work)
            result=deliver(ns.src,ns.out,ns.work,config,dry_run=ns.dry_run,
                           only=ns.only,skip=ns.skip,control=ns.control)
            print(_json(result))
        except (ValueError,KeyError,TypeError,OSError,RuntimeError,csv.Error) as e:
            print("未交付。"+str(e),file=sys.stderr)
            return 2
    elif ns.command in ("facts", "brief", "scan"):
        if ns.command == "brief" and ns.page != 1:
            a.error("brief has one screen; use facts --page N for the detailed view")
        print(facts(ns.src, ns.out, ns.work, only=ns.only or None, skip=ns.skip, control=ns.control, page=ns.page,
                    brief=ns.command=="brief"))
    elif ns.command == "seal":
        report = seal(ns.src, ns.path or ns.out, ns.work, ns.skip)
        print(_json(report))
    elif ns.command == "verify":
        report = verify(ns.path or ns.out, ns.src if Path(ns.src).is_dir() else None)
        print(_json(report))
        return 0 if report["ok"] else 1
    else:
        print("示例输出（合成材料，非正式案例）:", _json(demo(ns.path)))
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,"reconfigure"):
            stream.reconfigure(encoding="utf-8")
    sys.exit(main())
