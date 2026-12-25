"""
Work the plans count on that has ended: pull requests, issues and items, by what the
default branch, GitHub and the plans themselves say of them.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from enum import StrEnum
from functools import cache

from basstler.class_property import classproperty
from basstler.github.issue import AuthoredIssue
from basstler.github.pull_request_source import PullRequestSource
from basstler.github.repository import PullRequestReference
from basstler.plan.dependencies import (
    AwaitedPullRequest,
    DependencyReference,
    ItemReference,
    PlanReference,
)
from basstler.plan.plan_check.default_branch import DefaultBranch
from basstler.plan.plan_check.faults import FaultFinder, RemovalWord
from basstler.plan.plan_check.finding import (
    Certainty,
    EndedWorkMention,
    Evidence,
    FaultKind,
    NotChecked,
    NotCheckedReason,
    Outcome,
)
from basstler.plan.plan_check.plan_history import PlanHistory, RemovedItem
from basstler.plan.plan_check.pull_request_mentions import (
    HoldingWord,
    PullRequestMention,
    RepositoryNames,
)
from basstler.plan.plan_check.written_plans import (
    DatedText,
    OpenPlans,
    WrittenItem,
    WrittenPart,
)
from basstler.regular_expression import (
    Anchor,
    CharacterClass,
    CharacterSet,
    RegularExpression,
    Separator,
)

# %% how work ended


class WorkEnding(StrEnum):
    """
    The ways work ends. A member's name tells reports apart, however the ending is
    worded.
    """

    MERGED = "merged"
    """
    The pull request's changes landed.
    """

    MERGED_ELSEWHERE = "merged into another branch"
    """
    They did, though not on the default branch.
    """

    REVERTED = "merged and reverted since"
    """
    They landed and were taken out again.
    """

    GIVEN_UP = "closed without merging"
    """
    The pull request was closed and its changes never landed.
    """

    CLOSED = "closed"
    """
    The issue is not open.
    """

    DONE = "done"
    """
    The plans say the item is done.
    """

    DEFERRED = "deferred"
    """
    The plans say no one is going to do the item for now.
    """

    GONE = "gone"
    """
    No plan holds the item.
    """


@dataclass(frozen=True, kw_only=True)
class EndedWork:
    """
    Work something names that is over.
    """

    name: str
    """
    What the text calls it.
    """

    endings: tuple[WorkEnding, ...]
    """
    How it ended, each way once where several items have the name.
    """

    description: str
    """
    How a person is told that.
    """

    address: str | None = None
    """
    Where that can be read, ``None`` for the plans.
    """

    is_only_meaning: bool = True
    """
    Whether the name can mean no other work.
    """

    @property
    def is_gone(self) -> bool:
        """
        Whether whoever looks for it finds nothing.
        """
        return self.endings == (WorkEnding.GONE,)

    @property
    def has_landed(self) -> bool:
        """
        Whether all of it is finished and kept, so nothing has to wait for it any more.
        """
        return set(self.endings) <= {WorkEnding.MERGED, WorkEnding.DONE}

    @property
    def evidence(self) -> Evidence:
        """
        What a person is shown of it.
        """
        return Evidence(
            quote=f"Names {self.name}, {self.description}",
            address=self.address,
            identity=" ".join(
                (self.address or self.name, *(ending.name for ending in self.endings))
            ),
        )


type WorkState = EndedWork | NotChecked | None
"""
How work ended, why that is not known, or ``None`` where it is still to come.
"""


@dataclass(frozen=True, kw_only=True)
class WorkStates:
    """
    What became of the work texts name.
    """

    default_branch: DefaultBranch
    """
    Where work lands.
    """

    pull_request_source: PullRequestSource
    """
    Where pull requests are read from.
    """

    open_issues: Sequence[AuthoredIssue]
    """
    Every open issue of the default branch's repository, none where they were not read.
    """

    history: PlanHistory
    """
    What the plans held before.
    """

    plans: OpenPlans
    """
    The plans.
    """

    def of_number(self, *, number: int, name: str) -> WorkState:
        """
        :param number: A pull request's or issue's number on the default branch's
            repository.
        :param name: What a text calls it.
        :return: How it ended.
        """
        repository = self.default_branch.repository
        record = self.pull_request_source.pull_request(
            reference=PullRequestReference(repository=repository, number=number)
        )
        if record is None:
            return self.of_issue(number=number, name=name)
        if record.is_open:
            return None
        address = repository.pull_request_url(number=number)
        if not record.was_merged:
            return EndedWork(
                name=name,
                endings=(WorkEnding.GIVEN_UP,),
                description=WorkEnding.GIVEN_UP,
                address=address,
            )
        ending = WorkEnding.MERGED
        if not record.merges_into_default_branch:
            ending = WorkEnding.MERGED_ELSEWHERE
        if self.default_branch.reverted_pull_request(number=number):
            ending = WorkEnding.REVERTED
        _, _, circumstance = ending.partition(WorkEnding.MERGED)
        return EndedWork(
            name=name,
            endings=(ending,),
            description=f"{WorkEnding.MERGED} on "
            f"{record.merged_at.date().isoformat()}{circumstance}",
            address=address,
        )

    def of_issue(self, *, number: int, name: str) -> WorkState:
        """
        :param number: A number no pull request has.
        :param name: What a text calls it.
        :return: How the issue of that number ended.
        """
        if number in {issue.number for issue in self.open_issues}:
            return None
        address = self.pull_request_source.issue_url(
            repository=self.default_branch.repository, number=number
        )
        if address is None or not self.open_issues:
            return NotChecked(subject=name, reason=NotCheckedReason.UNKNOWN_NUMBER)
        return EndedWork(
            name=name,
            endings=(WorkEnding.CLOSED,),
            description=WorkEnding.CLOSED,
            address=address,
        )

    def of_name(self, *, name: str) -> WorkState:
        """
        :param name: A word that may be an item's id or a branch.
        :return: How the work of that name ended, ``None`` for any other word.
        """
        plan_identifier, _, identifier = name.rpartition("/")
        listed = [
            item
            for item in self.plans.written.items
            if item.item.identifier == identifier
            and plan_identifier in {"", item.manifest.identifier}
        ]
        if listed:
            return self.of_items(items=listed, name=name)
        merge = self.default_branch.merges_by_branch.get(name)
        if merge is not None:
            return EndedWork(
                name=name,
                endings=(WorkEnding.MERGED,),
                description=f"{WorkEnding.MERGED} on "
                f"{merge.landed_at.date().isoformat()}",
                address=self.default_branch.repository.commit_url(commit=merge.commit),
                is_only_meaning=False,
            )
        if plan_identifier:
            return self.of_unlisted(
                reference=ItemReference(
                    plan_id=plan_identifier, item_identifier=identifier
                ),
                name=name,
            )
        if identifier in self.plans.written.listed_identifiers:
            return None
        if any(identifier in plan.text for plan in self.plans.written.unreadable):
            return NotChecked(subject=name, reason=NotCheckedReason.UNREADABLE_PLAN)
        removed = self.history.removed_item(identifier=identifier)
        return None if removed is None else self.of_removed(item=removed, name=name)

    def of_unlisted(self, *, reference: ItemReference, name: str) -> WorkState:
        """
        :param reference: An item its plan does not list.
        :param name: What a text calls it.
        :return: How it ended by what its own plan held before, ``None`` where these
            notes hold no such plan and never held the item.
        """
        plans = self.plans.written
        if reference.plan_id in {plan.identifier for plan in plans.unreadable}:
            return NotChecked(subject=name, reason=NotCheckedReason.UNREADABLE_PLAN)
        removed = self.history.removed_item(
            identifier=reference.item_identifier, plan_identifier=reference.plan_id
        )
        if removed is not None:
            return self.of_removed(item=removed, name=name)
        if reference.plan_id in {plan.manifest.identifier for plan in plans.plans}:
            return self.gone(name=name)
        return None

    def gone(self, *, name: str) -> EndedWork:
        """
        :param name: What a text calls work the plan it means does not hold.
        :return: That whoever looks for it there finds nothing.
        """
        identifier = name.rpartition("/")[2]
        holder = "no plan holds"
        if identifier in self.plans.written.listed_identifiers:
            holder = "only another plan holds"
        elif identifier in self.history.listed_identifiers:
            holder = "no plan holds any more"
        return EndedWork(
            name=name, endings=(WorkEnding.GONE,), description=f"which {holder}"
        )

    @staticmethod
    def of_items(*, items: Sequence[WrittenItem], name: str) -> EndedWork | None:
        """
        :param items: Items the plans list.
        :param name: What a text calls them.
        :return: How they ended.
        """
        if any(item.open_items for item in items):
            return None
        statuses = {item.item.status for item in items}
        endings = tuple(ending for ending in WorkEnding if ending in statuses)
        return EndedWork(
            name=name,
            endings=endings,
            description=f"which is {' or '.join(endings)}",
            is_only_meaning=len(items) == 1,
        )

    def of_removed(self, *, item: RemovedItem, name: str) -> WorkState:
        """
        :param item: An item no plan lists any more.
        :param name: What a text calls it.
        :return: How it ended.
        """
        pull_request = item.pull_request
        is_ours = (
            pull_request is not None
            and pull_request.repository == self.default_branch.repository
        )
        if is_ours and self.default_branch.reverted_pull_request(
            number=pull_request.number
        ):
            return self.of_number(number=pull_request.number, name=name)
        if item.was_done or item.item.branch in self.default_branch.merges_by_branch:
            return EndedWork(
                name=name,
                endings=(WorkEnding.DONE,),
                description=f"which is {WorkEnding.DONE}",
            )
        if pull_request is None:
            return self.gone(name=name)
        subject = f"{pull_request.repository}#{pull_request.number} of {name}"
        if not is_ours:
            return NotChecked(subject=subject, reason=NotCheckedReason.OTHER_REPOSITORY)
        record = self.pull_request_source.pull_request(reference=pull_request)
        if record is None:
            return NotChecked(subject=subject, reason=NotCheckedReason.UNKNOWN_NUMBER)
        if record.was_merged:
            return self.of_number(number=pull_request.number, name=name)
        return self.gone(name=name)

    def of_dependency(self, *, entry: str, plan_identifier: str) -> WorkState:
        """
        :param entry: A dependency as an item records it.
        :param plan_identifier: The item's plan.
        :return: How what it names ended.
        """
        reference = DependencyReference.from_text(text=entry).qualified_in(
            plan_id=plan_identifier
        )
        if reference.names_another_repository:
            return NotChecked(subject=entry, reason=NotCheckedReason.OTHER_NOTES)
        named = [
            item
            for plan in self.plans.written.plans
            if plan.manifest.identifier == reference.plan_id
            for item in plan.items
            if isinstance(reference, PlanReference)
            or item.item.identifier == reference.item_identifier
        ]
        if named:
            return self.of_items(items=named, name=entry)
        if isinstance(reference, PlanReference):
            return self.gone(name=entry)
        return self.of_unlisted(reference=reference, name=entry) or self.gone(
            name=entry
        )

    def of_awaited(self, *, entry: str, item: WrittenItem) -> WorkState:
        """
        :param entry: What an item waits for or was folded into, as it records it.
        :param item: The item.
        :return: How that ended.
        """
        pull_request = AwaitedPullRequest.from_text(text=entry)
        if pull_request is not None:
            if item.repository != self.default_branch.repository:
                return NotChecked(
                    subject=entry, reason=NotCheckedReason.OTHER_REPOSITORY
                )
            return self.of_number(number=pull_request.number, name=entry)
        return self.of_dependency(entry=entry, plan_identifier=item.manifest.identifier)


# %% where the plans name it


class WorkNameGroup(StrEnum):
    """
    The groups of the patterns that hold a name.
    """

    NAME = "name"
    """
    An item's id, with its plan's or without, or a branch.
    """

    PERSON = "person"
    """
    Whose notes hold what a sentence names.
    """


class Determiner(StrEnum):
    """
    The words that make the next one a thing's, as in *an item's notes*.
    """

    A = "a"
    """
    Before a consonant.
    """

    AN = "an"
    """
    Before a vowel.
    """

    THE = "the"
    """
    Before a thing told already.
    """

    THAT = "that"
    """
    Before a thing pointed at.
    """

    EACH = "each"
    """
    Before every one of several things.
    """

    EVERY = "every"
    """
    Before all things of a kind.
    """


class DayWord(StrEnum):
    """
    The days notes are named by, as in *today's notes*.
    """

    TODAY = "today"
    """
    The day of writing.
    """

    YESTERDAY = "yesterday"
    """
    The day before it.
    """


@dataclass(frozen=True, kw_only=True)
class EndedWorkFinder(FaultFinder):
    """
    Finds items held by work that has ended: for certain where a field says so, for a
    reader to judge where a sentence does.
    """

    states: WorkStates
    """
    What became of the work the plans name.
    """

    @classproperty
    def kind(cls) -> FaultKind:
        return FaultKind.HELD_BY_ENDED_WORK

    @classproperty
    def proposal(cls) -> str:
        return "Does this still hold?"

    @staticmethod
    @cache
    def work_name_pattern() -> re.Pattern[str]:
        """
        >>> pattern = EndedWorkFinder.work_name_pattern()
        >>> pattern.findall("See `oven/new-door`, a well-known one, not a-b.py.")
        ['oven/new-door', 'well-known']

        :return: The pattern of a word that may be an item's id or a branch: prose is
            told apart by the hyphen.
        """
        word = CharacterClass.WORD_CHARACTER.one_or_more()
        part = CharacterSet.any_of(CharacterClass.WORD_CHARACTER, "-").one_or_more()
        return RegularExpression.sequence(
            RegularExpression.negative_lookbehind(
                piece=CharacterSet.any_of(CharacterClass.WORD_CHARACTER, "/.#@:-")
            ),
            RegularExpression.sequence(
                RegularExpression.sequence(part, "/").zero_or_more(),
                word,
                RegularExpression.sequence("-", word).one_or_more(),
            ).captured_as(group=WorkNameGroup.NAME),
            RegularExpression.negative_lookahead(
                piece=RegularExpression.either(
                    CharacterSet.any_of(CharacterClass.WORD_CHARACTER, "-/"),
                    RegularExpression.sequence(".", CharacterClass.WORD_CHARACTER),
                )
            ),
        ).compiled()

    @staticmethod
    @cache
    def persons_notes_pattern() -> re.Pattern[str]:
        """
        >>> pattern = EndedWorkFinder.persons_notes_pattern()
        >>> pattern.findall("In pastry-cook's notes, not in the item's notes.")
        ['pastry-cook']

        :return: The pattern by which a sentence says that someone's notes hold what it
            names. Those who write of their own notes do not name themselves.
        """
        pattern = RegularExpression.sequence(
            *(
                RegularExpression.negative_lookbehind(
                    piece=RegularExpression.sequence(
                        Anchor.WORD_BOUNDARY, determiner, Separator.SPACE
                    )
                )
                for determiner in Determiner
            ),
            Anchor.WORD_BOUNDARY,
            RegularExpression.negative_lookahead(
                piece=RegularExpression.sequence(
                    RegularExpression.either(*DayWord), Anchor.WORD_BOUNDARY
                )
            ),
            CharacterSet.any_of(CharacterClass.WORD_CHARACTER, "-")
            .one_or_more()
            .captured_as(group=WorkNameGroup.PERSON),
            CharacterSet.any_of("'\N{RIGHT SINGLE QUOTATION MARK}"),
            "s notes",
        )
        return pattern.case_insensitive().compiled()

    def find(self, *, plans: OpenPlans) -> Iterator[Outcome]:
        for item in plans.items:
            yield from self.found_in_fields(item=item)
        for part in plans.parts:
            for text in part.texts:
                for sentence in text.sentences:
                    yield from self.found_in_sentence(
                        part=part, text=text, sentence=sentence
                    )

    def found_in_fields(self, *, item: WrittenItem) -> Iterator[Outcome]:
        """
        :param item: An item.
        :return: Each work its fields name that ended, or was not checked.
        """
        named = []
        if item.open_items:
            named += [
                (
                    f"Depends on {entry}",
                    self.states.of_dependency(
                        entry=entry, plan_identifier=item.manifest.identifier
                    ),
                )
                for entry in item.item.dependencies
            ]
            named += [
                (f"Waits for {entry}", self.states.of_awaited(entry=entry, item=item))
                for entry in item.item.awaited_work
            ]
        successor = item.item.successor
        if successor is not None:
            state = self.states.of_awaited(entry=successor, item=item)
            named.append((f"Folded into {successor}", state))
        for quote, state in named:
            if isinstance(state, NotChecked):
                yield state.named_in(part=item.reference_text)
            elif state is not None:
                yield self.finding(
                    part=item.reference_text,
                    evidence=(Evidence(quote=quote), state.evidence),
                    certainty=Certainty.CERTAIN,
                )

    def found_in_sentence(
        self, *, part: WrittenPart, text: DatedText, sentence: str
    ) -> Iterator[Outcome]:
        """
        :param part: A part of a plan.
        :param text: One of its texts.
        :param sentence: One of the text's sentences.
        :return: One finding on all the ended work the sentence waits for, or one
            mention where it does not say that it waits, and what was not checked.
        """
        is_waiting = text.is_blocker or HoldingWord.is_in(text=sentence)
        states = list(self.states_named_in(part=part, sentence=sentence))
        yield from (
            state.named_in(part=part.reference_text)
            for state in states
            if isinstance(state, NotChecked)
            and (is_waiting or state.reason == NotCheckedReason.OTHER_PERSONS_NOTES)
        )
        named = [state for state in states if isinstance(state, EndedWork)]
        ended = [
            state
            for state in named
            if is_waiting or state.is_gone and not RemovalWord.is_in(sentence=sentence)
        ]
        evidence = (
            Evidence(quote=sentence),
            *dict.fromkeys(state.evidence for state in ended or named),
        )
        if named and not ended:
            yield EndedWorkMention(part=part.reference_text, evidence=evidence)
        if ended:
            is_certain = (
                text.is_blocker
                and self.is_reference(text=text.text)
                and all(state.is_only_meaning for state in ended)
            )
            yield self.finding(
                part=part.reference_text,
                evidence=evidence,
                certainty=Certainty.CERTAIN if is_certain else Certainty.TO_READ,
            )

    @classmethod
    def is_reference(cls, *, text: str) -> bool:
        """
        :param text: A blocker.
        :return: Whether it is the name of some work and nothing else.
        """
        mention = PullRequestMention.pattern().compiled().fullmatch(text)
        if mention is not None:
            return PullRequestMention.from_match(match=mention).is_plain
        return cls.work_name_pattern().fullmatch(text) is not None

    def states_named_in(
        self, *, part: WrittenPart, sentence: str
    ) -> Iterator[EndedWork | NotChecked]:
        """
        :param part: A part of a plan.
        :param sentence: One of its sentences.
        :return: What became of each number and name in it that is not still to come.
        """
        names = RepositoryNames(
            own=self.default_branch.repository,
            others=self.states.plans.other_repositories,
        )
        is_ours = part.manifest.default_repository == self.default_branch.repository
        for mention in PullRequestMention.all_in(text=sentence):
            if is_ours and names.certainly_owns(mention=mention, sentence=sentence):
                state = self.states.of_number(number=mention.number, name=mention.text)
            else:
                state = NotChecked(
                    subject=mention.text, reason=NotCheckedReason.OTHER_REPOSITORY
                )
            if state is not None:
                yield state
        named = dict.fromkeys(self.work_name_pattern().findall(sentence))
        persons = self.persons_notes_pattern().findall(sentence)
        if persons:
            yield from (
                NotChecked(subject=name, reason=NotCheckedReason.OTHER_PERSONS_NOTES)
                for name in named
                if name not in persons
            )
            return
        for name in named:
            state = self.states.of_name(name=name)
            if state is not None:
                yield state
