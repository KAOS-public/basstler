"""
Find which changed functions any test of the whole suites runs: those the tool's survey
missed are looked for in every other test that can reach them.

The tool runs every test of the packages that hold a changed function, and a sample of the
packages depending on them; only the latter have tests left to run here.

Usage: python experiments/flows-from-tests/record_whole_suites.py <records>
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import uuid
from contextlib import ExitStack
from pathlib import Path

from draw_pages import read_record

from basstler.flows_from_tests.call_recorder import RecordingFile
from basstler.flows_from_tests.call_tree import RecordingDirectory
from basstler.flows_from_tests.changed_functions import FunctionChangeKind
from basstler.flows_from_tests.pull_request_flows import PullRequestFlows
from basstler.flows_from_tests.test_run import (
    InstalledRecorder,
    RecordedCopy,
    RecorderSettings,
    SurveyPlan,
)
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.text_file import TextFile


def functions_run(copy: RecordedCopy, suite: Path) -> set[str]:
    """
    :return: Every function any test of *suite* runs, whether or not it passes.
    """
    directory = copy.recordings / uuid.uuid4().hex
    directory.mkdir(parents=True)
    settings = RecorderSettings(root=str(copy.root))
    TextFile(path=directory / RecordingFile.SETTINGS).write(
        text=json.dumps(settings.to_json())
    )
    subprocess.run(
        [
            str(copy.python),
            *("-m", "pytest", suite.as_posix(), "-q", "-n", str(os.cpu_count())),
            *("-p", InstalledRecorder.MODULE, "-p", "no:cacheprovider"),
            "--rootdir=.",
        ],
        cwd=copy.root,
        env=copy.variables(recording=directory),
        capture_output=True,
        check=False,
    )
    names: set[str] = set()
    for trees in RecordingDirectory(directory=directory).trees_by_test().values():
        waiting = list(trees)
        while waiting:
            step = waiting.pop()
            waiting.extend(step.children)
            names.add(step.name)
    return names


def run_by_any_test(git: GitCommandRunner, path: Path) -> dict[str, object]:
    """
    :return: The changed functions of one record that any test runs, and the suites run
        to find the ones the survey missed.
    """
    record = read_record(path)
    change = record.observation.change
    reached = set(record.observation.reached_names)
    flows = PullRequestFlows(
        git=git,
        base=GitCommit(object_hash=record.base),
        head=GitCommit(object_hash=record.head),
    )
    suites_run = []
    if change.functions.keys() - reached:
        with ExitStack() as removal:
            base, head = flows.copies(removal=removal)
            for copy, is_base in ((base, True), (head, False)):
                missing = {
                    name: function.path
                    for name, function in change.functions.items()
                    if name not in reached
                    and (function.kind is FunctionChangeKind.REMOVED) == is_base
                }
                plan = SurveyPlan(
                    workspace=copy.workspace, changed_paths=tuple(missing.values())
                )
                for suite in plan.depending_suites if missing else ():
                    if not missing.keys() - reached:
                        break
                    suites_run.append(f"{'base' if is_base else 'head'} {suite}")
                    names = functions_run(copy, suite)
                    if is_base:
                        names |= {
                            name.replace(old, new, 1)
                            for old, new in change.base_names.items()
                            for name in names
                            if name.startswith(f"{old}::")
                        }
                    reached |= names & missing.keys()
    return {"run_by_any_test": sorted(reached), "suites_run": suites_run}


if __name__ == "__main__":
    for record_path in sorted(Path(sys.argv[1]).glob("*.pickle")):
        output = record_path.with_suffix(".whole.json")
        if output.exists():
            continue
        found = run_by_any_test(
            GitCommandRunner(working_directory=Path.cwd()), record_path
        )
        TextFile(path=output).write(text=json.dumps(found, indent=1) + "\n")
        print(
            record_path.stem,
            len(found["run_by_any_test"]),
            found["suites_run"],
            flush=True,
        )
