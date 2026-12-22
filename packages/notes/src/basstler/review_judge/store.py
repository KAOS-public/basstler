"""
The judge's store: what was learned, judged and compared, in a directory outside every
clone.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import yaml

from basstler.github.repository import HasRepository, Repository
from basstler.json_model import ValidatedJSONModel
from basstler.locations import PathEnumeration, ProjectFile
from basstler.review_criteria.catalogue import CatalogueEntry, Criterion
from basstler.review_criteria.catalogue import CriterionCatalogue, EvidencedEntry
from basstler.review_criteria.decision_kinds import DecisionKind, DecisionKindCatalogue
from basstler.review_judge.concerns import Concern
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
    RefusedEntry,
    ReviewingHabits,
)
from basstler.review_judge.learning import LearnedProposals
from basstler.review_judge.owner_comments import OwnerComment, OwnerReview
from basstler.review_judge.standing import CriterionStanding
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
    The set every repository's judge reads.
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
    A set's criteria a model proposes.
    """

    DECISION_KIND_PROPOSALS = Path("decision-kind-proposals.yaml")
    """
    A set's decision kinds a model proposes.
    """

    HABITS = Path("reviewing-habits.yaml")
    """
    How the owner reviews, as a model sees it.
    """

    REVIEWS = Path("reviews.yaml")
    """
    Everything the owner wrote on one repository's pull requests.
    """

    CONCERNS = Path("concerns.yaml")
    """
    The concern behind each comment read so far, whatever its repository.
    """

    STANDINGS = Path("standings.yaml")
    """
    How often the owner raised each criterion, whatever its set.
    """

    REFUSED = Path("refused.yaml")
    """
    The proposals the owner refused.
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
class EntrySet:
    """
    The entries of one reach: those a model proposes and those the owner confirmed.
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
        How the owner reviews, one sentence each.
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

    def replace_proposals(
        self,
        criteria: Sequence[CriterionProposal],
        decision_kinds: Sequence[DecisionKindProposal],
    ) -> None:
        """
        :param criteria: The criteria now proposed.
        :param decision_kinds: The decision kinds now proposed.
        """
        self.stored_list(StoreLocation.CRITERION_PROPOSALS, CriterionProposal).write(
            criteria
        )
        self.stored_list(
            StoreLocation.DECISION_KIND_PROPOSALS, DecisionKindProposal
        ).write(decision_kinds)

    def remove_proposal(self, name: str) -> None:
        """
        :param name: The name of a proposal the owner answered.
        """
        self.replace_proposals(
            [kept for kept in self.criterion_proposals if kept.name != name],
            [kept for kept in self.decision_kind_proposals if kept.name != name],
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
class RepositorySet(EntrySet, HasRepository):
    """
    The entries only one repository's judge reads, learned from its own comments.
    """

    @property
    def reviews(self) -> StoredList[OwnerReview]:
        """
        The file keeping the owner's reviews of its pull requests.
        """
        return self.stored_list(StoreLocation.REVIEWS, OwnerReview)

    def replace_proposals(
        self,
        criteria: Sequence[CriterionProposal],
        decision_kinds: Sequence[DecisionKindProposal],
    ) -> None:
        """
        See :meth:`EntrySet.replace_proposals`.

        :raises EvidenceOfAnotherRepositoryError: If one was learned elsewhere.
        """
        for proposal in (*criteria, *decision_kinds):
            self._ensure_learned_here(proposal)
        super().replace_proposals(criteria, decision_kinds)

    def add(self, entry: CatalogueEntry) -> None:
        """
        See :meth:`EntrySet.add`.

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
    def general(self) -> EntrySet:
        """
        The set every repository's judge reads.
        """
        return EntrySet(self.root / StoreLocation.GENERAL)

    @property
    def concerns(self) -> StoredList[Concern]:
        """
        The file keeping the concern behind each comment read so far.
        """
        return self.general.stored_list(StoreLocation.CONCERNS, Concern)

    @property
    def standings(self) -> StoredList[CriterionStanding]:
        """
        The file keeping how often each criterion was raised.
        """
        return self.general.stored_list(StoreLocation.STANDINGS, CriterionStanding)

    @property
    def refused(self) -> StoredList[RefusedEntry]:
        """
        The file keeping the proposals the owner refused.
        """
        return self.general.stored_list(StoreLocation.REFUSED, RefusedEntry)

    @property
    def repositories(self) -> tuple[RepositorySet, ...]:
        """
        The set of every repository something was gathered or learned from.
        """
        return tuple(
            self.of_repository(Repository(directory.parent.name, directory.name))
            for directory in sorted(
                (self.root / StoreLocation.REPOSITORIES).glob("*/*")
            )
        )

    @property
    def sets(self) -> tuple[EntrySet, ...]:
        """
        Every set, the general one first.
        """
        return (self.general, *self.repositories)

    @property
    def reviews(self) -> tuple[OwnerReview, ...]:
        """
        Everything the owner wrote in any repository gathered.
        """
        return tuple(
            review
            for repository_set in self.repositories
            for review in repository_set.reviews.read(repository_set)
        )

    @property
    def comments(self) -> list[OwnerComment]:
        """
        Every comment of :attr:`reviews`.
        """
        return [comment for review in self.reviews for comment in review.comments]

    @property
    def answered_questions(self) -> dict[str, str]:
        """
        What the entries the owner confirmed or refused ask, by name.
        """
        return {
            **{
                entry.name: entry.question
                for entry_set in self.sets
                for entry in entry_set.criteria.effective_entries()
            },
            **{
                entry.name: entry.recognised_by
                for entry_set in self.sets
                for entry in entry_set.decision_kinds.effective_entries()
            },
            **{entry.name: entry.question for entry in self.refused.read()},
        }

    def replace_learned(self, learned: LearnedProposals) -> None:
        """
        Keep what was learned in place of every proposal kept before, each in the set of
        the reach it proposes; one holding for a single repository keeps only the
        evidence of the repository most of it comes from.

        :param learned: What was learned.
        """
        homes = {
            proposal.name: proposal.home
            for proposal in (*learned.criteria, *learned.decision_kinds)
        }
        repositories = {
            entry_set.repository: entry_set
            for entry_set in (
                *self.repositories,
                *(self.of_repository(home) for home in homes.values() if home),
            )
        }
        for home, entry_set in ((None, self.general), *repositories.items()):
            entry_set.replace_proposals(
                [
                    proposal.citing_only(home)
                    for proposal in learned.criteria
                    if homes[proposal.name] == home
                ],
                [
                    proposal.citing_only(home)
                    for proposal in learned.decision_kinds
                    if homes[proposal.name] == home
                ],
            )
        self.general.replace_habits(learned.habits)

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
        Move a proposal into the confirmed entries of the reach the owner chose.

        :param repository: The repository whose set is looked in besides the general
            one, and the one a repository's entry is kept for.
        :param name: The proposal's name.
        :param reach: The reach the owner chose.
        :param at: When the owner confirmed it.
        :param question: The owner's own wording of what it asks, ``None`` to keep the
            proposed one.
        :return: The confirmed entry.
        :raises UnknownProposalError: If neither set keeps such a proposal.
        """
        repository_set = self.of_repository(repository)
        home, proposal = self._find_proposal(repository_set, name)
        entry = proposal.confirmed(at, question)
        chosen = self.general if reach is CatalogueReach.GENERAL else repository_set
        chosen.add(entry)
        home.remove_proposal(name)
        return entry

    def refuse(self, repository: Repository, name: str, at: datetime) -> RefusedEntry:
        """
        Drop a proposal the owner said no to, and remember that.

        :param repository: The repository whose set is looked in besides the general
            one.
        :param name: The proposal's name.
        :param at: When the owner refused it.
        :return: What is remembered.
        :raises UnknownProposalError: If neither set keeps such a proposal.
        """
        home, proposal = self._find_proposal(self.of_repository(repository), name)
        refused = RefusedEntry(name, proposal.asked, at)
        self.refused.write((*self.refused.read(), refused))
        home.remove_proposal(name)
        return refused

    def _find_proposal(
        self, repository_set: RepositorySet, name: str
    ) -> tuple[EntrySet, Proposal]:
        """
        :param repository_set: The set looked in besides the general one.
        :param name: A proposal's name.
        :return: The set keeping it, and the proposal.
        :raises UnknownProposalError: If neither set keeps such a proposal.
        """
        found = [
            (entry_set, proposal)
            for entry_set in (repository_set, self.general)
            for proposal in entry_set.proposals
        ]
        for entry_set, proposal in found:
            if proposal.name == name:
                return entry_set, proposal
        raise UnknownProposalError(name, tuple(entry.name for _, entry in found))
