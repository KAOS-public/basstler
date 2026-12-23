import sys, json, time
from pathlib import Path
sys.path.insert(0, 'SCRATCH/judge/rerun')
from basstler.git.commands import GitCommandRunner
from sample import DrawnPullRequest, python_changed_lines
from measure import measure
import draw
clones = Path('SCRATCH/repos')
rec = json.load(open('SCRATCH/judge/rerun/data/draw.json'))
for r in rec:
    big = [int(n) for n, why in r['excluded'].items() if why == 'changes too many Python lines']
    if not big: continue
    git = GitCommandRunner(clones / r['project'].replace('/', '__'))
    cands = dict(draw.ProjectDraw(draw.Quota(r['project'], 10), git).candidates())
    for n in big:
        commit = cands[n]
        d = DrawnPullRequest(r['project'], n, git.commit_at(f'{commit}^1'), commit, is_read_twice=False)
        t = time.time()
        try:
            size = python_changed_lines(d.commits(clones).file_changes())
            print('start', d.identifier, size, flush=True)
            measure(d, clones)
            print('done', d.identifier, round(time.time() - t), flush=True)
        except Exception as e:
            print('FAIL', d.identifier, type(e).__name__, str(e)[:300], flush=True)
