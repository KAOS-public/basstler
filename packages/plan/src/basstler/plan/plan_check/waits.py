"""
Waits that are over: texts saying an item waits for something that landed.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from functools import cache

from basstler.class_property import classproperty
from basstler.plan.model import DependencyReferenceSyntax
from basstler.plan.plan_check.faults import (
    FaultFinder,
    PullRequestFaultFinder,
    RemovalWord,
)
from basstler.plan.plan_check.finding import (
    Certainty,
    Evidence,
    FaultKind,
    NotChecked,
    Outcome,
)
from basstler.plan.plan_check.plan_history import PlanHistory, RemovedItem
from basstler.plan.plan_check.pull_request_mentions import PullRequestMention
from basstler.plan.plan_check.written_plans import DatedText, OpenPlans, WrittenPart
from basstler.regular_expression import (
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


class WaitOpening(StrEnum):
    """
    The words a sentence that is itself the wait opens with, before it.
    """

    NOTHING = ""
    """
    The sentence opens with the wait.
    """

    STARTS = "starts"
    """
    The item starts then.
    """

    STARTS_ONLY = "starts only"
    """
    The item starts then.
    """

    IT = "it"
    """
    The item.
    """

    THIS = "this"
    """
    The item.
    """


class EndedWaitWord(StrEnum):
    """
    The words before a wait that say there is none, or that there was one.
    """

    NO = "no"
    """
    As in *no longer waits for*.
    """

    NOT = "not"
    """
    As in *is not blocked by*.
    """

    NEVER = "never"
    """
    As in *never waits for*.
    """

    WAS = "was"
    """
    As in *was blocked by*.
    """

    WERE = "were"
    """
    As in *were waiting for*.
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


class OriginWord(StrEnum):
    """
    The words right before an item that say it is where something came from.
    """

    FROM = "from"
    """
    As in *split from*.
    """

    OLD = "old"
    """
    As in *wider than the old*.
    """


START_WORDING = "can start"
"""
What a text says of an item it takes for one nobody started.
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

    @staticmethod
    @cache
    def bare_blocker_pattern() -> re.Pattern[str]:
        """
        :return: The pattern of a blocker naming a branch and nothing else that holds
            the item.
        """
        return RegularExpression.sequence(
            CharacterClass.NON_WHITESPACE.one_or_more(),
            RegularExpression.literal(text=" has not landed").optional(),
            RegularExpression.literal(text=".").optional(),
        ).compiled()

    def find(self, *, plans: OpenPlans) -> Iterator[Outcome]:
        merges = self.default_branch.merges_by_branch
        for item in plans.active_items:
            for blocker in item.blockers:
                merge = merges.get(blocker.text.partition(" ")[0].rstrip(",:"))
                if merge is None or merge.landed_at <= blocker.written_at:
                    continue
                is_bare = self.bare_blocker_pattern().fullmatch(blocker.text)
                yield self.finding(
                    part=item.reference_text,
                    evidence=(
                        Evidence(quote=blocker.text),
                        self.default_branch.evidence_of(change=merge),
                    ),
                    certainty=Certainty.EXACT if is_bare else Certainty.LIKELY,
                )


@dataclass(frozen=True, kw_only=True)
class FoundWording:
    """
    A stretch of a text a pattern found.
    """

    plan_part: WrittenPart
    """
    The part of a plan the text is of.
    """

    text: DatedText
    """
    The text.
    """

    match: re.Match[str]
    """
    The stretch.
    """

    @property
    def sentence(self) -> str:
        """
        The sentence holding it.
        """
        return self.text.sentence_around(start=self.match.start(), end=self.match.end())

    @property
    def words_before(self) -> str:
        """
        What the sentence says before it, without case.
        """
        before = self.text.text[: self.match.start()]
        return before.rpartition(". ")[2].casefold().strip()


@dataclass(frozen=True, kw_only=True)
class StatedWait(FoundWording):
    """
    A wait a text states.
    """

    @property
    def is_over_already(self) -> bool:
        """
        Whether the words right before the wait say that nothing waits.
        """
        clauses = CharacterSet.any_of(",;:()").compiled().split(self.words_before)
        return not set(EndedWaitWord).isdisjoint(clauses[-1].split())

    @property
    def is_whole_sentence(self) -> bool:
        """
        Whether the sentence opens with the wait, so it is about nothing else.
        """
        return (
            self.words_before in set(WaitOpening)
            and START_WORDING not in self.match.group()
        )


@dataclass(frozen=True, kw_only=True)
class TextWaitFinder(PullRequestFaultFinder, FinishedWaitFinder, ABC):
    """
    Finds texts saying that something waits for a pull request that landed.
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
            RegularExpression.literal(text="the ").optional(),
            cls.awaited,
        )
        until_it_lands = RegularExpression.sequence(
            RegularExpression.either(*ConditionWording),
            Separator.SPACE,
            cls.awaited,
            Separator.SPACE,
            RegularExpression.either(*LandingWording),
        )
        lands_first = RegularExpression.sequence(
            cls.awaited,
            Separator.SPACE,
            RegularExpression.either(LandingWording.LANDS, LandingWording.MERGES),
            " first",
        )
        can_start = RegularExpression.sequence(
            cls.awaited,
            Separator.SPACE,
            CharacterSet.any_except(".;:").zero_or_more(shortest=True),
            START_WORDING,
        )
        return tuple(
            RegularExpression.sequence(
                RegularExpression.negative_lookbehind(
                    piece=CharacterClass.WORD_CHARACTER
                ),
                wait,
                RegularExpression.negative_lookahead(
                    piece=CharacterClass.WORD_CHARACTER
                ),
            )
            .case_insensitive()
            .compiled()
            for wait in (held_up, until_it_lands, lands_first, can_start)
        )

    def find(self, *, plans: OpenPlans) -> Iterator[Outcome]:
        for plan_part in plans.parts:
            landings = []
            for text in plan_part.texts:
                for pattern in self.wait_patterns:
                    for match in pattern.finditer(text.text):
                        wait = StatedWait(plan_part=plan_part, text=text, match=match)
                        if wait.is_over_already:
                            continue
                        outcome = self.landing(wait=wait, plans=plans)
                        if isinstance(outcome, NotChecked):
                            yield outcome
                        elif outcome is not None:
                            landings.append(outcome)
            if not landings:
                continue
            yield self.finding(
                part=plan_part.reference_text,
                evidence=tuple(
                    dict.fromkeys(
                        evidence
                        for landing in landings
                        for evidence in landing.evidence
                    )
                ),
                certainty=Certainty.EXACT
                if all(landing.certainty is Certainty.EXACT for landing in landings)
                else Certainty.LIKELY,
            )

    @abstractmethod
    def landing(
        self, *, wait: StatedWait, plans: OpenPlans
    ) -> AwaitedLanding | NotChecked | None:
        """
        :param wait: A wait.
        :param plans: The plans.
        :return: What shows that the awaited thing landed, why that cannot be told, or
            ``None`` where it did not land.
        """

    def landing_of(self, *, number: int, wait: StatedWait) -> AwaitedLanding | None:
        """
        :param number: The number of the awaited pull request.
        :param wait: The wait.
        :return: What shows that it landed, ``None`` where it did not.
        """
        landed_at = self.landed_at(number=number)
        if landed_at is None:
            return None
        return AwaitedLanding(
            evidence=(
                Evidence(quote=wait.sentence),
                self.evidence_of_merge(number=number),
            ),
            certainty=Certainty.EXACT
            if wait.is_whole_sentence and landed_at > wait.text.written_at
            else Certainty.LIKELY,
        )


@dataclass(frozen=True, kw_only=True)
class AwaitedLanding:
    """
    That something a text waits for landed.
    """

    evidence: tuple[Evidence, ...]
    """
    What shows it.
    """

    certainty: Certainty
    """
    How sure it is that the wait is over.
    """


# %% what is waited for


@dataclass(frozen=True, kw_only=True)
class PullRequestWaitFinder(TextWaitFinder):
    """
    Finds waits for a pull request that landed.
    """

    @classproperty
    def awaited(cls) -> PatternPiece:
        return PullRequestMention.pattern()

    def landing(
        self, *, wait: StatedWait, plans: OpenPlans
    ) -> AwaitedLanding | NotChecked | None:
        mention = PullRequestMention.from_match(match=wait.match)
        return self.reason_not_checked(
            mention=mention,
            plan_part=wait.plan_part,
            sentence=wait.sentence,
            plans=plans,
        ) or self.landing_of(number=mention.number, wait=wait)


class NamedItemGroup(StrEnum):
    """
    The group of a pattern that holds an item's id.
    """

    IDENTIFIER = "identifier"
    """
    The item's id without its plan.
    """


@dataclass(frozen=True, kw_only=True)
class NamedItem(FoundWording):
    """
    An item a text names.
    """

    @property
    def identifier(self) -> str:
        """
        The item's id.
        """
        return self.match[NamedItemGroup.IDENTIFIER]

    @property
    def is_origin(self) -> bool:
        """
        Whether the text names it as where something came from.
        """
        words = CharacterClass.WORD_CHARACTER.one_or_more().compiled()
        return not set(OriginWord).isdisjoint(words.findall(self.words_before)[-1:])


@dataclass(frozen=True, kw_only=True)
class RemovedItemFinder(PullRequestFaultFinder, ABC):
    """
    Finds texts naming an item the plans hold no more.
    """

    history: PlanHistory
    """
    What the plans held before.
    """

    @staticmethod
    @cache
    def item_pattern() -> RegularExpression:
        """
        :return: The pattern of an item's id, with its plan's or without.
        """
        word = CharacterSet.any_of(CharacterRange.ASCII_ALPHANUMERIC, "_").one_or_more()
        hyphenated = RegularExpression.sequence(
            word, RegularExpression.sequence("-", word).one_or_more()
        )
        backtick = RegularExpression.literal(text="`").optional()
        return RegularExpression.sequence(
            backtick,
            RegularExpression.sequence(
                hyphenated, DependencyReferenceSyntax.SEPARATOR
            ).optional(),
            hyphenated.captured_as(group=NamedItemGroup.IDENTIFIER),
            backtick,
            RegularExpression.negative_lookahead(
                piece=RegularExpression.either(
                    CharacterSet.any_of(CharacterClass.WORD_CHARACTER, "-/"),
                    RegularExpression.sequence(".", CharacterClass.WORD_CHARACTER),
                )
            ),
        )

    def removed_item(self, *, identifier: str, plans: OpenPlans) -> RemovedItem | None:
        """
        :param identifier: An id some text names.
        :param plans: The plans.
        :return: The item that had it last, ``None`` where the plans still list the id
            or never did.
        """
        if identifier in plans.written.listed_identifiers:
            return None
        return self.history.removed_item(identifier=identifier)


@dataclass(frozen=True, kw_only=True)
class ItemWaitFinder(TextWaitFinder, RemovedItemFinder):
    """
    Finds waits for an item that landed, which the plans hold no more.
    """

    @classproperty
    def awaited(cls) -> PatternPiece:
        return cls.item_pattern()

    def landing(
        self, *, wait: StatedWait, plans: OpenPlans
    ) -> AwaitedLanding | NotChecked | None:
        identifier = wait.match[NamedItemGroup.IDENTIFIER]
        removed = self.removed_item(identifier=identifier, plans=plans)
        if removed is None or removed.pull_request is None:
            return None
        if removed.pull_request.repository != self.default_branch.repository:
            return NotChecked(
                subject=f"{identifier} in {wait.plan_part.reference_text}",
                reason=f"its pull request is on {removed.pull_request.repository}",
            )
        return self.landing_of(number=removed.pull_request.number, wait=wait)


@dataclass(frozen=True, kw_only=True)
class GoneItemFinder(RemovedItemFinder):
    """
    Finds texts naming an item that left the plans without landing.
    """

    @classproperty
    def kind(cls) -> FaultKind:
        return FaultKind.ITEM_GONE

    @classproperty
    def proposal(cls) -> str:
        return "Name what took its place, or take it out."

    def find(self, *, plans: OpenPlans) -> Iterator[Outcome]:
        pattern = RegularExpression.sequence(
            RegularExpression.negative_lookbehind(
                piece=CharacterSet.any_of(CharacterClass.WORD_CHARACTER, "/.#@:-")
            ),
            self.item_pattern(),
        ).compiled()
        for plan_part in plans.parts:
            evidence = []
            for text in plan_part.texts:
                for match in pattern.finditer(text.text):
                    naming = NamedItem(plan_part=plan_part, text=text, match=match)
                    if not self.is_gone(identifier=naming.identifier, plans=plans):
                        continue
                    outcome = self.loss(naming=naming, plans=plans)
                    if isinstance(outcome, NotChecked):
                        yield outcome
                    elif outcome is not None:
                        evidence.append(outcome)
            if evidence:
                yield self.finding(
                    part=plan_part.reference_text,
                    evidence=tuple(dict.fromkeys(evidence)),
                    certainty=Certainty.LIKELY,
                )

    def loss(
        self, *, naming: NamedItem, plans: OpenPlans
    ) -> Evidence | NotChecked | None:
        """
        :param naming: Where a text names an item that is gone.
        :param plans: The plans.
        :return: What shows that the text counts on the item, why that cannot be told,
            or ``None`` where it does not.
        """
        sentence = naming.sentence
        if RemovalWord.is_in(sentence=sentence) or naming.is_origin:
            return None
        for mention in PullRequestMention.all_in(text=sentence):
            unchecked = self.reason_not_checked(
                mention=mention,
                plan_part=naming.plan_part,
                sentence=sentence,
                plans=plans,
            )
            if unchecked is not None:
                part = naming.plan_part.reference_text
                return NotChecked(
                    subject=f"{naming.identifier} in {part}", reason=unchecked.reason
                )
            if self.landed_at(number=mention.number) is not None:
                return None
        return Evidence(quote=sentence, identity=naming.identifier)

    def is_gone(self, *, identifier: str, plans: OpenPlans) -> bool:
        """
        :param identifier: An id some text names.
        :param plans: The plans.
        :return: Whether an item had it, left the plans, and nothing shows it landed.
        """
        removed = self.removed_item(identifier=identifier, plans=plans)
        if (
            removed is None
            or removed.was_done
            or removed.item.branch in self.default_branch.merges_by_branch
        ):
            return False
        pull_request = removed.pull_request
        if pull_request is None:
            return True
        if pull_request.repository != self.default_branch.repository:
            return False
        record = self.record_of(number=pull_request.number)
        return record is None or not record.was_merged
