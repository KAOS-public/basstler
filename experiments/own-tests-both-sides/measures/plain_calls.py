"""
Checks what a changed function gave back, without the tool: runs the tests that name it, with
a few lines that print each call and its result through ``sys.setprofile``.

``python measures/plain_calls.py <lines.json> <output directory> <workers>`` with lines as
``[{"pull_request": 516, "path": …, "function": …, "tests": [test file, …]}, …]``. The first
job is the control: a call known to give back something else.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from plain_pytest import (
    REPOSITORY,
    STAND_INS,
    checkout,
    command,
    merge_commit,
    pytest_output,
    without_missing_name,
)

CONTROL = {
    "pull_request": 510,
    "path": "packages/core/src/basstler/affected_tests.py",
    "function": "PytestExitStatus.passes",
    "tests": ["packages/core/tests/test_affected_tests.py"],
}

PRINTER = """
import os, sys, threading
wanted = [tuple(one.split("::")) for one in os.environ["WANTED"].split("|")]
output = open(os.environ["CALLS"], "a", encoding="utf-8")
started = {}
def note(frame, event, value):
    if event not in ("call", "return"):
        return
    code = frame.f_code
    for path, name in wanted:
        if code.co_qualname == name and code.co_filename.endswith(path):
            if event == "call":
                started[id(frame)] = {one: repr(two) for one, two in frame.f_locals.items()}
            else:
                print(name, started.pop(id(frame), None), "->", repr(value), file=output, flush=True)
def pytest_runtest_setup(item):
    print("#", item.nodeid, file=output, flush=True)
    sys.setprofile(note); threading.setprofile(note)
def pytest_runtest_teardown(item):
    sys.setprofile(None)
"""


def check(number: int, lines: list[dict], output: Path) -> None:
    """
    Print the calls of the functions in *lines* on both sides.
    """
    head = merge_commit(number)
    base = command("git", "rev-parse", f"{head}^1", directory=REPOSITORY)
    tests = sorted({test for line in lines for test in line["tests"]})
    wanted = "|".join(sorted({f"{one['path']}::{one['function']}" for one in lines}))
    with tempfile.TemporaryDirectory(prefix="plain-calls-") as temporary:
        for side, commit in (("before", base), ("after", head)):
            directory = Path(temporary) / side / "checkout"
            directory.parent.mkdir()
            python = checkout(directory, commit, head)
            (directory.parent / "printer.py").write_text(PRINTER, encoding="utf-8")
            calls = directory.parent / "calls.txt"
            environment = {
                "PATH": f"{python.parent.as_posix()}:{os.environ['PATH']}",
                "HOME": directory.parent.as_posix(),
                "LANG": "C.UTF-8",
                "PYTHONPATH": directory.parent.as_posix(),
                "WANTED": wanted,
                "CALLS": calls.as_posix(),
            }
            for test in tests:
                for stand_in in STAND_INS if side == "before" else ():
                    text = pytest_output(python, directory, f"{test}", "--collect-only")
                    if "rror" not in text.splitlines()[-2]:
                        break
                    while without_missing_name(directory, text, stand_in):
                        text = pytest_output(python, directory, test, "--collect-only")
                subprocess.run(
                    [python, "-m", "pytest", "-q", "-p", "printer", test],
                    cwd=directory,
                    env=environment,
                    capture_output=True,
                    check=False,
                    timeout=900,
                )
            text = calls.read_text(encoding="utf-8") if calls.is_file() else ""
            text = text.replace(directory.as_posix(), "<checkout>")
            (output / f"{number}.{side}.txt").write_text(text, encoding="utf-8")
    print(number, len(lines), "functions done", flush=True)


if __name__ == "__main__":
    lines, output, workers = sys.argv[1:]
    directory = Path(output).resolve()
    (directory / "control").mkdir(parents=True, exist_ok=True)
    check(CONTROL["pull_request"], [CONTROL], directory / "control")
    wrong = [
        side
        for side, result in (("before", "True"), ("after", "False"))
        if not any(
            "NO_TESTS_COLLECTED" in line and line.endswith(f"-> {result}")
            for line in (directory / "control" / f"510.{side}.txt")
            .read_text(encoding="utf-8")
            .splitlines()
        )
    ]
    if wrong:
        sys.exit(f"The control failed: {wrong}")
    by_number: dict[int, list[dict]] = defaultdict(list)
    for line in json.loads(Path(lines).read_text(encoding="utf-8")):
        by_number[line["pull_request"]].append(line)
    with ThreadPoolExecutor(max_workers=int(workers)) as pool:
        list(pool.map(lambda one: check(one[0], one[1], directory), by_number.items()))
