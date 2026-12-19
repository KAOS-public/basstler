"""
The user's delegation to an orchestrator session, which a child session it starts
carries in its system prompt.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Self

from basstler.class_property import classproperty
from basstler.orchestration.exceptions import (
    DelegationTextShape,
    MalformedDelegationText,
)
from basstler.orchestration.locations import OrchestrationLocation
from basstler.regular_expression import CharacterRange, RegularExpression
from basstler.render_common import TemplatePage

# %% sessions

SESSION_IDENTIFIER = RegularExpression.sequence(
    "session_", CharacterRange.ASCII_ALPHANUMERIC.one_or_more()
).compiled()
"""
The shape of a cloud session's id.

>>> bool(SESSION_IDENTIFIER.fullmatch("session_018wfiv5KgpiDbAg2aDFn9sj"))
True
"""


@dataclass(frozen=True)
class CloudSession:
    """
    A claude.ai cloud session.
    """

    identifier: str
    """
    The session's id, such as ``session_01...``.
    """

    def __post_init__(self) -> None:
        """
        :raise MalformedDelegationText: When :attr:`identifier` is not of the shape
            :data:`SESSION_IDENTIFIER` matches.
        """
        if SESSION_IDENTIFIER.fullmatch(self.identifier) is None:
            raise MalformedDelegationText(
                self.identifier, DelegationTextShape.SESSION_IDENTIFIER
            )


# %% the orchestration's mode


class OrchestrationMode(StrEnum):
    """
    How much of accepting the work the user keeps in one orchestration.
    """

    PRODUCTION = "production"
    """
    The user reviews and merges every pull request.
    """

    SEMI_AUTONOMOUS = "semi-autonomous"
    """
    The orchestrator merges a low-risk pull request itself; the user every other one.
    """

    AUTONOMOUS = "autonomous"
    """
    The orchestrator merges pull requests itself, without the user accepting them.
    """


# %% what a message may and may not ask


class DelegatedRequest(StrEnum):
    """
    A request the orchestrator session may make of a child session without the user,
    within the child's item.
    """

    PAUSE = "pause: push and wait"
    """
    The child stops where it is, once its work is pushed.
    """

    RESUME = "resume"
    """
    The child goes on with a paused item.
    """

    MERGE_BASE_BRANCH = "merge the base branch"
    """
    The item's base moved on.
    """

    FIX_OPEN_POINTS = "fix a judge's open points"
    """
    A judge session reviewed the child's work and left points to fix.
    """

    RERUN_CHECKS = "rerun checks"
    """
    A check failed for a reason outside the child's change.
    """

    PUSH_TO_ITEM_BRANCH = "push to the item's branch"
    """
    The child's work is to be pushed to the branch of its own item.
    """

    POST_OPEN_POINTS = "post open points"
    """
    The child is to post what it leaves open on its pull request.
    """


class ForbiddenRequest(StrEnum):
    """
    A request no message may make of a child session, whichever session sends it.
    """

    WIDER_ACCESS = "wider access or permissions"
    """
    The child would reach more than it was started with.
    """

    OTHER_BRANCHES = "other branches"
    """
    The child would change a branch that is not its item's.
    """

    APPROVE_OR_MERGE = "approving or merging a pull request"
    """
    The child would accept work on the user's behalf.
    """


class ReservedDecision(StrEnum):
    """
    A decision reserved to the user in the modes it names, which no message may ask a
    child session to take.
    """

    reserved_in_modes: frozenset[OrchestrationMode]
    """
    The modes in which the decision is the user's; in any other, the orchestrator's.
    """

    def __new__(
        cls,
        text: str,
        reserved_in_modes: frozenset[OrchestrationMode] = frozenset(OrchestrationMode),
    ) -> Self:
        """
        :param text: The decision as a child session reads it, the member's value.
        :param reserved_in_modes: The modes in which it is reserved to the user.
        """
        member = str.__new__(cls, text)
        member._value_ = text
        member.reserved_in_modes = reserved_in_modes
        return member

    MERGE_LOW_RISK_PULL_REQUEST = (
        "merging a low-risk pull request or marking it ready for review",
        frozenset({OrchestrationMode.PRODUCTION}),
    )
    """
    Low-risk work would be accepted, or put before reviewers.
    """

    MERGE_OTHER_PULL_REQUEST = (
        "merging a pull request that is not low risk or marking it ready for review",
        frozenset({OrchestrationMode.PRODUCTION, OrchestrationMode.SEMI_AUTONOMOUS}),
    )
    """
    Work that is not low risk would be accepted, or put before reviewers.
    """

    SCOPE_CHANGE = "a change to the scope, to the plan's items or to its standing rules"
    """
    What is to be built would change.
    """

    IRREVERSIBLE_ACTION = "anything not easily reverted"
    """
    A mistake would not be undone by a later push.
    """

    NEW_DEPENDENCY = "a new dependency"
    """
    The project would require a library it does not yet require.
    """

    RULE_EXCEPTION = "an exception to a project rule"
    """
    The work would depart from a rule the project set.
    """

    PAST_USER_LIMITS = "going past the user's limits"
    """
    The work would spend more than the user allowed.
    """


class LowRiskCondition(StrEnum):
    """
    A condition a pull request meets, with all the others, to be low risk.
    """

    ROUTINE_ITEM = "its item is mechanical or routine"
    """
    The work follows a pattern the repository already holds.
    """

    JUDGED_FIT = "a judge found it fit"
    """
    A judge session reviewed the work and left nothing to fix.
    """

    GREEN_ON_CURRENT_BASE = (
        "the full test run is green on its merge with the current base"
    )
    """
    The work passes every test as it would land.
    """

    NOTHING_SENSITIVE_TOUCHED = (
        "it touches none of hooks, stored formats, defaults, permissions or how"
        " sessions start"
    )
    """
    The work changes nothing a mistake in which reaches past the pull request.
    """


# %% the delegation


@dataclass(frozen=True)
class Delegation(TemplatePage):
    """
    The authority the user gave one orchestrator session over the sessions it starts.
    """

    orchestrator: CloudSession
    """
    The session whose messages act for the user.
    """

    project_reserved_decisions: tuple[str, ...] = ()
    """
    The decisions the project reserves to the user beyond :class:`ReservedDecision`.
    """

    mode: OrchestrationMode = field(default=OrchestrationMode.PRODUCTION, kw_only=True)
    """
    The orchestration's mode, which decides the built-in decisions the user keeps.
    """

    def __post_init__(self) -> None:
        """
        :raise MalformedDelegationText: When a project reserved decision is not one
            line.
        """
        for decision in self.project_reserved_decisions:
            if decision.splitlines() != [decision]:
                raise MalformedDelegationText(decision, DelegationTextShape.SINGLE_LINE)

    @classproperty
    def template(cls) -> str:
        return OrchestrationLocation.DELEGATION_TEMPLATE.name

    @property
    def reserved_decisions(self) -> tuple[str, ...]:
        """
        Every decision reserved to the user: the built-in ones of :attr:`mode`, then
        the project's.
        """
        return (
            *(
                decision
                for decision in ReservedDecision
                if self.mode in decision.reserved_in_modes
            ),
            *self.project_reserved_decisions,
        )

    @property
    def orchestrator_decisions(self) -> tuple[ReservedDecision, ...]:
        """
        The built-in decisions :attr:`mode` leaves to the orchestrator itself.
        """
        return tuple(
            decision
            for decision in ReservedDecision
            if self.mode not in decision.reserved_in_modes
        )

    @property
    def system_prompt_text(self) -> str:
        """
        The delegation as the text appended to a child session's system prompt.
        """
        return self.render_template(
            delegation=self,
            delegated_requests=DelegatedRequest,
            forbidden_requests=ForbiddenRequest,
            low_risk_conditions=LowRiskCondition,
        )
