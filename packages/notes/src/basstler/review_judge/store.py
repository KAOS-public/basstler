"""
The judge's store: what was learned, judged and compared, in a directory outside every
clone.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Annotated

import yaml

from basstler.github.repository import HasRepository, Repository
from basstler.json_model import ValidatedJSONModel
from basstler.locations import PathEnumeration, ProjectFile
from basstler.review_criteria.catalogue import CatalogueEntry, Criterion
from basstler.review_criteria.catalogue import CriterionCatalogue, EvidencedEntry
from basstler.review_criteria.decision_kinds import DecisionKind, DecisionKindCatalogue
from basstler.review_criteria.evidence import CommentLink, CommentUrl
from basstler.review_judge.exceptions import (
    EvidenceOfAnotherRepositoryError,
    StoreInsideRepositoryError,
    UnknownProposalError,
)
from basstler.review_judge.proposals import (
    CatalogueReach,
    CriterionProposal,
    DecisionKindProposal,
    Proposal,
    ReviewingHabits,
)
from basstler.setup.basstler_home import BasstlerHome
from basstler.text_file import TextFile

# %% the files


class StoreLocation(PathEnumeration):
    """
    The files and directories of the store, each relative to the directory holding it.
    """

    ROOT = Path("review-judge")
    """
    The store itself, in basstler's home directory.
    """

    GENERAL = Path("general")
    """
    The set confirmed for every repository.
    """

    REPOSITORIES = Path("repositories")
    """
    One set per repository, by owner and name.
    """

    CRITERIA = Path("criteria.yaml")
    """
    A set's confirmed criteria.
    """

    DECISION_KINDS = Path("decision-kinds.yaml")
    """
    A set's confirmed decision kinds.
    """

    CRITERION_PROPOSALS = Path("criterion-proposals.yaml")
    """
    The criteria a model proposes from one repository's comments.
    """

    DECISION_KIND_PROPOSALS = Path("decision-kind-proposals.yaml")
    """
    The decision kinds a model proposes from one repository's comments.
    """

    HABITS = Path("reviewing-habits.yaml")
    """
    How the owner reviews in one repository, as a model sees it.
    """

    COMMENTS_WITHOUT_LESSON = Path("comments-without-lesson.yaml")
    """
    The comments of one repository no proposal cites, for the owner to look at.
    """

    GATE_PROPOSALS = Path("gate-proposals.yaml")
    """
    The checks, tests and fixes a model proposes for one repository's criteria.
    """

    JUDGEMENTS = Path("judgements")
    """
    One judgement per pull request of a repository.
    """

    COMPARISONS = Path("comparisons")
    """
    One comparison with the owner's review per pull request of a repository.
    """


class CitedComment(ValidatedJSONModel):
    """
    One comment in a list of comments.
    """

    comment: Annotated[CommentLink, CommentUrl()]
    """
    The comment.
    """


class JudgedProjectFile(ProjectFile):
    """
    The files of a judged project the judge reads by name.
    """

    RULES = Path("AGENTS.md")
    """
    The rules the project's contributors follow.
    """


@dataclass(frozen=True)
class StoredList[EntryType: ValidatedJSONModel]:
    """
    A file of the store holding a list of entries.
    """

    file: TextFile
    """
    The YAML file.
    """

    entry_type: type[EntryType]
    """
    The class each entry is read as.
    """

    def read(self, read: HasRepository | None = None) -> tuple[EntryType, ...]:
        """
        :param read: What the entries' owned fields take their repository from.
        :return: The entries, none when there is no such file.
        """
        if not self.file.path.exists():
            return ()
        return tuple(
            self.entry_type.from_json(entry, read)
            for entry in yaml.safe_load(self.file.read()) or ()
        )

    def write(self, entries: Sequence[EntryType]) -> None:
        """
        :param entries: What the file is to hold instead of what it holds.
        """
        self.file.path.parent.mkdir(parents=True, exist_ok=True)
        self.file.write(
            yaml.safe_dump(
                [entry.to_json() for entry in entries],
                sort_keys=False,
                allow_unicode=True,
            )
        )


# %% one set


@dataclass(frozen=True)
class ConfirmedSet:
    """
    The entries the owner confirmed for one reach.
    """

    directory: Path
    """
    Where they are kept.
    """

    def stored_list[EntryType: ValidatedJSONModel](
        self, location: Path, entry_type: type[EntryType]
    ) -> StoredList[EntryType]:
        """
        :param location: A file of the set, relative to its directory.
        :param entry_type: The class its entries are read as.
        :return: That file.
        """
        return StoredList(TextFile(self.directory / location), entry_type)

    @property
    def criteria(self) -> CriterionCatalogue:
        """
        The criteria the owner confirmed.
        """
        return CriterionCatalogue(
            self.stored_list(StoreLocation.CRITERIA, Criterion).read()
        )

    @property
    def decision_kinds(self) -> DecisionKindCatalogue:
        """
        The decision kinds the owner confirmed.
        """
        return DecisionKindCatalogue(
            self.stored_list(StoreLocation.DECISION_KINDS, DecisionKind).read()
        )

    def add(self, entry: CatalogueEntry) -> None:
        """
        :param entry: An entry the owner just confirmed.
        :raises InconsistentCatalogueError: If it contradicts the confirmed ones.
        """
        if isinstance(entry, Criterion):
            criteria = CriterionCatalogue((*self.criteria.entries, entry))
            self.stored_list(StoreLocation.CRITERIA, Criterion).write(criteria.entries)
            return
        kinds = DecisionKindCatalogue((*self.decision_kinds.entries, entry))
        self.stored_list(StoreLocation.DECISION_KINDS, DecisionKind).write(
            kinds.entries
        )


@dataclass(frozen=True)
class RepositorySet(ConfirmedSet, HasRepository):
    """
    What was learned from one repository's comments, and what became of it there.
    """

    @property
    def criterion_proposals(self) -> tuple[CriterionProposal, ...]:
        """
        The criteria proposed and not yet confirmed.
        """
        return self.stored_list(
            StoreLocation.CRITERION_PROPOSALS, CriterionProposal
        ).read()

    @property
    def decision_kind_proposals(self) -> tuple[DecisionKindProposal, ...]:
        """
        The decision kinds proposed and not yet confirmed.
        """
        return self.stored_list(
            StoreLocation.DECISION_KIND_PROPOSALS, DecisionKindProposal
        ).read()

    @property
    def proposals(self) -> tuple[Proposal, ...]:
        """
        Everything proposed and not yet confirmed.
        """
        return (*self.criterion_proposals, *self.decision_kind_proposals)

    @property
    def habits(self) -> tuple[str, ...]:
        """
        How the owner reviews in the repository, one sentence each.
        """
        return tuple(
            statement
            for habits in self.stored_list(StoreLocation.HABITS, ReviewingHabits).read()
            for statement in habits.statements
        )

    def replace_habits(self, habits: ReviewingHabits) -> None:
        """
        :param habits: How the owner is now seen to review.
        """
        self.stored_list(StoreLocation.HABITS, ReviewingHabits).write([habits])

    def replace_comments_without_lesson(self, links: Sequence[CommentLink]) -> None:
        """
        :param links: The comments nothing was learned from.
        """
        self.stored_list(StoreLocation.COMMENTS_WITHOUT_LESSON, CitedComment).write(
            [CitedComment(link) for link in links]
        )

    def replace_proposals(
        self,
        criteria: Sequence[CriterionProposal],
        decision_kinds: Sequence[DecisionKindProposal],
    ) -> None:
        """
        :param criteria: The criteria now proposed.
        :param decision_kinds: The decision kinds now proposed.
        :raises EvidenceOfAnotherRepositoryError: If one was learned elsewhere.
        """
        for proposal in (*criteria, *decision_kinds):
            self._ensure_learned_here(proposal)
        self.stored_list(StoreLocation.CRITERION_PROPOSALS, CriterionProposal).write(
            criteria
        )
        self.stored_list(
            StoreLocation.DECISION_KIND_PROPOSALS, DecisionKindProposal
        ).write(decision_kinds)

    def add(self, entry: CatalogueEntry) -> None:
        """
        See :meth:`ConfirmedSet.add`.

        :raises EvidenceOfAnotherRepositoryError: If it was learned elsewhere.
        """
        self._ensure_learned_here(entry)
        super().add(entry)

    def _ensure_learned_here(self, entry: EvidencedEntry) -> None:
        """
        :param entry: An entry to keep in this set.
        :raises EvidenceOfAnotherRepositoryError: If it was learned elsewhere.
        """
        for link in entry.evidence:
            if link.repository != self.repository:
                raise EvidenceOfAnotherRepositoryError(
                    entry.name, link.repository, self.repository
                )


# %% the store


@dataclass(frozen=True)
class JudgeStore:
    """
    Every set of the one judge.
    """

    root: Path
    """
    The directory holding it, outside every clone.
    """

    def __post_init__(self) -> None:
        """
        :raises StoreInsideRepositoryError: If a clone holds :attr:`root`.
        """
        root = self.root.resolve()
        for directory in (root, *root.parents):
            if (directory / ".git").exists():
                raise StoreInsideRepositoryError(root, directory)

    @classmethod
    def for_current_user(cls) -> JudgeStore:
        """
        :return: The store in basstler's home directory.
        """
        return cls(BasstlerHome.for_current_user().directory / StoreLocation.ROOT)

    @property
    def general(self) -> ConfirmedSet:
        """
        The set every repository's judge reads.
        """
        return ConfirmedSet(self.root / StoreLocation.GENERAL)

    def of_repository(self, repository: Repository) -> RepositorySet:
        """
        :param repository: A repository.
        :return: The set only its own judge reads.
        """
        return RepositorySet(
            repository=repository,
            directory=self.root
            / StoreLocation.REPOSITORIES
            / repository.owner
            / repository.name,
        )

    def confirm(
        self,
        repository: Repository,
        name: str,
        reach: CatalogueReach,
        at: datetime,
        question: str | None = None,
    ) -> CatalogueEntry:
        """
        Move a proposal into the set of the reach the owner chose.

        :param repository: The repository the proposal was learned in.
        :param name: The proposal's name.
        :param reach: The reach the owner chose.
        :param at: When the owner confirmed it.
        :param question: The owner's own wording of what it asks, ``None`` to keep the
            proposed one.
        :return: The confirmed entry.
        :raises UnknownProposalError: If the repository has no such proposal.
        """
        repository_set = self.of_repository(repository)
        proposals = repository_set.proposals
        proposal = next((entry for entry in proposals if entry.name == name), None)
        if proposal is None:
            raise UnknownProposalError(name, tuple(entry.name for entry in proposals))
        entry = proposal.confirmed(at, question)
        chosen = self.general if reach is CatalogueReach.GENERAL else repository_set
        chosen.add(entry)
        repository_set.replace_proposals(
            [kept for kept in repository_set.criterion_proposals if kept.name != name],
            [
                kept
                for kept in repository_set.decision_kind_proposals
                if kept.name != name
            ],
        )
        return entry
