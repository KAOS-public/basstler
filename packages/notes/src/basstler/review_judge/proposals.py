"""
What a model proposes for the owner's catalogues, unconfirmed until the owner confirms
it.
"""

from __future__ import annotations

from abc import abstractmethod
from collections import Counter
from dataclasses import replace
from datetime import datetime
from enum import StrEnum
from typing import Self

from basstler.github.repository import Repository
from basstler.json_model import ValidatedJSONModel
from basstler.review_criteria.catalogue import (
    CatalogueEntry,
    Criterion,
    CriterionWording,
    EvidencedEntry,
)
from basstler.review_criteria.decision_kinds import DecisionKind, DecisionKindWording

# %% where it applies and what it is worth


class CatalogueReach(StrEnum):
    """
    Which repositories a judge asks an entry of.
    """

    REPOSITORY = "repository"
    """
    Only the repository its evidence comes from.
    """

    GENERAL = "general"
    """
    Every repository.
    """


class ConfirmationStatus(StrEnum):
    """
    Whether the owner stands behind an entry.
    """

    UNCONFIRMED = "unconfirmed"
    """
    A model's opinion, which the owner has not confirmed.
    """


# %% what the owner refused


class RefusedEntry(ValidatedJSONModel):
    """
    A proposal the owner said no to, kept so that it is never proposed again.
    """

    name: str
    """
    The proposal's name.
    """

    question: str
    """
    What it asked.
    """

    refused_at: datetime
    """
    When the owner refused it.
    """


# %% how the owner reviews


class ReviewingHabits(ValidatedJSONModel):
    """
    How the owner reviews, whatever the comment is about: where in a change comments
    fall, and how they are written.
    """

    statements: tuple[str, ...]
    """
    One habit each, in a sentence.
    """

    status: ConfirmationStatus
    """
    Marks them as an opinion wherever they are read.
    """


# %% a proposal


class Proposal(EvidencedEntry):
    """
    One entry a model proposes.
    """

    proposed_reach: CatalogueReach
    """
    Which repositories the model believes it holds for; the owner decides.
    """

    status: ConfirmationStatus
    """
    Marks the entry as an opinion wherever it is read.
    """

    @property
    def home(self) -> Repository | None:
        """
        The repository it holds for, the one most of its evidence comes from; ``None``
        when it holds for every one.
        """
        if self.proposed_reach is CatalogueReach.GENERAL:
            return None
        cited = Counter(link.repository for link in self.evidence)
        [(repository, _)] = cited.most_common(1)
        return repository

    def citing_only(self, repository: Repository | None) -> Self:
        """
        :param repository: A repository, ``None`` for every one.
        :return: The proposal, citing only comments of that repository.
        """
        return replace(
            self,
            evidence=tuple(
                link for link in self.evidence if repository in (None, link.repository)
            ),
        )

    @property
    @abstractmethod
    def asked(self) -> str:
        """
        What the owner is asked to confirm.
        """

    @abstractmethod
    def confirmed(self, at: datetime, question: str | None = None) -> CatalogueEntry:
        """
        :param at: When the owner confirmed it.
        :param question: The owner's own wording of what it asks, ``None`` to keep the
            proposed one.
        :return: The entry the owner's catalogue keeps for it.
        """


class CriterionProposal(CriterionWording, Proposal):
    """
    A question a model proposes a judge asks.
    """

    @property
    def asked(self) -> str:
        return self.question

    def confirmed(self, at: datetime, question: str | None = None) -> Criterion:
        return Criterion(
            name=self.name,
            evidence=self.evidence,
            confirmed_at=at,
            question=question or self.question,
            passes_when=self.passes_when,
            applies_when=self.applies_when,
        )


class DecisionKindProposal(DecisionKindWording, Proposal):
    """
    A kind of decision a model proposes the owner takes.
    """

    @property
    def asked(self) -> str:
        return self.recognised_by

    def confirmed(self, at: datetime, question: str | None = None) -> DecisionKind:
        return DecisionKind(
            name=self.name,
            evidence=self.evidence,
            confirmed_at=at,
            recognised_by=question or self.recognised_by,
            settled_by=self.settled_by,
        )
