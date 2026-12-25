"""
One run of a GitHub Actions workflow, and the jobs it ran.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Any

from pydantic import Field

from basstler.class_property import classproperty
from basstler.github.workflows import RepositoryWorkflow
from basstler.github.client import HttpMethod, RepositoryWrite
from basstler.github.repository import Repository
from basstler.github.states import CheckOutcome, ConclusionOutcome
from basstler.json_model import JSONModel, ValidatedJSONModel

# %% a run


class WorkflowRun(ValidatedJSONModel):
    """
    One run of a workflow.
    """

    identifier: Annotated[int, Field(alias="id")]
    """
    The run's own number, which its page is addressed by.
    """

    commit: Annotated[str, Field(alias="head_sha")]
    """
    The commit it ran on.
    """

    outcome: Annotated[ConclusionOutcome, Field(alias="conclusion")]
    """
    How it ended, :attr:`CheckOutcome.PENDING` while it runs.
    """

    @property
    def failed(self) -> bool:
        """:return: Whether it ended without succeeding."""
        return self.outcome not in {CheckOutcome.SUCCESS, CheckOutcome.PENDING}

    @property
    def has_result(self) -> bool:
        """
        :return: Whether it ran to its end, so it says whether its workflow works; a
            cancelled run, such as one a later run replaced, does not.
        """
        return self.outcome not in {CheckOutcome.PENDING, CheckOutcome.CANCELLED}


# %% the jobs it ran


@dataclass(frozen=True, kw_only=True)
class RunJob(JSONModel):
    """
    One job of a workflow run.
    """

    name: str
    """
    The job's name, as the run lists it.
    """

    outcome: CheckOutcome
    """
    How it ended, :attr:`CheckOutcome.PENDING` while it runs.
    """

    identifier: int
    """
    The job's own number, which is also its check run's.
    """

    @classmethod
    def from_json(cls, *, data: dict[str, Any]) -> RunJob:
        return cls(
            name=data["name"],
            outcome=CheckOutcome.from_conclusion(conclusion=data["conclusion"]),
            identifier=data["id"],
        )


@dataclass(frozen=True, kw_only=True)
class RunJobPage(JSONModel):
    """
    The jobs one workflow run lists, as many as one page holds.
    """

    jobs: list[RunJob]
    """
    The jobs, in the order the run lists them.
    """

    @classproperty
    def maximum_jobs_per_page(cls) -> int:
        """
        The most jobs GitHub lists on one page.
        """
        return 100

    @classmethod
    def path(cls, *, repository: Repository, run: int) -> str:
        """
        :param repository: The repository the run ran in.
        :param run: The run's own number.
        :return: The REST path listing its jobs.
        """
        return (
            f"{repository.workflow_run_path(run=run)}/jobs"
            f"?per_page={cls.maximum_jobs_per_page}"
        )

    @classmethod
    def from_json(cls, *, data: dict[str, Any]) -> RunJobPage:
        return cls(jobs=[RunJob.from_json(data=job) for job in data["jobs"]])


# %% starting a run


class WorkflowDispatch(RepositoryWorkflow, RepositoryWrite):
    """
    A request to run a workflow.
    """

    branch: Annotated[str, Field(alias="ref")]
    """
    The branch the workflow runs on.
    """

    @classproperty
    def method(cls) -> HttpMethod:
        return HttpMethod.POST

    @property
    def path(self) -> str:
        return self.repository.workflow_dispatch_path(workflow=self.workflow_path)
