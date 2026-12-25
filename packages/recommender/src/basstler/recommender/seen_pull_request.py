"""
What a look at GitHub says about the pull request of a piece of work.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated

from pydantic import AwareDatetime, Field

from basstler.github.head_commit import HasHeadCommit
from basstler.github.repository import PullRequestReference, Repository
from basstler.github.states import CombinedCheckState, RestPullRequestState
from basstler.github.wire_form import RepositoryFullName
from basstler.recommender.priority_policy import UNSET_LEFT_OUT, PolicySection
from basstler.recommender.private_inputs import CalendarDayText
from basstler.recommender.wording import CountedNoun, PlainDay
from basstler.recommender.work_reference import IssueReference, WorkReferenceText
from basstler.recommender.work_task import TaskKind

# %% the words of its checks

CHECK_WORDS: dict[CombinedCheckState | None, str] = {
    None: "checks not read",
    CombinedCheckState.SUCCESS: "checks passed",
    CombinedCheckState.FAILURE: "checks failed",
    CombinedCheckState.ERROR: "checks failed",
    CombinedCheckState.PENDING: "checks still running",
    CombinedCheckState.EXPECTED: "checks still running",
    CombinedCheckState.NOT_REPORTED: "no checks ran",
}
"""
What the page says of each verdict over the checks, ``None`` for one not read.
"""

# %% one pull request


class SeenPullRequest(HasHeadCommit, PolicySection):
    """
    A pull request as it was read.
    """

    repository: Annotated[Repository, RepositoryFullName()]
    """
    The repository it is opened on.
    """

    number: int
    """
    Its number there.
    """

    state: RestPullRequestState
    """
    Whether it is open.
    """

    read_at: AwareDatetime
    """
    When it was read.
    """

    title: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    Its title, ``None`` when nothing says.
    """

    is_draft: Annotated[bool, Field(exclude_if=lambda given: not given)] = False
    """
    Whether it is a draft.
    """

    was_merged: Annotated[bool, Field(exclude_if=lambda given: not given)] = False
    """
    Whether its changes landed.
    """

    merged_on: Annotated[date | None, CalendarDayText(), UNSET_LEFT_OUT] = None
    """
    The day it was merged, ``None`` when it was not or nothing says.
    """

    checks: Annotated[CombinedCheckState | None, UNSET_LEFT_OUT] = None
    """
    What its checks say, ``None`` while they were not read.
    """

    conflicts_with_base: Annotated[bool, Field(exclude_if=lambda given: not given)] = (
        False
    )
    """
    Whether GitHub was read saying that it conflicts with its base; nothing says that it
    does not.
    """

    changed_line_count: Annotated[int | None, UNSET_LEFT_OUT] = None
    """
    How many lines somebody wrote it adds and deletes together, ``None`` while that was
    not read.
    """

    unsent_comment_count: Annotated[int, Field(exclude_if=lambda given: not given)] = 0
    """
    How many comments of a review the owner began and never sent; only they can see
    these on GitHub.
    """

    has_owner_commit: Annotated[bool | None, UNSET_LEFT_OUT] = None
    """
    Whether the owner wrote a commit of it, ``None`` while that was not read.
    """

    @property
    def reference(self) -> PullRequestReference:
        """
        The pull request itself.
        """
        return PullRequestReference(repository=self.repository, number=self.number)

    @property
    def work_name(self) -> str:
        """
        The pull request as a piece of work of its own, named in lower case.
        """
        return WorkReferenceText().caseless_name_of(
            reference=IssueReference(repository=self.repository, number=self.number)
        )

    @property
    def is_open(self) -> bool:
        """
        Whether it still waits to be merged.
        """
        return self.state is RestPullRequestState.OPEN and not self.was_merged

    @property
    def needed_task_kind(self) -> TaskKind:
        """
        What the owner does next with it while it is open: what they wrote is sent
        first, then what is broken is mended, else it is read.
        """
        is_broken = self.conflicts_with_base or (
            self.checks is not None and self.checks.failed
        )
        if is_broken and self.unsent_comment_count == 0:
            return TaskKind.BUILD
        return TaskKind.REVIEW

    def state_text_on(self, *, day: date) -> str:
        """
        :param day: The day it is read on.
        :return: How it stands, in words, naming only what was read.
        """
        if self.was_merged:
            if self.merged_on is None:
                return "merged"
            return f"merged on {PlainDay(named_day=self.merged_on, day=day).text}"
        if not self.is_open:
            return "closed without a merge"
        words = ["open, a draft" if self.is_draft else "open"]
        if self.unsent_comment_count > 0:
            unsent = CountedNoun(count=self.unsent_comment_count, singular="comment")
            words.append(f"{unsent.text} of yours not sent yet")
        words.append(CHECK_WORDS[self.checks])
        if self.conflicts_with_base:
            words.append("conflicts with its base")
        return ", ".join(words)
