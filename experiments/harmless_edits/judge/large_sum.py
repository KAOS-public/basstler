import json,glob,statistics,collections
rec=json.load(open('rerun/data/draw.json'))
big={f"{r['project'].replace('/','__')}-{n}" for r in rec for n,w in r['excluded'].items() if w=='changes too many Python lines'}
rows=[]
def walk(m):
    return m
for i in sorted(big):
    try: d=json.load(open(f'rerun/data/measurements/{i}.json'))
    except FileNotFoundError: print(i,'missing'); continue
    rows.append((i,d))
print(len(big),len(rows))
i,d=rows[0]; print(json.dumps(d)[:1500])

print('--- per PR: lines, a, b files, b lines (percent of all changed python lines, comment/docstring not counted)')
tot=collections.Counter(); per=[]
for i,d in rows:
    n=a=bf=bl=text=free_blank=pb=0
    for f in d['files']:
        for side in ('removed','added'):
            s=f[side]
            vis=set(s['visible_without_whitespace']); un=set(s['unproven'])
            for k,kind in s['kinds'].items():
                k=int(k); n+=1
                t=kind in('comment','docstring'); text+=t
                if not t:
                    if f['has_same_tree'] or k not in vis: a+=1
                    if f['mechanical_kinds'] is not None: bf+=1
                    if k not in un: bl+=1; pb+= kind=='blank'
    r=[100*a/n,100*bf/n,100*bl/n]
    per.append(r); tot.update(n=n,a=a,bf=bf,bl=bl,pb=pb)
    print(i,n,*[round(x,1) for x in r],'blank among b lines',pb)
for j,name in enumerate(('a','b files','b lines')):
    v=[p[j] for p in per]; print(name,'median',round(statistics.median(v),1),'>=20:',sum(x>=20 for x in v),'zero:',sum(x==0 for x in v))
print('pooled',{k:round(100*tot[k]/tot['n'],1) for k in('a','bf','bl')},tot)
