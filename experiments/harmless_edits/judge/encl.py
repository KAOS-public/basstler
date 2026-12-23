import sys, json, ast, pickle
items=json.load(open('sealed_labels.json')); prs=pickle.load(open('prs.pkl','rb'))
def defs(text):
    if text is None: return []
    try: t=ast.parse(text)
    except SyntaxError: return []
    out=[]
    def walk(n,q):
        for c in ast.iter_child_nodes(n):
            if isinstance(c,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
                out.append((q+c.name,c)); walk(c,q+c.name+'.')
            else: walk(c,q)
    walk(t,''); return out
for n,(it) in enumerate(items,1):
    pid,(pos,sign,num),_=it
    p=prs[pid]; files=p['files']; s,old,new,rem,add,before,after=files[pos-1]
    mine=defs(before if sign=='-' else after)
    enc=[(q,c) for q,c in mine if min([c.lineno]+[d.lineno for d in c.decorator_list])<=num<=c.end_lineno]
    if not enc: print(n,'module level'); continue
    q,c=enc[-1]
    found=[]
    for i,f in enumerate(files,1):
        o=f[6] if sign=='-' else f[5]
        for q2,c2 in defs(o):
            if q2.split('.')[-1]==q.split('.')[-1]:
                same=ast.dump(c)==ast.dump(c2)
                found.append((f[2].split('/')[-1], q2, 'SAME' if same else 'diff'))
    print(n,q,found[:5])
