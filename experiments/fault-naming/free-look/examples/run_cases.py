"""Compare old and new code on changed copies of the arguments the project's own old tests use: old twice, new once.

usage: run_cases.py CASES.json OUT WORK [KEY...] (WORK as built by ../../../statement-alarm/setup/set_up.sh); writes OUT/<key>.json
"""
import collections, concurrent.futures, json, os, pathlib, re, runpy, subprocess, sys, threading, time
here=pathlib.Path(__file__).parent.resolve(); W=pathlib.Path(sys.argv[3]).resolve(); out=pathlib.Path(sys.argv[2]).resolve(); out.mkdir(exist_ok=True)
argv=sys.argv; cases={c['key']:c for c in json.load(open(argv[1]))}; keys=argv[4:] or list(cases)
src=open(here/'../../../statement-alarm/scripts/write_statements.py').read()
NOT=re.search(r'^NOT_CODE = .*$',src,re.M); space={'re':re}; import ast; space.update(ast=ast,collections=collections)
def git(f,*a): return subprocess.run(['git','-C',f,*a],capture_output=True,encoding='utf-8',errors='replace').stdout
space['git']=git; exec(NOT[0]+'\n'+re.search(r'^def touched.*?(?=^\S)',src[src.index('def touched'):]+'\nX',re.M|re.S)[0],space); touched=space['touched']
def module(repo,commit,path):
    parts=path[:-3].split('/'); start=len(parts)-1
    while start>0 and git(repo,'cat-file','-t',f"{commit}:{'/'.join(parts[:start])}/__init__.py").strip()=='blob': start-=1
    names=parts[start:]
    if names[-1]=='__init__': names=names[:-1]
    return '.'.join(names)
locks=collections.defaultdict(threading.Lock)
extra={"mypy":["-n0"],"sqlfluff":["-p","no:sugar"],"pypdf":["-m","not enable_socket"]}
def one(key):
    c=cases[key]; project=c['project']; repo=W/'clones'/project; tree=W/'trees'/project; new=git(repo,'rev-parse',c['change']).strip(); old=git(repo,'rev-parse',c['change']+'^1').strip()
    targets=[]
    for t in touched(repo,new):
        m=re.fullmatch(r'`(.*)` in `(.*)`',t)
        if m and git(repo,'cat-file','-t',f'{new}:{m[2]}').strip()=='blob': targets.append((module(repo,old,m[2]),m[1]))
    record={'key':key,'targets':targets}
    files=[f for f in git(repo,'ls-tree','-r','--name-only',old).splitlines() if re.search(r'(^|/)(tests?|testing)/|(^|/)test_[^/]*\.py$|_test\.py$',f) and f.endswith('.py')]
    runnable=[f for f in files if re.search(r'(^|/)(test_[^/]*|[^/]*_test|tests?)\.py$',f) or project=='django' and f.startswith('tests/') and not f.endswith('__init__.py')]
    if project=='mypy': runnable=['mypy/test/testcheck.py']
    changed=set(git(repo,'diff','--name-only',old,new).splitlines()); names=[q.split('.')[-1] for _,q in targets if not q.split('.')[-1].startswith('__')]+[m.split('.')[-1] for m,_ in targets]
    rank=[]
    for f in runnable:
        score=1000*(f in changed)
        if names and not score:
            text=git(repo,'show',f'{old}:{f}'); score=sum(len(re.findall(r'\b'+re.escape(n)+r'\b',text)) for n in set(names))
        if score: rank.append((-score,f))
    tests=[f for _,f in sorted(rank)[:6]]; record['tests']=tests
    if not targets or not tests: record['stopped']='no changed function' if not targets else 'no test found'; (out/f'{key}.json').write_text(json.dumps(record)); return key,record['stopped']
    folder=out/key; folder.mkdir(exist_ok=True); ends={}
    python=W/'envs'/project/'bin'/'python'
    with locks[project]:
        for name,commit in (('old',old),('again',old),('new',new)):
            git(tree,'checkout','-q','-f','--detach',commit); git(tree,'clean','-qfd','-e','*.egg-info','-e','*.so')
            tops=sorted({f.split('/')[0] if f.startswith('test') else f for f in files}); git(tree,'checkout','-q',old,'--',*tops)
            result=folder/f'{name}.jsonl'; result.write_text('')
            env={k:v for k,v in os.environ.items() if k in ('PATH','LANG')}|{'HOME':str(folder/'home'),'TMPDIR':str(folder/'tmp'),'PYTHONPATH':f'{tree}/src:{tree}/hypothesis/src:{tree}:{here}','PYTHONDONTWRITEBYTECODE':'1','PYTHONHASHSEED':'0','TARGETS':json.dumps(targets),'OUTCOMES':str(result)}
            if project=='django':
                labels=sorted({'.'.join(f[:-3].split('/')[1:]) for f in tests})
                command=[python,'-c','import sys,runpy,replayer;replayer.under_unittest();sys.path.insert(0,"tests");sys.argv=["tests/runtests.py","--parallel","1","--noinput",*sys.argv[1:]];runpy.run_path("tests/runtests.py",run_name="__main__")',*labels]
            else: command=['bash','-c','for t in "$@"; do timeout 100 '+' '.join(map(str,[python,'-m','pytest','-q','-p','replayer','-p','no:cacheprovider',*(repr(e) for e in extra.get(project,[]))]))+' "$t"; done','_',*tests]
            start=time.time()
            try: d=subprocess.run(['timeout','650',here/'boxed.sh',tree,folder,*map(str,command)],env=env,capture_output=True,encoding='utf-8',errors='replace'); end=d.returncode; said=(d.stdout+d.stderr)[-700:]
            except Exception as e: end,said=repr(e),''
            ends[name]=[end,round(time.time()-start),said]
    record['ends']=ends
    def load(n):
        return {tuple(x[:4]):x[4:] for x in map(json.loads,open(folder/f'{n}.jsonl'))}
    a,b,n=load('old'),load('again'),load('new'); kinds=collections.Counter(k[3] for k in a if k[3] in ('watched','not found','not a function','cannot replace','cannot copy'))
    calls={k:v for k,v in a.items() if k[3] not in kinds and b.get(k)==v}
    both={k for k in calls if k in n and n[k][0]==calls[k][0]}; differ=[(k,calls[k],n[k]) for k in both if n[k][1:]!=calls[k][1:]]
    record.update(watch=dict(kinds),calls=len([k for k in a if k[3] not in kinds]),steady=len(calls),compared=len(both),result_differs=sum(x[1][1]!=x[2][1] for x in differ),differ=[[list(k),v,w] for k,v,w in sorted(differ)])
    (out/f'{key}.json').write_text(json.dumps(record)); 
    return key,len(targets),'targets',dict(kinds),'calls',record['calls'],'steady',len(calls),'compared',len(both),'differ',len(differ),'result',record['result_differs'],[(e[0],e[1]) for e in ends.values()]
if __name__=='__main__':
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        for f in concurrent.futures.as_completed([pool.submit(one,k) for k in keys]):
            try: print(*f.result(),flush=True)
            except Exception as e: print('BROKE',repr(e),flush=True)
