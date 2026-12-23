import ast,json
from lib import *
drawn=json.loads((X/"data/checks/drawn_actions.json").read_text())
mine=json.load(open("my_draw.json"))
def mods(tree):
    out=set()
    for n in ast.walk(tree):
        if isinstance(n,ast.ImportFrom) and n in tree.body: out.add((n.level,n.module))
        if isinstance(n,ast.Import) and n in tree.body: out|={(0,a.name) for a in n.names}
    return out
for i,d in enumerate(drawn):
    if "loading the module" not in d["judgement"]["reason"]: continue
    ch,ex,st=load(d["identifier"]); k=d["index"]
    b,a=st[k],st[k+1]; same=True; any_=False
    for p,f in a.files.items():
        if p in b.files and b.files[p].text!=f.text:
            any_=True
            mb,ma=mods(b.files[p].tree),mods(f.tree)
            same&= (mb==ma)
    if any_ and same: print(i, "in50" if i in mine else "", type(ex.steps[k].action).__name__, d["sentence"][:110])
