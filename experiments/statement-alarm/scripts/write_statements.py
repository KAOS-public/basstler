"""Have statements written about the functions a change touches, from the code before it, and check them by running code on both sides.

usage: write_statements.py CASES.json CLONES WORK OUT_FOLDER PARALLEL (model from READER_MODEL)

The writer is told which functions to describe, not that a change exists. Per case: at most 5 functions, most changed lines first, at
most 5 statements each. A check that fails on the old code goes back to the writer once. A statement counts as checked if its check passes
twice on the old code; it stops holding if that check then fails twice on the new code.
"""

import ast
import collections
import concurrent.futures
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import threading

here = pathlib.Path(__file__).parent.resolve()
sys.path.insert(0, str(here))
from headless_agent import answered, run

FUNCTIONS, STATEMENTS = 5, 5
NOT_CODE = re.compile(r"(^|/)(tests?|testing|docs?|examples?|benchmarks?|scripts|tools|ci)(/|$)|(^|/)(test_|conftest|setup\.py|noxfile)|_test\.py$|_version")
text = {"type": "string"}
FIELDS = {"function": text, "situation": text, "outcome": text, "check": text, "why_no_check": text}
WRITE = {"type": "object", "required": ["statements"], "properties": {"statements": {"type": "array", "items": {"type": "object", "required": [*FIELDS], "properties": FIELDS}}}}
MEND = {"type": "object", "required": ["answers"], "properties": {"answers": {"type": "array", "items": {
    "type": "object", "required": ["number", "decision", "situation", "outcome", "check"],
    "properties": {"number": {"type": "integer"}, "decision": {"enum": ["corrected", "check mended", "withdrawn", "no check"]}, "situation": text, "outcome": text, "check": text}}}}}


def git(folder, *arguments):
    return subprocess.run(["git", "-C", folder, *arguments], capture_output=True, encoding="utf-8", errors="replace").stdout


def touched(repo, change):
    """The functions of the old code the change writes in, most changed lines first; classes or modules only where it writes in no function."""
    counts = {"function": collections.Counter(), "class": collections.Counter(), "module": collections.Counter()}
    for path in git(repo, "diff", "--name-only", "--diff-filter=MD", "--no-renames", f"{change}^1", change).splitlines():
        if not path.endswith(".py") or NOT_CODE.search(path):
            continue
        tree, places = ast.parse(git(repo, "show", f"{change}^1:{path}")), []

        def walk(node, owners):
            for child in ast.iter_child_nodes(node):
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    name = [*owners, child.name]
                    first = min([child.lineno, *(d.lineno for d in child.decorator_list)])
                    kind = "class" if isinstance(child, ast.ClassDef) else "function"
                    places.append((kind, first, child.end_lineno, ".".join(name)))
                    if kind == "class":
                        walk(child, name)
                else:
                    walk(child, owners)

        walk(tree, [])
        for start, old, new in re.findall(r"^@@ -(\d+)(?:,(\d+))? \+\d+(?:,(\d+))? @@", git(repo, "diff", "--unified=0", "--no-renames", f"{change}^1", change, "--", path), re.M):
            start, old, new = int(start), int(old or 1), int(new or 1)
            lines = range(start, start + old) if old else (start,)
            for kind in ("function", "class"):
                for _, first, last, name in {p for p in places if p[0] == kind for n in lines if p[1] <= n <= p[2] and (old or n < p[2])}:
                    counts[kind][f"`{name}` in `{path}`"] += max(old, new)
            counts["module"][f"module `{path}`"] += max(old, new)
    chosen = next((c for c in counts.values() if c), collections.Counter())
    return [name for name, _ in sorted(chosen.items(), key=lambda item: (-item[1], item[0]))]


locks = collections.defaultdict(threading.Lock)


def passes(project, commit, checks):
    """For every check, how two runs on the code of a commit ended and what the failure said."""
    tree, python = work / "trees" / project, work / "envs" / project / "bin" / "python"
    home = work / "home" / project
    home.mkdir(parents=True, exist_ok=True)
    kept = {k: v for k, v in os.environ.items() if k in ("PATH", "LANG", "TMPDIR")}
    environment = kept | {"HOME": str(home), "PYTHONPATH": f"{tree}/src:{tree}", "PYTHONDONTWRITEBYTECODE": "1"}
    outcome = {}
    with locks[project]:
        git(tree, "checkout", "-q", "-f", "--detach", commit)
        git(tree, "clean", "-qfd", "-e", "*.egg-info", "-e", "*.so")
        assert git(tree, "rev-parse", "HEAD") == git(tree, "rev-parse", commit), f"{project} is not at {commit}"
        file = tree / "test_one_statement.py"
        for number, code in checks.items():
            file.write_text(code)
            ends = []
            for _ in range(2):
                try:
                    done = subprocess.run([python, "-m", "pytest", "-q", "-c", "/dev/null", f"--rootdir={tree}", "-p", "no:cacheprovider", "--tb=short", file.name],
                                          cwd=tree, env=environment, capture_output=True, encoding="utf-8", errors="replace", timeout=60)
                    ends.append((done.returncode == 0 and " passed" in done.stdout, done.stdout[-1800:]))
                except subprocess.TimeoutExpired:
                    ends.append((False, "no end after 60 seconds"))
            outcome[number] = {"passed": [e[0] for e in ends], "said": next((e[1] for e in ends if not e[0]), "").replace(str(work), "<work>")}
        file.unlink(missing_ok=True)
    return outcome


def ask(prompt, case, name, schema):
    saved = out / "answers" / f"{case['key']}-{name}.json"
    if saved.exists():
        outcome = json.loads(saved.read_text())
        return outcome["result"]["structured_output"], outcome["result"]["total_cost_usd"]
    saved.parent.mkdir(exist_ok=True)
    folder = work / "writers" / f"{case['key']}-{name}"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    archive = subprocess.run(["git", "-C", clones / case["project"], "archive", f"{case['change']}^1"], capture_output=True, check=True).stdout
    subprocess.run(["tar", "x", "-C", folder], input=archive, check=True)
    for inner in ("CLAUDE.md", "AGENTS.md", ".claude", ".agents"):
        for path in [*folder.rglob(inner)]:
            shutil.rmtree(path) if path.is_dir() and not path.is_symlink() else path.unlink(missing_ok=True)
    outcome = run(prompt, folder, os.environ["READER_MODEL"], schema=schema, extra=["--restricted"], timeout=1500)
    shutil.rmtree(folder)
    if not answered(outcome):
        raise RuntimeError(f"no valid answer: {json.dumps(outcome)[-300:]}")
    saved.write_text(json.dumps(outcome, indent=1).replace(str(folder), "<folder>").replace(str(work), "<work>"))
    return outcome["result"]["structured_output"], outcome["result"]["total_cost_usd"]


def one_case(case):
    target = out / f"{case['key']}.json"
    if target.exists():
        return case["key"], "kept"
    repo, old = clones / case["project"], git(clones / case["project"], "rev-parse", f"{case['change']}^1").strip()
    names = touched(repo, case["change"])
    prompts = here.parent / "prompts"
    written, cost = ask((prompts / "write.md").read_text().format(project=case["project"], functions="\n".join(f"- {n}" for n in names[:FUNCTIONS]), limit=STATEMENTS), case, "write", WRITE)
    statements = [{"number": n, "at first": "", **s} for n, s in enumerate(written["statements"][: FUNCTIONS * STATEMENTS], 1)]
    before = passes(case["project"], old, {s["number"]: s["check"] for s in statements if s["check"].strip()})
    failed = [s for s in statements if s["number"] in before and not all(before[s["number"]]["passed"])]
    for s in statements:
        s["at first"] = "no check" if not s["check"].strip() else "failed" if s in failed else "passed"
    if failed:
        shown = "\n\n".join(f"### {s['number']}: {s['function']}\n\nSituation: {s['situation']}\nOutcome: {s['outcome']}\n\n```python\n{s['check']}\n```\n\nIt said:\n\n```\n{before[s['number']]['said']}\n```" for s in failed)
        mended, more = ask((prompts / "mend.md").read_text().format(project=case["project"], failures=shown), case, "mend", MEND)
        cost += more
        answers = {a["number"]: a for a in mended["answers"]}
        for s in failed:
            answer = answers.get(s["number"])
            s["decision"] = answer["decision"] if answer else "no answer"
            if answer and answer["decision"] != "withdrawn":
                s["as first written"] = {k: s[k] for k in ("situation", "outcome", "check")}
                s |= {k: answer[k] for k in ("situation", "outcome", "check")}
        before |= passes(case["project"], old, {s["number"]: s["check"] for s in failed if s["decision"] in ("corrected", "check mended") and s["check"].strip()})
    kept = [s for s in statements if s.get("decision") != "withdrawn"]
    checked = [s for s in kept if s["check"].strip() and all(before[s["number"]]["passed"])]
    after = passes(case["project"], case["change"], {s["number"]: s["check"] for s in checked})
    for s in statements:
        s["checked"] = s in checked
        s["stops holding"] = s in checked and not any(after[s["number"]]["passed"])
        s["before"], s["after"] = before.get(s["number"]), after.get(s["number"])
    target.write_text(json.dumps({"case": case["key"], "functions touched": names, "described": names[:FUNCTIONS], "statements": statements, "dollars": cost}, indent=1).replace(str(work), "<work>"))
    return case["key"], len(names), "functions,", len(statements), "statements,", len(kept), "kept,", len(checked), "checked,", sum(s["stops holding"] for s in statements), "stop holding,", round(cost, 3)


if __name__ == "__main__":
    cases, clones, work, out, parallel = sys.argv[1:]
    cases, clones, work, out = json.load(open(cases)), pathlib.Path(clones).resolve(), pathlib.Path(work).resolve(), pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(int(parallel)) as pool:
        for future in concurrent.futures.as_completed([pool.submit(one_case, c) for c in cases]):
            print(*(("FAILED", repr(future.exception())[:400]) if future.exception() else future.result()), flush=True)
