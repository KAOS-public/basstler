import ast,sys,pathlib
for f in sys.argv[1:]:
    t=ast.parse(pathlib.Path(f).read_text())
    for n in ast.walk(t):
        if isinstance(n,(ast.Module,ast.ClassDef,ast.FunctionDef)) and ast.get_docstring(n):
            n.body=n.body[1:] or [ast.Pass()]
    print("#####",f.split("results/counted/")[-1]); print(ast.unparse(t).replace("\n\n","\n"))
