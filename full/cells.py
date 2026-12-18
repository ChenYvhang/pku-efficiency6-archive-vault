"""Typed equality for direct CSV/TSV lookups. Identifiers are never coerced into numbers."""
from decimal import Decimal, InvalidOperation
from math import isfinite


def equal_cell(raw, wanted):
    if isinstance(wanted, str):
        return raw == wanted
    if isinstance(wanted, bool) or wanted is None:
        return False
    try:
        x, y = Decimal(str(raw)), Decimal(str(wanted))
        return x.is_finite() and y.is_finite() and x == y
    except (InvalidOperation, ValueError):
        return False


def excluded(missing):
    if isinstance(missing, (str, bytes)) or not isinstance(missing, (list, tuple, set, frozenset)):
        raise ValueError("missing must be a collection of explicit markers")
    return tuple(missing)


def is_missing(raw, markers):
    return not raw.strip() or any(equal_cell(raw,marker) for marker in markers)


def _rows(vault, name):
    # Cache private rows only. Public table() still returns new mutable objects, and finish()
    # reopens the source independently. Bound total source bytes, records and cells.
    if name in vault._lookup_cache:
        return vault._lookup_cache[name]
    rows=vault.table(name, lines=True, strip=False)
    cost=(vault.files[name]["bytes"],len(rows),sum(len(r) for _,r in rows))
    total=tuple(x+y for x,y in zip(vault._lookup_cost,cost))
    if all(x<=limit for x,limit in zip(total,(4<<20,40000,200000))):
        vault._lookup_cache[name]=rows
        vault._lookup_cost=total
    return rows


def lookup(vault, sources, column, where, *, missing=(), number=False):
    """Return (hit, reason) across the supplied {id: inventory path} collection.
    A hit is {id, line, value} only for exactly one eligible source row.
    Missing markers are applied before counting; repeated equal values still count separately.
    `number=True` converts a unique value to a finite float, without removing bad candidates."""
    vault.last_lookup=None
    if not isinstance(sources,dict) or not isinstance(column,str) or not column:
        raise ValueError("provide {id:path} and a non-empty value column")
    if not isinstance(where,dict) or any(not isinstance(k,str) or type(v) not in (str,int,float) for k,v in where.items()):
        raise ValueError("where expects column names and string or numeric selectors")
    omit = excluded(missing)
    hit = None
    valid=skipped=0
    positions, omitted=[],[]
    def outcome(value,reason):
        note={"ambiguous":f"命中 {valid} 条有效记录，无法唯一定位","no_match":"没有符合全部条件的记录",
              "missing":f"命中 {skipped} 条，读数均缺失","invalid":"读数无法转换为有限数值",
              "unique":"唯一有效记录"}[reason]
        examples=positions or omitted
        if examples:
            note+="（"+"、".join(f"{r['id']} 第 {r['line']} 行" for r in examples)+(" 等" if (valid or skipped)>len(examples) else "")+"）"
        vault.last_lookup=dict(reason=reason,valid_rows=valid,skipped_cells=skipped,
                               locations=positions,excluded=omitted,explanation=note)
        return value,reason
    for doc,path in sources.items():
        name = vault._in(path)
        if name not in vault.files:
            raise ValueError("lookup requires material files")
        for line,row in _rows(vault,name):
            if not all(k in row and equal_cell(row[k],x) for k,x in where.items()):
                continue
            if column not in row:
                raise ValueError(f"missing value column {column!r} in {name}")
            if is_missing(row[column],omit):
                skipped+=1
                if len(omitted)<5:
                    omitted.append(dict(id=doc,line=line))
                continue
            valid+=1
            if len(positions)<5:
                positions.append(dict(id=doc,line=line))
            if valid==1:
                hit = dict(id=doc,line=line,value=row[column])
    if valid>1:
        return outcome(None,"ambiguous")
    if hit is None:
        return outcome(None,"missing" if skipped else "no_match")
    if number:
        try:
            converted = float(hit["value"])
        except (ValueError,OverflowError):
            return outcome(None,"invalid")
        if not isfinite(converted):
            return outcome(None,"invalid")
        hit["value"] = converted
    return outcome(hit,"unique")
