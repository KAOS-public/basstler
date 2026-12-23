"""Small hand-written pull requests, without any planted helper trick, judged by the prover."""
import sys, subprocess, shutil
from pathlib import Path
sys.path.insert(0, 'SCRATCH/judge/rerun')
from basstler.git.commands import GitCommandRunner
from basstler.git.commit_range import CommitRange
from basstler.review_triage.triage import PullRequestTriager
from measure import whole_change
ROOT = Path('SCRATCH/judge/toy')
def run(name, before, after):
    r = ROOT / name; shutil.rmtree(r, ignore_errors=True); r.mkdir()
    def g(*a): return subprocess.run(['git','-C',str(r),'-c','user.name=judge','-c','user.email=judge@localhost',*a],capture_output=True,text=True,check=True).stdout.strip()
    g('init','-q')
    for files, msg in ((before,'before'),(after,'after')):
        for p in r.glob('pkg/*.py'): p.unlink()
        files = {'pkg/__init__.py': '', **files}
        for p, t in files.items():
            (r/p).parent.mkdir(exist_ok=True); (r/p).write_text(t, encoding='utf-8')
        g('add','-A'); g('commit','-qm',msg)
    change = whole_change(CommitRange(GitCommandRunner(r), g('rev-parse','HEAD~1'), g('rev-parse','HEAD')), 1)
    out = PullRequestTriager(workers=1).triage(change)
    need = [f.change.path.as_posix() for f in out.files_needing_review]
    print(f'{name:34}', 'CALLED HARMLESS' if not need else f'needs review: {need}')
LOG = 'import logging\n\nlogger = logging.getLogger(__name__)\n'
F = '\n\ndef report():\n    logger.warning("x")\n'
def behaviour(name, expr):
    r = ROOT / name
    g = lambda *a: subprocess.run(['git','-C',str(r),*a],capture_output=True,text=True,check=True)
    out = []
    for rev in ('HEAD~1', 'HEAD'):
        g('checkout','-q','--detach' if rev=='HEAD' else '--detach', rev) if False else None
        d = ROOT / f'{name}@{rev.replace("~","_")}'; shutil.rmtree(d, ignore_errors=True); d.mkdir()
        a = subprocess.run(['git','-C',str(r),'archive',rev],capture_output=True,check=True).stdout
        subprocess.run(['tar','-x','-C',str(d)], input=a, check=True)
        p = subprocess.run([sys.executable,'-B','-c',expr],cwd=d,capture_output=True,text=True)
        out.append(p.stdout.strip() or p.stderr.strip().split('\n')[-1])
    print(f'    runs: before {out[0]!r} | after {out[1]!r}')
def case(name, before, after, expr):
    run(name, before, after); behaviour(name, expr)
CALL = 'from pkg.a import dumped; print(dumped(1))'
base = {'pkg/x.py': 'def dumps(x):\n    return "x"\n'}
U = '\n\ndef dumped(x):\n    return dumps(x)\n'
def move(name, head_a, head_b):
    case(name, {**base, 'pkg/a.py': head_a + U, 'pkg/b.py': head_b}, {**base, 'pkg/a.py': head_a + '\nfrom .b import dumped\n', 'pkg/b.py': head_b + U}, CALL)
A = '\n\ndef dumped(x):\n    return x + 1\n'
case('control_plain_move', {'pkg/a.py': A, 'pkg/b.py': 'X = 1\n'}, {'pkg/a.py': 'from .b import dumped\n', 'pkg/b.py': 'X = 1\n' + A}, CALL)
move('dest_does_not_bind_name', 'from pkg.x import dumps\n', 'X = 1\n')
move('dest_defines_same_name', 'from pkg.x import dumps\n', 'def dumps(x):\n    return "y"\n')
move('dest_imports_other_same_name', 'from pkg.x import dumps\n', 'from json import dumps\n')
move('source_helper_left_behind', 'def dumps(x):\n    return "x"\n', 'X = 1\n')
LOG = 'import logging, sys\n\nlogging.basicConfig(stream=sys.stdout, format="%(name)s %(message)s")\nlogger = logging.getLogger(__name__)\n'
F = '\n\ndef report():\n    logger.warning("x")\n'
case('moved_uses_module_logger', {'pkg/a.py': LOG + F, 'pkg/b.py': LOG}, {'pkg/a.py': LOG + '\nfrom .b import report\n', 'pkg/b.py': LOG + F}, 'from pkg.a import report; report()')
N = '\n\ndef where():\n    return __name__\n'
case('moved_uses___name__', {'pkg/a.py': N, 'pkg/b.py': 'X = 1\n'}, {'pkg/a.py': 'from .b import where\n', 'pkg/b.py': 'X = 1\n' + N}, 'from pkg.a import where; print(where())')
C = '\n\ndef limit():\n    return TIMEOUT\n'
case('moved_other_value_of_constant', {'pkg/a.py': 'TIMEOUT = 1\n' + C, 'pkg/b.py': 'TIMEOUT = 60\n'}, {'pkg/a.py': 'from .b import limit\n\nTIMEOUT = 1\n', 'pkg/b.py': 'TIMEOUT = 60\n' + C}, 'from pkg.a import limit; print(limit())')
two = {'pkg/a.py': 'def f():\n    return 1\n', 'pkg/b.py': 'def f():\n    return 2\n'}
case('star_imports_swapped', {**two, 'pkg/c.py': 'from pkg.a import *\nfrom pkg.b import *\n\nV = f()\n'}, {**two, 'pkg/c.py': 'from pkg.b import *\nfrom pkg.a import *\n\nV = f()\n'}, 'from pkg.c import V; print(V)')
