"""Run tasks through the arms that use an agent, each run in a fresh folder of its own.

usage: run_arms.py GOALS.json OUT_FOLDER WORK PARALLEL REPETITIONS ARMS BUNDLE_SIZE
(ARMS such as abc; WORK holds snap/<project>; the model is read from ARM_MODEL; with BUNDLE_SIZE 1 every goal is a
task of its own, else the goals of a project are shuffled once and cut into tasks of that many)
"""

import concurrent.futures
import json
import os
import pathlib
import random
import shutil
import sys

here = pathlib.Path(__file__).parent.resolve()
sys.path.insert(0, str(here))
from headless_agent import run
from statement_answers import StatementProgram, describe

goals, out, work, parallel, repetitions, arms, size = sys.argv[1:]
goals, size = json.load(open(goals)), int(size)
out, work = pathlib.Path(out).resolve(), pathlib.Path(work).resolve()
out.mkdir(parents=True, exist_ok=True)
prompts = here.parent / "prompts"
NEW_FILE = {"pypdf": "pypdf/_new_function.py", "basstler": "packages/plan/src/basstler/plan/new_function.py"}


def prepare_base(project):
    """The snapshot without its history and without instructions for agents, with the statements as text beside it."""
    base = work / "base" / project
    if base.exists():
        shutil.rmtree(base)
    shutil.copytree(work / "snap" / project, base / "source", ignore=shutil.ignore_patterns(
        ".git", "CLAUDE.md", "AGENTS.md", "__pycache__", "*.pdf", "resources", "sample-files", "*.egg-info", ".hypothesis"))
    program = StatementProgram(here.parent / "statements" / f"{project}.json")
    files = {}
    for one in program.statements:
        files.setdefault(one.place.split("::")[0], []).append(describe(one, checked=False))
    for file, texts in files.items():
        target = base / "statements" / f"{file}.txt"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("\n\n".join(texts) + "\n")


def one_run(task, arm, repetition):
    name, project = f"{task['key']}-{arm}-{repetition}", task["project"]
    target = out / f"{name}.json"
    if target.exists():
        return name, "kept"
    folder = work / "runs" / out.name / name
    if folder.exists():
        shutil.rmtree(folder)
    shutil.copytree(work / "base" / project / "source", folder)
    extra, tools = ["--restricted"], "Read,Grep,Glob,Write,Edit"
    log = work / "logs" / f"{out.name}-{name}.jsonl"
    allowed = tools
    if arm == "b":
        shutil.copytree(work / "base" / project / "statements", folder / "STATEMENTS")
    if arm == "c":
        log.parent.mkdir(exist_ok=True)
        log.unlink(missing_ok=True)
        server = {"command": sys.executable, "args": [str(here / "statement_server.py"), str(here.parent / "statements" / f"{project}.json"), str(log)]}
        extra += ["--mcp-config", json.dumps({"mcpServers": {"statements": server}})]
        allowed += ",mcp__statements__which_functions"
    new_file = NEW_FILE[project]
    how_to_find = (prompts / f"arm-{arm}.md").read_text().strip()
    if size == 1:
        goal = task["goals"][0]
        prompt = (prompts / "arm-single.md").read_text().format(
            project=project, new_file=new_file, imports=goal["imports"], signature=goal["signature"], goal=goal["goal"], how_to_find=how_to_find)
    else:
        tasks = "\n\n".join(f"## Function {n}\n\n```python\n{g['imports']}\n{g['signature']}\n```\n\nGOAL: {g['goal']}" for n, g in enumerate(task["goals"], 1))
        prompt = (prompts / "arm-bundle.md").read_text().format(
            project=project, new_file=new_file, count=len(task["goals"]), tasks=tasks, how_to_find=how_to_find)
    outcome = run(prompt, folder, os.environ["ARM_MODEL"], tools=tools, allowed=allowed, extra=extra, timeout=900)
    written = folder / new_file
    outcome["code"] = written.read_text() if written.exists() else ""
    outcome["asked"] = [json.loads(line) for line in log.read_text().splitlines()] if arm == "c" and log.exists() else []
    outcome |= {"task": task["key"], "goals": [g["key"] for g in task["goals"]], "arm": arm, "repetition": repetition}
    target.write_text(json.dumps(outcome, indent=1).replace(str(folder), "<folder>"))
    shutil.rmtree(folder)
    result = outcome["result"] or {}
    return name, result.get("subtype"), outcome["seconds"], result.get("total_cost_usd"), len(outcome["steps"])


tasks = []
for project in sorted({g["project"] for g in goals}):
    prepare_base(project)
    own = [g for g in goals if g["project"] == project]
    if size > 1:
        random.Random(f"bundles{project}").shuffle(own)
    tasks += [{"key": own[n]["key"] if size == 1 else f"{project}-bundle{n // size}", "project": project, "goals": own[n : n + size]} for n in range(0, len(own), size)]
jobs = [(t, a, r) for r in range(1, int(repetitions) + 1) for t in tasks for a in arms]
random.Random(1).shuffle(jobs)
jobs.sort(key=lambda j: j[2])
with concurrent.futures.ThreadPoolExecutor(int(parallel)) as pool:
    for future in concurrent.futures.as_completed([pool.submit(one_run, *j) for j in jobs]):
        print(*(("FAILED", repr(future.exception())) if future.exception() else future.result()), flush=True)
