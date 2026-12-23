"""Runs a project's own tests before and after each run's edits, without network.

Usage: run_tests.py CASES_FILE FOLDERS LIBRARIES WORK RUNS_FOLDER TESTS_FOLDER HIDDEN PARALLEL

Run are the test files the pull request or any arm touched, and the test files that share their name with a changed module. The same
files run before and after. A test counts as broken when it passed before and does not pass after.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from headless_agent import HERE

MOST_SECONDS = 400
"""How long the tests of one state may take."""


MOST_TEST_FILES = 40
"""With more files than this, only those in a folder named like that of a changed file run."""


def is_test(path: str) -> bool:
    """:return: Whether a path is a test file."""
    name = path.rsplit("/", 1)[-1]
    return name.endswith(".py") and (name.startswith("test_") or name.endswith(("_test.py", "_tests.py")))  # fmt: skip


def changed_files(difference: str) -> set[str]:
    """:return: The files a difference touches."""
    return {
        line[6:]
        for line in difference.splitlines()
        if line.startswith(("+++ b/", "--- a/"))
    }


def outcomes(
    folder: Path, tests: list[str], libraries: Path, hidden: Path
) -> dict[str, str]:
    """:return: The outcome of each test by its name."""
    present = [test for test in tests if (folder / test).exists()]
    if not present:
        return {}
    root = next((part for part in ("strands-py", "backend") if all(one.startswith(f"{part}/") for one in present)), ".")  # fmt: skip
    names = " ".join(
        one.removeprefix(f"{root}/") if root != "." else one for one in present
    )
    environment = dict(os.environ) | {"PATH": f"/work/libraries/bin:{os.environ['PATH']}", "LIBRARIES_READ_ONLY": "1"}  # fmt: skip
    command = f"cd {root}; timeout {MOST_SECONDS} python -m pytest -p no:cacheprovider -q -rA --tb=no --color=no {names} 2>&1"
    printed = subprocess.run(
        [str(HERE / "apart.sh"), str(folder), str(libraries), str(hidden), "/work/without_network.sh", command],
        capture_output=True, encoding="utf-8", errors="replace", env=environment,
    ).stdout  # fmt: skip
    found = {}
    for line in printed.splitlines():
        word, _, rest = line.partition(" ")
        if word in ("PASSED", "FAILED", "ERROR", "XFAIL", "XPASS") and rest:
            name = rest.split(" - ")[0].strip()
            found[name] = "PASSED" if word in ("PASSED", "XFAIL", "XPASS") and found.get(name) != "ERROR" else word  # fmt: skip
    if not found and len(present) > 1:
        # Test files of the same name in several packages stop pytest before it runs any.
        for test in present:
            found |= outcomes(folder, [test], libraries, hidden)
    return found


def test_case(case: dict, places: dict[str, Path]) -> tuple:
    """:return: What to print about one pull request."""
    target = places["tests"] / f"{case['key']}.json"
    runs = {
        arm: json.loads(
            (places["runs"] / f"{case['key']}-{arm}.json").read_text(encoding="utf-8")
        )["edits"]
        for arm in "SR"
        if (places["runs"] / f"{case['key']}-{arm}.json").exists()
    }
    if target.exists() or len(runs) < 2:
        return case["key"], "skipped"
    source = places["folders"] / case["key"]
    git = ["git", "-C", str(source)]
    change = subprocess.run([*git, "diff", "HEAD~1", "HEAD"], capture_output=True, encoding="utf-8", errors="replace").stdout  # fmt: skip
    every = subprocess.run([*git, "ls-files"], capture_output=True, encoding="utf-8").stdout.splitlines()  # fmt: skip
    touched = set.union(changed_files(change), *map(changed_files, runs.values()))
    stems = {
        path.rsplit("/", 1)[-1].removesuffix(".py").strip("_")
        for path in touched
        if path.endswith(".py") and not is_test(path)
    }
    tests = sorted(
        path
        for path in {*every, *touched}
        if is_test(path)
        and (path in touched or path.rsplit("/", 1)[-1].removeprefix("test_").removesuffix(".py").removesuffix("_test") in stems - {"init", "const", "utils", "common", "client", "api"})
    )  # fmt: skip
    if len(tests) > MOST_TEST_FILES:
        near = {path.rsplit("/", 2)[-2] for path in touched if path.count("/") > 1}
        tests = [path for path in tests if path in touched or path.rsplit("/", 2)[-2] in near]  # fmt: skip
    results = {}
    for state, edits in {"before": "", **runs}.items():
        folder = places["work"] / f"tests-{case['key']}-{state}"
        if folder.exists():
            shutil.rmtree(folder)
        shutil.copytree(source, folder, symlinks=True)
        if edits.strip():
            subprocess.run(["git", "-C", str(folder), "apply", "--whitespace=nowarn", "-"], input=edits, encoding="utf-8", check=True)  # fmt: skip
        results[state] = outcomes(
            folder, tests, places["libraries"] / case["key"], places["hidden"]
        )
        shutil.rmtree(folder)
    before = results["before"]
    passed = {name for name, outcome in before.items() if outcome == "PASSED"}
    report = {
        "case": case["key"],
        "files": tests,
        "before": {"passed": len(passed), "not passed": len(before) - len(passed)},
    }
    for arm in runs:
        after = results[arm]
        report[arm] = {
            "passed": sum(one == "PASSED" for one in after.values()),
            "broken": sorted(name for name in passed if after.get(name, "gone") not in ("PASSED", "gone")),
            "gone": sorted(name for name in passed if name not in after),
            "new and failing": sorted(name for name, one in after.items() if name not in before and one != "PASSED"),
        }  # fmt: skip
    target.write_text(json.dumps(report, indent=1), encoding="utf-8")
    return case["key"], report["before"], *[(arm, report[arm]["passed"], len(report[arm]["broken"]), len(report[arm]["gone"]), len(report[arm]["new and failing"])) for arm in runs]  # fmt: skip


def main() -> None:
    """Tests every pull request whose runs are done."""
    names = ("cases", "folders", "libraries", "work", "runs", "tests", "hidden")
    places = {
        name: Path(value).resolve()
        for name, value in zip(names, sys.argv[1:8], strict=True)
    }
    places["tests"].mkdir(parents=True, exist_ok=True)
    cases = json.loads(places["cases"].read_text(encoding="utf-8"))
    with ThreadPoolExecutor(int(sys.argv[8])) as pool:
        for line in pool.map(lambda case: test_case(case, places), cases):
            print(*line, flush=True)


if __name__ == "__main__":
    main()
