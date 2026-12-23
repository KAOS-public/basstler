import ast,glob,collections
J='<checkout of this branch>'
L=[]
for f in glob.glob(J+"/experiments/semantic-diff/**/*.py",recursive=True):
    if "dataset" in f: continue
    for n in ast.walk(ast.parse(open(f).read())):
        if isinstance(n,(ast.FunctionDef,)):
            body=n.body[1:] if ast.get_docstring(n) else n.body
            cc=1+sum(isinstance(x,(ast.If,ast.For,ast.While,ast.BoolOp,ast.IfExp,ast.comprehension)) for x in ast.walk(n))
            if body: L.append((cc,n.end_lineno-body[0].lineno+1,f.split("semantic-diff/")[1],n.lineno,n.name))
for x in sorted(L,reverse=True)[:8]: print(x)
