"""Branches near-base and near-head: the changed files, what they import, and so on until 40,000 lines are reached (whole rounds only, at least one). With --changed-only: own-base and own-head, the changed files alone."""
import subprocess,sys,os,ast
def g(r,*a,**k): return subprocess.run(['git','-C',r,*a],capture_output=True,encoding='utf-8',errors='replace',check=True,**k).stdout
for k in [a for a in sys.argv[1:] if a[0]!='-']:
    r=os.environ['FACTS']+'/sources/'+k; files=set(g(r,'ls-tree','-r','--name-only','head').split()); base=set(g(r,'ls-tree','-r','--name-only','base').split())
    changed={f for f in g(r,'diff','--name-only','base','head').split() if f.endswith('.py')}
    roots=[p for p in ('src/','lib/','') if any(f.startswith(p) for f in files) and (p or True)]
    text={}
    def read(f):
        if f not in text: text[f]=g(r,'show',('head:' if f in files else 'base:')+f)
        return text[f]
    allf=files|base
    def at(mod):
        for p in roots:
            for s in('.py','/__init__.py'):
                f=p+mod.replace('.','/')+s
                if f in allf: return f
    def imports(f):
        out=set(); mod=f[:-3]
        for p in roots:
            if mod.startswith(p): mod=mod[len(p):]; break
        pk=mod.split('/')[:-1]
        try: tree=ast.parse(read(f))
        except SyntaxError: return out
        for n in ast.walk(tree):
            if isinstance(n,ast.Import): out|={at(a.name) for a in n.names}
            elif isinstance(n,ast.ImportFrom):
                head='.'.join((pk[:len(pk)-n.level+1] if n.level else [])+([n.module] if n.module else []))
                for a in n.names: out.add(at(head+'.'+a.name) or at(head))
        return out-{None}
    keep=set(changed); front=changed; rounds=0; whole='--changed-only' in sys.argv
    while front and not whole:
        new=set().union(*map(imports,front))-keep
        if not new: break
        size=sum(read(f).count('\n') for f in keep|new)
        if rounds and size>40000: break
        keep|=new; front=new; rounds+=1
    pk={ '/'.join(f.split('/')[:i])+'/__init__.py' for f in keep for i in range(1,f.count('/')+1)}&allf
    keep|=pk
    for n in('base','head'):
        env=os.environ|{'GIT_INDEX_FILE':os.path.abspath(f'index-{k}-{n}'),'GIT_AUTHOR_NAME':'x','GIT_AUTHOR_EMAIL':'x@x','GIT_COMMITTER_NAME':'x','GIT_COMMITTER_EMAIL':'x@x'}
        g(r,'read-tree',n,env=env)
        drop=[f for f in g(r,'ls-files',env=env).splitlines() if f.endswith('.py') and f not in keep]
        g(r,'update-index','--force-remove','--stdin',env=env,input='\n'.join(drop)+'\n')
        g(r,'update-ref',f'refs/heads/{"own" if whole else "near"}-{n}',g(r,'commit-tree',g(r,'write-tree',env=env).strip(),'-m','x',env=env).strip())
    print(k,'rounds',rounds,'files',len(keep),'lines',sum(read(f).count('\n') for f in keep),flush=True)
