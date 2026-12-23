import sys, json, re; sys.path.insert(0,'SCRATCH/judge')
from recompute import *
import pickle
prs={p['id']:p for p in load()}
items=json.load(open('sealed_labels.json'))
pickle.dump(prs,open('prs.pkl','wb'))
ids=[int(a) for a in sys.argv[1:]]
for n in ids:
    pid,(pos,sign,num),_=items[n-1]
    p=prs[pid]; s,old,new,rem,add,before,after=p['files'][pos-1]
    text=(before if sign=='-' else after).split('\n'); line=text[num-1].strip()
    print(f'#{n} {pid} {sign}{num}: {line}')
    # longest matching block of changed lines on the opposite side
    best=(0,None)
    for i,(s2,o2,n2,rem2,add2,b2,a2) in enumerate(p['files'],1):
        other=(a2 if sign=='-' else b2); ch=set(add2 if sign=='-' else rem2)
        if other is None: continue
        o=other.split('\n')
        for j in ch:
            if o[j-1].strip()!=line: continue
            u=0
            while num-u-2>=0 and j-u-2>=0 and text[num-u-2].strip()==o[j-u-2].strip() and (j-u-1) in ch: u+=1
            d=0
            while num+d<len(text) and j+d<len(o) and text[num+d].strip()==o[j+d].strip() and (j+d+1) in ch: d+=1
            if u+d+1>best[0]: best=(u+d+1,(n2 if sign=='-' else o2, j, u, d))
    print('    opposite-side match block:', best)
    d=git(REPOS/p['project'].replace('/','__'),'diff','--find-renames','-U2',p['base'],p['head'],'--',*([old] if old==new else [old,new]))
    hunk=None
    for h in re.split(r'(?m)^(?=@@ )',d)[1:]:
        m=re.match(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))?',h)
        a,an,b,bn=m.groups(); start=int(a if sign=='-' else b); cnt=int((an if sign=='-' else bn) or 1)
        if start<=num<start+cnt:
            ls=h.split('\n'); cur=start-1; k=0
            for k,l in enumerate(ls[1:],1):
                if l[:1] in (' ',sign): cur+=1
                if cur==num and l[:1] in (' ',sign): break
            print('\n'.join(ls[max(0,k-9):k+8]))
