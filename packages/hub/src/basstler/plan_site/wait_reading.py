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
from basstler.plan.dependencies import DependencyResolver, PlanDirectory
from basstler.plan.item_bootstrap.exceptions import NotesBranchUnavailableError
from basstler.plan.item_live_state import ConflictSource, MergeProbeConflicts
from basstler.plan.other_repository_plans import NotesBranchPlansReader
from basstler.plan_site.__main__ import HubSite
from basstler.recommender.wait_report import WaitReport
from basstler.recommender.waits import Waits
from basstler.recommender.work_activity import WorkActivity

# %% the branches


@dataclass(frozen=True, kw_only=True)
class FetchedBranches:
    """
    Every branch of a repository as it stood at one moment.
    """

    git: GitCommandRunner
    """
    The directory of their own the branches were fetched into.
    """

    @classmethod
    def fetch(cls, *, remote_url: str, directory: Path) -> FetchedBranches:
        """
        :param remote_url: Where the repository is fetched from.
        :param directory: An empty directory to fetch into.
        :return: Its branches, with their history.
        """
        git = GitHubLoginLendingRunner(working_directory=directory)
        git.run("init", GitOption.QUIET)
        git.run(
            "fetch",
            GitOption.QUIET,
            GitOption.NO_TAGS,
            remote_url,
            f"+{Branch.namespace}/*:{Branch.namespace}/*",
        )
        return cls(git=git)

    @property
    def conflicts(self) -> ConflictSource:
        """
        The conflicts of one of the branches with another, by merging both here.
        """
        return MergeProbeConflicts(
            project_root=self.git.working_directory,
            remote=self.git.working_directory.as_posix(),
        )

    def last_commit_times(self) -> dict[str, datetime]:
        """
        :return: The time of each branch's last commit, by the branch's name.
        """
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

    def read(self) -> WaitReport:
        """
        :return: What holds the open items up now, against the owner's own limit.
        :raises NotesBranchUnavailableError: If the plans cannot be fetched.
        :raises pydantic.ValidationError: If the notes' priority policy breaks a rule of
            the policy.
        """
        waits = self.read_waits()
        return WaitReport(
            waits=waits,
            repository=self.repository,
            review_queue=waits.review_queue(
                awaiting_review_limit=self.read_awaiting_review_limit()
            ),
        )

    def read_waits(self) -> Waits:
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
        return Waits.read(
            plan_directory=plan_directory,
            activity=self.read_activity(plan_directory=plan_directory),
        )

    def read_activity(self, *, plan_directory: PlanDirectory) -> WorkActivity:
        """
        :param plan_directory: The plans whose items' pull requests are read.
        :return: The state of the followed repository's pull requests and branches now.
        """
        references = dict.fromkeys(
            reference
            for plan in plan_directory.every_plan()
            for reference in DependencyResolver(
                plan=plan, plan_directory=plan_directory
            ).pull_request_references
            if reference.repository == self.repository
        )
        directory = self.scratch / "branches"
        directory.mkdir()
        branches = FetchedBranches.fetch(
            remote_url=self.repository.clone_url_under(root=self.remote_root),
            directory=directory,
        )
        return WorkActivity(
            followed_repository=self.repository,
            live_pull_requests=self.pull_requests.live_pull_requests_of(
                references=references
            ),
            last_commit_times=branches.last_commit_times(),
            conflict_source=branches.conflicts,
            read_at=datetime.now(UTC),
        )

    def read_awaiting_review_limit(self) -> int | None:
        """
        :return: The most pull requests the priority policy of the notes lets wait for
            review while new work starts, ``None`` when they hold no policy.
        """
        policy = HubSite.read_priority_policy(
            registry=self.notes_repository, remote_root=self.remote_root
        )
        return None if policy is None else policy.awaiting_review_limit
