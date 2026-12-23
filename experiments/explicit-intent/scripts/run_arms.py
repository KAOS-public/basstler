"""Run goals through the arms that use an agent, each run in a fresh folder of its own.

usage: run_arms.py GOALS.json OUT_FOLDER WORK PARALLEL REPETITIONS ARMS [GOAL_KEY ...]
(ARMS such as abc; WORK holds snap/<project>; the model is read from ARM_MODEL)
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

goals, out, work, parallel, repetitions, arms, *only = sys.argv[1:]
goals = [g for g in json.load(open(goals)) if not only or g["key"] in only]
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


def one_run(goal, arm, repetition):
    name = f"{goal['key']}-{arm}-{repetition}"
    target = out / f"{name}.json"
    if target.exists():
        return name, "kept"
    folder = work / "runs" / out.name / name
    if folder.exists():
        shutil.rmtree(folder)
    shutil.copytree(work / "base" / goal["project"] / "source", folder)
    extra, tools = ["--restricted"], "Read,Grep,Glob,Write,Edit"
    log = work / "logs" / f"{out.name}-{name}.jsonl"
    allowed = tools
    if arm == "b":
        shutil.copytree(work / "base" / goal["project"] / "statements", folder / "STATEMENTS")
    if arm == "c":
        log.parent.mkdir(exist_ok=True)
        log.unlink(missing_ok=True)
        server = {"command": sys.executable, "args": [str(here / "statement_server.py"), str(here.parent / "statements" / f"{goal['project']}.json"), str(log)]}
        extra += ["--mcp-config", json.dumps({"mcpServers": {"statements": server}})]
        allowed += ",mcp__statements__which_functions"
    new_file = NEW_FILE[goal["project"]]
    prompt = (prompts / os.environ.get("ARM_PROMPT", "arm-common.md")).read_text().format(
        project=goal["project"], new_file=new_file, imports=goal["imports"], signature=goal["signature"], goal=goal["goal"],
        how_to_find=(prompts / f"arm-{arm}.md").read_text().strip())
    outcome = run(prompt, folder, os.environ["ARM_MODEL"], tools=tools, allowed=allowed, extra=extra, timeout=600)
    written = folder / new_file
    outcome["code"] = written.read_text() if written.exists() else ""
    outcome["asked"] = [json.loads(line) for line in log.read_text().splitlines()] if arm == "c" and log.exists() else []
    outcome |= {"goal": goal["key"], "arm": arm, "repetition": repetition}
    target.write_text(json.dumps(outcome, indent=1).replace(str(folder), "<folder>"))
    shutil.rmtree(folder)
    result = outcome["result"] or {}
    return name, result.get("subtype"), outcome["seconds"], result.get("total_cost_usd"), len(outcome["steps"])


for project in sorted({g["project"] for g in goals}):
    prepare_base(project)
jobs = [(g, a, r) for r in range(1, int(repetitions) + 1) for g in goals for a in arms]
random.Random(1).shuffle(jobs)
jobs.sort(key=lambda j: j[2])
with concurrent.futures.ThreadPoolExecutor(int(parallel)) as pool:
    for future in concurrent.futures.as_completed([pool.submit(one_run, *j) for j in jobs]):
        print(*(("FAILED", repr(future.exception())) if future.exception() else future.result()), flush=True)
