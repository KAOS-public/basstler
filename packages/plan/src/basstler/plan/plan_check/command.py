"""
The ``basstler plan-check`` command: finding faults in the plans of the notes branch.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

from cyclopts import App, Parameter

from basstler.basstler_command import BasstlerCommand
from basstler.class_property import classproperty
from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git.personal_notes import PersonalNotesBranch
from basstler.git.remote_branch import RemoteBranch
from basstler.github.client import GitHubRestClient
from basstler.github.pull_request_source import GitHubPullRequestSource
from basstler.github.repository import Repository
from basstler.github.repository_details import RepositoryDetailsRead
from basstler.personal_notes.branch import NotesBranchWriter
from basstler.plan.locations import PlanProjectLocation
from basstler.plan.plan_check.answers import Dismissal, PlanCheckAnswers
from basstler.plan.plan_check.default_branch import DefaultBranch
from basstler.plan.plan_check.exceptions import (
    PlanCheckExitCode,
    UnknownReportError,
)
from basstler.plan.plan_check.finding import FailedRead, NotChecked
from basstler.plan.plan_check.plan_check import PlanCheck, PlanCheckReport
from basstler.plan.plan_check.plan_fixing import PlanFixing
from basstler.plan.plan_check.written_plans import WrittenPlans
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

    FIX = "fix"
    """
    Make the corrections that need no one's word.
    """

    DISMISS = "dismiss"
    """
    Say no to reports, so they are not made again until their evidence changes.
    """


plan_check_app = App(
    name=PlanCheckCommand.group,
    help="Find what the default branch has overtaken in your plans.",
)
"""
The ``plan-check`` command group.
"""


@dataclass(frozen=True, kw_only=True)
class PlanCheckInClone:
    """
    A check of the plans one clone's notes branch holds.
    """

    check: PlanCheck
    """
    The check.
    """

    notes_branch: PersonalNotesBranch
    """
    The notes branch.
    """

    @classmethod
    def from_working_directory(
        cls,
        *,
        reading_list_length: int | None,
        notes_commit: str | None,
        default_branch_commit: str | None,
    ) -> PlanCheckInClone:
        """
        :param reading_list_length: How many items to give a reader to compare, ``None``
            for all.
        :param notes_commit: The notes to check, ``None`` for the latest.
        :param default_branch_commit: The commit to compare with, ``None`` for the
            default branch's latest.
        :return: The check of the clone the command runs in.
        """
        started_in = GitCommandRunner(working_directory=Path.cwd())
        git = GitCommandRunner.build_with_network_timeout(
            working_directory=Path(started_in.run("rev-parse", GitOption.TOP_LEVEL))
        )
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
        return cls(
            notes_branch=branch,
            check=PlanCheck(
                plans=WrittenPlans(
                    git=git,
                    commit=GitCommit(object_hash=git.commit_at(reference=notes_commit)),
                ),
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
                moment=datetime.now(tz=UTC),
                reading_list_length=reading_list_length,
            ),
        )

    def report(self, *, answers: PlanCheckAnswers) -> PlanCheckReport:
        """
        :param answers: What was said of earlier reports.
        :return: What the check finds, once the clone keeps no branch fetched for it
            that the plans recorded once and do not any more.
        """
        report = self.check.report(answers=answers)
        plans = self.check.plans
        RemoteBranch.remove_local_references(
            git=plans.git,
            branch_names=self.check.history.recorded_branches
            - {item.branch_name for item in plans.items},
        )
        return report

    @property
    def answers(self) -> PlanCheckAnswers:
        """
        What was said of earlier reports.
        """
        plans = self.check.plans
        return PlanCheckAnswers.from_yaml(
            text=plans.git.file_at(
                commit=plans.commit.object_hash,
                path=PlanProjectLocation.PLAN_CHECK_ANSWERS,
            )
            or ""
        )


@plan_check_app.default
def check_plans(
    *,
    as_json: bool = False,
    lists_all: Annotated[bool, Parameter(name="--all")] = False,
    reading_list_length: int = 25,
    notes_commit: str | None = None,
    default_branch_commit: str | None = None,
) -> PlanCheckExitCode:
    """
    Print the faults in the notes branch's plans, and the items a landed change may have
    overtaken, which a reader has to compare. It changes no plan.

    :param as_json: Print JSON instead of text.
    :param lists_all: List the sentences too that name ended work without saying they
        wait for it, which are only counted otherwise.
    :param reading_list_length: How many items to give a reader to compare.
    :param notes_commit: The notes to check, the latest when not given.
    :param default_branch_commit: The commit to compare with, the default branch's
        latest when not given.
    """
    run = PlanCheckInClone.from_working_directory(
        reading_list_length=reading_list_length,
        notes_commit=notes_commit,
        default_branch_commit=default_branch_commit,
    )
    report = run.report(answers=run.answers)
    logger.info(json.dumps(report.to_json(), indent=2) if as_json else report.text)
    if lists_all and not as_json:
        for mention in report.mentions:
            logger.info(mention.text)
    if report.failed_reads:
        return PlanCheckExitCode.NOT_EVERYTHING_READ
    return PlanCheckExitCode.SUCCESS


@plan_check_app.command(name=PlanCheckCommand.FIX)
def fix_plans(
    *,
    write: Annotated[bool, Parameter(negative="--dry-run")] = False,
    notes_commit: str | None = None,
    default_branch_commit: str | None = None,
) -> PlanCheckExitCode:
    """
    Print the corrections of plans and tracking issues that need no one's word, and make
    them where asked to: one commit for each plan, which ``git revert`` takes back.

    :param write: Make them. A dry run, the default, prints exactly what this writes.
    :param notes_commit: The notes to correct, the latest when not given.
    :param default_branch_commit: The commit to compare with, the default branch's
        latest when not given.
    """
    run = PlanCheckInClone.from_working_directory(
        reading_list_length=None,
        notes_commit=notes_commit,
        default_branch_commit=default_branch_commit,
    )
    fixing = PlanFixing(check=run.check, client=GitHubRestClient())
    unchecked = [each for each in fixing.outcomes if isinstance(each, NotChecked)]
    for each in dict.fromkeys(unchecked):
        logger.info(f"Not checked, {each.reason}: {each.subject}")
    for text in fixing.preview:
        logger.info(text)
    if write:
        fixing.write(writer=NotesBranchWriter(branch=run.notes_branch, push_attempts=3))
    plans, issues = fixing.corrected_plans, fixing.issue_fixes
    logger.info(
        f"{sum(len(plan.fixes) for plan in plans)} corrections of {len(plans)} plans, "
        f"{len(issues)} of issues: {'made' if write else 'none made, as --write says to'}"
    )
    if any(isinstance(each, FailedRead) for each in unchecked):
        return PlanCheckExitCode.NOT_EVERYTHING_READ
    return PlanCheckExitCode.SUCCESS


@plan_check_app.command(name=PlanCheckCommand.DISMISS)
def dismiss(
    *fingerprints: str, default_branch_commit: str | None = None
) -> PlanCheckExitCode:
    """
    Say no to reports, which are then not made again until their evidence changes.

    :param fingerprints: The fingerprint each was printed with.
    :param default_branch_commit: The commit the reports compared with, the default
        branch's latest when not given.
    :raises UnknownReportError: If a fingerprint is of no report the check makes now.
    """
    run = PlanCheckInClone.from_working_directory(
        reading_list_length=None,
        notes_commit=None,
        default_branch_commit=default_branch_commit,
    )
    report = run.report(answers=PlanCheckAnswers())
    unknown = run.answers.unknown(
        fingerprints=fingerprints,
        reports=(*report.findings, *report.mentions, *report.similar_changes),
    )
    if unknown:
        raise UnknownReportError(fingerprints=unknown)
    NotesBranchWriter(branch=run.notes_branch, push_attempts=3).write(
        edit=Dismissal(fingerprints=fingerprints),
        message="Say no to plan check reports",
    )
    return PlanCheckExitCode.SUCCESS


if __name__ == "__main__":
    plan_check_app()
