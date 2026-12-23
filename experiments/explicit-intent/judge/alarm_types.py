"""Run mypy on each changed file of the alarm test, before and after the change.

usage: <python with mypy> alarm_types.py <experiment> <basstler snapshot> <basstler python> <pypdf snapshot> <scratch folder>
"""

# %% loading
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

experiment, basstler, basstler_python, pypdf, scratch = (pathlib.Path(a) for a in sys.argv[1:])


def errors(folder, file, project):
    environment = dict(os.environ)
    command = [sys.executable, "-m", "mypy", file, "--follow-imports=silent", "--ignore-missing-imports", "--check-untyped-defs", "--no-error-summary", "--cache-dir", str(scratch / f"cache-{project}")]
    if project == "basstler":
        environment["MYPYPATH"] = os.pathsep.join(str(p) for p in sorted(folder.glob("packages/*/src")))
        command += ["--python-executable", str(basstler_python), "--namespace-packages", "--explicit-package-bases"]
    done = subprocess.run(command, cwd=folder, env=environment, capture_output=True, encoding="utf-8")
    if done.returncode not in (0, 1):
        raise RuntimeError(done.stdout + done.stderr)
    return sorted(re.sub(r":\d+:", ":", line) for line in done.stdout.splitlines() if ": error:" in line)


# %% comparing
number = noticed = 0
for project, snapshot in (("basstler", basstler), ("pypdf", pypdf)):
    statements = {f"{s['file']}::{s['name']}": s for s in json.loads((experiment / f"statements/{project}.json").read_text())}
    folder = scratch / f"types-{project}"
    shutil.rmtree(folder, ignore_errors=True)
    shutil.copytree(snapshot, folder, symlinks=True, ignore=shutil.ignore_patterns(".git", ".venv", "__pycache__"))
    for row in json.loads((experiment / f"runs/staleness-{project}.json").read_text()):
        number += 1
        one = statements[row["function"]]
        file = folder / one["file"]
        original = file.read_text()
        lines = original.splitlines()
        cut = slice(one["line"] - 1, one["line"] - 1 + one["lines"])
        assert "\n".join(lines[cut]).strip() == row["source"].strip(), row["function"]
        before = errors(folder, one["file"], project)
        lines[cut] = row["false_version"].strip("\n").splitlines()
        file.write_text("\n".join(lines) + "\n")
        after = errors(folder, one["file"], project)
        file.write_text(original)
        new = list(after)
        for line in before:
            if line in new:
                new.remove(line)
        noticed += bool(new)
        print(f"{number:02d} {row['function'].split('::')[-1]}: {len(before)} errors before, new: {new}")
print(f"mypy notices {noticed} of {number}")
