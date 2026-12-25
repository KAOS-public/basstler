"""Absolute paths and telling words in every tool call and tool answer."""
import collections, json, lzma, re, sys
from pathlib import Path
paths = collections.Counter(); words = collections.defaultdict(list)
W = re.compile(r"tests\.jsonl|one-sentence|many-changes|hidden test|hidden_tests|experiments/|REFERENCE_STEP|unclear-|kinds\.json")
P = re.compile(r"(?<![\w.\-/\\<])/(?:home|root|etc|var|opt|srv|usr|proc|mnt|checker|project[\w\-]*|tmp)(?:/[\w.\-]+)?")
n=0
for t in sorted(Path(sys.argv[1]).glob("round-*/*/talk.jsonl.xz")):
    for line in lzma.open(t, "rt"):
        e = json.loads(line); n+=1
        inp = e.get("input") or {}
        s = json.dumps(inp) if e["kind"]=="tool_use" else ""
        if e["kind"]=="tool_use":
            for m in P.findall(s): paths[m]+=1
        text = json.dumps(e)
        for m in set(W.findall(text)):
            words[m].append((t.parent.name, e["step"], e["kind"], text[max(0,text.find(m)-100):text.find(m)+120]))
print(n, "events")
for p,c in sorted(paths.items()):
    if not p.startswith(("/tmp/","/project/")) or c>50: print(p,c)
for m,v in words.items():
    print("==",m,len(v), collections.Counter(x[0].split('-')[1] for x in v))
    for x in v[:8]: print("  ",x)
