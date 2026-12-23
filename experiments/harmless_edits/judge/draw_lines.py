import sys, random, json; sys.path.insert(0,'SCRATCH/judge')
from recompute import *
prs = load()
yes=[]; no=[]
for p in prs:
    ms=[set(m) for m in p['readings'].values()]
    for k,v in sorted(p['lines'].items()):
        if v[0]!='code': continue
        if all(k in m for m in ms): yes.append((p['id'],k))
        elif not any(k in m for m in ms): no.append((p['id'],k))
r=random.Random(7)
items=[(i,True) for i in r.sample(yes,40)]+[(i,False) for i in r.sample(no,40)]
r.shuffle(items)
json.dump([[i[0],list(i[1]),lab] for i,lab in items],open('sealed_labels.json','w'))
byid={p['id']:p for p in prs}
out=[]
for n,((pid,k),_) in enumerate(items,1):
    p=byid[pid]; pos,sign,num=k
    s,old,new,rem,add,before,after=p['files'][pos-1]
    text=(before if sign=='-' else after).split('\n'); ch=set(rem if sign=='-' else add)
    block=[f"#{n:02d} {pid} {old if sign=='-' else new} {sign}{num}"]
    for i in range(max(1,num-4),min(len(text),num+4)+1):
        block.append(f"{'>>' if i==num else '  '} {sign if i in ch else ' '}{i:5} {text[i-1][:120]}")
    out.append('\n'.join(block))
Path('blind.txt').write_text('\n'.join(out))
print(len(yes),len(no), len(out))
