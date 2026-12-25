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
    DependencyReference,
    PlanReference,
)
from basstler.plan.model import ItemStatus
from basstler.plan.plan_check.default_branch import DefaultBranch
from basstler.plan.plan_check.faults import FaultFinder, RemovalWord
from basstler.plan.plan_check.finding import (
    Certainty,
    Evidence,
    FaultKind,
    NotChecked,
    NotCheckedReason,
    Outcome,
)
from basstler.plan.plan_check.plan_history import PlanHistory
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
    CharacterClass,
    CharacterSet,
    RegularExpression,
)

# %% how work ended


@dataclass(frozen=True, kw_only=True)
class EndedWork:
    """
    Work something names that is over.
    """

    name: str
    """
    What the text calls it.
    """

    ending: str
    """
    How it ended.
    """

    address: str | None = None
    """
    Where that can be read, ``None`` for the plans.
    """

    is_gone: bool = False
    """
    Whether whoever looks for it finds nothing.
    """

    @property
    def evidence(self) -> Evidence:
        """
        What a person is shown of it.
        """
        return Evidence(
            quote=f"Names {self.name}, {self.ending}",
            address=self.address,
            identity=self.address or self.name,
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
                name=name, ending="closed without merging", address=address
            )
        ending = f"merged on {record.merged_at.date().isoformat()}"
        if not record.merges_into_default_branch:
            ending += " into another branch"
        if self.default_branch.reverted_pull_request(number=number):
            ending += " and reverted since"
        return EndedWork(name=name, ending=ending, address=address)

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
        return EndedWork(name=name, ending="closed", address=address)

    def of_name(self, *, name: str) -> WorkState:
        """
        :param name: A word that may be an item's id or a branch.
        :return: How the work of that name ended, ``None`` for any other word.
        """
        merge = self.default_branch.merges_by_branch.get(name)
        if merge is not None:
            return EndedWork(
                name=name,
                ending=f"merged on {merge.landed_at.date().isoformat()}",
                address=self.default_branch.repository.commit_url(commit=merge.commit),
            )
        identifier = name.rpartition("/")[2]
        listed = [
            item
            for item in self.plans.written.items
            if item.item.identifier == identifier
        ]
        if listed:
            return self.of_items(items=listed, name=name)
        if identifier in self.plans.written.listed_identifiers:
            return None
        return self.of_removed_item(identifier=identifier, name=name)

    @staticmethod
    def of_items(*, items: Sequence[WrittenItem], name: str) -> EndedWork | None:
        """
        :param items: Items the plans list.
        :param name: What a text calls them.
        :return: How they ended.
        """
        if any(item.open_items for item in items):
            return None
        statuses = dict.fromkeys(item.item.status for item in items)
        return EndedWork(name=name, ending=f"which is {' or '.join(statuses)}")

    def of_removed_item(self, *, identifier: str, name: str) -> WorkState:
        """
        :param identifier: A word that no plan lists as an id.
        :param name: What a text calls it.
        :return: How the item that had the id ended, ``None`` where none did.
        """
        removed = self.history.removed_item(identifier=identifier)
        if removed is None:
            return None
        if (
            removed.was_done
            or removed.item.branch in self.default_branch.merges_by_branch
        ):
            return EndedWork(name=name, ending=f"which is {ItemStatus.DONE}")
        gone = EndedWork(name=name, ending="which no plan holds any more", is_gone=True)
        pull_request = removed.pull_request
        if pull_request is None:
            return gone
        subject = f"{pull_request.repository}#{pull_request.number} of {name}"
        if pull_request.repository != self.default_branch.repository:
            return NotChecked(subject=subject, reason=NotCheckedReason.OTHER_REPOSITORY)
        record = self.pull_request_source.pull_request(reference=pull_request)
        if record is None:
            return NotChecked(subject=subject, reason=NotCheckedReason.UNKNOWN_NUMBER)
        if record.was_merged:
            return self.of_number(number=pull_request.number, name=name)
        return gone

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
        return EndedWork(name=entry, ending="which no plan holds", is_gone=True)


# %% where the plans name it


class WorkNameGroup(StrEnum):
    """
    The group of a pattern that holds a name.
    """

    NAME = "name"
    """
    An item's id, with its plan's or without, or a branch.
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

    def find(self, *, plans: OpenPlans) -> Iterator[Outcome]:
        for item in plans.active_items:
            yield from self.found_in_dependencies(item=item)
        for part in plans.parts:
            for text in part.texts:
                for sentence in text.sentences:
                    yield from self.found_in_sentence(
                        part=part, text=text, sentence=sentence
                    )

    def found_in_dependencies(self, *, item: WrittenItem) -> Iterator[Outcome]:
        """
        :param item: An item.
        :return: Each of its dependencies that ended, or was not checked.
        """
        for entry in item.item.dependencies:
            state = self.states.of_dependency(
                entry=entry, plan_identifier=item.manifest.identifier
            )
            if isinstance(state, NotChecked):
                yield state.named_in(part=item.reference_text)
            elif state is not None:
                yield self.finding(
                    part=item.reference_text,
                    evidence=(Evidence(quote=f"Depends on {entry}"), state.evidence),
                    certainty=Certainty.CERTAIN,
                )

    def found_in_sentence(
        self, *, part: WrittenPart, text: DatedText, sentence: str
    ) -> Iterator[Outcome]:
        """
        :param part: A part of a plan.
        :param text: One of its texts.
        :param sentence: One of the text's sentences.
        :return: One finding on all the ended work the sentence waits for, and what of
            it was not checked.
        """
        is_waiting = text.is_blocker or HoldingWord.is_in(text=sentence)
        states = list(self.states_named_in(part=part, sentence=sentence))
        ended = [
            state
            for state in states
            if isinstance(state, EndedWork)
            and (
                is_waiting or state.is_gone and not RemovalWord.is_in(sentence=sentence)
            )
        ]
        if is_waiting:
            yield from (
                state.named_in(part=part.reference_text)
                for state in states
                if isinstance(state, NotChecked)
            )
        if ended:
            yield self.finding(
                part=part.reference_text,
                evidence=(
                    Evidence(quote=sentence),
                    *dict.fromkeys(state.evidence for state in ended),
                ),
                certainty=Certainty.CERTAIN
                if text.is_blocker and self.is_reference(text=text.text)
                else Certainty.TO_READ,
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
        for name in dict.fromkeys(self.work_name_pattern().findall(sentence)):
            state = self.states.of_name(name=name)
            if state is not None:
                yield state
