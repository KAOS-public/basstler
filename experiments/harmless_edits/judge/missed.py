"""Code lines no reader marked that mechanical tests suggest are moved, renamed or reformatted."""
import pickle, io, tokenize, re, ast, statistics as st
from collections import Counter, defaultdict
exec(open('recompute.py').read())
prs = pickle.load(open('prs.pkl','rb'))
def toks(lines):
    out=[]
    s='\n'.join(lines)
    return [t for t in re.findall(r'[A-Za-z_]\w*|"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'|\d+|#.*|\S', s) if not t.startswith('#')]
def normal(t):
    t=[x for x in t]
    return [x for i,x in enumerate(t) if not (x==',' and i+1<len(t) and t[i+1] in ')]}')]
tot=Counter(); per={}; add_by_pr=defaultdict(set); examples=defaultdict(list)
for pid,p in prs.items():
    L=p['lines']
    marked=set().union(*[set(m) for m in p['readings'].values()])
    un={k for k,v in L.items() if v[0]=='code' and k not in marked}
    sides={'-':[], '+':[]}
    for k,v in sorted(L.items()):
        if v[0] in ('code',): sides[k[1]].append(k)
    # (a) moved: run of >=4 unmarked changed lines equal, indentation aside, to a run on the other side
    def windows(sign,n=4):
        keys=[k for k in sides[sign]]
        for i in range(len(keys)-n+1):
            w=keys[i:i+n]
            if w[0][0]==w[-1][0] and w[-1][2]-w[0][2]<=n+2:
                txt=tuple(L[k][1].strip() for k in w)
                if sum(len(x) for x in txt)>40: yield txt,w
    other=defaultdict(list)
    for txt,w in windows('-'): other[txt].append(w)
    moved=set()
    for txt,w in windows('+'):
        if txt in other:
            moved|=set(w)|set(other[txt][0])
    moved&=un
    # (b) reformatted: hunk whose removed and added tokens are equal
    fmt=set(); ren=set(); hunks=[]
    for pos,(s,old,new,rem,add,before,after) in enumerate(p['files'],1):
        d=git(REPOS/p['project'].replace('/','__'),'diff','--find-renames','-U0',p['base'],p['head'],'--',*([old] if old==new else [old,new]))
        for m in re.finditer(r'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))?', d, re.M):
            a,an,b,bn=m.groups(); an=int(an if an is not None else 1); bn=int(bn if bn is not None else 1)
            if an and bn:
                r=[(pos,'-',n) for n in range(int(a),int(a)+an)]; q=[(pos,'+',n) for n in range(int(b),int(b)+bn)]
                A=normal(toks([L[k][1] for k in r])); B=normal(toks([L[k][1] for k in q]))
                if A and A==B: fmt|=set(r+q)&un
                elif len(A)==len(B):
                    subs={(x,y) for x,y in zip(A,B) if x!=y}
                    if subs and all(re.fullmatch(r'[A-Za-z_]\w*',x) and re.fullmatch(r'[A-Za-z_]\w*',y) for x,y in subs):
                        hunks.append((subs, set(r+q)&un))
    count=Counter(s for subs,_ in hunks for s in subs)
    for subs,ls in hunks:
        if all(count[s]>=3 for s in subs): ren|=ls; examples[pid].append(sorted(subs))
    for n,s in (('moved',moved),('formatting',fmt-moved),('renamed (same swap 3+ times)',ren-fmt-moved)):
        tot[n]+=len(s); add_by_pr[pid]|=s
    if add_by_pr[pid]: per[pid]=(len(moved),len(fmt-moved),len(ren-fmt-moved))
print(dict(tot)); 
for k,v in sorted(per.items(), key=lambda x:-sum(x[1])): print(k, v, examples[k][:1])
def group(p):
    return p['project'] if p['project'] in ('KAOS-public/basstler','cram2/cognitive_robot_abstract_machine') else 'independent'
# effect if all of them were harmless (upper bound)
with_b=[]; nob=[]
for pid,p in prs.items():
    L=p['lines']; blank={k for k,v in L.items() if v[0]=='blank'}
    ms=[({k for k in m if k in L and L[k][0]=='code'}|add_by_pr[pid]) for m in p['readings'].values()]
    with_b.append((group(p), st.fmean(100*len(m|blank)/len(L) for m in ms)))
    if len(L)>len(blank): nob.append((group(p), st.fmean(100*len(m)/(len(L)-len(blank)) for m in ms)))
print('upper with blank', dist(with_b)); print('upper no blank', dist(nob))
import json
json.dump({k:sorted(map(list,v)) for k,v in add_by_pr.items() if v}, open('suspect_lines.json','w'))
