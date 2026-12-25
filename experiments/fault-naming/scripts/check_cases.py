"""Before any call of a model: can the box run every case's project on both sides, and does its environment hold another copy of the changed files?

usage: check_cases.py CASES.json WORK (WORK as for run_readers.py)
"""

import json
import pathlib
import shutil
import sys

here = pathlib.Path(__file__).parent.resolve()
sys.path.insert(0, str(here))
from run_readers import git, lay_out

IMPORTED = {"agents": "agents", "sqlalchemy": "sqlalchemy"}
cases, work = json.load(open(sys.argv[1])), pathlib.Path(sys.argv[2]).resolve()
for case in cases:
    project, folder, box = case["project"], work / "checking" / case["key"], work / "checking" / f"{case['key']}-box"
    lay_out(case, work, folder)
    box.mkdir(parents=True, exist_ok=True)
    sys.argv = ["", project, str(work / "trees" / project), str(folder / "old"), str(folder / "new"), str(work / "envs" / project), str(box)]
    sys.modules.pop("example_tool", None)
    import example_tool

    name = IMPORTED.get(project, project)
    said = example_tool.answer({"side": "both", "code": f"import {name}; print({name}.__file__)"}, 1)
    changed = [f for f in git(work / "clones" / project, "diff", "--name-only", f"{case['change']}^1", case["change"], encoding="utf-8").splitlines() if f.endswith(".py") and "test" not in f]
    copies = [str(p) for f in changed for p in (work / "envs" / project).rglob(pathlib.Path(f).name) if str(p).endswith("/".join(pathlib.Path(f).parts[-2:]))]
    good = said.count("exit code 0") == 2 and said.count(f"trees/{project}/") == 2
    print(case["key"], "runs on both sides" if good else said, "| other copies:", copies or "none", flush=True)
    shutil.rmtree(folder)
    shutil.rmtree(box)
