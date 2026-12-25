"""The list a reader would get: what the functions a change writes in newly do or no longer do, shortest useful form. usage: reader_list.py KEY..."""
import re, sys, collections
from differ import diff, changed_lines, F, load
import ast, subprocess
def spans(k):
    out={}
    for f in changed_lines(k):
        src=subprocess.run(['git','-C',F/'sources'/k,'show',f'head:{f}'],capture_output=True,text=True).stdout
        try: tree=ast.parse(src)
        except SyntaxError: continue
        for n in ast.walk(tree):
            if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.Lambda)): out[(f,n.lineno)]=(n.lineno,n.end_lineno)
            for d in getattr(n,'decorator_list',[]): out[(f,d.lineno)]=(d.lineno,n.end_lineno)
    return out
def plain(aspect,subject):
    s=re.sub(r' of (an unknown object|something held by .*|an object it creates|argument \w+|.*)$','',subject) if subject.startswith('field') else subject
    return f'{aspect} {s}'
def listing(k):
    b,h,res,removed=diff(k); lines=changed_lines(k); sp=spans(k); out=[]; far=collections.Counter()
    for name,kind,f,nf,gone,nc,gc,no in res:
        file,q,_=name.split('|'); own={(x[0],x[1]):x for x in f['facts']}
        a,z=sp.get((file,f['line']),(f['line'],f['line']))
        written=file in lines and any(a<=l<=z for l in lines[file]) and not name.endswith('module')
        if not written:
            for x in nf:
                if x[0] in('raises','changes') and own[x][2]!='unknown': far[plain(*x)]+=1
            continue
        old=b['functions'].get(name); before={plain(*x[:2]) for x in old['facts']} if old else set(); now={plain(*x[:2]) for x in f['facts']}
        new_here=sorted({plain(*x)+(' [maybe]' if own[x][2]=='unknown' else '') for x in nf if not own[x][3] and plain(*x) not in before and 'unknown object' not in plain(*x)})
        new_via=sorted({plain(*x)+f' [through {own[x][3].split(".")[-1]}]' for x in nf if own[x][3] and x[0]!='reads' and own[x][2]!='unknown' and plain(*x) not in before})
        lost=sorted({plain(*x) for x in gone}-now)
        out.append((q,kind,new_here,new_via,nc,gc,lost))
    return out,far,len(res)
if __name__=='__main__':
    for k in sys.argv[1:]:
        out,far,n=listing(k); text=[]
        for q,kind,here,via,nc,gc,lost in out:
            text.append(f'{q}{" (new function)" if kind=="new" else ""}')
            for t,v,m in (('newly, here',here,15),('newly, through what it calls',via,12),('newly calls',[c for c in nc if not re.match(r'builtins\.(len|str|isinstance|list|dict|tuple|set|int|enumerate|zip|range)(\.|$)',c)],12),('no longer calls',gc,8),('no longer',lost,8)):
                if v: text.append(f'  {t}: '+'; '.join(v[:m])+(f'; and {len(v)-m} more' if len(v)>m else ''))
        print('=====',k,'functions whose effects differ',n,'| written in and differing',len(out),'| words',sum(len(t.split()) for t in text)); print('\n'.join(t[:700] for t in text)); print('  elsewhere:',far.most_common(6))
