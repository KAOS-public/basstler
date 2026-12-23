"""
Sorting every open pull request, and what is left to answer afterwards.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property

from basstler.open_pull_requests.examination import ExaminedPullRequest
from basstler.open_pull_requests.groups import (
    AnswerCount,
    PileGroup,
    SortedPullRequest,
)
from basstler.open_pull_requests.model import OpenPile
from basstler.open_pull_requests.rules import (
    AbandonedBaseRule,
    AlreadyThereRule,
    NeverMergesRule,
    OvertakenRule,
    ReadyRule,
    SessionCanFinishRule,
    SortingRule,
    TooLargeRule,
    WaitsRule,
)

# %% sorting


@dataclass(frozen=True, kw_only=True)
class PullRequestSorter:
    """
    Puts each open pull request into the group of the first rule that applies.
    """

    rules: tuple[SortingRule, ...] = (
        AlreadyThereRule(),
        NeverMergesRule(),
        WaitsRule(),
        AbandonedBaseRule(),
        OvertakenRule(),
        TooLargeRule(),
        SessionCanFinishRule(),
        ReadyRule(),
    )
    """
    The rules in the order they are asked; the last one always applies.
    """

    def sort(self, *, pile: OpenPile) -> SortedPile:
        """
        :param pile: The open pull requests.
        :return: Each in its group.
        """
        return SortedPile(
            pull_requests=tuple(
                self.sort_one(
                    examined=ExaminedPullRequest(pull_request=pull_request, pile=pile)
                )
                for pull_request in pile.pull_requests
            )
        )

    def sort_one(self, *, examined: ExaminedPullRequest) -> SortedPullRequest:
        """
        :param examined: An open pull request.
        :return: It in its group.
        """
        pull_request = examined.pull_request
        finding = next(
            finding
            for rule in self.rules
            if (finding := rule.find(examined=examined)) is not None
        )
        ancestors = examined.pile.ancestors_of(pull_request=pull_request)
        return SortedPullRequest(
            number=pull_request.number,
            title=pull_request.title,
            web_url=pull_request.web_url,
            created_at=pull_request.created_at,
            head_commit=pull_request.head.commit,
            line_count=examined.change.line_count,
            group=finding.group,
            evidence=finding.evidence,
            waits_for=tuple(ancestor.number for ancestor in ancestors),
        )


# %% the sorted pile


@dataclass(frozen=True, kw_only=True)
class GroupRelease:
    """
    What settling every member of a group lets go.
    """

    member_count: int
    """
    The members, which leave the pile.
    """

    next_count: int
    """
    The pull requests that then wait for nothing any more.
    """

    later_count: int
    """
    The pull requests that still wait for those.
    """


@dataclass(frozen=True, kw_only=True)
class SortedPile:
    """
    Every open pull request in its group.
    """

    pull_requests: tuple[SortedPullRequest, ...]
    """
    The pull requests.
    """

    def members(self, *, group: PileGroup) -> tuple[SortedPullRequest, ...]:
        """
        :param group: A group.
        :return: Its pull requests, the one that frees the most lines first.
        """
        return tuple(
            sorted(
                (one for one in self.pull_requests if one.group is group),
                key=lambda one: (-self.freed_line_count(pull_request=one), one.number),
            )
        )

    @cached_property
    def waiting_by_end(self) -> dict[int, tuple[SortedPullRequest, ...]]:
        """
        By the number of a pull request that waits for none, those behind it.
        """
        waiting: dict[int, tuple[SortedPullRequest, ...]] = {}
        for one in self.pull_requests:
            if one.group is PileGroup.WAITS:
                end = one.waits_for[-1]
                waiting[end] = (*waiting.get(end, ()), one)
        return waiting

    def waiting_for(
        self, *, pull_request: SortedPullRequest
    ) -> tuple[SortedPullRequest, ...]:
        """
        :param pull_request: A pull request.
        :return: Those at whose chain's end it is.
        """
        return self.waiting_by_end.get(pull_request.number, ())

    def freed_line_count(self, *, pull_request: SortedPullRequest) -> int:
        """
        :param pull_request: A pull request.
        :return: Its lines and those of everything that waits for it.
        """
        return sum(
            one.line_count
            for one in (pull_request, *self.waiting_for(pull_request=pull_request))
        )

    def release(self, *, group: PileGroup) -> GroupRelease:
        """
        :param group: A group with members.
        :return: What settling all its members lets go.
        """
        numbers = {one.number for one in self.members(group=group)}
        waiting = [
            one
            for one in self.pull_requests
            if one.group is PileGroup.WAITS and one.waits_for[-1] in numbers
        ]
        next_count = sum(numbers.issuperset(one.waits_for) for one in waiting)
        return GroupRelease(
            member_count=len(numbers),
            next_count=next_count,
            later_count=len(waiting) - next_count,
        )

    @cached_property
    def groups(self) -> tuple[PileGroup, ...]:
        """
        The groups that have members, the one that frees the most lines first and those
        that only wait last.
        """
        return tuple(
            sorted(
                (group for group in PileGroup if self.members(group=group)),
                key=lambda group: (
                    group is PileGroup.WAITS,
                    -self.freed_in(group=group),
                ),
            )
        )

    def freed_in(self, *, group: PileGroup) -> int:
        """
        :param group: A group.
        :return: The lines freed by settling all its members.
        """
        return sum(
            self.freed_line_count(pull_request=one) for one in self.members(group=group)
        )

    @property
    def line_count(self) -> int:
        """
        The changed lines of the whole pile.
        """
        return sum(one.line_count for one in self.pull_requests)

    @property
    def answer_count(self) -> int:
        """
        How many answers settle the whole pile.
        """
        return sum(self.answers_in(group=group) for group in self.groups)

    def answers_in(self, *, group: PileGroup) -> int:
        """
        :param group: A group with members.
        :return: How many answers settle it.
        """
        match group.answers:
            case AnswerCount.NONE:
                return 0
            case AnswerCount.ONE_FOR_ALL:
                return 1
        return len(self.members(group=group))
