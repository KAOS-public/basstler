import json, re, glob, collections, sys
base='TRANSCRIPTS'
for f in sorted(glob.glob(base+'/*.jsonl')):
    if 'a97e58c287971d104' in f: continue
    first=None; tools=collections.Counter(); calls=[]; models=set(); t0=t1=None
    for line in open(f):
        d=json.loads(line)
        t=d.get('timestamp'); t0=t0 or t; t1=t or t1
        m=d.get('message') or {}
        if m.get('model'): models.add('x')
        c=m.get('content')
        if d.get('type')=='user' and first is None and isinstance(c,str): first=c
        if isinstance(c,list):
            for b in c:
                if isinstance(b,dict) and b.get('type')=='tool_use':
                    tools[b['name']]+=1; calls.append((t,b['name'],b['input']))
    name=f.split('agent-')[1][:8]
    meta=glob.glob(f.replace('.jsonl','.meta.json'))
    print(name, t0, t1, dict(tools), '|', (first or '')[:140].replace('\n',' '))
    if len(sys.argv)>1:
        outside=[]
        m=re.search(r'READERS/[a-z0-9-]+', first or '')
        own=m.group(0) if m else None
        if not own: continue
        for t,n,i in calls:
            s=json.dumps(i)
            cmd=i.get('command','') if n=='Bash' else i.get('file_path') or i.get('path') or ''
            paths=re.findall(r'(?<![\w.])(/(?:tmp|home|root|usr|etc|var|proc)[^\s"\';|)<>]*)',cmd)
            bad=[p for p in paths if not p.startswith(own)]
            rel=re.search(r'\.\./|\bgit\b|curl|wget|\bfind /', cmd) if n=='Bash' else None
            cdok = n=='Bash' and own in cmd
            if bad or rel: outside.append((n,cmd[:200]))
            if n not in('Read','Bash','Write','Edit','Glob','Grep','SubagentHandback'): outside.append((n,s[:200]))
        bash=[i['command'] for t,n,i in calls if n=='Bash']
        print('   own', own.split('/')[-1], 'flagged', len(outside), outside[:6], 'bash without own path', sum(own not in b for b in bash), 'of', len(bash))
