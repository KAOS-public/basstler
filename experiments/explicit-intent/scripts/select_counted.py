"""Join the drafts into the counted goals: whole functions, functions a real author missed, and goals nothing achieves.

usage: select_counted.py GOALS_FOLDER PILOT_WHOLE.json
"""

import json
import pathlib
import sys

folder, pilot = pathlib.Path(sys.argv[1]), {g["key"] for g in json.load(open(sys.argv[2]))}
FIELDS = ("goal", "signature", "imports", "reused", "solution")
goals = []
for project in ("basstler", "pypdf"):
    for number, draft in enumerate(json.loads((folder / f"drafts-whole-{project}.json").read_text())):
        said, key = (draft["outcome"]["result"] or {}).get("structured_output"), f"{project}-w{number}"
        if said and said["usable"] and said["reused"] and key not in pilot:
            goals.append({"key": key, "kind": "whole", "project": project, "new": False, "from": draft["from"], **{k: said[k] for k in FIELDS}})
for draft in json.loads((folder / "drafts-missed.json").read_text()):
    said = draft["outcome"]["result"]["structured_output"]
    if said["usable"]:
        goals.append({"key": draft["claim"].replace("-", "-m", 1), "kind": "missed", "project": draft["project"], "new": False, "from": draft["from"], **{k: said[k] for k in FIELDS}})
goals += [{"kind": "new", **g} for g in json.loads((folder / "counted-easy.json").read_text()) if g["new"] and g["key"] != "pypdf-36"]
(folder / "counted.json").write_text(json.dumps(goals, indent=1))
print(len(goals), [(g["key"], g["reused"] and [r.split("::")[1] for r in g["reused"]]) for g in goals])
