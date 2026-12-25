"""What every function of one side of a change does, saved as sets that can be compared.

usage: read_side.py REPOSITORY COMMIT OUT.json, with the Python of branch experiment/function-effects at f626687dd1.
The four guards below keep the program from breaking on some projects; it does not run there as shipped.
"""
import sys as _s, threading as _t
import resource as _q; _q.setrlimit(_q.RLIMIT_STACK,(_q.RLIM_INFINITY if _q.getrlimit(_q.RLIMIT_STACK)[1]==_q.RLIM_INFINITY else _q.getrlimit(_q.RLIMIT_STACK)[1],_q.getrlimit(_q.RLIMIT_STACK)[1]))
_s.setrecursionlimit(60000)
import json, pathlib, sys, time, resource
if pathlib.Path(sys.argv[3]).exists(): sys.exit(0)
from basstler.code_catalogue.catalogue import CommitCatalogueReader
from basstler.code_catalogue.effects.facts import FactsOfCommit

repository, commit, out = sys.argv[1:]
start = time.time()
from basstler.code_catalogue.effects import library as _l
_C=next(v for v in vars(_l).values() if isinstance(v,type) and 'linear_bases' in vars(v))
def _guarded(self, path, below=frozenset()):
    # the only change: a class listed as its own (indirect) base ends the walk
    found={path:None}
    for b in self.classes[path].bases:
        if b not in below and b!=path: found |= dict.fromkeys(_guarded(self,b,below|{path}))
    found.pop(_l.OBJECT,None)
    return (*found,_l.OBJECT)
_C.linear_bases=_guarded
import ast as _ast
from basstler.code_catalogue.effects import call_reading as _r
_R=next(v for v in vars(_r).values() if isinstance(v,type) and 'lookup_of' in vars(v))
_W=next(v for v in vars(_r).values() if isinstance(v,type) and 'write_exception' in vars(v))
_look,_write,_depth=_R.lookup_of,_W.write_exception,[0]
def _lookup(self,node,unit): return None if isinstance(unit.node,_ast.Lambda) else _look(self,node,unit)
def _writing(self,value,names,node):
    # an exception made with itself is followed three times, not for ever
    if _depth[0]>=3: return
    _depth[0]+=1
    try: _write(self,value,names,node)
    finally: _depth[0]-=1
from basstler.code_catalogue.effects import object_reading as _o, values as _v
_O=next(v for v in vars(_o).values() if isinstance(v,type) and 'element' in vars(v))
_element=_O.element
def _element_or_unknown(self,value): return _v.Value(frozenset((_v.UnknownShape(_v.OpenReason.UNKNOWN_CLASS),))) if value is None else _element(self,value)
_O.element=_element_or_unknown
_R.lookup_of=_lookup; _W.write_exception=_writing
from basstler.git.commands import GitCommandRunner
reader = CommitCatalogueReader.at_revision(GitCommandRunner(pathlib.Path(repository)), commit)
facts = FactsOfCommit.from_reader(reader)
found = {}
for key, one in facts.functions.items():
    r = one.record()
    found[f"{key.place.file}|{key.place.qualified_name}|{'module' if FactsOfCommit.is_top_level(one) else 'function'}"] = {
        "line": r.line,
        "calls": sorted({c.called.qualified_name for c in r.calls}),
        "facts": sorted({(f.aspect.value, f.subject, str(f.evidence.certainty.level), f.evidence.through.qualified_name if f.evidence.through else "", f.evidence.source[:160]) for f in r.facts}),
        "open": sorted({(str(s.reason), s.called_name or "", s.evidence.through.qualified_name if s.evidence.through else "", s.evidence.source[:120]) for s in r.open_steps}),
        "result": sorted(r.result_decided_by), "result_is_open": r.result_is_open}
pathlib.Path(out).write_text(json.dumps({"seconds": time.time() - start, "memory_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024,
  "lines": sum(len(m.source.lines) for m in reader.modules.values()), "files": len(reader.modules), "roots": str(reader.import_roots)[:1500],
  "unreadable": [str(u.file) for u in reader.unreadable_files], "functions": found}))
