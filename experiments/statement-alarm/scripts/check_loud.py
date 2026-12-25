"""Say for each faulty case whether a test the project already had at the change was failing: a loud fault, not a silent one.

usage: check_loud.py SELECTED.json CLONES WORK
"""

import json
import pathlib
import runpy
import sys

cases, clones, work = sys.argv[1:]
for case in json.load(open(cases)):
    if case["kind"] != "faulty":
        continue
    sys.argv = ["find_regressions.py", clones, work, "/nonexistent", "9999", case["project"]]
    tools = runpy.run_path(str(pathlib.Path(__file__).with_name("find_regressions.py")), run_name="tools")
    names = [n for f in case["faults"] for n in f["tests"]]
    files = sorted({n.split("::")[0] for n in names}) if case["project"] != "django" else sorted({f"tests/{n.split('::')[1].split('.')[0]}/tests.py" for n in names})
    own = tools["results"](case["change"], case["change"], files[:0], names if case["project"] == "django" else files)
    print(case["key"], "LOUD" if any(own.get(n, {}).get("outcome") == "failed" for n in names) else "silent", sum(n in own for n in names), "of", len(names), "tests existed;", len(own), "ran", flush=True)
