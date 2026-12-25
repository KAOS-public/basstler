"""Let a model read each change, once per arm, in a folder of its own holding the project before the change.

usage: run_readers.py CASES.json CLONES WORK OUT_FOLDER ARMS PARALLEL (model from READER_MODEL)

An arm whose prompt has a place for a list takes it from LISTS/<case>-<arm>.md. A case without one gets no run: its prompt would be the plain one.
"""

import concurrent.futures
import json
import os
import pathlib
import random
import shutil
import subprocess
import sys

here = pathlib.Path(__file__).parent.resolve()
sys.path.insert(0, str(here))
from headless_agent import answered, run

cases, clones, work, out, arms, parallel = sys.argv[1:]
cases, clones, work, out = json.load(open(cases)), pathlib.Path(clones), pathlib.Path(work).resolve(), pathlib.Path(out)
out.mkdir(parents=True, exist_ok=True)
text = {"type": "string"}
SCHEMA = {"type": "object", "required": ["remarks"], "properties": {"remarks": {"type": "array", "maxItems": 3, "items": {
    "type": "object", "required": ["where", "situation", "before", "after"], "properties": {"where": text, "situation": text, "before": text, "after": text}}}}}
MEMORY = {"type": "object", "required": ["remember", "fault", "evidence"], "properties": {"remember": {"type": "boolean"}, "fault": text, "evidence": text}}
prompts = here.parent / "prompts"


def one_run(case, arm):
    name = f"{case['key']}-{arm}"
    target = out / f"{name}.json"
    if target.exists():
        return name, "kept"
    extra = "" if arm == "memory" else (prompts / f"arm-{arm}.md").read_text().strip()
    if "{list}" in extra:
        listed = pathlib.Path(os.environ["LISTS"], f"{name}.md")
        if not listed.exists():
            target.with_suffix(".none").write_text("no list\n")
            return name, "no list"
        extra = extra.replace("{list}", listed.read_text().strip())
    repo, folder = clones / case["project"], work / "readers" / out.name / name
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    if arm == "memory":
        prompt = (prompts / "memory.md").read_text().format(project=case["project"], date=case["date"], message=case["message"])
        outcome = run(prompt, folder, os.environ["READER_MODEL"], tools="", schema=MEMORY, extra=["--restricted"]) | {"case": case["key"], "arm": arm}
        (target if answered(outcome) else target.with_suffix(".failed")).write_text(json.dumps(outcome, indent=1).replace(str(folder), "<folder>"))
        return name, (outcome["result"] or {}).get("structured_output"), (outcome["result"] or {}).get("total_cost_usd")
    archive = subprocess.run(["git", "-C", repo, "archive", f"{case['change']}^1"], capture_output=True, check=True).stdout
    subprocess.run(["tar", "x", "-C", folder], input=archive, check=True)
    for name_ in ("CLAUDE.md", "AGENTS.md", ".claude", ".agents"):
        for path in [*folder.rglob(name_)]:
            shutil.rmtree(path) if path.is_dir() and not path.is_symlink() else path.unlink(missing_ok=True)
    diff = subprocess.run(["git", "-C", repo, "diff", f"{case['change']}^1", case["change"]], capture_output=True, encoding="utf-8", errors="replace").stdout
    prompt = (prompts / "reader.md").read_text().format(project=case["project"], message=case["message"], diff=diff, extra=f"{extra}\n\n" if extra else "")
    outcome = run(prompt, folder, os.environ["READER_MODEL"], schema=SCHEMA, extra=["--restricted"], timeout=900)
    outcome |= {"case": case["key"], "arm": arm}
    kept = target if answered(outcome) else target.with_suffix(".failed")
    kept.write_text(json.dumps(outcome, indent=1).replace(str(folder), "<folder>"))
    shutil.rmtree(folder)
    result = outcome["result"] or {}
    return name, result.get("subtype"), outcome["seconds"], result.get("total_cost_usd"), len((result.get("structured_output") or {}).get("remarks", []))


jobs = [(c, a) for c in cases for a in arms.split(",")]
random.Random(1).shuffle(jobs)
with concurrent.futures.ThreadPoolExecutor(int(parallel)) as pool:
    for future in concurrent.futures.as_completed([pool.submit(one_run, *j) for j in jobs]):
        print(*(("FAILED", repr(future.exception())) if future.exception() else future.result()), flush=True)
