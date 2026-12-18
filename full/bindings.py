"""Join registered material, original aliases and approved version edges without conflating them."""
import re
from collections import defaultdict, Counter
from copy import deepcopy
from archive_engine import need, resolve

def pairs(raw):
    out=[]
    for pair in (raw.items() if isinstance(raw,dict) else raw):
        need(isinstance(pair,(list,tuple)) and len(pair)==2 and
             all(isinstance(s,str) and s.strip() for s in pair),"expected two non-empty identifiers per edge")
        out.append(tuple(pair))
    return out


def trace(start,edges,stop):
    route=[start]
    seen={start}
    while route[-1] not in stop:
        choices=edges.get(route[-1],())
        if not choices:
            return route,"dangling"
        if len(choices)!=1:
            return route,"ambiguous"
        node=next(iter(choices))
        route.append(node)
        if node in seen:
            return route,"cycle"
        seen.add(node)
    return route,None


class Binding:
    """Record IDs stay separate even if their bytes are identical. Follow only explicit links."""
    def __init__(self,v,records,checksum,aliases,replacements,containers,eligible=None):
        need(isinstance(records,dict) and all(isinstance(k,str) and k.strip() for k in records),"expected register keyed by ID")
        self.v=v
        self._ids=set(records)
        self._a=defaultdict(set)
        self._v=defaultdict(set)
        ap,vp=pairs(aliases),pairs(replacements)
        for k,x in ap:self._a[k].add(x)
        self.aliases,self.alias_issues=resolve(ap,self._ids)
        def canonical(k):
            name=k if k in records else self.aliases.get(k)
            need(name in records,"unknown or ambiguous replacement ID: "+k)
            return name
        vp=[(canonical(k),canonical(x)) for k,x in vp]
        for k,x in vp:self._v[k].add(x)
        # Pre-filter by approval / cutoff and decide superseded instructions before passing pairs.
        self.current,self.version_issues=resolve(vp,self._ids-self._v.keys())
        for k in records:
            if k not in self._v:self.current[k]=k
        self.hashes={}
        self.paths={}
        self.owners={}
        self.absent=[]
        self.invalid=[]
        self.rejected={}
        if eligible is not None:
            need(isinstance(eligible,dict) and set(eligible)<=self._ids,
                 "eligible must map registered IDs to ordered authorized paths")
        group=v.sources(containers=containers)
        for k,r in records.items():
            raw=checksum(r) if callable(checksum) else r[checksum]
            h=raw.lower().strip() if isinstance(raw,str) else ""
            if not re.fullmatch("[a-f0-9]{64}",h):
                self.invalid.append(k)
                h=None
            self.hashes[k]=h
            matches=group.get(h,[])
            if eligible is not None:
                allowed=eligible.get(k,[])
                need(isinstance(allowed,(tuple,list)) and all(isinstance(p,str) and p for p in allowed),
                     "eligible must contain ordered input paths")
                candidates=list(dict.fromkeys(allowed))
                good=set(matches)
                self.rejected[k]={p:("not_in_inventory" if p not in v.files else "checksum_or_container")
                                  for p in candidates if p not in good}
                matches=[p for p in candidates if p in good]
            if h and not matches:self.absent.append(k)
            self.paths[k]=list(matches)
            for p in self.paths[k]:self.owners.setdefault(p,[]).append(k)
        self.missing=[k for k,ps in self.paths.items() if not ps]
        for ids in self.owners.values():ids.sort()
        self.unmatched=sorted(p for paths in group.values() for p in paths if p not in self.owners)
        self._known=set(self.unmatched)|set(self.owners)
        self._cells={}
        self._evidence=dict(hashes=deepcopy(self.hashes),paths=deepcopy(self.paths),invalid=self.invalid[:],
            missing=self.missing[:],unmatched=self.unmatched[:],aliases=[list(x) for x in ap],versions=[list(x) for x in vp],
            current=deepcopy(self.current),version_issues=deepcopy(self.version_issues),alias_issues=deepcopy(self.alias_issues),
            rejected=deepcopy(self.rejected),lookups=[],checks=[],fields={})
        v.__dict__.setdefault("_bindings",[]).append(self._evidence)

    def locate(self,name,*,latest=False,source=False):
        """Exact ID/alias -> registered ID -> requested version. source=True starts at an exact material path."""
        need(isinstance(name,str) and name and type(latest)==bool and type(source)==bool,"invalid lookup")
        row=dict(name=name,source=source,latest=latest,alias_path=[],versions=[],original=None,id=None,paths=[],issue=None)
        def finish(issue):
            row["issue"]=issue
            self._evidence["lookups"].append(deepcopy(row))
            return row
        if source:
            if name not in self._known:return finish("unknown_source")
            owners=self.owners.get(name,[])
            if len(owners)!=1:return finish("multiple_owners" if owners else "unmatched")
            ident=owners[0]
        else:
            route,error=trace(name,self._a,self._ids)
            row["alias_path"]=route
            if error:return finish("alias_"+error)
            ident=route[-1]
            need(ident==self.aliases.get(name,name),"inconsistent alias lookup")
        row["original"]=ident
        if latest:
            chain,error=trace(ident,self._v,self._ids-self._v.keys())
            row["versions"]=chain
            if error:return finish("version_"+error)
            need(chain[-1]==self.current[ident],"inconsistent version lookup")
            ident=chain[-1]
        else:
            row["versions"]=[ident]
        row["id"]=ident
        row["paths"]=self.paths[ident][:]
        return finish("invalid_digest" if ident in self.invalid else "missing" if not row["paths"] else None)

    def describe(self,ident,candidates,*,missing=()):
        """Decide the fields of one registered item. Return two dicts: values and first winning source paths."""
        need(ident in self._ids and ident not in self._cells,"unregistered or repeated description")
        resolved=decide(self.v,candidates,missing,record=False)
        self._evidence["fields"][ident]=deepcopy(resolved)
        self._cells[ident]=resolved
        return self.values(ident)

    def values(self,ident):
        row=self._cells[ident]
        return ({k:r["value"] for k,r in row.items()},
                {k:r["refs"][0]["path"] if r["state"] in ("selected","cleared") else None for k,r in row.items()})

    def search(self,where,*,latest=True,available=True):
        """Exact typed metadata match. Missing and conflicting values never count as positive matches."""
        need(isinstance(where,dict) and where,"nonempty filters required")
        result=[]
        for k in sorted(self._ids):
            if available and not self._evidence["paths"][k]:continue
            if latest and self._evidence["current"].get(k)!=k:continue
            need(k in self._cells,"missing description: "+k)
            cells=self._cells[k]
            if all(f in cells and cells[f]["state"]=="selected" and type(cells[f]["value"]) is type(x)
                   and cells[f]["value"]==x for f,x in where.items()):result.append(k)
        return result

    def spare(self,ident,*,lost=None):
        """First authorized alternative left after losing the primary of every item, or a given set of paths."""
        sources=self._evidence["paths"]
        need(ident in sources,"unknown item")
        need(not isinstance(lost,(str,bytes)),"lost must be a collection of paths")
        blocked=set(lost) if lost is not None else {ps[0] for ps in sources.values() if ps}
        return next((p for p in sources[ident] if p not in blocked),None)

    def check(self,rows,*,key="id",path="path",sources="sources",checksum="sha256",expected=None,strict=True,
              source=None,latest=None,metadata=None,evidence=None,backup=None,ordered=False):
        """Validate one index row per matched ID. Omit an optional column by passing None. No guesses or edits."""
        expected=list(expected) if expected is not None else [k for k,ps in self._evidence["paths"].items() if ps]
        need(len(expected)==len(set(expected)) and set(expected)<=self._ids,"invalid expected IDs")
        expected=set(expected)
        emitted=Counter()
        problems=[]
        ops={x["dst"]:x for x in self.v.ops if x["op"]=="copy"}
        for i,r in enumerate(rows,1):
            if not isinstance(r,dict) or not isinstance(r.get(key),str):
                problems.append([str(i),"invalid_row"])
                continue
            k=r[key]
            emitted[k]+=1
            if k not in expected:
                problems.append([k,"unexpected"])
                continue
            h=self._evidence["hashes"][k]
            ps=self._evidence["paths"][k]
            if not ps and path is not None and r.get(path) is not None:problems.append([k,"no_source"])
            def check_field(column,expected_value):
                if column is None:return
                if column not in r or type(r[column]) is not type(expected_value) or r[column]!=expected_value:
                    problems.append([k,column])
            check_field(source,ps[0] if ps else None)
            check_field(latest,self._evidence["current"].get(k))
            if backup is not None:check_field(backup,self.spare(k))
            if metadata is not None or evidence is not None:
                need(k in self._cells,"missing field evidence for "+k)
                for column,want in zip((metadata,evidence),self.values(k)):
                    if column is None:continue
                    actual=r.get(column)
                    if not isinstance(actual,dict):
                        problems.append([k,column])
                        continue
                    for field,val in want.items():
                        if field not in actual or type(actual[field]) is not type(val) or actual[field]!=val:
                            problems.append([k,column+"."+field])
            if checksum is not None and r.get(checksum)!=h:problems.append([k,"digest"])
            if sources is not None:
                values=r.get(sources)
                if not isinstance(values,list) or not all(isinstance(p,str) for p in values) or (
                        values!=ps if ordered else sorted(values)!=sorted(ps)):
                    problems.append([k,"sources"])
            if path is not None and ps:
                target=r.get(path)
                op=ops.get(target) if isinstance(target,str) else None
                if not op or op["src"] not in ps or op["sha256"]!=h or (source and op["src"]!=ps[0]):
                    problems.append([k,"receipt"])
        for k in sorted(expected):
            if emitted[k]!=1:problems.append([k,"duplicate" if emitted[k] else "omitted"])
        self._evidence["checks"].append(dict(expected=len(expected),observed=sum(emitted.values()),errors=problems))
        if problems and strict:raise ValueError("index review: "+str(problems[:8]))
        return problems


def decide(v,candidates,missing,record=True):
    """Select per field at the lowest numeric priority. A conflict blocks fallbacks and identical votes retain all origins."""
    need(isinstance(candidates,dict),"expected field -> list of (priority, value, origin)")
    need(isinstance(missing,(list,tuple,set,frozenset)) and all(isinstance(x,str) for x in missing),"missing must contain strings")
    blanks={x.strip() for x in missing}
    out={}
    for field,items in candidates.items():
        options=[]
        for rank,value,origin in items:
            need(type(rank)==int and isinstance(origin,dict) and "path" in origin,
                 "use integer priority and a reference containing path")
            name=v._in(origin["path"])
            need(any(type(origin.get(x))==int and origin[x]>0 for x in ("line","data_row")) or
                 any(isinstance(origin.get(x),str) and origin[x] for x in ("key","pointer","cell")),
                 "give line, data_row, key, pointer or cell")
            need(type(value) in (str,int,float,bool,type(None)),"one scalar per candidate")
            cleared=origin.get("cleared") is True
            if not cleared and (value is None or isinstance(value,str) and (not value.strip() or value.strip() in blanks)):
                continue
            if isinstance(value,float):
                import math
                need(math.isfinite(value),"non-finite field")
            options.append(dict(rank=rank,value=None if cleared else value,origin={**origin,"path":name}))
        top=min((x["rank"] for x in options),default=None)
        best=[x for x in options if x["rank"]==top]
        conflict=len({(type(x["value"]),x["value"]) for x in best})>1
        value=None if not best or conflict else best[0]["value"]
        state="missing" if not best else "conflict" if conflict else "cleared" if value is None else "selected"
        out[field]=dict(value=value,state=state,refs=[x["origin"] for x in best],rank=top)
    if record:v.__dict__.setdefault("_decisions",[]).append(deepcopy(out))
    return out
