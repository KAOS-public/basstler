"""
What a session start checks on GitHub of the repository it works in: how near its
workflows are to their daily ceilings, and whether the default branch's tests fail.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

from basstler.class_property import classproperty
from basstler.git.commands import GitCommandRunner
from basstler.github.actions_budget import ActionsBudget
from basstler.github.actions_usage import UsageReport
from basstler.github.client import GitHubReader, GitHubRestClient
from basstler.github.main_failure import MainFailureTracker
from basstler.github.repository import Repository
from basstler.playbook.session_start import (
    SessionStartPhase,
    SessionStartStep,
    StepReport,
)

# %% a check of the clone's repository


@dataclass(frozen=True, kw_only=True)
class RepositoryCheck(SessionStartStep, ABC):
    """
    A check of the GitHub repository the session's clone was made from.
    """

    github: GitHubReader = field(default_factory=GitHubRestClient)
    """
    What reads GitHub.
    """

    @classproperty
    def phase(cls) -> SessionStartPhase:
        return SessionStartPhase.CHECK

    def run(self, *, project_root: Path) -> StepReport:
        return self.report_on(
            repository=Repository.from_configured_remote(
                git=GitCommandRunner(working_directory=project_root)
            )
        )

    @abstractmethod
    def report_on(self, *, repository: Repository) -> StepReport:
        """
        :param repository: The repository the clone's origin names.
        :return: The check's row.
        """


# %% the Actions usage


class ActionsUsageLine(StrEnum):
    """
    What the Actions usage row says.
    """

    WITHIN_BUDGET = "no workflow is near a daily ceiling"
    """
    No workflow is near a ceiling, or the budget sets none.
    """

    FLAGGED = "near or over a daily ceiling:"
    """
    Some workflows are near or over a ceiling, each listed below the row.
    """


@dataclass(frozen=True, kw_only=True)
class ActionsUsageCheck(RepositoryCheck):
    """
    The last 24 hours of Actions runs against the budget's daily ceilings.
    """

    @classproperty
    def summary_label(cls) -> str:
        return "Actions usage"

    def report_on(self, *, repository: Repository) -> StepReport:
        budget = ActionsBudget.load()
        if not budget.has_daily_ceilings:
            return StepReport(line=ActionsUsageLine.WITHIN_BUDGET)
        flagged = UsageReport.measure(
            client=self.github,
            repository=repository,
            budget=budget,
            now=datetime.now(UTC),
        ).flagged
        if not flagged:
            return StepReport(line=ActionsUsageLine.WITHIN_BUDGET)
        return StepReport(
            line=ActionsUsageLine.FLAGGED,
            details=tuple(usage.summary() for usage in flagged),
        )


# %% the default branch's tests


class MainTestsLine(StrEnum):
    """
    What the main tests row says.
    """

    PASSING = "no open issue reports them failing"
    """
    The issue :class:`~basstler.github.main_failure.MainFailureTracker` keeps is closed.
    """

    FAILING = "failing - fix them first: {issue_url}"
    """
    Links the open issue.
    """


@dataclass(frozen=True, kw_only=True)
class MainTestsCheck(RepositoryCheck):
    """
    Whether the issue open while the default branch's tests fail is there.
    """

    @classproperty
    def summary_label(cls) -> str:
        return "main tests"

    def report_on(self, *, repository: Repository) -> StepReport:
        issue = MainFailureTracker(repository=repository).open_issue(github=self.github)
        if issue is None:
            return StepReport(line=MainTestsLine.PASSING)
        return StepReport(line=MainTestsLine.FAILING.format(issue_url=issue.url))
