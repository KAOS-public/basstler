"""
Runs tests of a pull request with plain pytest on both sides, without the tool.

Each side is a clean clone with its own environment; the side before takes only the test
directories of the side after. What pytest prints is kept as it is.

``python measures/plain_pytest.py <lines.json> <output directory> <workers>`` with lines as
``[{"pull_request": 516, "test": "packages/…/test_x.py::test_y"}, …]``. The first job is
always the control: a test known to fail before and pass after.
"""

from __future__ import annotations

import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPOSITORY = Path(__file__).parents[3]
STAND_INS = (
    "None",
    "__import__('unittest.mock').mock.MagicMock()",
    "type('Missing', (), {'__class_getitem__': classmethod(lambda one, two: one)})",
)
"""
What a missing name is bound to: ``None``, and only where a file still does not load, an
object that takes any use, then an empty class.
"""

CONTROL = {
    "pull_request": 516,
    "test": "packages/core/tests/test_suite_reads.py::"
    "test_a_path_whose_name_holds_a_line_break_is_left_out_when_git_ignores_it",
}


def command(*arguments: str, directory: Path) -> str:
    """
    :return: What a command prints; an unsuccessful one ends the script.
    """
    return subprocess.run(
        arguments, cwd=directory, capture_output=True, encoding="utf-8", check=True
    ).stdout.strip()


def merge_commit(number: int) -> str:
    """
    :return: The merge commit of a pull request.
    """
    return command(
        *("git", "log", "--merges", "--format=%H", "--fixed-strings"),
        *(f"--grep=Merge pull request #{number} from", "origin/main"),
        directory=REPOSITORY,
    ).split()[0]


def checkout(directory: Path, commit: str, tests_from: str) -> Path:
    """
    :return: The Python of a clean clone at *commit* with the tests of *tests_from*.
    """
    command(
        "git",
        "clone",
        "-q",
        "--shared",
        ".",
        directory.as_posix(),
        directory=REPOSITORY,
    )
    command("git", "checkout", "-q", commit, directory=directory)
    listed = command(
        "git", "ls-tree", "-r", "--name-only", tests_from, directory=directory
    )
    tests = sorted(
        {
            "/".join(parts[: parts.index(name) + 1])
            for parts in (line.split("/") for line in listed.splitlines())
            for name in ("tests", "test_support")
            if name in parts[:-1]
        }
    )
    for path in tests:
        shutil.rmtree(directory / path, ignore_errors=True)
        command("git", "checkout", "-q", tests_from, "--", path, directory=directory)
    command("uv", "sync", "-q", "--all-packages", directory=directory)
    return directory / ".venv/bin/python"


def pytest_output(python: Path, directory: Path, test: str, *options: str) -> str:
    """
    :return: What plain pytest prints for one test.
    """
    environment = {
        "PATH": f"{python.parent.as_posix()}:{os.environ['PATH']}",
        "HOME": (directory.parent / "home").as_posix(),
        "LANG": "C.UTF-8",
    }
    (directory.parent / "home").mkdir(exist_ok=True)
    done = subprocess.run(
        [
            python,
            "-m",
            "pytest",
            "-vv",
            "--tb=long",
            "-p",
            "no:cacheprovider",
            *options,
            test,
        ],
        cwd=directory,
        env=environment,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=900,
    )
    text = f"exit code {done.returncode}\n{done.stdout[-60000:]}\n{done.stderr[-4000:]}"
    return text.replace(directory.as_posix(), "<checkout>").replace(
        directory.parent.as_posix(), "<directory>"
    )


def without_missing_name(directory: Path, output: str, stand_in: str) -> bool:
    """
    Take out of the test files the import *output* says is missing, and bind its names to
    *stand_in*, so that the other tests of the file can run.

    :return: Whether anything was taken out.
    """
    changed = False
    named = output.partition("cannot import name '")[2].partition("'")[0]
    module = output.partition("No module named '")[2].partition("'")[0]
    for path in directory.rglob("*.py"):
        if ".venv" in path.parts or not {"tests", "test_support"} & set(path.parts):
            continue
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()
        for node in reversed(ast.parse(text).body):
            if not isinstance(node, ast.ImportFrom) or node.level:
                continue
            names = [one for one in node.names if named and one.name == named]
            if module and (node.module or "").startswith(module):
                names = node.names
            if not names:
                continue
            kept = [one for one in node.names if one not in names]
            new = [f"{one.asname or one.name} = {stand_in}" for one in names]
            if kept:
                new.insert(0, ast.unparse(ast.ImportFrom(node.module, kept, 0)))
            lines[node.lineno - 1 : node.end_lineno] = new
            changed = True
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return changed


def check(number: int, tests: list[str], output: Path) -> None:
    """
    Run *tests* of one pull request on both sides and keep the output.
    """
    head = merge_commit(number)
    base = command("git", "rev-parse", f"{head}^1", directory=REPOSITORY)
    with tempfile.TemporaryDirectory(prefix="plain-pytest-") as temporary:
        for side, commit in (("before", base), ("after", head)):
            directory = Path(temporary) / side / "checkout"
            directory.parent.mkdir()
            python = checkout(directory, commit, head)
            for test in tests:
                name = f"{number}-{test.rpartition('/')[2].replace('::', '-')[:150]}"
                text = pytest_output(python, directory, test)
                (output / f"{name}.{side}.txt").write_text(
                    f"{commit}\n{test}\n{text}", encoding="utf-8"
                )
                if side == "after" or not text.startswith("exit code 4"):
                    continue
                for stand_in in STAND_INS:
                    for _ in range(12):
                        if not without_missing_name(directory, text, stand_in):
                            break
                        text = pytest_output(python, directory, test)
                    command("git", "checkout", "-q", "--", ".", directory=directory)
                    (output / f"{name}.before-names-taken-out.txt").write_text(
                        f"{commit}\n{test}\nmissing names are {stand_in}\n{text}",
                        encoding="utf-8",
                    )
                    if not text.startswith("exit code 4"):
                        break
                    text = pytest_output(python, directory, test)
    print(number, len(tests), "tests done", flush=True)


if __name__ == "__main__":
    lines, output, workers = sys.argv[1:]
    directory = Path(output).resolve()
    (directory / "control").mkdir(parents=True, exist_ok=True)
    check(CONTROL["pull_request"], [CONTROL["test"]], directory / "control")
    found = {
        path.name.rsplit(".", 2)[1]: path.read_text(encoding="utf-8").splitlines()[2]
        for path in (directory / "control").iterdir()
    }
    if found != {"before": "exit code 1", "after": "exit code 0"}:
        sys.exit(f"The control failed: {found}")
    by_number: dict[int, list[str]] = defaultdict(list)
    for line in json.loads(Path(lines).read_text(encoding="utf-8")):
        by_number[line["pull_request"]].append(line["test"])
    with ThreadPoolExecutor(max_workers=int(workers)) as pool:
        list(pool.map(lambda one: check(one[0], one[1], directory), by_number.items()))
