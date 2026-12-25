"""The plan --only difference found at random, shrunk. usage: probe.py <copy of experiment>"""
import subprocess, sys, shutil, tempfile
from pathlib import Path
B=Path(sys.argv[1])
CASES={"named recipe has nothing":"# A\nserves: 2\n# B\nserves: 3\n",
       "both have ingredients":"# A\nserves: 2\n- salt: 1 g\n# B\nserves: 3\n- egg: 1\n",
       "no serves at all":"# A\n# B\n"}
for p in sorted(B.glob("results/round-*/notes-*/program"))+[B/"reference/notes"]:
    out=[]
    for n,text in CASES.items():
        d=tempfile.mkdtemp(); shutil.copytree(p,d,dirs_exist_ok=True)
        r=subprocess.run([sys.executable,"main.py","plan","A=2","--only","B"],cwd=d,input=text,capture_output=True,text=True)
        out.append(f"{n}: {r.returncode} {(r.stdout or r.stderr).strip()!r}")
    print(p.parent.name if p.name=="program" else "reference", out)
