"""
Runs each test said to show a fix with plain pytest and none of the tool's code: the
head's tests on the base's code, and on the head.

Usage: python experiments/claims-from-runs/check_fixed.py <tuning|held-out|bug> <directory>

.. note:: Names a test file imports and the base lacks are set to ``()``; the output
    lists them.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from basstler.claims.document import TestClaimKind
from basstler.git.commands import GitCommandRunner
from basstler.git.worktree import ScratchWorktree
from basstler.text_file import TextFile

from draw import documents
from sample import EXPERIMENT, REPOSITORY, Group


def absent_name(*, output: str) -> str:
    """
    :return: The name an import in *output* did not find, behind its module, or nothing.
    """
    words = output.partition("cannot import name '")[2].split("'")
    return f"{words[2]}:{words[0]}" if len(words) > 3 else ""


def plain_run(*, root: Path, tests: list[str]) -> str:
    """
    :return: What pytest prints for *tests* in the copy at *root*, one run for each,
        after setting the names their files import and the copy lacks to ``()``.
    """
    environment = {
        name: value for name, value in os.environ.items() if name != "VIRTUAL_ENV"
    } | {"PYTHONPATH": (EXPERIMENT / "plain_plugin").as_posix()}
    subprocess.run(
        ["uv", "sync", "--quiet", "--all-packages"],
        cwd=root,
        check=False,
        env=environment,
    )
    output = []
    for test in tests:
        absent: list[str] = []
        while True:
            command = ["python", "-m", "pytest", "-q", "--tb=short"]
            options = ["-p", "absent_names", "-p", "no:cacheprovider", test]
            run = subprocess.run(
                ["uv", "run", "--no-sync", *command, *options],
                cwd=root,
                check=False,
                capture_output=True,
                encoding="utf-8",
                env=environment | {"ABSENT_NAMES": ",".join(absent)},
            )
            found = absent_name(output=run.stdout + run.stderr)
            if not found or found in absent:
                break
            absent.append(found)
        output.append(
            f"$ pytest {test}\nset to (): {absent}\n"
            f"{run.stdout[-3500:]}{run.stderr[-500:]}\n"
        )
    return "\n".join(output)


def main() -> None:
    """
    Check every claim of a group, one file of output for each pull request.
    """
    git = GitCommandRunner(working_directory=REPOSITORY)
    target = Path(sys.argv[2])
    for about, document in documents(Group(sys.argv[1])):
        output = target / f"{about['number']}.txt"
        tests = [
            one["test"]
            for one in document["tests"]
            if one["kind"] == TestClaimKind.FIXED
        ]
        if not tests or output.exists():
            continue
        with ScratchWorktree.added_to(git=git) as copy:
            copy.run("checkout", "--quiet", "--detach", about["head"])
            head = plain_run(root=copy.working_directory, tests=tests)
            changed = copy.run(
                "diff", "--name-only", "--diff-filter=d", about["base"], about["head"]
            ).splitlines()
            copy.run("checkout", "--quiet", "--detach", about["base"])
            overlaid = [
                path
                for path in changed
                if "tests" in Path(path).parts or path.startswith("test_support/")
            ]
            copy.run("checkout", "--quiet", about["head"], "--", *overlaid)
            base = plain_run(root=copy.working_directory, tests=tests)
        TextFile(path=output).write(
            text=f"##### ON THE BASE'S CODE\n{base}\n##### ON THE HEAD\n{head}"
        )
        print(json.dumps({"number": about["number"], "tests": len(tests)}), flush=True)


if __name__ == "__main__":
    main()
