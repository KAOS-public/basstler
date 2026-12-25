"""
Waits that are over: texts saying an item waits for something that landed.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from enum import StrEnum

from basstler.class_property import classproperty
from basstler.plan.model import DependencyReferenceSyntax
from basstler.plan.plan_check.faults import (
    FaultFinder,
    PullRequestFaultFinder,
    ReferencedNumber,
)
from basstler.plan.plan_check.finding import Evidence, FaultKind, Finding
from basstler.plan.plan_check.written_items import DatedText, WrittenItem, WrittenPlans
from basstler.regular_expression import (
    Anchor,
    CharacterClass,
    CharacterRange,
    CharacterSet,
    PatternPiece,
    RegularExpression,
    Separator,
)

# %% how a text says it waits


class WaitWording(StrEnum):
    """
    The words before what an item waits for.
    """

    WAITS_FOR = "waits for"
    """
    The item is held up.
    """

    WAITS_ON = "waits on"
    """
    The item is held up.
    """

    WAITING_FOR = "waiting for"
    """
    The item is held up.
    """

    WAITING_ON = "waiting on"
    """
    The item is held up.
    """

    BLOCKED_BY = "blocked by"
    """
    The item is held up.
    """

    BLOCKED_ON = "blocked on"
    """
    The item is held up.
    """


class ConditionWording(StrEnum):
    """
    The words that open a condition on something landing.
    """

    AFTER = "after"
    """
    The item starts then.
    """

    ONCE = "once"
    """
    Something is done then.
    """

    UNTIL = "until"
    """
    Something is left undone up to then.
    """


class LandingWording(StrEnum):
    """
    The words saying that something is yet to land.
    """

    LANDS = "lands"
    """
    It reaches the default branch.
    """

    MERGES = "merges"
    """
    Its pull request is merged.
    """

    IS_MERGED = "is merged"
    """
    Its pull request is merged.
    """


@dataclass(frozen=True, kw_only=True)
class FinishedWaitFinder(FaultFinder, ABC):
    """
    Finds items that wait for something that landed.
    """

    @classproperty
    def kind(cls) -> FaultKind:
        return FaultKind.WAIT_IS_OVER

    @classproperty
    def proposal(cls) -> str:
        return "Take the wait out of the text; it can start if nothing else holds it."


@dataclass(frozen=True, kw_only=True)
class BranchBlockerFinder(FinishedWaitFinder):
    """
    Finds blockers that open with a branch merged since they were written.
    """

    def find(self, *, items: Sequence[WrittenItem]) -> Iterator[Finding]:
        merges = {
            change.branch_name: change
            for change in self.default_branch.changes
            if change.branch_name is not None
        }
        for item in items:
            for blocker in item.blockers:
                merge = merges.get(blocker.text.partition(" ")[0].rstrip(",:"))
                if merge is not None and merge.landed_at > blocker.written_at:
                    yield self.finding(
                        item=item,
                        evidence=(
                            Evidence(quote=blocker.text),
                            self.default_branch.evidence_of(change=merge),
                        ),
                    )


@dataclass(frozen=True, kw_only=True)
class TextWaitFinder(PullRequestFaultFinder, FinishedWaitFinder, ABC):
    """
    Finds texts saying that an item waits for a pull request that landed.
    """

    @classproperty
    @abstractmethod
    def awaited(cls) -> PatternPiece:
        """
        The pattern of what this finds waits for.
        """

    @classproperty
    def wait_patterns(cls) -> tuple[re.Pattern[str], ...]:
        """
        The patterns of a text that waits for :attr:`awaited`.
        """
        held_up = RegularExpression.sequence(
            RegularExpression.either(*WaitWording),
            RegularExpression.literal(text=":").optional(),
            Separator.SPACE,
            cls.awaited,
        )
        until_it_lands = RegularExpression.sequence(
            RegularExpression.either(*ConditionWording),
            Separator.SPACE,
            cls.awaited,
            Separator.SPACE,
            RegularExpression.either(*LandingWording),
        )
        return tuple(
            RegularExpression.sequence(Anchor.WORD_BOUNDARY, wait, Anchor.WORD_BOUNDARY)
            .case_insensitive()
            .compiled()
            for wait in (held_up, until_it_lands)
        )

    def find(self, *, items: Sequence[WrittenItem]) -> Iterator[Finding]:
        for item in items:
            evidence = tuple(
                part
                for text in item.texts
                for pattern in self.wait_patterns
                for wait in pattern.finditer(text.text)
                for part in self.evidence_of_landing(item=item, text=text, wait=wait)
            )
            if evidence:
                yield self.finding(item=item, evidence=evidence)

    @abstractmethod
    def evidence_of_landing(
        self, *, item: WrittenItem, text: DatedText, wait: re.Match[str]
    ) -> tuple[Evidence, ...]:
        """
        :param item: The waiting item.
        :param text: The text that says so.
        :param wait: Where it does.
        :return: What shows that the awaited thing landed, nothing where it did not.
        """


# %% what is waited for


@dataclass(frozen=True, kw_only=True)
class PullRequestWaitFinder(TextWaitFinder):
    """
    Finds waits for a pull request that landed.
    """

    @classproperty
    def awaited(cls) -> PatternPiece:
        return ReferencedNumber.piece

    def evidence_of_landing(
        self, *, item: WrittenItem, text: DatedText, wait: re.Match[str]
    ) -> tuple[Evidence, ...]:
        number = int(wait[ReferencedNumber.NUMBER])
        if not self.landed(number=number):
            return ()
        return (
            Evidence(quote=text.sentence_around(start=wait.start(), end=wait.end())),
            self.evidence_of_merge(number=number),
        )


class AwaitedItem(StrEnum):
    """
    The group of a pattern that holds an item's id.
    """

    IDENTIFIER = "identifier"
    """
    The item's id without its plan.
    """


@dataclass(frozen=True, kw_only=True)
class ItemWaitFinder(TextWaitFinder):
    """
    Finds waits for an item that landed, which the plans hold no more.
    """

    plans: WrittenPlans
    """
    The notes branch, whose history holds the landed items.
    """

    @classproperty
    def awaited(cls) -> PatternPiece:
        word = CharacterSet.any_of(CharacterRange.ASCII_ALPHANUMERIC, "_").one_or_more()
        hyphenated = RegularExpression.sequence(
            word, RegularExpression.sequence("-", word).one_or_more()
        )
        return RegularExpression.sequence(
            RegularExpression.sequence(
                hyphenated, DependencyReferenceSyntax.SEPARATOR
            ).optional(),
            hyphenated.captured_as(group=AwaitedItem.IDENTIFIER),
            RegularExpression.negative_lookahead(
                piece=CharacterSet.any_of(CharacterClass.WORD_CHARACTER, "-/")
            ),
        )

    def evidence_of_landing(
        self, *, item: WrittenItem, text: DatedText, wait: re.Match[str]
    ) -> tuple[Evidence, ...]:
        identifier = wait[AwaitedItem.IDENTIFIER]
        reference = self.plans.pull_request_of_removed_item(identifier=identifier)
        if (
            reference is None
            or reference.repository != self.default_branch.repository
            or not self.landed(number=reference.number)
        ):
            return ()
        return (
            Evidence(quote=text.sentence_around(start=wait.start(), end=wait.end())),
            self.evidence_of_merge(number=reference.number),
        )
