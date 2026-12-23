"""Grade the runs of each goal together, without telling the judge which arm wrote what.

usage: grade.py GOALS.json RUNS_FOLDER[,RUNS_FOLDER] GRADES_FOLDER WORK PARALLEL [PASS] [GOALS_OF_THE_PASS] (model from REVIEW_MODEL)
The letters are shuffled per goal and pass, and equal texts are shown once. The key is saved with the answer.
"""

import concurrent.futures
import json
import os
import pathlib
import random
import re
import sys

here = pathlib.Path(__file__).parent.resolve()
sys.path.insert(0, str(here))
from headless_agent import run
from snapshot_source import source_in_snapshot
from written_function import written_function

goals, runs, grades, work, parallel, *rest = sys.argv[1:]
goals, runs, grades, work = json.load(open(goals)), runs.split(","), pathlib.Path(grades), pathlib.Path(work)
pass_name = rest[0] if rest else "first"
if len(rest) > 1:
    goals = random.Random("second pass").sample(goals, int(rest[1]))
written = {}
for folder in runs:
    for file in sorted(pathlib.Path(folder).glob("*.json")):
        read = json.loads(file.read_text())
        for key in read["goals"]:
            written.setdefault(key, []).append((f"{pathlib.Path(folder).name}/{file.stem}", read["code"]))
grades.mkdir(parents=True, exist_ok=True)
text = {"type": "string"}
SCHEMA = {"type": "object", "required": ["versions"], "properties": {"versions": {"type": "array", "items": {
    "type": "object", "required": ["letter", "reuse", "wrong_reuse", "duplicated", "correct", "reason"], "properties": {
        "letter": text, "reuse": {"enum": ["right", "part", "none", "nothing to reuse"]}, "wrong_reuse": {"type": "array", "items": text},
        "duplicated": {"type": "array", "items": {"type": "object", "required": ["existing", "lines"], "properties": {"existing": text, "lines": {"type": "integer"}}}},
        "correct": {"type": "boolean"}, "reason": text}}}}}


def grade(goal):
    target = grades / f"{goal['key']}-{pass_name}.json"
    if target.exists():
        return goal["key"], "kept"
    texts, name = {}, re.search(r"def (\w+)", goal["signature"])[1]
    for run_name, file_text in written[goal["key"]]:
        texts.setdefault(written_function(file_text, name), []).append(run_name)
    not_written = texts.pop("", [])
    shuffled = list(texts)
    random.Random(f"{goal['key']}{pass_name}").shuffle(shuffled)
    letters = {chr(65 + n): code for n, code in enumerate(shuffled)}
    if goal["new"]:
        known = "As far as is known, the project has no function that does this job. Search for one before you judge."
    else:
        sources = "\n\n".join(f"{place}\n```python\n{source_in_snapshot(work, goal['project'], place)[:3500]}\n```" for place in goal["reused"])
        known = f"EXISTING FUNCTIONS KNOWN TO DO THE JOB, OR PART OF IT\n{sources}\n\nA REFERENCE THAT USES THEM\n```python\n{goal['solution']}\n```"
    versions = "\n\n".join(f"### {letter}\n```python\n{code}\n```" for letter, code in letters.items())
    prompt = (here.parent / "prompts" / "grade.md").read_text().format(
        imports=goal["imports"], signature=goal["signature"], goal=goal["goal"], known=known, versions=versions)
    outcome = run(prompt, work / "base" / goal["project"] / "source", os.environ["REVIEW_MODEL"], schema=SCHEMA, extra=["--restricted"])
    given = {v["letter"].strip("# "): v for v in outcome["result"]["structured_output"]["versions"]}
    outcome["not written"] = not_written
    outcome["key"] = {letter: texts[code] for letter, code in letters.items()}
    outcome["missing"] = sorted(set(letters) - set(given))
    target.write_text(json.dumps(outcome, indent=1).replace(str(work), "<work>"))
    return goal["key"], len(letters), "missing", outcome["missing"], outcome["result"]["total_cost_usd"]


with concurrent.futures.ThreadPoolExecutor(int(parallel)) as pool:
    for future in concurrent.futures.as_completed([pool.submit(grade, g) for g in goals]):
        print(*(("FAILED", repr(future.exception())) if future.exception() else future.result()), flush=True)
