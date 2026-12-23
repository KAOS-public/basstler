import sys,json,random
from lib import *
drawn=json.loads((X/"data/checks/drawn_actions.json").read_text())
mine=sorted(random.Random(7).sample(range(len(drawn)),50))
json.dump(mine,open(O/"my_draw.json","w"))
for i in mine[int(sys.argv[1]):int(sys.argv[2])]:
    a=drawn[i]; ch,ex,st=load(a["identifier"]); k=a["index"]
    print(f"\n=== {i} {a['identifier']} #{k} [{type(ex.steps[k].action).__name__}] {a['sentence']}\n    => {a['judgement']['effect']}: {a['judgement']['reason']}")
    d=udiff(texts(st[k]),texts(st[k+1]))
    cap=int(sys.argv[3]) if len(sys.argv)>3 else 40
    print("\n".join(l[:150] for l in d[:cap]))
    if len(d)>cap: print(f"   ... {len(d)-cap} more diff lines")
