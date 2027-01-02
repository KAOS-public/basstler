"""
The workflow runs a repository's branch has had, read from GitHub.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Annotated
from urllib.parse import urlencode

from pydantic import Field

from basstler.git.branch import Branch
from basstler.git.commit import GitCommit
from basstler.github.client import (
    GitHubReader,
)
from basstler.github.repository import Repository
from basstler.github.states import CheckOutcome
from basstler.github.web_url import HasWebUrl
from basstler.github.workflow_run import WorkflowRun
from basstler.github.workflows import TriggerEvent
from basstler.json_model import ValidatedJSONModel
from basstler.standard_streams import StandardStreamHandler
from basstler.locations import ActionsWorkflowFile

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""

MAXIMUM_RUNS_PER_PAGE = 100
"""
The most runs GitHub lists on one page.
"""

# %% the runs that confirm a step


class ListedRun(WorkflowRun, HasWebUrl):
    """
    One run, as a repository's run listing describes it.
    """

    workflow_file_path: Annotated[Path, Field(alias="path")]
    """
    The workflow file it ran, relative to its repository's root.
    """

    created_at: datetime
    """
    When it was started.
    """


class RunListing(ValidatedJSONModel):
    """
    The latest runs a repository lists for one query, newest first.
    """

    workflow_runs: list[ListedRun]
    """
    The runs.
    """

    @staticmethod
    def path(
        *,
        branch: Branch[Repository],
    ) -> str:
        """
        :param branch: The branch the runs ran on.
        :return: The REST path listing its repository's latest runs on it.
        """
        query = urlencode({"branch": branch.name, "per_page": MAXIMUM_RUNS_PER_PAGE})
        return branch.repository.workflow_run_listing_path(query=query)

    @staticmethod
    def workflow_path(
        *,
        repository: Repository,
        workflow: ActionsWorkflowFile,
        number_of_runs: int = 10,
    ) -> str:
        """
        :param repository: The repository.
        :param workflow: One of its workflows.
        :param number_of_runs: The most runs to list.
        :return: The REST path listing the workflow's latest runs on any branch.
        """
        return repository.single_workflow_run_listing_path(
            workflow=workflow, query=urlencode({"per_page": number_of_runs})
        )

    @staticmethod
    def latest_scheduled_run_path(
        *, repository: Repository, workflow: ActionsWorkflowFile
    ) -> str:
        """
        :param repository: The repository.
        :param workflow: One of its workflows.
        :return: The REST path listing only the workflow's latest run that its schedule
            started.
        """
        query = urlencode({"event": TriggerEvent.SCHEDULE, "per_page": 1})
        return repository.single_workflow_run_listing_path(
            workflow=workflow, query=query
        )

    @staticmethod
    def pull_request_runs_path(*, repository: Repository, commit: GitCommit) -> str:
        """
        :param repository: The repository.
        :param commit: The head commit of a pull request.
        :return: The REST path listing the latest runs its pull requests started on it.
        """
        query = urlencode(
            {
                "head_sha": commit.object_hash,
                "event": TriggerEvent.PULL_REQUEST,
                "per_page": MAXIMUM_RUNS_PER_PAGE,
            }
        )
        return repository.workflow_run_listing_path(query=query)

    @classmethod
    def read(
        cls, *, client: GitHubReader, repository: Repository, branch_name: str
    ) -> RunListing:
        """
        :param client: What reads the listing.
        :param repository: The repository.
        :param branch_name: The name of the branch the runs ran on.
        :return: The listing.
        """
        return cls.from_json(
            data=client.get(
                path=cls.path(branch=Branch(repository=repository, name=branch_name))
            )
        )

    def run_for_commit(self, *, commit: GitCommit) -> ListedRun | None:
        """
        :param commit: The commit a run was started for.
        :return: The latest run started for it, ``None`` when none was.
        """
        return next((run for run in self.workflow_runs if run.commit == commit), None)

    def select(self, *, workflow: ActionsWorkflowFile) -> RunListing:
        """
        :param workflow: The workflow.
        :return: The listing of its runs alone.
        """
        return RunListing(
            workflow_runs=[
                run for run in self.workflow_runs if run.workflow_file_path == workflow
            ]
        )

    def count(self, *, outcome: CheckOutcome) -> int:
        """
        :param outcome: How a run ended.
        :return: How many listed runs ended so.
        """
        return sum(run.outcome is outcome for run in self.workflow_runs)

    def latest(self, *, workflow: ActionsWorkflowFile) -> ListedRun | None:
        """
        :param workflow: The workflow.
        :return: Its latest run, ``None`` when the listing holds none.
        """
        return next(
            (run for run in self.workflow_runs if run.workflow_file_path == workflow),
            None,
        )

    def deciding_run(
        self, *, workflow: ActionsWorkflowFile, not_before: datetime | None = None
    ) -> ListedRun | None:
        """
        :param workflow: The workflow.
        :param not_before: When what the workflow needs last changed, ``None`` when not
            known.
        :return: Its latest run that ended, which tells whether it works; ``None`` when
            there is none, or when a newer run goes on and this one was cancelled or
            started before *not_before*.
        """
        runs = self.select(workflow=workflow).workflow_runs
        ended = next(
            (run for run in runs if run.outcome is not CheckOutcome.PENDING), None
        )
        if ended is None or ended == runs[0]:
            return ended
        is_outdated = not_before is not None and ended.created_at < not_before
        if is_outdated or ended.outcome is CheckOutcome.CANCELLED:
            return None
        return ended

    def latest_success(self, *, workflow: ActionsWorkflowFile) -> ListedRun | None:
        """
        :param workflow: The workflow.
        :return: Its latest run that succeeded, ``None`` when the listing holds none.
        """
        return next(
            (
                run
                for run in self.workflow_runs
                if run.workflow_file_path == workflow
                and run.outcome is CheckOutcome.SUCCESS
            ),
            None,
        )
