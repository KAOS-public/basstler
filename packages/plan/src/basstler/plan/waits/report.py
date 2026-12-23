"""
The ends of the waits as text for a terminal, as data, and as one page.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from typing import Any

from basstler.class_property import classproperty
from basstler.github.repository import Repository
from basstler.json_model import JSONSerializable
from basstler.plan.waits.ends import WaitEnd, WaitEndKind
from basstler.plan.waits.graph import WaitGraph
from basstler.render_common import TemplatePage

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
class WaitReport(JSONSerializable, TemplatePage):
    """
    What holds the open items up, the end holding the most first.
    """

    graph: WaitGraph
    """
    The waits reported on.
    """

    repository: Repository
    """
    The repository whose items are followed.
    """

    @classproperty
    def template(cls) -> str:
        return "plan_waits.html"

    @cached_property
    def ends(self) -> list[WaitEnd]:
        """
        Every end, the one holding the most first.
        """
        return self.graph.ends()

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

    def held_by_first(self, *, count: int) -> frozenset[str]:
        """
        :param count: How many of the first ends to take.
        :return: The items they hold together.
        """
        return frozenset().union(*(end.held_items for end in self.ends[:count]))

    @staticmethod
    def mover_of(end: WaitEnd) -> WaitMover:
        """
        :param end: An end of the report.
        :return: Who has to move for it.
        """
        return WaitMover.of_kind(kind=end.kind)

    # %% the three forms

    def text(self, *, limit: int) -> str:
        """
        :param limit: How many ends to list.
        :return: The summary, then a paragraph an end.
        """
        lines = [
            f"{len(self.graph.held_items)} of {len(self.graph.open_items)} open items "
            f"wait, on {len(self.ends)} ends. {len(self.items_worked_on_by_nobody)} of "
            "them wait on something nobody is working on.",
            "",
        ]
        for end in self.ends[:limit]:
            lines += [
                f"{len(end.held_items):>4} held, {len(end.items_held_by_it_alone)} by "
                f"it alone: {end.name} - {end.kind}",
                f"     {end.title}" if end.title else "     (no title)",
                f"     {end.way_out}",
                *(f"     Blocked by: {question}" for question in end.open_questions),
            ]
        if len(self.ends) > limit:
            lines.append(f"{len(self.ends) - limit} more ends are not listed.")
        return "\n".join(lines)

    def to_json(self) -> dict[str, Any]:
        return {
            "repository": self.repository.full_name,
            "read_at": self.graph.activity.read_at.isoformat(timespec="minutes"),
            "open_items": len(self.graph.open_items),
            "held_items": sorted(self.graph.held_items),
            "ends": [end.to_json() for end in self.ends],
        }

    def html(self) -> str:
        """
        :return: One page that loads nothing from elsewhere.
        """
        return self.render_template(report=self, movers=list(WaitMover))
