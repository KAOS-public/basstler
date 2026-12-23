"""
Open pull requests of a scratch fork, with real branches and recorded checks.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime

from basstler.github.pull_request_models import CheckResult, CheckStatus
from basstler.github.repository_access import CommitCheckReader
from basstler.github.rest_models import PullRequestEnd
from basstler.github.states import CheckOutcome, RestPullRequestState
from basstler.open_pull_requests.examination import ExaminedPullRequest
from basstler.open_pull_requests.groups import SortedPullRequest
from basstler.open_pull_requests.model import OpenPile, OpenPullRequest
from basstler.open_pull_requests.sorting import PullRequestSorter

from basstler_testing.fork_checkout import UPSTREAM_BASE, ForkCheckout

from ..pull_request_stack.listed_pull_requests import STACK_REPOSITORY

# %% checks

PASSED_CHECK = CheckResult(name="pytest", outcome=CheckOutcome.SUCCESS, target_url="")
"""
The check every pull request of the scene has passed unless told otherwise.
"""


@dataclass(frozen=True, kw_only=True)
class KnownChecks(CommitCheckReader):
    """
    Answers with the checks given for a commit, :data:`PASSED_CHECK` for any other.
    """

    results: Mapping[str, list[CheckResult]]
    """
    The checks of the commits that have others.
    """

    def check_status(self, *, commit: str) -> CheckStatus | None:
        return CheckStatus.over(results=self.results.get(commit, [PASSED_CHECK]))


# %% the pull requests


@dataclass(kw_only=True)
class OpenedPile:
    """
    A scratch fork whose branches are opened as pull requests one by one.
    """

    checkout: ForkCheckout
    """
    The clone holding the branches.
    """

    pull_requests: list[OpenPullRequest] = field(default_factory=list)
    """
    The pull requests opened so far.
    """

    results: dict[str, list[CheckResult]] = field(default_factory=dict)
    """
    The checks of the commits that have others than :data:`PASSED_CHECK`.
    """

    def write(self, *, branch: str, start: str, files: Mapping[str, str]) -> str:
        """
        :param branch: The branch to commit on, created at *start* when it is new.
        :param start: A branch.
        :param files: The text to write into each file.
        :return: The branch's new commit.
        """
        exists = self.checkout.run_git("branch", "--list", branch)
        self.checkout.run_git(
            "checkout", "--quiet", *([branch] if exists else ["-b", branch, start])
        )
        for name, content in files.items():
            (self.checkout.project_root / name).parent.mkdir(
                parents=True, exist_ok=True
            )
            self.checkout.commit(name=name, content=content)
        return self.checkout.run_git("rev-parse", "HEAD")

    def land(self, *, files: Mapping[str, str]) -> str:
        """
        :param files: The text to write into each file of the default branch.
        :return: The default branch's new commit.
        """
        return self.write(branch=UPSTREAM_BASE, start=UPSTREAM_BASE, files=files)

    def merge(self, *, branch: str, others: list[str]) -> None:
        """
        :param branch: A branch.
        :param others: The branches merged into it.
        """
        self.checkout.run_git("checkout", "--quiet", branch)
        for other in others:
            self.checkout.run_git("merge", "--quiet", "--no-ff", "--no-edit", other)

    def add_pull_request(
        self,
        *,
        branch: str,
        base: str = UPSTREAM_BASE,
        description: str | None = None,
        checks: list[CheckResult] | None = None,
    ) -> OpenPullRequest:
        """
        :param branch: The branch it is opened from.
        :param base: The branch it is opened on.
        :param description: What it says about itself.
        :param checks: The checks on its head, :data:`PASSED_CHECK` alone when not given.
        :return: The new pull request.
        """
        number = len(self.pull_requests) + 1
        pull_request = OpenPullRequest(
            number=number,
            web_url=STACK_REPOSITORY.pull_request_url(number=number),
            head=self._end(name=branch),
            base=self._end(name=base),
            title=f"Work on {branch}",
            state=RestPullRequestState.OPEN,
            merged_at=None,
            created_at=datetime(2026, 12, 1, tzinfo=UTC),
            description=description,
        )
        self.pull_requests.append(pull_request)
        if checks is not None:
            self.results[pull_request.head.commit] = checks
        return pull_request

    def _end(self, *, name: str) -> PullRequestEnd:
        """
        :param name: A branch.
        :return: It at its commit.
        """
        return PullRequestEnd(
            repository=STACK_REPOSITORY,
            name=name,
            commit=self.checkout.run_git("rev-parse", name),
        )

    @property
    def pile(self) -> OpenPile:
        """
        The pull requests opened so far.
        """
        return OpenPile(
            git=self.checkout.git,
            pull_requests=tuple(self.pull_requests),
            default_branch=self._end(name=UPSTREAM_BASE),
            checks=KnownChecks(results=self.results),
        )

    def sorted(self, *, pull_request: OpenPullRequest) -> SortedPullRequest:
        """
        :param pull_request: One of the pull requests.
        :return: It in its group.
        """
        return PullRequestSorter().sort_one(
            examined=ExaminedPullRequest(pull_request=pull_request, pile=self.pile)
        )
