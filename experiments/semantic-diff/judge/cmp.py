import json
from collections import Counter
from lib import *
m=json.loads((X/"data/checks/action_verdicts.json").read_text()); d=json.loads((X/"data/checks/drawn_actions.json").read_text())
mine=json.load(open("my_draw.json")); V={int(k):v for k,v in json.load(open("my_verdicts.json")).items()}
assert all(a["identifier"]==b["identifier"] and a["index"]==b["index"] for a,b in zip(m,d))
print(Counter(x["verdict"] for x in m))
print(Counter((V[i][0],m[i]["verdict"]) for i in mine))
for i,x in enumerate(m):
    if x["verdict"]!="right": print("MAKER",i,"in50" if i in mine else "",x["verdict"],d[i]["sentence"][:90],"|",x["reason"])
for i in mine:
    if (V[i][0]=="right")!=(m[i]["verdict"]=="right"): print("DIFF",i,V[i],m[i]["verdict"],m[i]["reason"])
