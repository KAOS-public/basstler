"""Turn the statements of every case into the lists the readers get and into the remarks of the program alone.

usage: list_statements.py STATEMENTS_FOLDER LISTS_FOLDER RUNS_FOLDER

`text` holds every statement left, in the order written, without saying which were checked. `list` holds those that stop holding, with what
the failed test said. The program alone "remarks" on the same ones, as a run of the arm `program`, so that they are graded like any other remark.
"""

import json
import pathlib
import re
import sys

statements, lists, runs = map(pathlib.Path, sys.argv[1:])
lists.mkdir(parents=True, exist_ok=True)
runs.mkdir(parents=True, exist_ok=True)


def error(said):
    """The lines of the failure that say what happened, without places."""
    lines = [line[1:].strip() for line in said.splitlines() if line.startswith("E ")]
    return re.sub(r"\S*test_one_statement\S*", "the test", "; ".join(lines or said.strip().splitlines()[-1:]))[:500]


for file in sorted(statements.glob("*.json")):
    read = json.loads(file.read_text())
    left = [s for s in read["statements"] if s.get("decision") != "withdrawn"]
    broken = [s for s in left if s["stops holding"]]
    if left:
        (lists / f"{read['case']}-text.md").write_text("\n".join(f"- {s['function']}. {s['situation']} Then: {s['outcome']}" for s in left))
    if broken:
        (lists / f"{read['case']}-list.md").write_text("\n".join(f"- {s['function']}. {s['situation']} Then: {s['outcome']} After the change the test said: {error(s['after']['said'])}" for s in broken))
    remarks = [{"where": s["function"], "situation": s["situation"], "before": s["outcome"], "after": f"This no longer holds: {error(s['after']['said'])}"} for s in broken]
    (runs / f"{read['case']}-program.json").write_text(json.dumps({"case": read["case"], "arm": "program", "result": {"structured_output": {"remarks": remarks}}}, indent=1))
