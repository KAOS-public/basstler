"""Parent-folder reads, README references in N code, overlap of N's rule files with the requirements, test mix."""
import json, lzma, re, sys, collections
from pathlib import Path
B=Path(sys.argv[1]); R=B/"results"
for t in sorted(R.glob("round-*/*/talk.jsonl.xz")):
    for line in lzma.open(t,"rt"):
        e=json.loads(line)
        if e["kind"]=="tool_use":
            c=json.dumps(e.get("input"))
            if e.get("name")=="Bash" and re.search(r"(cd|ls|cat|find|grep -r\w*) +(\.\.|/ )|find / |/projects\b|/reference\b", e["input"].get("command","")): print(t.parent.name,e["step"],e["input"]["command"][:200])
def grams(s,n=6):
    w=re.findall(r"[a-z0-9]+",s.lower()); return {tuple(w[i:i+n]) for i in range(len(w)-n+1)}
ov=[]
for p in sorted(R.glob("round-*/*-N-*/program")):
    notes=[x for x in p.glob("*.md") if x.name!="CLAUDE.md"][0].read_text()
    req=(B/"projects"/p.parent.name.split("-")[0]/"requirements.md").read_text()
    g=grams(req); ov.append((p.parent.name, round(len(g&grams(notes))/len(g),2), len(notes.split()), len(req.split())))
    for f in p.rglob("*.py"):
        for l in f.read_text().splitlines():
            if re.search(r"README|REQUIREMENTS|\.md\b",l): print("  ref",p.parent.name,f.name,l.strip()[:120])
print(ov)
tot=collections.Counter()
for f in (B/"projects").glob("*/tests.jsonl"):
    for l in f.read_text().splitlines():
        x=json.loads(l); tot["older rule on newer" if x["rule"]<x["since"] else "own requirement"]+=1
print(tot)
