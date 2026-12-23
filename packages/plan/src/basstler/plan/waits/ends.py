"""
What a wait ends in, and the way out of it.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from typing import Any

from basstler.github.repository import PullRequestReference
from basstler.json_model import JSONSerializable
from basstler.plan.dependencies import Dependency, ItemDependency

# %% the kinds of end


class WaitEndKind(StrEnum):
    """
    What state the last thing waited on is in, by the words a reader sees.
    """

    BEING_BUILT = "being built"
    """
    Its branch got a commit lately.
    """

    AWAITING_REVIEW = "waiting for your review"
    """
    Its open pull request is left for its author to review.
    """

    AWAITING_ANSWER = "waiting for an answer"
    """
    Its plan writes down what blocks it: a decision, or work outside the plans.
    """

    NOT_STARTED = "not started, and startable"
    """
    Nothing holds it, and nobody began it.
    """

    STALLED = "stalled"
    """
    Its branch is quiet and not ready for a review.
    """

    DEFERRED = "deferred"
    """
    It was put off.
    """

    CIRCLE = "a circle"
    """
    It waits, through others, on itself.
    """

    MISSING = "does not exist"
    """
    Nothing by its name, or its branch or pull request is gone.
    """

    ELSEWHERE = "in another repository"
    """
    It belongs to a repository that is not followed.
    """

    @property
    def is_worked_on_by_nobody(self) -> bool:
        """
        Whether no session and no person is about to end the wait.
        """
        return self in {
            WaitEndKind.NOT_STARTED,
            WaitEndKind.STALLED,
            WaitEndKind.DEFERRED,
            WaitEndKind.CIRCLE,
            WaitEndKind.MISSING,
        }

    @property
    def holds_whatever_it_waits_on(self) -> bool:
        """
        Whether the wait lasts even once everything the end depends on has landed.
        """
        return self in {
            WaitEndKind.DEFERRED,
            WaitEndKind.MISSING,
            WaitEndKind.ELSEWHERE,
        }


# %% one end


@dataclass(frozen=True, kw_only=True)
class WaitEnd(JSONSerializable):
    """
    One thing open items wait on that itself waits on nothing, or on itself.
    """

    kind: WaitEndKind
    """
    The state it is in.
    """

    dependencies: tuple[Dependency, ...]
    """
    What is waited on: one entry, or every member of a circle.
    """

    held_items: frozenset[str]
    """
    The open items waiting on it, directly or through others, as ``<plan-id>/<item-
    id>``.
    """

    items_held_by_it_alone: frozenset[str]
    """
    Those of :attr:`held_items` that wait on no other end.
    """

    direct_dependents: tuple[str, ...]
    """
    The open items whose ``depends_on`` names it, or its whole plan.
    """

    conflicts_with_base: bool = False
    """
    Whether its open pull request conflicts with its base.
    """

    @property
    def names(self) -> tuple[str, ...]:
        """
        Each of :attr:`dependencies` as ``<plan-id>/<item-id>``.
        """
        return tuple(dependency.reference.text for dependency in self.dependencies)

    @property
    def name(self) -> str:
        """
        What is waited on, in one phrase.
        """
        return " and ".join(self.names)

    @property
    def item_dependency(self) -> ItemDependency | None:
        """
        The single item waited on, ``None`` for a circle, a whole plan and an entry
        naming nothing.
        """
        first = self.dependencies[0]
        if len(self.dependencies) > 1 or not isinstance(first, ItemDependency):
            return None
        return first

    @property
    def title(self) -> str:
        """
        The title of what is waited on; empty for a circle and an entry naming nothing.
        """
        if self.item_dependency is None:
            return ""
        return self.item_dependency.item.title

    @property
    def shareable_names(self) -> tuple[str, ...]:
        """
        :attr:`names` without an item of another repository, which may be private.
        """
        return () if self.kind is WaitEndKind.ELSEWHERE else self.names

    @property
    def shareable_title(self) -> str:
        """
        What a page anyone may open calls it.
        """
        if self.kind is WaitEndKind.ELSEWHERE:
            return "An item of another repository"
        return self.title or self.name

    @property
    def pull_request(self) -> PullRequestReference | None:
        """
        The pull request waited on, ``None`` when there is none.
        """
        if self.item_dependency is None:
            return None
        return next(iter(self.item_dependency.pull_request_references), None)

    @property
    def open_questions(self) -> tuple[str, ...]:
        """
        What the plan writes down as blocking it.
        """
        if self.item_dependency is None:
            return ()
        return tuple(self.item_dependency.item.blockers)

    @cached_property
    def way_out(self) -> str:
        """
        One sentence saying what ends the wait.
        """
        dependents = ", ".join(self.direct_dependents)
        plan_and_item = " ".join(self.dependencies[0].reference.named_parts)
        match self.kind:
            case WaitEndKind.BEING_BUILT:
                return "Nothing to do: it is being built."
            case WaitEndKind.AWAITING_REVIEW:
                resolving = (
                    f"Resolve its conflicts (/plan-item-resolve {plan_and_item}) and r"
                    if self.conflicts_with_base
                    else "R"
                )
                return (
                    f"{resolving}eview pull request {self.pull_request.number}. "
                    f"Until it merges, "
                    f"build on its branch {self.item_dependency.item.branch}: "
                    f"{dependents}."
                )
            case WaitEndKind.AWAITING_ANSWER:
                return f"Settle what the plan writes down as holding {self.name}."
            case WaitEndKind.NOT_STARTED:
                return f"Start it: /plan-item-kickoff {plan_and_item}"
            case WaitEndKind.STALLED:
                return f"Take it up again: /plan-item-resolve {plan_and_item}"
            case WaitEndKind.DEFERRED:
                return (
                    f"Bring it back, or cut it out of the depends_on of {dependents}."
                )
            case WaitEndKind.CIRCLE:
                return (
                    "Cut one dependency between its members; they never end otherwise."
                )
            case WaitEndKind.MISSING:
                return (
                    f"Nothing will ever land it: name its replacement in, or cut it out "
                    f"of, the depends_on of {dependents}."
                )
            case WaitEndKind.ELSEWHERE:
                return "Look it up in the repository it belongs to."

    def to_json(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "names": list(self.shareable_names),
            "title": self.shareable_title,
            "pull_request_number": (
                None
                if self.pull_request is None or self.kind is WaitEndKind.ELSEWHERE
                else self.pull_request.number
            ),
            "held_items": sorted(self.held_items),
            "items_held_by_it_alone": sorted(self.items_held_by_it_alone),
            "direct_dependents": list(self.direct_dependents),
            "way_out": self.way_out,
        }
