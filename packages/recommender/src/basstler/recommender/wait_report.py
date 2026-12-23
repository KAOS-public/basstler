"""
The ends of the waits as text for a terminal, and as data.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import StrEnum
from functools import cached_property
from typing import Any

from basstler.github.repository import Repository
from basstler.json_model import JSONSerializable
from basstler.recommender.review_queue import ReviewQueue
from basstler.recommender.wait_end import WaitEnd, WaitEndKind
from basstler.recommender.waits import BuildableItem, Waits

# %% who ends a wait


class WaitMover(StrEnum):
    """
    Who has to move for a wait to end, by the words a reader sees.
    """

    YOU = "you"
    """
    A review or an answer only its owner gives.
    """

    ANY_SESSION = "any session, once told to"
    """
    Work nobody does now.
    """

    NOBODY = "nobody: change the plan"
    """
    It never ends unless the plan is changed.
    """

    ALREADY_MOVING = "already moving"
    """
    Work under way, here or in another repository.
    """

    @classmethod
    def of_kind(cls, *, kind: WaitEndKind) -> WaitMover:
        """
        :param kind: The kind of end.
        :return: Who has to move for it.
        """
        match kind:
            case WaitEndKind.AWAITING_REVIEW | WaitEndKind.AWAITING_ANSWER:
                return cls.YOU
            case WaitEndKind.NOT_STARTED | WaitEndKind.STALLED:
                return cls.ANY_SESSION
            case WaitEndKind.BEING_BUILT | WaitEndKind.ELSEWHERE:
                return cls.ALREADY_MOVING
        return cls.NOBODY


# %% the summary


@dataclass(frozen=True, kw_only=True)
class WaitReport(JSONSerializable):
    """
    What holds the open items up, the end freeing the most first.
    """

    waits: Waits
    """
    The waits reported on.
    """

    repository: Repository
    """
    The repository whose items are followed.
    """

    review_queue: ReviewQueue
    """
    The owner's pull requests left for review, against the owner's own limit.
    """

    @cached_property
    def ends(self) -> list[WaitEnd]:
        """
        Every end, in the order :meth:`Waits.ends` ranks them.
        """
        return self.waits.ends()

    @cached_property
    def buildable_items(self) -> list[BuildableItem]:
        """
        The held items a session could begin on branches that have not landed.
        """
        return self.waits.buildable_items()

    @cached_property
    def held_items_by_kind(self) -> dict[WaitEndKind, frozenset[str]]:
        """
        The items with an end of each kind.
        """
        return {
            kind: frozenset().union(
                *(end.held_items for end in self.ends if end.kind is kind)
            )
            for kind in WaitEndKind
        }

    @cached_property
    def held_items_by_mover(self) -> dict[WaitMover, frozenset[str]]:
        """
        The items waiting on each one who has to move.
        """
        return {
            mover: frozenset().union(
                *(
                    held
                    for kind, held in self.held_items_by_kind.items()
                    if WaitMover.of_kind(kind=kind) is mover
                )
            )
            for mover in WaitMover
        }

    @property
    def items_worked_on_by_nobody(self) -> frozenset[str]:
        """
        The items with at least one end nobody works on.
        """
        return frozenset().union(
            *(
                held
                for kind, held in self.held_items_by_kind.items()
                if kind.is_worked_on_by_nobody
            )
        )

    @property
    def stuck_items(self) -> frozenset[str]:
        """
        The items with at least one end that stopped, rather than one only next in the
        backlog.
        """
        return frozenset().union(
            *(held for kind, held in self.held_items_by_kind.items() if kind.is_stuck)
        )

    def held_by_the_largest(self, *, count: int) -> frozenset[str]:
        """
        :param count: How many of the ends holding the most to take.
        :return: The items they hold together.
        """
        holding_most = sorted(
            self.ends, key=lambda end: (-len(end.held_items), end.names)
        )
        return frozenset().union(*(end.held_items for end in holding_most[:count]))

    @staticmethod
    def mover_of(end: WaitEnd) -> WaitMover:
        """
        :param end: An end of the report.
        :return: Who has to move for it.
        """
        return WaitMover.of_kind(kind=end.kind)

    # %% the two forms

    def text(self, *, limit: int) -> str:
        """
        :param limit: How many ends to list, and how many items that could be begun.
        :return: The summary, a paragraph an end, then what could be begun on a branch.
        """
        lines = [
            f"{len(self.waits.held_items)} of {len(self.waits.open_items)} open items "
            f"wait, on {len(self.ends)} ends: {len(self.stuck_items)} of them on "
            "something that stopped, "
            f"{len(self.held_items_by_kind[WaitEndKind.NOT_STARTED])} on something "
            "nobody began. An item with several ends counts at each.",
        ]
        if self.review_queue.is_over_limit:
            lines.append(self.review_queue.explanation)
        for end in self.ends[:limit]:
            lines += ["", *self.lines_of(end=end)]
        if len(self.ends) > limit:
            lines += ["", f"{len(self.ends) - limit} more ends are not listed."]
        return "\n".join([*lines, *self.lines_of_buildable_items(limit=limit)])

    def lines_of(self, *, end: WaitEnd) -> list[str]:
        """
        :param end: An end of the report.
        :return: What it holds, the state it is in, the way out, and what its plan entry
            says about it.
        """
        return [
            f"frees {len(end.freed_items)} now, holds {len(end.held_items)}: "
            f"{end.name} - {end.kind}",
            f"     {end.title or '(no title)'}",
            f"     {end.way_out(review_queue=self.review_queue)}",
            *(f"     Blocked by: {question}" for question in end.open_questions),
            *(f"     Its plan says: {caveat}" for caveat in end.caveats),
        ]

    def lines_of_buildable_items(self, *, limit: int) -> list[str]:
        """
        :param limit: How many to list.
        :return: The held items that could be begun, each with the branches to build on;
            nothing when there are none.
        """
        if not self.buildable_items:
            return []
        when = (
            "once your reviews are back under your limit"
            if self.review_queue.is_over_limit
            else "now"
        )
        listed = [
            f"     {item.name} on {', '.join(item.branch_names)} ("
            + (
                f"conflicts: {', '.join(item.conflicting_branch_names)}"
                if item.conflicting_branch_names
                else "merges cleanly"
            )
            + ")"
            for item in self.buildable_items[:limit]
        ]
        left_out = len(self.buildable_items) - len(listed)
        return [
            "",
            f"{len(self.buildable_items)} waiting items could be begun {when}, on "
            "branches that have not landed:",
            *listed,
            *([f"     {left_out} more are not listed."] if left_out else []),
        ]

    def to_json(self) -> dict[str, Any]:
        return {
            "repository": self.repository.full_name,
            "read_at": self.waits.activity.read_at.isoformat(timespec="minutes"),
            "open_items": len(self.waits.open_items),
            "held_items": sorted(self.waits.held_items),
            "review_queue": asdict(self.review_queue),
            "ends": [
                end.to_json() | {"way_out": end.way_out(review_queue=self.review_queue)}
                for end in self.ends
            ],
            "buildable_items": [
                {
                    "name": item.name,
                    "branch_names": list(item.branch_names),
                    "conflicting_branch_names": list(item.conflicting_branch_names),
                }
                for item in self.buildable_items
            ],
        }
