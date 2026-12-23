import json, re, glob, sys
from pathlib import Path
base='TRANSCRIPTS'
def texts(c):
    if isinstance(c,str): yield c
    elif isinstance(c,list):
        for b in c:
            if isinstance(b,dict):
                if b.get('type')=='text': yield b['text']
                if b.get('type')=='tool_result': yield from texts(b.get('content'))
for f in sorted(glob.glob(base+'/*.jsonl')):
    if 'a97e58c287971d104' in f: continue
    results=''; first=None; pre=[]; calls=[]
    for line in open(f):
        d=json.loads(line); m=d.get('message') or {}; c=m.get('content')
        if d.get('type')=='user':
            if first is None and isinstance(c,str): first=c
            if isinstance(c,list): results+='\n'.join(texts(c))+'\n'
            elif isinstance(c,str) and c!=first: pre.append(c)
        if isinstance(c,list):
            calls+= [b for b in c if isinstance(b,dict) and b.get('type')=='tool_use']
    own=re.search(r'READERS/([a-z0-9-]+)', first).group(1)
    root=Path('READERS')/own
    out=[]
    for diff in sorted(root.glob('*/diff.txt')):
        lines=[l for l in diff.read_text().split('\n') if re.match(r'F\d+[+-]\d+\tcode\t',l)]
        def seen(l):
            ident, kind, src = l.split('\t',2)
            if ident+'\t' in results: return True
            body=src[2:]
            return len(body.strip())>8 and body in results
        s=sum(map(seen,lines))
        out.append(f'{diff.parent.name.split("__")[-1]}:{s}/{len(lines)}')
    for edits in root.glob('edits.txt'):
        ls=[l for l in edits.read_text().split('\n') if l.startswith('=== E')]
        out.append(f"edit headers seen {sum(l in results for l in ls)}/{len(ls)}; diff lines {sum(l in results for l in edits.read_text().split(chr(10)) if l[:1] in '+-')}/{sum(1 for l in edits.read_text().split(chr(10)) if l[:1] in '+-')}")
    truncated=len(re.findall(r'Output too large|truncated',results))
    print(own, out, 'trunc', truncated, 'result chars', len(results))
