import sys
from lib import *
pid=sys.argv[1]; p=PRS[pid]
out=git(pid,"diff","--find-renames",p.base_commit,p.landed_commit,"--",*(sys.argv[2:] or ["*.py","*.pyi"]))
print(out)
