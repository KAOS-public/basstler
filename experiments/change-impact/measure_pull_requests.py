"""
Counts, for each of the last merged pull requests that change source functions, the
tests the record selects beside those the present choice by package runs.

Usage:
    python experiments/change-impact/measure_pull_requests.py <record> [--count 24]
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from cyclopts import run

from basstler.affected_tests import SuiteRun, SuiteSelection, UnreadFile
from basstler.change_impact.code_changes import CodeChangeKind
from basstler.change_impact.impact_report import ChangeImpact
from basstler.change_impact.recorded_run import RunRecord
from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.git.commit_range import CommitRange
from basstler.package_map import Workspace


def main(record: Path, *, count: int = 24, newest: str = "origin/main") -> None:
    """
    Print one line for each pull request, the newest first, then their totals.

    :param record: The record of what each test runs.
    :param count: How many pull requests are measured.
    :param newest: The commit whose history they are merged into.
    """
    git = GitCommandRunner(Path.cwd())
    run_record = RunRecord.read(record)
    workspace = Workspace(Path.cwd())
    suite_run = SuiteRun(workspace)
    seconds = {
        test: test_run.seconds
        for suite in run_record.suites
        for test, test_run in suite.tests.items()
    }
    tests_by_suite = {suite.directory: set(suite.tests) for suite in run_record.suites}
    all_seconds = sum(seconds.values())
    print(f"{len(seconds)} tests, {all_seconds:.0f} test seconds")
    print(
        "pull request | changed | no test | run a change | selected | present choice "
        "| test seconds: run a change, selected, present | not answered"
    )
    merges = git.run(
        "log", GitOption.FIRST_PARENT, "--merges", "--format=%H %s", newest
    )
    measured = 0
    unanswered = Counter()
    for merge in merges.splitlines():
        commit, _, subject = merge.partition(" ")
        files = CommitRange(git, f"{commit}^1", commit).file_versions()
        impact = ChangeImpact(run_record, files, workspace)
        if not impact.changed_functions:
            continue
        measured += 1
        running = set().union(*map(impact.tests_running, impact.changed_functions))
        present = SuiteSelection(
            suite_run, tuple(file.path for file in files), UnreadFile.RUNS_NO_SUITE
        ).chosen_suites
        present_tests = set().union(
            *(tests_by_suite[suite_run.suite_directory(suite)] for suite in present)
        )
        selected = impact.selection.selected_tests
        kinds = {
            change.kind
            for change in impact.unanswered
            if change.kind is not CodeChangeKind.FILE
        }
        kinds |= {
            f"file {change.path.suffix}"
            for change in impact.unanswered
            if change.kind is CodeChangeKind.FILE
        }
        unanswered.update(kinds)
        print(
            f"{subject.split()[3]} | {len(impact.changed_functions)} | "
            f"{sum(not impact.tests_running(c) for c in impact.changed_functions)} | "
            f"{len(running)} | {len(selected)} | {len(present_tests)} | "
            f"{sum(seconds[test] for test in running):.0f} "
            f"{sum(seconds[test] for test in selected):.0f} "
            f"{sum(seconds[test] for test in present_tests):.0f} | "
            f"{len(impact.unanswered)}"
        )
        if measured == count:
            break
    for kind, pull_requests in unanswered.most_common():
        print(f"{pull_requests} with {kind}")


if __name__ == "__main__":
    run(main)
