import sys, re
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).parent/"exp/harness"))
from caught import lines, cases
for run in sorted((Path(__file__).parent/"exp/results/counted").glob("*-C-?")):
    ch=set(); same=set()
    for step,line in lines(run):
        for name,case,err in re.findall(r"statement '([^']+)', case (\w+): (.{0,300})",line):
            old,new=cases(run,step-1),cases(run,step)
            if (name,case) in old: (same if old[name,case]==new.get((name,case)) else ch).add((step,name,case))
    print(run.name,"old cases that failed: kept",len(same),"rewritten or removed",len(ch),"in steps",sorted({s for s,_,_ in ch}))
