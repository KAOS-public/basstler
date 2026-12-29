"""
What an earlier run of a pull request's tests already passed, so that marking a draft
ready runs only what is left.

Usage:
    python -m basstler.github.earlier_tests describe --head <sha> --base <sha>
    python -m basstler.github.earlier_tests find --repository <owner/name> --run <id>
        --commit <sha> --tested <text>
    python -m basstler.github.earlier_tests confirm --repository <owner/name> --run <id>
        --earlier-run <id> --tested <text>
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Annotated

from cyclopts import App, Parameter, Token

from basstler.affected_tests import (
    PULL_REQUEST_UNREAD_FILE,
    Resolution,
    SuiteRun,
    SuiteSelection,
    append_to_summary,
)
from krrood.patterns.called_positionally import called_positionally
from basstler.git.commit import GitCommit
from basstler.github.client import GitHubReader, GitHubRestClient
from basstler.github.environment import GitHubActionsOutputVariable
from basstler.github.locations import SuiteWorkflowLocation
from basstler.github.repository import HasRepository, Repository
from basstler.github.repository_option import RepositoryArgument
from basstler.github.run_listing import RunListing
from basstler.github.states import CheckOutcome
from basstler.github.workflow_run import RunJob, RunJobPage
from basstler.github.workflows import Workflow
from basstler.package_map import Workspace
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its commands print through.
"""


class EarlierTestsOutput(StrEnum):
    """
    The outputs the commands give the tests workflow.
    """

    TESTED = "tested"
    """
    What the run tests, on one line.
    """

    RUN = "earlier_run"
    """
    The number of the earlier run that passed what this one leaves out.
    """

    RESOLUTIONS = "passed_resolutions"
    """
    The resolutions that run passed every shard of, separated by spaces.
    """


# %% what one run passed


@dataclass(frozen=True, kw_only=True)
class ShardedRun(HasRepository):
    """
    One run of the tests workflow, as far as its jobs have ended.
    """

    identifier: int
    """
    The run's own number.
    """

    jobs: tuple[RunJob, ...]
    """
    Its jobs.
    """

    @classmethod
    def read(
        cls, *, github: GitHubReader, repository: Repository, identifier: int
    ) -> ShardedRun:
        """
        :param github: What reads the run's jobs.
        :param repository: The repository it ran in.
        :param identifier: The run's own number.
        :return: The run.
        """
        page = RunJobPage.from_json(
            data=github.get(path=RunJobPage.path(repository=repository, run=identifier))
        )
        return cls(repository=repository, identifier=identifier, jobs=tuple(page.jobs))

    @classmethod
    def read_before(
        cls,
        *,
        github: GitHubReader,
        repository: Repository,
        run: int,
        commit: GitCommit,
    ) -> ShardedRun | None:
        """
        :param github: What reads the runs.
        :param repository: The repository.
        :param run: The number of the run to look before.
        :param commit: The pull request's head commit.
        :return: The last run of the tests on that commit before it, if any.
        """
        listing = RunListing.from_json(
            data=github.get(
                path=RunListing.pull_request_runs_path(
                    repository=repository, commit=commit
                )
            )
        ).select(workflow=SuiteWorkflowLocation.TESTS)
        earlier = [
            listed.identifier
            for listed in listing.workflow_runs
            if listed.identifier < run and listed.commit == commit.object_hash
        ]
        if not earlier:
            return None
        return cls.read(github=github, repository=repository, identifier=max(earlier))

    @staticmethod
    def shard_job_name_ending(*, resolution: Resolution, shard: int) -> str:
        """
        :param resolution: The versions the shard installs.
        :param shard: The shard's number.
        :return: What the name of its job ends with, after its Python's version.
        """
        return f" ({resolution.command_line_name} versions) / pytest (shard {shard})"

    def tested(self, *, description: str) -> bool:
        """
        :param description: What a run tests, as :func:`describe` writes it.
        :return: Whether this run recorded testing exactly that.
        """
        return any(description in job.step_names for job in self.jobs)

    def passed(self, *, resolution: Resolution, shard_count: int) -> bool:
        """
        :param resolution: The versions the shards install.
        :param shard_count: How many shards there are.
        :return: Whether each of them ran in this run and succeeded.
        """
        return all(
            self.outcomes_of(resolution=resolution, shard=shard)
            == {CheckOutcome.SUCCESS}
            for shard in range(shard_count)
        )

    def outcomes_of(self, *, resolution: Resolution, shard: int) -> set[CheckOutcome]:
        """
        :param resolution: The versions the shard installs.
        :param shard: The shard's number.
        :return: How its jobs in this run ended, empty when it has none.
        """
        ending = self.shard_job_name_ending(resolution=resolution, shard=shard)
        return {job.outcome for job in self.jobs if job.name.endswith(ending)}


def read_shard_count(*, one_shard: bool) -> int:
    """
    :param one_shard: Whether the first shard alone runs every chosen suite.
    :return: How many shards each Python runs, in the checkout this runs in.
    """
    if one_shard:
        return 1
    (shards,) = Workflow.at(path=SuiteWorkflowLocation.LINUX_TESTS).jobs
    return shards.instances


# %% the commands


@called_positionally
def commit_named(_: type, tokens: Sequence[Token]) -> GitCommit:
    """
    :param tokens: What the command line gives it.
    :return: The commit whose object hash was given.
    """
    (token,) = tokens
    return GitCommit(object_hash=token.value)


CommitArgument = Annotated[
    GitCommit, Parameter(converter=commit_named, n_tokens=1, accepts_keys=False)
]
"""
A commit given on the command line by its object hash.
"""

app = App(help=__doc__)
"""
The commands recording what a run tests and reading what an earlier one passed.
"""


@app.command
def describe(
    *,
    head: CommitArgument,
    base: CommitArgument,
    one_shard: bool = False,
    root: Path = Path(),
) -> None:
    """
    Write what a pull request's run tests as an output of the step.

    :param head: The pull request's head commit.
    :param base: The commit it is merged onto.
    :param one_shard: Whether the first shard alone runs every chosen suite.
    :param root: The workspace's root.
    """
    run = SuiteRun(workspace=Workspace(root=root.resolve()))
    selection = SuiteSelection.since(
        revision=base, run=run, unread_file=PULL_REQUEST_UNREAD_FILE
    )
    suites = " ".join(
        run.suite_directory(suite=suite).as_posix() for suite in selection.chosen_suites
    )
    GitHubActionsOutputVariable.OUTPUT.append(
        name=EarlierTestsOutput.TESTED,
        value=(
            f"Tests {head.object_hash} on {base.object_hash} in {read_shard_count(one_shard=one_shard)} "
            f"shard(s): {suites or 'no suite'}"
        ),
    )


@app.command
def find(
    *,
    repository: RepositoryArgument,
    run: int,
    commit: CommitArgument,
    tested: str,
    one_shard: bool = False,
) -> None:
    """
    Write the last run on the same commit, and the resolutions it passed, as outputs of
    the step; nothing when it tested anything else or passed none.

    :param repository: The repository, as ``owner/name``.
    :param run: This run's own number.
    :param commit: The pull request's head commit.
    :param tested: What this run tests, as :func:`describe` wrote it.
    :param one_shard: Whether the first shard alone runs every chosen suite.
    """
    earlier = ShardedRun.read_before(
        github=GitHubRestClient(), repository=repository, run=run, commit=commit
    )
    if earlier is None or not tested or not earlier.tested(description=tested):
        logger.info("No earlier run tested the same: every shard runs.")
        return
    shard_count = read_shard_count(one_shard=one_shard)
    passed = [
        resolution.command_line_name
        for resolution in Resolution
        if earlier.passed(resolution=resolution, shard_count=shard_count)
    ]
    if not passed:
        logger.info(f"Run {earlier.identifier} passed no Python: every shard runs.")
        return
    output = GitHubActionsOutputVariable.OUTPUT
    output.append(name=EarlierTestsOutput.RUN, value=str(earlier.identifier))
    output.append(name=EarlierTestsOutput.RESOLUTIONS, value=" ".join(passed))


@app.command
def confirm(
    *,
    repository: RepositoryArgument,
    run: int,
    earlier_run: int,
    tested: str,
    one_shard: bool = False,
) -> None:
    """
    Name the run that passed each resolution, here and in the job summary, and fail when
    neither this run nor the earlier one passed every shard of one.

    :param repository: The repository, as ``owner/name``.
    :param run: This run's own number.
    :param earlier_run: The number of the run whose passes this one relies on.
    :param tested: What this run tests, as :func:`describe` wrote it.
    :param one_shard: Whether the first shard alone runs every chosen suite.
    """
    github = GitHubRestClient()
    runs = [ShardedRun.read(github=github, repository=repository, identifier=run)]
    earlier = ShardedRun.read(
        github=github, repository=repository, identifier=earlier_run
    )
    if tested and earlier.tested(description=tested):
        runs.append(earlier)
    shard_count = read_shard_count(one_shard=one_shard)
    unpassed = []
    for resolution in Resolution:
        name = resolution.command_line_name
        passing = next(
            (
                repository.workflow_run_url(run=candidate.identifier)
                for candidate in runs
                if candidate.passed(resolution=resolution, shard_count=shard_count)
            ),
            None,
        )
        if passing is None:
            unpassed.append(name)
        report = f"The {name} versions: {passing or 'not passed'}"
        logger.info(report)
        append_to_summary(f"- {report}\n")
    if unpassed:
        sys.exit(f"No run passed every shard of: {', '.join(unpassed)}")


if __name__ == "__main__":
    app()
