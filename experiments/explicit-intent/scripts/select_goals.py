"""Choose pilot and counted goals from the drafts, by a fixed random order.

usage: select_goals.py GOALS_FOLDER PROJECT=PILOT:COUNTED:PILOT_NEW:COUNTED_NEW ...
"""

import json
import pathlib
import random
import sys

folder = pathlib.Path(sys.argv[1])
chosen = {"pilot": [], "counted": []}
for argument in sys.argv[2:]:
    project, numbers = argument.split("=")
    pilot, counted, pilot_new, counted_new = map(int, numbers.split(":"))
    ready = []
    for number, draft in enumerate(json.loads((folder / f"drafts-{project}.json").read_text())):
        said = draft["outcome"]["result"]["structured_output"]
        if said["usable"] and (draft["new"] or said["reused"]):
            ready.append({"key": f"{project}-{number}", "project": project, "new": draft["new"], "from": draft["from"], **{k: said[k] for k in ("goal", "signature", "imports", "reused", "solution")}})
    random.Random(f"goals{project}").shuffle(ready)
    for new, first, second in ((False, pilot, counted), (True, pilot_new, counted_new)):
        kind = [g for g in ready if g["new"] == new]
        chosen["pilot"] += kind[:first]
        chosen["counted"] += kind[first : first + second]
for name, goals in chosen.items():
    (folder / f"{name}.json").write_text(json.dumps(goals, indent=1))
    print(name, len(goals), "reuse", sum(not g["new"] for g in goals), "new", sum(g["new"] for g in goals), [g["key"] for g in goals])
