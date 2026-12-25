"""List the type errors mypy reports after a change and not before it, in the files the change touches.

usage: type_errors.py CASES.json CLONES WORK OUT.json MYPY
"""

import json
import pathlib
import re
import shutil
import subprocess
import sys

cases, clones, work, out, mypy = sys.argv[1:]
clones, work = pathlib.Path(clones).resolve(), pathlib.Path(work).resolve()
NOT_CODE = re.compile(r"(^|/)(tests?|testing|docs?|examples?|benchmarks?|scripts|tools|ci)(/|$)|(^|/)(test_|conftest|setup\.py|noxfile)|_test\.py$|_version")
found = {}
for case in json.load(open(cases)):
    repo, sides = clones / case["project"], []
    names = subprocess.run(["git", "-C", repo, "diff", "--name-only", "--diff-filter=AM", f"{case['change']}^1", case["change"]], capture_output=True, encoding="utf-8").stdout.splitlines()
    for commit in (f"{case['change']}^1", case["change"]):
        folder = work / "types" / case["key"]
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        archive = subprocess.run(["git", "-C", repo, "archive", commit], capture_output=True, check=True).stdout
        subprocess.run(["tar", "x", "-C", folder], input=archive, check=True)
        files = [n for n in names if n.endswith(".py") and not NOT_CODE.search(n) and (folder / n).exists()]
        done = subprocess.run([mypy, "--python-executable", work / "envs" / case["project"] / "bin" / "python", "--no-error-summary", "--hide-error-context",
                               "--no-incremental", *files], cwd=folder, capture_output=True, encoding="utf-8", timeout=900)
        errors = [re.sub(r":\d+(:\d+)?:", ":", line) for line in done.stdout.splitlines() if ": error:" in line and line.split(":")[0] in files]
        sides.append({"code": done.returncode, "errors": errors, "said": done.stderr[-300:].replace(str(work), "<work>")})
        shutil.rmtree(folder)
    left = list(sides[0]["errors"])
    new = [e for e in sides[1]["errors"] if not (e in left and not left.remove(e))]
    found[case["key"]] = {"before": len(sides[0]["errors"]), "after": len(sides[1]["errors"]), "new": new, "codes": [s["code"] for s in sides], "said": [s["said"] for s in sides]}
    print(case["key"], found[case["key"]]["codes"], found[case["key"]]["before"], found[case["key"]]["after"], new[:4], sides[1]["said"][-120:] if sides[1]["code"] > 1 else "", flush=True)
    pathlib.Path(out).write_text(json.dumps(found, indent=1))
