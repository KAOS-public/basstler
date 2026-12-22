"""
Checking a whole clone's setup: the checks this process answers, and check-setup.sh for
the others.
"""

from __future__ import annotations

import os
from collections.abc import Iterable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from cyclopts import App

from basstler.exit_codes import SetupCheckExitCode
from basstler.git.commands import GitCommandRunner
from basstler.locations import ClaudeCodeVariable
from basstler.playbook.playbook import PlaybookFile
from basstler.playbook.session_start import SummaryRow
from basstler.plugin_root import PluginRoot
from basstler.setup.checks import SetupCheck
from basstler.setup.locations import SetupPluginLocation
from basstler.setup.report import (
    CheckResult,
    CheckStatus,
    InspectedClone,
    ReportRowField,
    RepositoryCheck,
    SetupCheckName,
    SetupCheckScript,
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
    The check's name, or check-setup.sh's where the script itself failed.
    """

    result: CheckResult
    """
    The status found, and why.
    """

    @classmethod
    def from_failure(
        cls,
        *,
        subject: str,
        error: BaseException,
        status: CheckStatus = CheckStatus.UNVERIFIED,
    ) -> SetupFinding:
        """
        :param subject: What raised.
        :param error: What it raised.
        :param status: The status to report.
        :return: The finding that the subject was not checked, and why.
        """
        row = SummaryRow.from_failure(summary_label=subject, error=error)
        return cls(subject=subject, result=CheckResult(status=status, detail=row.line))

    @classmethod
    def from_answer(
        cls, *, check: SetupCheck, answer: Future[CheckResult | None]
    ) -> tuple[SetupFinding, ...]:
        """
        :param check: The check that ran.
        :param answer: Its answer, waited for.
        :return: What it found, of the clone and then of other repositories, or why it
            was not checked; nothing where only check-setup.sh can say.
        """
        error = answer.exception()
        if error is not None:
            return (
                cls.from_failure(
                    subject=check.check_name,
                    error=error,
                    status=check.status_when_unreadable,
                ),
            )
        result = answer.result()
        if result is None:
            return ()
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
        The finding as check-setup.sh prints a row.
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
    Every check of a clone's setup.
    """

    checks: tuple[SetupCheck, ...]
    """
    The checks answered in this process.
    """

    script: SetupCheckScript
    """
    The clone's check-setup.sh, which answers the others.
    """

    @classmethod
    def from_project(
        cls, *, project_root: Path, has_fetched_notes: bool = False
    ) -> SetupInspection:
        """
        :param project_root: The root of the clone to check.
        :param has_fetched_notes: Whether the clone fetched its notes just before.
        :return: The inspection with the checks the project's playbook holds.
        """
        return cls(
            checks=PlaybookFile(project_root=project_root)
            .read()
            .components_of(kind=SetupCheck),
            script=SetupCheckScript(
                clone=InspectedClone(
                    project_root=project_root,
                    plugin_root=PluginRoot.locate(environment=os.environ),
                    has_fetched_notes=has_fetched_notes,
                ),
                environment=os.environ,
            ),
        )

    def findings(self) -> tuple[SetupFinding, ...]:
        """
        :return: One finding for each check, in the order of :class:`SetupCheckName`
            with those about other repositories after the plan site's, then
            check-setup.sh's own failure.
        """
        with ThreadPoolExecutor() as executor:
            answers = [
                (check, executor.submit(check.result, clone=self.script.clone))
                for check in self.checks
            ]
            found = [
                finding
                for check, answer in answers
                for finding in SetupFinding.from_answer(check=check, answer=answer)
            ]
            unanswered = frozenset(SetupCheckName) - {
                finding.subject for finding in found
            }
            if not unanswered:
                return self.ordered(findings=found)
            scripted = executor.submit(self.script.report, requested_checks=unanswered)
            error = scripted.exception()
        script_failures = []
        if error is not None:
            script_failures.append(
                SetupFinding.from_failure(
                    subject=SetupPluginLocation.SETUP_CHECK_SCRIPT.name, error=error
                )
            )
        else:
            report = scripted.result()
            found += [
                SetupFinding(subject=check, result=result)
                for check, result in report.results.items()
            ]
            found += [
                SetupFinding(
                    subject=RepositoryCheck.PLAN_SITE_REPOSITORY, result=result
                )
                for result in report.repository_results
            ]
        return (*self.ordered(findings=found), *script_failures)

    @staticmethod
    def ordered(*, findings: Iterable[SetupFinding]) -> tuple[SetupFinding, ...]:
        """
        :param findings: What was found, in any order.
        :return: It in the order of :class:`SetupCheckName`, what is about other
            repositories after the plan site's.
        """
        order = list(SetupCheckName)
        return tuple(
            sorted(
                findings,
                key=lambda finding: order.index(
                    SetupCheckName.PLAN_SITE
                    if finding.subject in RepositoryCheck
                    else finding.subject
                ),
            )
        )


# %% the command line

setup_app = App(name="setup", help="Check what a clone still needs to be set up.")
"""
The ``basstler setup`` command group.
"""


@setup_app.command
def check() -> SetupCheckExitCode:
    """
    Print the rows of check-setup.sh, one for each check, changing nothing.

    :return: Whether anything is left to set up, or that this is no git work tree.
    """
    project_directory = ClaudeCodeVariable.PROJECT_DIRECTORY.read()
    directory = Path(project_directory or Path.cwd())
    work_tree = GitCommandRunner(working_directory=directory).attempt(
        "rev-parse", "--show-toplevel"
    )
    if not work_tree.succeeded:
        logger.error(
            f"basstler: {directory.as_posix()} is not inside a git work tree, so "
            "nothing was checked - run this from the project's checkout"
        )
        return SetupCheckExitCode.NOT_IN_REPOSITORY
    findings = SetupInspection.from_project(
        project_root=Path(project_directory or work_tree.output)
    ).findings()
    for finding in findings:
        logger.info(finding.report_row)
    if any(finding.result.status in CheckStatus.incomplete for finding in findings):
        return SetupCheckExitCode.SETUP_INCOMPLETE
    return SetupCheckExitCode.SUCCESS
