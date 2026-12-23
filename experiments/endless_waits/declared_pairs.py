"""
Which merged pull requests of basstler belong to items one of which declared the other.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from plan_history import ItemHistory
from pull_requests import ListedPullRequest, PullRequestListing

# %% one pair


@dataclass(frozen=True, kw_only=True, order=True)
class PullRequestPair:
    """
    Two merged pull requests, by their numbers.
    """

    later: int
    """
    The one whose item declared the dependency.
    """

    earlier: int
    """
    The one whose item was depended on.
    """


# %% why a declared dependency is or is not measured


class PairStanding(StrEnum):
    """
    What keeps a declared dependency from being measured, if anything.
    """

    MEASURED = "both merged"
    """
    Both pull requests merged, the later one after the earlier.
    """

    OTHER_REPOSITORY = "of another repository"
    """
    One of the two items is not basstler's.
    """

    LATER_NOT_STARTED = "the later item has no pull request"
    """
    Nothing was written yet that could use the dependency.
    """

    EARLIER_WITHOUT_PULL_REQUEST = "the dependency has no pull request"
    """
    It names a plan, an unknown item, or an item that has none.
    """

    SAME_PULL_REQUEST = "both items share one pull request"
    """
    The two landed as one.
    """

    NOT_BOTH_MERGED = "not both merged"
    """
    One of the two is open or was closed.
    """

    WITHDRAWN = "withdrawn before the dependency merged"
    """
    The plan had dropped it by then.
    """

    LATER_MERGED_FIRST = "the later item merged first"
    """
    The dependency did not hold it.
    """


# %% all of them


@dataclass(frozen=True, kw_only=True)
class DeclaredPairs:
    """
    Every dependency the plans of basstler ever declared.
    """

    items: dict[str, ItemHistory]
    """
    The history of every item, by its key.
    """

    listing: PullRequestListing
    """
    The pull requests of basstler.
    """

    repository_name: str = "basstler"
    """
    The repository's name without its owner, which changed twice.
    """

    pairs: dict[PullRequestPair, list[tuple[str, str]]] = field(
        init=False, default_factory=dict
    )
    """
    The measured pairs, each with the keys of the items behind it.
    """

    withdrawn_pairs: dict[PullRequestPair, datetime] = field(
        init=False, default_factory=dict
    )
    """
    The merged pairs whose dependency the plan dropped before it merged, each with when.
    """

    standings: Counter[PairStanding] = field(init=False, default_factory=Counter)
    """
    How many declared dependencies have each standing.
    """

    def __post_init__(self) -> None:
        """
        Sort every declared dependency by its standing.
        """
        for history in self.items.values():
            for dependency_key in sorted(
                {key for version in history.versions for key in version.dependency_keys}
            ):
                standing = self.standing_of(
                    history=history, dependency_key=dependency_key
                )
                self.standings[standing] += 1
                if standing not in (PairStanding.MEASURED, PairStanding.WITHDRAWN):
                    continue
                pair = PullRequestPair(
                    later=history.pull_request_number,
                    earlier=self.items[dependency_key].pull_request_number,
                )
                if standing is PairStanding.MEASURED:
                    self.pairs.setdefault(pair, []).append(
                        (history.key, dependency_key)
                    )
                    continue
                self.withdrawn_pairs[pair] = max(
                    version.replaced_at
                    for version in history.versions_naming(
                        dependency_key=dependency_key
                    )
                )

    def is_elsewhere(self, *, key: str) -> bool:
        """
        :param key: An item.
        :return: Whether it is known to belong to another repository.
        """
        history = self.items.get(key)
        return (
            history is not None
            and history.latest.repository.name != self.repository_name
        )

    def pull_request_of(self, *, key: str) -> ListedPullRequest | None:
        """
        :param key: An item.
        :return: Its pull request, ``None`` when it has none.
        """
        history = self.items.get(key)
        if history is None or history.pull_request_number is None:
            return None
        return self.listing.by_number.get(history.pull_request_number)

    def standing_of(self, *, history: ItemHistory, dependency_key: str) -> PairStanding:
        """
        :param history: An item.
        :param dependency_key: Something it declared at some time.
        :return: Whether the two can be measured, and if not, why.
        """
        if self.is_elsewhere(key=history.key) or self.is_elsewhere(key=dependency_key):
            return PairStanding.OTHER_REPOSITORY
        later = self.pull_request_of(key=history.key)
        earlier = self.pull_request_of(key=dependency_key)
        if later is None:
            return PairStanding.LATER_NOT_STARTED
        if earlier is None:
            return PairStanding.EARLIER_WITHOUT_PULL_REQUEST
        if later.number == earlier.number:
            return PairStanding.SAME_PULL_REQUEST
        if later.merged_at is None or earlier.merged_at is None:
            return PairStanding.NOT_BOTH_MERGED
        if not any(
            version.was_in_force_after(moment=earlier.merged_at)
            for version in history.versions_naming(dependency_key=dependency_key)
        ):
            return PairStanding.WITHDRAWN
        if later.merged_at < earlier.merged_at:
            return PairStanding.LATER_MERGED_FIRST
        return PairStanding.MEASURED
