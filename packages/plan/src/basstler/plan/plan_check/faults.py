"""
The faults a script can decide from what the plans, the default branch and GitHub say.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections import defaultdict
from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from enum import StrEnum
from functools import cache

from basstler.class_property import classproperty
from basstler.git.commit import GitCommit
from basstler.github.pull_request_source import PullRequestSource
from basstler.github.pull_request_state import PullRequestRecord
from basstler.github.repository import PullRequestReference
from basstler.plan.model import ItemStatus
from basstler.plan.plan_check.code_names import CodeName
from basstler.plan.plan_check.default_branch import DefaultBranch
from basstler.plan.plan_check.finding import (
    Certainty,
    Evidence,
    FaultKind,
    Finding,
    SafeRepair,
)
from basstler.plan.plan_check.written_items import DatedText, WrittenItem
from basstler.regular_expression import (
    Anchor,
    CharacterClass,
    CharacterRange,
    CharacterSet,
    RegularExpression,
)

# %% finding one kind of fault


@dataclass(frozen=True, kw_only=True)
class FaultFinder(ABC):
    """
    Finds one kind of fault in the items of a notes branch.
    """

    default_branch: DefaultBranch
    """
    The default branch the items are compared with.
    """

    @classproperty
    @abstractmethod
    def kind(cls) -> FaultKind:
        """
        The kind it finds.
        """

    @classproperty
    @abstractmethod
    def proposal(cls) -> str:
        """
        What to do about an item with the fault.
        """

    @classproperty
    def certainty(cls) -> Certainty:
        """
        How sure what it finds is.
        """
        return Certainty.EXACT

    @abstractmethod
    def find(self, *, items: Sequence[WrittenItem]) -> Iterator[Finding]:
        """
        :param items: The items to look at, none of them done.
        :return: What is wrong with them.
        """

    def finding(
        self,
        *,
        item: WrittenItem,
        evidence: tuple[Evidence, ...],
        repair: SafeRepair | None = None,
    ) -> Finding:
        """
        :param item: The faulty item.
        :param evidence: What shows the fault.
        :param repair: The repair that is safe, if one is.
        :return: The finding.
        """
        return Finding(
            item=item.reference.text,
            kind=self.kind,
            certainty=self.certainty,
            evidence=evidence,
            proposal=self.proposal,
            repair=repair,
        )


# %% faults the default branch shows


@dataclass(frozen=True, kw_only=True)
class SameTitleFinder(FaultFinder):
    """
    Finds items whose title a landed change has.
    """

    @classproperty
    def kind(cls) -> FaultKind:
        return FaultKind.LANDED_AS_ANOTHER_CHANGE

    @classproperty
    def proposal(cls) -> str:
        return "Record it done, and close its own pull request if one is still open."

    @staticmethod
    def words(*, title: str) -> tuple[str, ...]:
        """
        :param title: A title.
        :return: Its words, without case and punctuation.
        """
        word = CharacterClass.WORD_CHARACTER.one_or_more().compiled()
        return tuple(word.findall(title.casefold()))

    def find(self, *, items: Sequence[WrittenItem]) -> Iterator[Finding]:
        changes = {
            self.words(title=change.title): change
            for change in self.default_branch.changes
        }
        for item in items:
            change = changes.get(self.words(title=item.title.text))
            if change is not None:
                yield self.finding(
                    item=item,
                    evidence=(
                        Evidence(quote=item.title.text),
                        self.default_branch.evidence_of(change=change),
                    ),
                )


@dataclass(frozen=True, kw_only=True)
class MentionedPart:
    """
    A name of code in a text of an item, by one of the parts it is made of.
    """

    item: WrittenItem
    """
    The item.
    """

    text: DatedText
    """
    The text.
    """

    name: CodeName
    """
    The name.
    """

    part: str
    """
    What the default branch would hold.
    """

    @property
    def sentence(self) -> str:
        """
        The sentence of the text that mentions the name first.
        """
        start = self.text.text.index(self.name.text)
        return self.text.sentence_around(start=start, end=start + len(self.name.text))

    @classmethod
    def all_in(cls, *, item: WrittenItem, text: DatedText) -> Iterator[MentionedPart]:
        """
        :param item: An item.
        :param text: One of its texts.
        :return: Every name the text mentions, by each of its parts.
        """
        for name in CodeName.mentioned_in(text=text.text):
            for part in name.parts:
                yield cls(item=item, text=text, name=name, part=part)


@dataclass(frozen=True, kw_only=True)
class GoneNameFinder(FaultFinder):
    """
    Finds items naming code the default branch defined when the text was written, or at a
    commit the text cites, and does not mention any more.
    """

    @classproperty
    def kind(cls) -> FaultKind:
        return FaultKind.NAME_GONE

    @classproperty
    def certainty(cls) -> Certainty:
        """
        :attr:`FaultFinder.certainty`, left to a reader for this kind.
        """
        return Certainty.LIKELY

    @classproperty
    def proposal(cls) -> str:
        return (
            "Read what replaced it, then correct the text, or drop the item if that "
            "did its work."
        )

    @staticmethod
    @cache
    def cited_commit_pattern() -> re.Pattern[str]:
        """
        :return: The pattern of a commit's hash, abbreviated or not.
        """
        digit = CharacterSet.any_of(CharacterRange.ASCII_DIGIT, "abcdef")
        return RegularExpression.sequence(
            Anchor.WORD_BOUNDARY,
            RegularExpression.lookahead(
                piece=RegularExpression.sequence(
                    digit.zero_or_more(), CharacterClass.DIGIT
                )
            ),
            digit.repeated(minimum=7, maximum=40),
            Anchor.WORD_BOUNDARY,
        ).compiled()

    def find(self, *, items: Sequence[WrittenItem]) -> Iterator[Finding]:
        mentions = [
            mention
            for item in items
            for text in item.texts
            for mention in MentionedPart.all_in(item=item, text=text)
        ]
        named = {mention.part for mention in mentions}
        head = self.default_branch.commit
        absent = named - self.default_branch.names_at(commit=head, names=named)
        absent_mentions = [mention for mention in mentions if mention.part in absent]
        meant = {
            text: self.commits_meant(text=text)
            for text in {mention.text for mention in absent_mentions}
        }
        held = self.held_before(mentions=absent_mentions, meant=meant)
        evidence: dict[str, list[Evidence]] = defaultdict(list)
        for mention in absent_mentions:
            holding = next(
                (
                    commit
                    for commit in meant[mention.text]
                    if mention.part in held[commit]
                ),
                None,
            )
            if holding is not None:
                evidence[mention.item.reference.text] += [
                    Evidence(quote=mention.sentence),
                    self.evidence_of_loss(name=mention.name, held_at=holding),
                ]
        for item in items:
            if item.reference.text in evidence:
                yield self.finding(
                    item=item,
                    evidence=tuple(dict.fromkeys(evidence[item.reference.text])),
                )

    def held_before(
        self,
        *,
        mentions: Sequence[MentionedPart],
        meant: dict[DatedText, tuple[GitCommit, ...]],
    ) -> dict[GitCommit, frozenset[str]]:
        """
        :param mentions: Mentions of names the default branch does not hold now.
        :param meant: The commits each text speaks of.
        :return: Which of the names it defined at each commit the texts mean.
        """
        names: dict[GitCommit, set[str]] = defaultdict(set)
        for mention in mentions:
            for commit in meant[mention.text]:
                names[commit].add(mention.part)
        with ThreadPoolExecutor() as executor:
            reads = {
                commit: executor.submit(
                    self.default_branch.definitions_at, commit=commit, names=parts
                )
                for commit, parts in names.items()
            }
            return {commit: read.result() for commit, read in reads.items()}

    def commits_meant(self, *, text: DatedText) -> tuple[GitCommit, ...]:
        """
        :param text: A text of an item.
        :return: The default branch's commits it speaks of: the latest when it was
            written, and those it cites.
        """
        latest = self.default_branch.commit_at(moment=text.written_at)
        cited = (
            GitCommit(object_hash=commit)
            for commit in self.cited_commit_pattern().findall(text.text)
            if self.default_branch.holds(commit=commit)
        )
        return tuple(commit for commit in (latest, *cited) if commit is not None)

    def evidence_of_loss(self, *, name: CodeName, held_at: GitCommit) -> Evidence:
        """
        :param name: A name the default branch does not hold.
        :param held_at: A commit at which it did.
        :return: What shows that it is gone.
        """
        return Evidence(
            quote=f"{name.text} is on the default branch no more, and was here",
            address=self.default_branch.repository.commit_url(commit=held_at),
        )


# %% faults the plans show


@dataclass(frozen=True, kw_only=True)
class PlannedTwiceFinder(FaultFinder):
    """
    Finds items of one name in two plans that mention the same code.
    """

    @classproperty
    def kind(cls) -> FaultKind:
        return FaultKind.PLANNED_TWICE

    @classproperty
    def certainty(cls) -> Certainty:
        """
        :attr:`FaultFinder.certainty`, left to a reader for this kind.
        """
        return Certainty.LIKELY

    @classproperty
    def proposal(cls) -> str:
        return "Keep it in one plan, with what only the other says."

    def find(self, *, items: Sequence[WrittenItem]) -> Iterator[Finding]:
        by_identifier: dict[str, list[WrittenItem]] = defaultdict(list)
        for item in items:
            by_identifier[item.item.identifier].append(item)
        for first, *others in by_identifier.values():
            twins = [
                other
                for other in others
                if self.code_parts(item=first) & self.code_parts(item=other)
            ]
            if twins:
                yield self.finding(
                    item=first,
                    evidence=tuple(
                        Evidence(
                            quote=f"{item.reference.text}: "
                            + " ".join(text.text for text in item.texts)
                        )
                        for item in (first, *twins)
                    ),
                )

    @staticmethod
    def code_parts(*, item: WrittenItem) -> set[str]:
        """
        :param item: An item.
        :return: The names of code its texts mention.
        """
        return {
            part
            for text in item.texts
            for name in CodeName.mentioned_in(text=text.text)
            for part in name.parts
        }


class Disposal(StrEnum):
    """
    What opens the notes of an item no one is going to do.
    """

    DROPPED = "Dropped"
    """
    The work is not wanted.
    """

    FOLDED = "Folded into"
    """
    Another item holds the work.
    """

    ABSORBED = "Absorbed by"
    """
    Another item does the work on its way.
    """

    SUPERSEDED = "Superseded by"
    """
    Another item takes its place.
    """


@dataclass(frozen=True, kw_only=True)
class DroppedItemFinder(FaultFinder):
    """
    Finds deferred items whose notes open by saying that they are not going to be done.
    """

    @classproperty
    def kind(cls) -> FaultKind:
        return FaultKind.DROPPED_ITEM_KEPT

    @classproperty
    def proposal(cls) -> str:
        return (
            "Remove it, once the item that took its work holds what only its notes say."
        )

    @staticmethod
    @cache
    def disposal_pattern() -> re.Pattern[str]:
        """
        :return: The pattern of notes that open with a disposal.
        """
        return (
            RegularExpression.sequence(
                Anchor.TEXT_START,
                RegularExpression.either(*Disposal),
                Anchor.WORD_BOUNDARY,
            )
            .case_insensitive()
            .compiled()
        )

    def find(self, *, items: Sequence[WrittenItem]) -> Iterator[Finding]:
        for item in items:
            if item.item.status is not ItemStatus.DEFERRED or item.notes is None:
                continue
            if self.disposal_pattern().match(item.notes.text):
                yield self.finding(
                    item=item, evidence=(Evidence(quote=item.notes.text),)
                )


# %% faults pull requests show


@dataclass(frozen=True, kw_only=True)
class PullRequestFaultFinder(FaultFinder, ABC):
    """
    Finds a fault that a pull request's state shows.
    """

    pull_request_source: PullRequestSource
    """
    Where pull requests are read from.
    """

    def record_of(self, *, number: int) -> PullRequestRecord | None:
        """
        :param number: A pull request's number on the default branch's repository.
        :return: What GitHub says of it, ``None`` where no pull request has the number.
        """
        return self.pull_request_source.pull_request(
            reference=PullRequestReference(
                repository=self.default_branch.repository, number=number
            )
        )

    def landed(self, *, number: int) -> bool:
        """
        :param number: A pull request's number.
        :return: Whether it merged into the default branch.
        """
        record = self.record_of(number=number)
        return (
            record is not None
            and record.was_merged
            and record.merges_into_default_branch is True
        )

    def evidence_of_merge(self, *, number: int) -> Evidence:
        """
        :param number: The number of a merged pull request.
        :return: Where it can be read.
        """
        return Evidence(
            quote=f"#{number} merged",
            address=self.default_branch.repository.pull_request_url(number=number),
        )


@dataclass(frozen=True, kw_only=True)
class ClosedPullRequestFinder(PullRequestFaultFinder):
    """
    Finds items underway on a pull request that was closed without merging.
    """

    @classproperty
    def kind(cls) -> FaultKind:
        return FaultKind.PULL_REQUEST_CLOSED

    @classproperty
    def proposal(cls) -> str:
        return "Find where the work went, then record that, or drop the item."

    def find(self, *, items: Sequence[WrittenItem]) -> Iterator[Finding]:
        for item in items:
            number = item.item.pull_request_number
            if number is None or item.item.status is ItemStatus.DEFERRED:
                continue
            record = self.record_of(number=number)
            if record is None or record.is_open or record.was_merged:
                continue
            repository = self.default_branch.repository
            yield self.finding(
                item=item,
                evidence=(
                    Evidence(
                        quote=f"#{number} was closed without merging",
                        address=repository.pull_request_url(number=number),
                    ),
                ),
            )


class ReferencedNumber(StrEnum):
    """
    The group of a pattern that holds a pull request's number.
    """

    NUMBER = "number"
    """
    The digits after ``#``.
    """

    @classproperty
    def piece(cls) -> RegularExpression:
        """
        The pattern of a pull request of the plan's own repository.
        """
        return RegularExpression.sequence(
            RegularExpression.negative_lookbehind(piece=CharacterClass.WORD_CHARACTER),
            "#",
            CharacterClass.DIGIT.one_or_more().captured_as(group=cls.NUMBER),
            Anchor.WORD_BOUNDARY,
        )


@dataclass(frozen=True, kw_only=True)
class FoldedWorkFinder(PullRequestFaultFinder):
    """
    Finds items whose notes open by saying that another pull request holds their work,
    where that one landed.
    """

    @classproperty
    def kind(cls) -> FaultKind:
        return FaultKind.FOLDED_WORK_LANDED

    @classproperty
    def proposal(cls) -> str:
        return "Record it done."

    @staticmethod
    @cache
    def folded_pattern() -> re.Pattern[str]:
        """
        :return: The pattern of notes whose first sentence names the pull request.
        """
        return (
            RegularExpression.sequence(
                Anchor.TEXT_START,
                RegularExpression.either(Disposal.FOLDED, Disposal.ABSORBED),
                CharacterSet.any_except(".").one_or_more(),
                ReferencedNumber.piece,
            )
            .case_insensitive()
            .compiled()
        )

    def find(self, *, items: Sequence[WrittenItem]) -> Iterator[Finding]:
        for item in items:
            if item.notes is None or item.item.status is ItemStatus.DEFERRED:
                continue
            folded = self.folded_pattern().match(item.notes.text)
            if folded is None:
                continue
            number = int(folded[ReferencedNumber.NUMBER])
            if not self.landed(number=number):
                continue
            # Any further sentence may hold work the other pull request did not do.
            says_nothing_else = ". " not in item.notes.text and not item.blockers
            is_safe = says_nothing_else and item.item.pull_request_number is None
            yield self.finding(
                item=item,
                evidence=(
                    Evidence(quote=item.notes.text),
                    self.evidence_of_merge(number=number),
                ),
                repair=SafeRepair.RECORD_DONE if is_safe else None,
            )
