"""
Checking a whole clone's setup, every check at the same time.
"""

from __future__ import annotations

import os
import sys
from concurrent.futures import Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Annotated, NoReturn

from cyclopts import App, Parameter

from basstler.exit_codes import SetupCheckExitCode
from basstler.git.commands import GitCommandRunner
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.interruption import InterruptibleThreads
from basstler.locations import ClaudeCodeVariable
from basstler.playbook.playbook import PlaybookFile
from basstler.playbook.session_start import NOT_CHECKED_PREFIX, SummaryRow
from basstler.plugin_root import PluginRoot
from basstler.setup.checks import SetupCheck
from basstler.setup.report import (
    CheckResult,
    CheckSetupOption,
    CheckStatus,
    InspectedClone,
    ReportRowField,
    RepositoryCheck,
    SetupCheckName,
)
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""

# %% what is found


@dataclass(frozen=True, kw_only=True)
class SetupFinding:
    """
    What one check of a clone's setup found.
    """

    subject: str
    """
    The check's name.
    """

    result: CheckResult
    """
    The status found, and why.
    """

    @classmethod
    def from_unanswered(cls, *, check: SetupCheck, row: SummaryRow) -> SetupFinding:
        """
        :param check: The check that gave no answer.
        :param row: The row saying why.
        :return: The finding that its subject was not checked, and why.
        """
        return cls(
            subject=check.check_name,
            result=CheckResult(status=check.status_when_unreadable, detail=row.line),
        )

    @classmethod
    def from_left_out(cls, *, check_name: SetupCheckName) -> SetupFinding:
        """
        :param check_name: A check the project's playbook does not hold.
        :return: The finding that its subject was not checked, as the project decided.
        """
        return cls(
            subject=check_name,
            result=CheckResult(
                status=CheckStatus.INFORMATIONAL,
                detail=f"{NOT_CHECKED_PREFIX}the project's playbook holds no such check",
            ),
        )

    @classmethod
    def from_answer(
        cls,
        *,
        check: SetupCheck,
        answer: Future[CheckResult],
        time_limit_seconds: float | None,
    ) -> tuple[SetupFinding, ...]:
        """
        :param check: The check that ran.
        :param answer: Its answer, not done where it hung.
        :param time_limit_seconds: How long it was waited for, ``None`` for until it
            answered.
        :return: What it found, of the clone and then of other repositories, or why it
            was not checked.
        """
        if time_limit_seconds is not None and not answer.done():
            late = SummaryRow.from_lateness(
                summary_label=check.check_name, deadline_seconds=time_limit_seconds
            )
            return (cls.from_unanswered(check=check, row=late),)
        error = answer.exception()
        if error is not None:
            failed = SummaryRow.from_failure(
                summary_label=check.check_name, error=error
            )
            return (cls.from_unanswered(check=check, row=failed),)
        result = answer.result()
        return (
            cls(subject=check.check_name, result=result),
            *(
                cls(subject=RepositoryCheck.PLAN_SITE_REPOSITORY, result=other)
                for other in result.other_repositories
            ),
        )

    @property
    def report_row(self) -> str:
        """
        The finding as one row of the report.
        """
        return f"{self.subject}{ReportRowField.SEPARATOR}{self.result.fields}"

    @property
    def summary_line(self) -> str:
        """
        The finding as the session start lists it, without the status where that is only
        that something needs setup.
        """
        if self.result.status is CheckStatus.NEEDS_SETUP:
            return f"{self.subject}: {self.result.detail}"
        return f"{self.subject} ({self.result.status}): {self.result.detail}"


# %% checking a clone


@dataclass(frozen=True, kw_only=True)
class SetupInspection:
    """
    The checks of a clone's setup.
    """

    checks: tuple[SetupCheck, ...]
    """
    Every check the project's playbook holds.
    """

    clone: InspectedClone
    """
    The clone they check.
    """

    requested_checks: frozenset[SetupCheckName] = frozenset(SetupCheckName)
    """
    The checks to report on; no other is run.
    """

    time_limit_seconds: float | None = None
    """
    How long the checks are waited for, ``None`` for until each has answered.
    """

    @classmethod
    def from_project(
        cls,
        *,
        project_root: Path,
        requested_checks: frozenset[SetupCheckName] = frozenset(SetupCheckName),
        requires_upstream: bool = False,
        has_fetched_notes: bool = False,
        time_limit_seconds: float | None = None,
    ) -> SetupInspection:
        """
        :param project_root: The root of the clone to check.
        :param requested_checks: The checks to report on.
        :param requires_upstream: Whether a project naming no upstream needs setup.
        :param has_fetched_notes: Whether the clone fetched its notes just before.
        :param time_limit_seconds: How long the checks are waited for, ``None`` for
            until each has answered.
        :return: The inspection with the checks the project's playbook holds.
        """
        return cls(
            checks=PlaybookFile(project_root=project_root)
            .read()
            .components_of(kind=SetupCheck),
            clone=InspectedClone(
                project_root=project_root,
                plugin_root=PluginRoot.locate(environment=os.environ),
                requires_upstream=requires_upstream,
                has_fetched_notes=has_fetched_notes,
            ),
            requested_checks=requested_checks,
            time_limit_seconds=time_limit_seconds,
        )

    def findings(self) -> tuple[SetupFinding, ...]:
        """
        Run the requested checks, each on a thread of its own, which one that hangs is
        left on.

        :return: One finding for each requested check, in the order of
            :class:`SetupCheckName`, with those about other repositories after the plan
            site's.
        """
        executor = ThreadPoolExecutor(max_workers=max(1, len(self.checks)))
        answers = [
            (check, executor.submit(check.result, clone=self.clone))
            for check in self.checks
            if check.check_name in self.requested_checks
        ]
        executor.shutdown(wait=False)
        wait([answer for _, answer in answers], timeout=self.time_limit_seconds)
        return tuple(
            finding
            for check_name in SetupCheckName
            if check_name in self.requested_checks
            for finding in self.findings_of(check_name=check_name, answers=answers)
        )

    def findings_of(
        self,
        *,
        check_name: SetupCheckName,
        answers: list[tuple[SetupCheck, Future[CheckResult]]],
    ) -> tuple[SetupFinding, ...]:
        """
        :param check_name: A requested check.
        :param answers: Every check that ran, with its answer.
        :return: What the check found, or that the playbook holds no such check.
        """
        found = tuple(
            finding
            for check, answer in answers
            if check.check_name is check_name
            for finding in SetupFinding.from_answer(
                check=check, answer=answer, time_limit_seconds=self.time_limit_seconds
            )
        )
        return found or (SetupFinding.from_left_out(check_name=check_name),)


# %% the command line

setup_app = App(name="setup", help="Check what a clone still needs to be set up.")
"""
The ``basstler setup`` command group.
"""


@setup_app.command
def check(
    *,
    only: Annotated[
        tuple[SetupCheckName, ...],
        Parameter(name=CheckSetupOption.ONLY, negative=()),
    ] = (),
    require_upstream: Annotated[
        bool, Parameter(name=CheckSetupOption.REQUIRE_UPSTREAM, negative=())
    ] = False,
    time_limit_seconds: float | None = None,
) -> NoReturn:
    """
    Print one tab-separated row for each check - its name, its status and why - changing
    nothing, and exit with a :class:`SetupCheckExitCode`.

    :param only: A check to report on, repeatable; every check where none is named.
    :param require_upstream: Report a project that names no upstream as needing setup.
    :param time_limit_seconds: How long the checks are waited for; until each has
        answered where it is not given.
    """
    with InterruptibleThreads(time_to_end=timedelta(seconds=1)):
        exit_code = print_report(
            requested_checks=frozenset(only or SetupCheckName),
            requires_upstream=require_upstream,
            time_limit_seconds=time_limit_seconds,
        )
    sys.stdout.flush()
    sys.stderr.flush()
    # A check that hangs keeps its thread, which an ordinary exit would wait for.
    os._exit(exit_code)


def print_report(
    *,
    requested_checks: frozenset[SetupCheckName],
    requires_upstream: bool,
    time_limit_seconds: float | None,
) -> SetupCheckExitCode:
    """
    :param requested_checks: The checks to print a row for.
    :param requires_upstream: Whether a project naming no upstream needs setup.
    :param time_limit_seconds: How long the checks are waited for, ``None`` for until
        each has answered.
    :return: Whether anything is left to set up, or that this is no git work tree.
    """
    project_directory = ClaudeCodeVariable.PROJECT_DIRECTORY.read()
    directory = Path(project_directory or Path.cwd())
    work_tree = GitCommandRunner(working_directory=directory).attempt(
        GitSubcommand.REVISION_PARSE, GitOption.SHOW_TOP_LEVEL
    )
    if not work_tree.succeeded:
        logger.error(
            f"basstler: {directory.as_posix()} is not inside a git work tree, so "
            "nothing was checked - run this from the project's checkout"
        )
        return SetupCheckExitCode.NOT_IN_REPOSITORY
    findings = SetupInspection.from_project(
        project_root=Path(project_directory or work_tree.output),
        requested_checks=requested_checks,
        requires_upstream=requires_upstream,
        time_limit_seconds=time_limit_seconds,
    ).findings()
    for finding in findings:
        logger.info(finding.report_row)
    if any(finding.result.status in CheckStatus.incomplete for finding in findings):
        return SetupCheckExitCode.SETUP_INCOMPLETE
    return SetupCheckExitCode.SUCCESS
