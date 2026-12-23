"""List every step of a run that named a path outside its own folder and was not refused (its own long tool results do not count). usage: check_isolation.py RUNS_FOLDER ..."""

import json
import pathlib
import sys

outside = failed = total = 0
for folder in sys.argv[1:]:
    for file in sorted(pathlib.Path(folder).glob("*.json")):
        run = json.loads(file.read_text())
        total += 1
        if not run["result"] or run["result"]["is_error"] or not run["code"]:
            failed += 1
            print("NOT FINISHED", file.name, (run["result"] or {}).get("subtype"))
        for step in run["steps"]:
            paths = [str(step["input"].get(k, "")) for k in ("file_path", "path")] + ([str(step["input"].get("pattern", ""))] if step["tool"] == "Glob" else [])
            refused = any(d["tool_name"] == step["tool"] and d["tool_input"] == step["input"] for d in run["result"]["permission_denials"])
            for path in paths:
                if refused or "<own results>" in path:
                    continue
                if ".." in path.split("/") or (path.startswith("/") and "<folder>" not in path):
                    outside += 1
                    print("OUTSIDE", file.name, step["tool"], path[:160])
print("runs", total, "not finished", failed, "steps outside", outside)
