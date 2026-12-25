"""
Which checks of a commit still count, once a run of a workflow was cancelled and a later
one ran its checks again.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from pydantic import Field

from basstler.github.client import GitHubAttemptReader
from basstler.github.repository import Repository
from basstler.github.rest_models import RestCheckRun
from basstler.github.states import CheckOutcome
from basstler.github.workflow_run import WorkflowRun
from basstler.json_model import ValidatedJSONModel

# %% the workflow runs of a commit


class CommitWorkflowRun(WorkflowRun):
    """
    One run of a workflow, as the listing of a commit's runs describes it.
    """

    check_suite_identifier: Annotated[int, Field(alias="check_suite_id")]
    """
    The check suite holding the run's checks, which running it again keeps.
    """

    workflow_identifier: Annotated[int, Field(alias="workflow_id")]
    """
    The number of the workflow it ran.
    """

    event: str
    """
    What started it, as GitHub names it.
    """

    branch_name: Annotated[str | None, Field(alias="head_branch")]
    """
    The branch it ran for, ``None`` when it ran for none.
    """

    run_number: int
    """
    Which run of its workflow it is, counting from one.
    """

    def is_repeated_by(self, *, later: CommitWorkflowRun) -> bool:
        """
        :param later: Another run on the same commit.
        :return: Whether it is a later run of the same workflow, for the same event and
            branch.
        """
        return (
            later.workflow_identifier == self.workflow_identifier
            and later.event == self.event
            and later.branch_name == self.branch_name
            and later.run_number > self.run_number
        )


class CommitWorkflowRunPage(ValidatedJSONModel):
    """
    The latest workflow runs on one commit.
    """

    workflow_runs: tuple[CommitWorkflowRun, ...]
    """
    The runs, newest first.
    """


# %% the checks that count


@dataclass(frozen=True, kw_only=True)
class CommitCheckRuns:
    """
    The check runs reported on one commit, and the workflow runs they belong to.
    """

    check_runs: tuple[RestCheckRun, ...]
    """
    The check runs, in the order GitHub lists them.
    """

    workflow_runs: tuple[CommitWorkflowRun, ...] = ()
    """
    The commit's workflow runs, empty where they were not needed or cannot be read.
    """

    @classmethod
    def with_workflow_runs(
        cls,
        *,
        check_runs: tuple[RestCheckRun, ...],
        client: GitHubAttemptReader,
        repository: Repository,
        commit: str,
    ) -> CommitCheckRuns:
        """
        Read the commit's workflow runs, unless no check was cancelled.

        :param check_runs: The check runs reported on the commit.
        :param client: What reads the workflow runs.
        :param repository: The repository holding the commit.
        :param commit: The commit.
        :return: The check runs with the workflow runs, or alone where those are not
            needed or refused.
        """
        if all(check.outcome is not CheckOutcome.CANCELLED for check in check_runs):
            return cls(check_runs=check_runs)
        answer = client.attempt_get(path=repository.commit_runs_path(commit=commit))
        if answer.failure is not None:
            return cls(check_runs=check_runs)
        return cls(
            check_runs=check_runs,
            workflow_runs=CommitWorkflowRunPage.from_json(
                data=answer.body
            ).workflow_runs,
        )

    @property
    def counted(self) -> list[RestCheckRun]:
        """
        The check runs without the cancelled ones that a later run ran again.
        """
        return [
            check for check in self.check_runs if not self._was_replaced(check=check)
        ]

    def _was_replaced(self, *, check: RestCheckRun) -> bool:
        """
        :param check: One of the check runs.
        :return: Whether it was cancelled and a later run of its workflow ran it again.
        """
        if check.outcome is not CheckOutcome.CANCELLED:
            return False
        return any(
            run.is_repeated_by(later=later)
            and self._ran_again(check=check, later=later)
            for run in self.workflow_runs
            if run.check_suite_identifier == check.check_suite_identifier
            for later in self.workflow_runs
        )

    def _ran_again(self, *, check: RestCheckRun, later: CommitWorkflowRun) -> bool:
        """
        :param check: A cancelled check run.
        :param later: A later run of its workflow.
        :return: Whether every check of that name in *later* ran to its end, having
            started after *check*.
        """
        repeats = [
            repeat
            for repeat in self.check_runs
            if repeat.check_suite_identifier == later.check_suite_identifier
            and repeat.name == check.name
        ]
        return bool(repeats) and all(
            repeat.ran_to_its_end and repeat.started_after(earlier=check)
            for repeat in repeats
        )
