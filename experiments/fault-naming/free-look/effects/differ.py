"""What each function newly does after a change. usage: differ.py KEY... [--show] (FACTS: the folder of read_side.py's files, with the repositories, branches base and head, in FACTS/sources)"""
import json, os, sys, collections, pathlib, re, subprocess
F=pathlib.Path(os.environ['FACTS'])
def load(k,n): p=F/f'{k}-{n}.json'; return json.load(open(p if p.exists() and (F/f'{k}-base.json').exists() and (F/f'{k}-head.json').exists() else F/f'near-{k}-{n}.json' if (F/f'near-{k}-head.json').exists() and (F/f'near-{k}-base.json').exists() else F/f'own-{k}-{n}.json'))
def changed_files(k):
    return set(subprocess.run(['git','-C',F/'sources'/k,'diff','--name-only','base','head'],capture_output=True,text=True).stdout.split())
def changed_lines(k):
    out={}
    f=None
    for l in subprocess.run(['git','-C',F/'sources'/k,'diff','-U0','base','head'],capture_output=True,text=True).stdout.splitlines():
        if l.startswith('+++ '): f=l[6:]; out.setdefault(f,set())
        m=re.match(r'@@ -\S+ \+(\d+)(?:,(\d+))? @@',l)
        if m: s=int(m[1]);n=int(m[2] or 1); out[f]|=set(range(s,s+max(n,1)))
    return out
def diff(k):
    b,h=load(k,'base'),load(k,'head'); res=[]
    key=lambda f:{(x[0],x[1]) for x in f['facts']}
    for name,f in h['functions'].items():
        o=b['functions'].get(name)
        if o is None:
            res.append((name,'new',f,sorted(key(f)),[],f['calls'],[],[])); continue
        nf=key(f)-key(o); gone=key(o)-key(f)
        nc=set(f['calls'])-set(o['calls']); gc=set(o['calls'])-set(f['calls'])
        no={(x[0],x[1]) for x in f['open']}-{(x[0],x[1]) for x in o['open']}
        if nf or gone or nc or gc or no: res.append((name,'both',f,sorted(nf),sorted(gone),sorted(nc),sorted(gc),sorted(no)))
    removed=[n for n in b['functions'] if n not in h['functions']]
    return b,h,res,removed
if __name__=='__main__':
    for k in [a for a in sys.argv[1:] if a[0]!='-']:
        b,h,res,removed=diff(k); files=changed_files(k)
        near=[r for r in res if r[0].split('|')[0] in files]
        print('=====',k,'sec',round(b['seconds']),round(h['seconds']),'mb',h['memory_mb'],'lines',h['lines'],'funcs',len(h['functions']),'unreadable',h['unreadable'][:3],'changed in effects',len(res),'in changed files',len(near),'removed',len(removed))
        if '--roots' in sys.argv: print(h['roots'][:400])
        if '--show' in sys.argv:
            for name,kind,f,nf,gone,nc,gc,no in near:
                own={(x[0],x[1]):x for x in f['facts']}
                print(' ##',kind,name.split('|')[1])
                for x in nf[:40]:
                    y=own[x]; print('    +',x[0],x[1],f'({y[2]})',('via '+y[3].split('.')[-1]) if y[3] else 'here:'+y[4][:80])
                if len(nf)>40: print('    + ...',len(nf)-40,'more')
                if gone: print('    -',[' '.join(x) for x in gone][:12])
                if nc: print('    calls',nc[:15])
                if gc: print('    no longer calls',gc[:12])
                if no and kind=='both': print('    open',no[:8])
