"""
The ``basstler plan-check`` command: finding faults in the plans of the notes branch.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from cyclopts import App

from basstler.basstler_command import BasstlerCommand
from basstler.class_property import classproperty
from basstler.exit_codes import ExitCode
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git.personal_notes import PersonalNotesBranch
from basstler.github.client import GitHubRestClient
from basstler.github.pull_request_source import GitHubPullRequestSource
from basstler.github.repository import Repository
from basstler.github.repository_details import RepositoryDetailsRead
from basstler.personal_notes.branch import NotesBranchWriter
from basstler.plan.locations import PlanProjectLocation
from basstler.plan.plan_check.answers import Dismissal, PlanCheckAnswers
from basstler.plan.plan_check.default_branch import DefaultBranch
from basstler.plan.plan_check.plan_check import PlanCheck
from basstler.plan.plan_check.repair import PlanRepairs
from basstler.plan.plan_check.written_items import WrittenPlans
from basstler.shell_configuration import FetchedBranchReference
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its commands print through.
"""

# %% the commands


class PlanCheckCommand(BasstlerCommand):
    """
    The ``basstler plan-check`` command group and its commands, by name.
    """

    @classproperty
    def group(cls) -> str:
        """:return: The word invoking the command group."""
        return "plan-check"

    DISMISS = "dismiss"
    """
    Say no to reports, so they are not made again until their evidence changes.
    """


class PlanCheckExitCode(ExitCode):
    """
    What a ``basstler plan-check`` command's exit status tells its caller.
    """

    SUCCESS = 0
    """
    The command did what it was asked, whether or not it found faults.
    """


plan_check_app = App(
    name=PlanCheckCommand.group,
    help="Find what the default branch has overtaken in your plans.",
)
"""
The ``plan-check`` command group.
"""


@plan_check_app.default
def check_plans(
    *,
    apply: bool = False,
    as_json: bool = False,
    reading_list_length: int = 25,
    notes_commit: str | None = None,
    default_branch_commit: str | None = None,
) -> PlanCheckExitCode:
    """
    Print the faults in the notes branch's plans, and the items a landed change may have
    overtaken, which a reader has to compare. Nothing is saved without *apply*.

    :param apply: Save the repairs that are safe, one commit for each plan.
    :param as_json: Print JSON instead of text.
    :param reading_list_length: How many items to give a reader to compare.
    :param notes_commit: The notes to check, the latest when not given.
    :param default_branch_commit: The commit to compare with, the default branch's
        latest when not given.
    """
    git = GitCommandRunner.build_with_network_timeout(working_directory=Path.cwd())
    branch = PersonalNotesBranch.from_clone(git=git, environment=os.environ)
    repository = Repository.from_configured_remote(git=git)
    if notes_commit is None:
        branch.fetch()
        notes_commit = FetchedBranchReference.PERSONAL_NOTES
    if default_branch_commit is None:
        details = RepositoryDetailsRead(repository=repository)
        name = (
            details.parse(body=GitHubRestClient().get(path=details.path))
        ).default_branch.name
        git.fetch_tracked_branches(name, remote="origin")
        default_branch_commit = f"origin/{name}"
    notes = GitCommit(object_hash=git.commit_at(reference=notes_commit))
    check = PlanCheck(
        plans=WrittenPlans(git=git, commit=notes),
        default_branch=DefaultBranch(
            repository=repository,
            git=git,
            commit=GitCommit(
                object_hash=git.commit_at(reference=default_branch_commit)
            ),
        ),
        pull_request_source=GitHubPullRequestSource.from_environment(
            reads_check_states=False, reads_upstream_pull_requests=False
        ),
        reading_list_length=reading_list_length,
    )
    answers = PlanCheckAnswers.from_yaml(
        text=git.file_at(
            commit=notes.object_hash, path=PlanProjectLocation.PLAN_CHECK_ANSWERS
        )
        or ""
    )
    report = check.report(answers=answers)
    logger.info(json.dumps(report.to_json(), indent=2) if as_json else report.text)
    if apply:
        for message in PlanRepairs(branch=branch).save(
            findings=report.findings, items=check.open_items
        ):
            logger.info(
                f"Saved: {message}\nTo undo it, revert the commit of that name on "
                f"{branch.location.branch} and push."
            )
    return PlanCheckExitCode.SUCCESS


@plan_check_app.command(name=PlanCheckCommand.DISMISS)
def dismiss(*fingerprints: str) -> PlanCheckExitCode:
    """
    Say no to reports, which are then not made again until their evidence changes.

    :param fingerprints: The fingerprint each was printed with.
    """
    git = GitCommandRunner.build_with_network_timeout(working_directory=Path.cwd())
    NotesBranchWriter(
        branch=PersonalNotesBranch.from_clone(git=git, environment=os.environ),
        push_attempts=3,
    ).write(
        edit=Dismissal(fingerprints=fingerprints),
        message="Say no to plan check reports",
    )
    return PlanCheckExitCode.SUCCESS


if __name__ == "__main__":
    plan_check_app()
