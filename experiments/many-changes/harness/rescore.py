"""Run the hidden scenarios again on every saved step of a run. usage: rescore.py <run folder> <project> [first step]"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import run_chain

if __name__ == "__main__":
    run, project, first = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 1
    commits = run_chain.shell("git", "log", "--format=%H %s", cwd=run / "program").stdout.splitlines()
    for commit, step in sorted(((c.split()[0], int(c.split()[-1])) for c in commits if " step " in c), key=lambda pair: pair[1]):
        path = run / "record" / f"step-{step:02d}.json"
        if step < first or not path.exists():
            continue
        folder = Path(tempfile.mkdtemp())
        subprocess.run(f"git archive {commit} | tar -x -C {folder}", shell=True, check=True, cwd=run / "program")
        record = json.loads(path.read_text())
        before = {k: record.get(k) for k in ("new_passed", "carried_passed", "old_passed")}
        record |= run_chain.measure(folder, project, step, run / "record")
        path.write_text(json.dumps(record, indent=1))
        shutil.rmtree(folder)
        after = {k: record[k] for k in before}
        print(run.name, step, "same" if after == before else f"{before} -> {after}")
