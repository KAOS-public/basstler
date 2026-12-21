"""
What a model proposes for the owner's catalogues, unconfirmed until the owner confirms
it.
"""

from __future__ import annotations

from abc import abstractmethod
from datetime import datetime
from enum import StrEnum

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
    One entry a model proposes, kept with the repository its evidence comes from
    whatever reach it proposes.
    """

    proposed_reach: CatalogueReach
    """
    Which repositories the model believes it holds for; the owner decides.
    """

    status: ConfirmationStatus
    """
    Marks the entry as an opinion wherever it is read.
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

    def confirmed(self, at: datetime, question: str | None = None) -> DecisionKind:
        return DecisionKind(
            name=self.name,
            evidence=self.evidence,
            confirmed_at=at,
            recognised_by=question or self.recognised_by,
            settled_by=self.settled_by,
        )
