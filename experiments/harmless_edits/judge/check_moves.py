import pickle
from collections import Counter
prs=pickle.load(open('prs.pkl','rb'))
tot=Counter(); bad=[]
for pid,p in prs.items():
    L=p['lines']
    opp={s:Counter(v[1].strip() for k,v in L.items() if k[1]==s) for s in '+-'}
    for name,m in p['readings'].items():
        for k,kind in m.items():
            if kind!='moves' or k not in L or L[k][0]!='code': continue
            tot['moves lines']+=1
            if not opp['-' if k[1]=='+' else '+'][L[k][1].strip()]:
                tot['no identical line on the other side']+=1; bad.append((pid,name,k,L[k][1][:90]))
print(tot); c=Counter((b[0],b[1]) for b in bad); print(c)
for x in bad[:25]: print(x[0][-12:],x[2],x[3])
