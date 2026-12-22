"""
What a change can break.

Usage:
    "${BASSTLER_PYTHON}" -m basstler.change_impact record <commit> --output <record>
    "${BASSTLER_PYTHON}" -m basstler.change_impact report <base> <head> --record <record> [--trial full|quick]
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from cyclopts import App

from basstler.change_impact.change_trial import ChangeTrial, ResultDifference
from basstler.change_impact.impact_report import ChangeImpact, ImpactReport
from basstler.change_impact.recorded_run import RunRecord
from basstler.change_impact.suite_trial import SuiteTrial
from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git.commit_range import CommitRange
from basstler.git.worktree import ScratchWorktree
from basstler.package_map import Workspace
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(__name__)
"""
This module's logger, which prints the command's answer.
"""

app = App(help=__doc__)
"""
The command.
"""

# %% the commands


class TrialExtent(StrEnum):
    """
    Which tests a change is tried on.
    """

    FULL = "full"
    """
    Every test it can affect as far as the record shows.
    """

    QUICK = "quick"
    """
    The tests that run a changed function alone, which proves nothing about the others.
    """


@app.command(name="record")
def write_record(commit: str, *, output: Path) -> None:
    """
    Run every suite in a throwaway copy of a commit, and write which functions each test
    runs.

    :param commit: The commit recorded.
    :param output: The file the record is written to.
    """
    git = GitCommandRunner(Path.cwd())
    commit_hash = git.commit_at(commit)
    with ScratchWorktree.added_to(git) as copy:
        copy.run("checkout", GitOption.QUIET, GitOption.DETACH, commit_hash)
        record = SuiteTrial().record(copy.working_directory, commit_hash)
    record.write(output)


@app.command(name="report")
def print_report(
    base: str, head: str, *, record: Path, trial: TrialExtent | None = None
) -> None:
    """
    Print what a change can affect.

    :param base: The commit the change is applied to.
    :param head: The commit holding the change.
    :param record: The record of what each test runs, best at the base.
    :param trial: Also apply the change to the base in a throwaway copy, run these tests
        there, and print those that now fail.
    """
    git = GitCommandRunner(Path.cwd())
    change = ChangeTrial(
        git, GitCommit(git.commit_at(base)), GitCommit(git.commit_at(head))
    )
    run_record = RunRecord.read(record)
    changed = change.changed_commit()
    impact = ChangeImpact(
        run_record,
        CommitRange(git, change.base.object_hash, changed.object_hash).file_versions(),
        Workspace(git.working_directory),
    )
    logger.info(ImpactReport(impact).text())
    if trial is None:
        return
    suite_trial = SuiteTrial(
        impact.running_selection if trial is TrialExtent.QUICK else impact.selection
    )
    before = (
        run_record.outcomes
        if run_record.commit == change.base.object_hash
        else change.results_at(change.base, suite_trial)
    )
    differences = change.differences(before, change.results_at(changed, suite_trial))
    logger.info(difference_report(differences))


def difference_report(differences: tuple[ResultDifference, ...]) -> str:
    """
    :return: The tests that end differently with the change, one per line.
    """
    broken = [
        difference
        for difference in differences
        if difference.with_change not in ("passed", "skipped")
    ]
    return "\n".join(
        (
            "",
            f"Tried: {len(differences)} tests end differently, {len(broken)} of them "
            "now fail.",
            *(
                f"  {difference.name}: {difference.without_change or 'not run'} -> "
                f"{difference.with_change}"
                for difference in broken
            ),
        )
    )


if __name__ == "__main__":
    app()
