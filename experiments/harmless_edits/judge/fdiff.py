import sys, json, ast, pickle, difflib
exec(open('encl.py').read().split("for n,(it)")[0])
for n in map(int,sys.argv[1:]):
    pid,(pos,sign,num),_=items[n-1]; p=prs[pid]; files=p['files']; s,old,new,rem,add,before,after=files[pos-1]
    text=before if sign=='-' else after
    enc=[(q,c) for q,c in defs(text) if min([c.lineno]+[d.lineno for d in c.decorator_list])<=num<=c.end_lineno]
    q,c=enc[-1]
    seg=lambda t,c: t.split('\n')[min([c.lineno]+[d.lineno for d in c.decorator_list])-1:c.end_lineno]
    for f in files:
        o=f[6] if sign=='-' else f[5]
        for q2,c2 in defs(o):
            if q2==q or q2.split('.')[-1]==q.split('.')[-1] and q.startswith('test_'):
                A,B=seg(text,c),seg(o,c2)
                print(f'### {n} {q} [{sign}] vs {f[2]}'); print('\n'.join(list(difflib.unified_diff(A,B,lineterm='',n=1))[:40])); 
                break
