"""
Reading a repository's plans, pull requests and branches as its waits need them.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from basstler.git.branch import Branch
from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.github.login_lending import GitHubLoginLendingRunner
from basstler.github.pull_request_source import PullRequestSource
from basstler.github.repository import GitHubAddress, Repository
from basstler.plan.dependencies import DependencyResolver
from basstler.plan.item_bootstrap.exceptions import NotesBranchUnavailableError
from basstler.plan.other_repository_plans import NotesBranchPlansReader
from basstler.plan.waits.graph import WaitGraph
from basstler.plan.waits.work_activity import WorkActivity

# %% the branches


@dataclass(frozen=True, kw_only=True)
class BranchCommitTimes:
    """
    When each branch of a repository got its last commit.
    """

    git: GitCommandRunner
    """
    An empty directory of its own to fetch the branches' last commits into.
    """

    def read(self, *, remote_url: str) -> dict[str, datetime]:
        """
        :param remote_url: Where the repository is fetched from.
        :return: The time of each branch's last commit, by the branch's name.
        """
        self.git.run("init", GitOption.QUIET)
        self.git.run(
            "fetch",
            GitOption.QUIET,
            GitOption.NO_TAGS,
            GitOption.LATEST_COMMIT_ONLY,
            GitOption.WITHOUT_FILE_CONTENTS,
            remote_url,
            f"+{Branch.namespace}/*:{Branch.namespace}/*",
        )
        listed = self.git.run(
            "for-each-ref",
            GitOption.COMMIT_TIME_AND_REFERENCE_FORMAT,
            Branch.namespace,
        )
        return {
            reference.removeprefix(f"{Branch.namespace}/"): datetime.fromtimestamp(
                int(committed), UTC
            )
            for committed, reference in (line.split() for line in listed.splitlines())
        }


# %% everything the waits need


@dataclass(frozen=True, kw_only=True)
class WaitReader:
    """
    Reads the waits of the plans one repository's notes hold.
    """

    repository: Repository
    """
    The repository whose items are followed.
    """

    notes_repository: Repository
    """
    The repository whose notes hold the plans.
    """

    notes_branch_name: str
    """
    The branch the plans are kept on.
    """

    pull_requests: PullRequestSource
    """
    Where the state of the items' pull requests is read.
    """

    scratch: Path
    """
    An empty directory to fetch into, which the waits read keep reading the plans from.
    """

    remote_root: str = GitHubAddress.WEB
    """
    Where repositories are fetched from, as :meth:`Repository.clone_url_under` takes it.
    """

    def read(self) -> WaitGraph:
        """
        :return: The waits as they stand now; a pull request of another repository is
            not read.
        :raises NotesBranchUnavailableError: If the plans cannot be fetched.
        """
        plan_directory = NotesBranchPlansReader(
            scratch=self.scratch / "notes",
            notes_branch_name=self.notes_branch_name,
            remote_root=self.remote_root,
        ).read(repository=self.notes_repository)
        if plan_directory is None:
            raise NotesBranchUnavailableError(
                detail=f"{self.notes_repository} has no {self.notes_branch_name}"
            )
        references = dict.fromkeys(
            reference
            for plan in plan_directory.every_plan()
            for reference in DependencyResolver(
                plan=plan, plan_directory=plan_directory
            ).pull_request_references
            if reference.repository == self.repository
        )
        branches = self.scratch / "branches"
        branches.mkdir()
        return WaitGraph.read(
            plan_directory=plan_directory,
            activity=WorkActivity(
                followed_repository=self.repository,
                live_pull_requests=self.pull_requests.live_pull_requests_of(
                    references=references
                ),
                last_commit_times=BranchCommitTimes(
                    git=GitHubLoginLendingRunner(working_directory=branches)
                ).read(
                    remote_url=self.repository.clone_url_under(root=self.remote_root)
                ),
                read_at=datetime.now(UTC),
            ),
        )
