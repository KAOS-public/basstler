"""
The faults a script can decide from what the plans, the default branch and GitHub say.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from functools import cache

from basstler.class_property import classproperty
from basstler.git.commit import GitCommit
from basstler.github.pull_request_source import PullRequestSource
from basstler.github.pull_request_state import PullRequestRecord
from basstler.github.repository import PullRequestReference
from basstler.plan.model import ItemStatus
from basstler.plan.plan_check.code_names import CodeName
from basstler.plan.plan_check.default_branch import DefaultBranch, NameSearch
from basstler.plan.plan_check.finding import (
    Certainty,
    Evidence,
    FaultKind,
    Finding,
    NotChecked,
    Outcome,
)
from basstler.plan.plan_check.plan_history import PlanHistory
from basstler.plan.plan_check.pull_request_mentions import (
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
    CharacterRange,
    CharacterSet,
    RegularExpression,
    Separator,
)

# %% finding one kind of fault


@dataclass(frozen=True, kw_only=True)
class FaultFinder(ABC):
    """
    Finds one kind of fault in the plans of a notes branch.
    """

    default_branch: DefaultBranch
    """
    The default branch the plans are compared with.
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
        What to do about a part of a plan with the fault.
        """

    @abstractmethod
    def find(self, *, plans: OpenPlans) -> Iterator[Outcome]:
        """
        :param plans: The plans to look at.
        :return: What is wrong with them, and what was not looked at.
        """

    def finding(
        self,
        *,
        part: str,
        evidence: tuple[Evidence, ...],
        certainty: Certainty = Certainty.EXACT,
    ) -> Finding:
        """
        :param part: The name of the faulty part.
        :param evidence: What shows the fault.
        :param certainty: How sure it is.
        :return: The finding.
        """
        return Finding(
            part=part,
            kind=self.kind,
            certainty=certainty,
            evidence=evidence,
            proposal=self.proposal,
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

    def find(self, *, plans: OpenPlans) -> Iterator[Outcome]:
        changes = {
            self.words(title=change.title): change
            for change in self.default_branch.standing_changes
        }
        for item in plans.items:
            change = changes.get(self.words(title=item.title.text))
            if change is None:
                continue
            # Whoever writes a title that landed already may want the work again.
            landed_since = change.landed_at > item.title.written_at
            yield self.finding(
                part=item.reference_text,
                evidence=(
                    Evidence(quote=item.title.text),
                    self.default_branch.evidence_of(change=change),
                ),
                certainty=Certainty.EXACT if landed_since else Certainty.LIKELY,
            )


@dataclass(frozen=True, kw_only=True)
class MentionedPart:
    """
    A name of code in a text of the plans, by one of the parts it is made of.
    """

    plan_part: str
    """
    The name of the part of a plan the text is of.
    """

    branch_name: str | None
    """
    The branch that part's work is on, ``None`` where it has none.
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
    def all_in(cls, *, plan_part: WrittenPart) -> Iterator[MentionedPart]:
        """
        :param plan_part: A part of a plan.
        :return: Every name its texts mention, by each of the name's own parts.
        """
        for text in plan_part.texts:
            for name in CodeName.mentioned_in(text=text.text):
                for part in name.parts:
                    yield cls(
                        plan_part=plan_part.reference_text,
                        branch_name=plan_part.branch_name,
                        text=text,
                        name=name,
                        part=part,
                    )


class RemovalWord(StrEnum):
    """
    The words of a sentence saying itself that something it names is not there any more.
    """

    REMOVED = "removed"
    """
    It was taken out.
    """

    DROPPED = "dropped"
    """
    It was given up.
    """

    RENAMED = "renamed"
    """
    It has another name.
    """

    RENAMES = "renames"
    """
    It gets another name.
    """

    REPLACED = "replaced"
    """
    Something took its place.
    """

    REPLACES = "replaces"
    """
    Something takes its place.
    """

    SUPERSEDED = "superseded"
    """
    Something took its place.
    """

    SUPERSEDES = "supersedes"
    """
    Something takes its place.
    """

    ABSORBED = "absorbed"
    """
    Something else holds it.
    """

    ABSORBS = "absorbs"
    """
    Something else holds it.
    """

    FOLDED = "folded"
    """
    Something else holds it.
    """

    FOLDS = "folds"
    """
    Something else holds it.
    """

    PORTED = "ported"
    """
    It was moved.
    """

    @classmethod
    def is_in(cls, *, sentence: str) -> bool:
        """
        >>> RemovalWord.is_in(sentence="The mixer replaces the spoon.")
        True
        >>> RemovalWord.is_in(sentence="Use the spoon.")
        False

        :param sentence: A sentence.
        :return: Whether it holds one of the words.
        """
        words = CharacterClass.WORD_CHARACTER.one_or_more().compiled()
        return not set(cls).isdisjoint(words.findall(sentence.casefold()))


@dataclass(frozen=True, kw_only=True)
class GoneNameFinder(FaultFinder):
    """
    Finds texts naming code that the default branch defined once the plans named it, or
    at a commit the text cites, and does not mention any more.
    """

    history: PlanHistory
    """
    What the plans held before.
    """

    @classproperty
    def kind(cls) -> FaultKind:
        return FaultKind.NAME_GONE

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

    def find(self, *, plans: OpenPlans) -> Iterator[Outcome]:
        mentions = [
            mention
            for plan_part in plans.parts
            for mention in MentionedPart.all_in(plan_part=plan_part)
        ]
        named = {mention.part for mention in mentions}
        now = self.default_branch.names_at(
            commit=self.default_branch.commit, names=named
        )
        if now.failure is not None:
            yield now.failure
            return
        absent = [
            mention
            for mention in mentions
            if mention.part not in now.found
            and not RemovalWord.is_in(sentence=mention.sentence)
        ]
        meant = {mention: self.commits_meant(mention=mention) for mention in absent}
        held = self.definitions_by_commit(meant=meant)
        added = self.definitions_by_branch(mentions=absent)
        yield from dict.fromkeys(
            search.failure
            for search in (*held.values(), *added.values())
            if search.failure is not None
        )
        evidence: dict[str, list[Evidence]] = defaultdict(list)
        for mention, commits in meant.items():
            holding = next(
                (commit for commit in commits if mention.part in held[commit].found),
                None,
            )
            on_branch = added.get(mention.branch_name)
            if holding is None or (
                on_branch is not None
                and holding not in self.commits_cited(text=mention.text)
                and (on_branch.failure is not None or mention.part in on_branch.found)
            ):
                continue
            evidence[mention.plan_part] += [
                Evidence(quote=mention.sentence),
                self.evidence_of_loss(name=mention.name, held_at=holding),
            ]
        for part, shown in evidence.items():
            yield self.finding(
                part=part,
                evidence=tuple(dict.fromkeys(shown)),
                certainty=Certainty.LIKELY,
            )

    def definitions_by_commit(
        self, *, meant: Mapping[MentionedPart, tuple[GitCommit, ...]]
    ) -> dict[GitCommit, NameSearch]:
        """
        :param meant: Mentions of names the default branch does not hold now, and the
            commits each speaks of.
        :return: Which of the names each of those commits defines.
        """
        names: dict[GitCommit, set[str]] = defaultdict(set)
        for mention, commits in meant.items():
            for commit in commits:
                names[commit].add(mention.part)
        with ThreadPoolExecutor() as executor:
            reads = {
                commit: executor.submit(
                    self.default_branch.definitions_at, commit=commit, names=parts
                )
                for commit, parts in names.items()
            }
            return {commit: read.result() for commit, read in reads.items()}

    def definitions_by_branch(
        self, *, mentions: Sequence[MentionedPart]
    ) -> dict[str, NameSearch]:
        """
        :param mentions: Mentions of names the default branch does not hold now.
        :return: Which of the names the branch of each mentioning item defines anew,
            where this clone holds the branch.
        """
        names: dict[str, set[str]] = defaultdict(set)
        for mention in mentions:
            if mention.branch_name is not None:
                names[mention.branch_name].add(mention.part)
        return {
            branch_name: self.default_branch.definitions_added_by(
                reference=f"origin/{branch_name}", names=parts
            )
            for branch_name, parts in names.items()
            if self.default_branch.git.commit_or_none(reference=f"origin/{branch_name}")
        }

    def commits_meant(self, *, mention: MentionedPart) -> tuple[GitCommit, ...]:
        """
        :param mention: A mention of a name.
        :return: The default branch's commits it speaks of: those the text cites, and
            the latest when the plans named it first and when the text was written.
        """
        first_named_at = self.history.first_mentions[mention.part]
        latest = (
            self.default_branch.commit_at(moment=moment)
            for moment in (first_named_at, mention.text.written_at)
        )
        return tuple(
            dict.fromkeys(
                commit
                for commit in (*self.commits_cited(text=mention.text), *latest)
                if commit is not None
            )
        )

    def commits_cited(self, *, text: DatedText) -> tuple[GitCommit, ...]:
        """
        :param text: A text.
        :return: The default branch's commits it names by their hash.
        """
        return tuple(
            GitCommit(object_hash=commit)
            for commit in self.cited_commit_pattern().findall(text.text)
            if self.default_branch.holds(commit=commit)
        )

    def evidence_of_loss(self, *, name: CodeName, held_at: GitCommit) -> Evidence:
        """
        :param name: A name the default branch does not hold.
        :param held_at: A commit at which it did.
        :return: What shows that it is gone.
        """
        return Evidence(
            quote=f"{name.text} is on the default branch no more, and was here",
            address=self.default_branch.repository.commit_url(commit=held_at),
            identity=name.text,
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
    def proposal(cls) -> str:
        return "Keep it in one plan, with what only the other says."

    def find(self, *, plans: OpenPlans) -> Iterator[Outcome]:
        by_identifier: dict[str, list[WrittenItem]] = defaultdict(list)
        for item in plans.active_items:
            by_identifier[item.item.identifier].append(item)
        for first, *others in by_identifier.values():
            twins = [
                other
                for other in others
                if self.code_parts(item=first) & self.code_parts(item=other)
            ]
            if not twins:
                continue
            yield self.finding(
                part=first.reference_text,
                evidence=tuple(
                    Evidence(
                        quote=f"{item.reference_text}: "
                        + " ".join(text.text for text in item.texts),
                        identity=item.reference_text,
                    )
                    for item in (first, *twins)
                ),
                certainty=Certainty.LIKELY,
            )

    @staticmethod
    def code_parts(*, item: WrittenItem) -> set[str]:
        """
        :param item: An item.
        :return: The names of code its texts mention.
        """
        return {mention.part for mention in MentionedPart.all_in(plan_part=item)}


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

    def find(self, *, plans: OpenPlans) -> Iterator[Outcome]:
        for item in plans.items:
            if item.item.status is not ItemStatus.DEFERRED or item.notes is None:
                continue
            disposal = self.disposal_pattern().match(item.notes.text)
            if disposal is None:
                continue
            yield self.finding(
                part=item.reference_text,
                evidence=(
                    Evidence(
                        quote=item.notes.text,
                        identity=item.notes.sentence_around(
                            start=disposal.start(), end=disposal.end()
                        ),
                    ),
                ),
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

    def landed_at(self, *, number: int) -> datetime | None:
        """
        :param number: A pull request's number on the default branch's repository.
        :return: When it merged into the default branch, ``None`` where it did not or
            was reverted since.
        """
        record = self.record_of(number=number)
        if (
            record is None
            or not record.merges_into_default_branch
            or self.default_branch.reverted_pull_request(number=number)
        ):
            return None
        return record.merged_at

    def evidence_of_merge(self, *, number: int) -> Evidence:
        """
        :param number: The number of a merged pull request.
        :return: Where it can be read.
        """
        return Evidence(
            quote=f"#{number} merged",
            address=self.default_branch.repository.pull_request_url(number=number),
        )

    def reason_not_checked(
        self,
        *,
        mention: PullRequestMention,
        plan_part: WrittenPart,
        sentence: str,
        plans: OpenPlans,
    ) -> NotChecked | None:
        """
        :param mention: A number.
        :param plan_part: The part of a plan naming it.
        :param sentence: The sentence that does.
        :param plans: The plans.
        :return: Why nothing can be said about it, ``None`` where GitHub knows it as a
            pull request of the default branch's repository.
        """
        subject = f"{mention.text} in {plan_part.reference_text}"
        names = RepositoryNames(
            own=self.default_branch.repository, others=plans.other_repositories
        )
        if (
            plan_part.manifest.default_repository != self.default_branch.repository
            or not names.certainly_owns(mention=mention, sentence=sentence)
        ):
            return NotChecked(
                subject=subject, reason="may be a number of another repository"
            )
        if self.record_of(number=mention.number) is None:
            return NotChecked(subject=subject, reason="no pull request here has it")
        return None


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

    def find(self, *, plans: OpenPlans) -> Iterator[Outcome]:
        for item in plans.active_items:
            number = item.item.pull_request_number
            if number is None:
                continue
            record = self.record_of(number=number)
            if record is None:
                yield NotChecked(
                    subject=f"#{number} in {item.reference_text}",
                    reason="no pull request here has it",
                )
                continue
            if record.is_open or record.was_merged:
                continue
            repository = self.default_branch.repository
            yield self.finding(
                part=item.reference_text,
                evidence=(
                    Evidence(
                        quote=f"#{number} was closed without merging",
                        address=repository.pull_request_url(number=number),
                    ),
                ),
            )


@dataclass(frozen=True, kw_only=True)
class FoldedWorkFinder(PullRequestFaultFinder):
    """
    Finds items whose notes open by saying that other pull requests hold their work,
    where those landed.
    """

    @classproperty
    def kind(cls) -> FaultKind:
        return FaultKind.FOLDED_WORK_LANDED

    @classproperty
    def proposal(cls) -> str:
        return "Record it done, once nothing its notes ask for is missing from what landed."

    @staticmethod
    @cache
    def fold_pattern() -> re.Pattern[str]:
        """
        :return: The pattern of notes that open by saying where the work went.
        """
        return (
            RegularExpression.sequence(
                Anchor.TEXT_START,
                RegularExpression.either(Disposal.FOLDED, Disposal.ABSORBED),
                Anchor.WORD_BOUNDARY,
            )
            .case_insensitive()
            .compiled()
        )

    @staticmethod
    @cache
    def bare_fold_pattern() -> re.Pattern[str]:
        """
        >>> pattern = FoldedWorkFinder.bare_fold_pattern()
        >>> pattern.fullmatch("Folded into the-mixer, #7.") is not None
        True
        >>> pattern.fullmatch("Folded into #7 by mistake.") is not None
        False

        :return: The pattern of notes holding one fold and nothing else.
        """
        holder = CharacterSet.any_of(CharacterClass.WORD_CHARACTER, "/`-").one_or_more()
        return (
            RegularExpression.sequence(
                RegularExpression.either(Disposal.FOLDED, Disposal.ABSORBED),
                Separator.SPACE,
                RegularExpression.sequence(
                    holder, RegularExpression.either(", ", " (", " ")
                ).optional(),
                "#",
                CharacterClass.DIGIT.one_or_more(),
                RegularExpression.literal(text=")").optional(),
                RegularExpression.literal(text=".").optional(),
            )
            .case_insensitive()
            .compiled()
        )

    def find(self, *, plans: OpenPlans) -> Iterator[Outcome]:
        for item in plans.active_items:
            fold = item.notes and self.fold_pattern().match(item.notes.text)
            if not fold:
                continue
            sentence = item.notes.sentence_around(start=fold.start(), end=fold.end())
            mentions = tuple(PullRequestMention.all_in(text=sentence))
            unchecked = [
                reason
                for mention in mentions
                for reason in (
                    self.reason_not_checked(
                        mention=mention,
                        plan_part=item,
                        sentence=sentence,
                        plans=plans,
                    ),
                )
                if reason is not None
            ]
            yield from unchecked
            numbers = tuple(dict.fromkeys(mention.number for mention in mentions))
            if (
                unchecked
                or not numbers
                or any(self.landed_at(number=number) is None for number in numbers)
            ):
                continue
            says_only_that = self.bare_fold_pattern().fullmatch(item.notes.text)
            yield self.finding(
                part=item.reference_text,
                evidence=(
                    Evidence(quote=item.notes.text, identity=sentence),
                    *(self.evidence_of_merge(number=number) for number in numbers),
                ),
                certainty=Certainty.EXACT if says_only_that else Certainty.LIKELY,
            )
