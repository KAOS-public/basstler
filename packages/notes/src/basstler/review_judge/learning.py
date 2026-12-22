"""
Turning the concerns behind the owner's comments into proposed criteria and decision kinds.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Annotated

from pydantic import ConfigDict, Field

from basstler.json_model import ValidatedJSONModel
from basstler.review_criteria.catalogue import CriterionWording
from basstler.review_criteria.decision_kinds import Decider
from basstler.review_criteria.evidence import CommentLink
from basstler.review_criteria.exceptions import DuplicateEntryNameError
from basstler.review_judge.exceptions import UnknownAnswerReferenceError
from basstler.review_judge.language_model import LanguageModel, ModelQuestion
from basstler.review_judge.concerns import Concern
from basstler.review_judge.prompts import JudgeTemplate
from basstler.review_judge.proposals import (
    CatalogueReach,
    ConfirmationStatus,
    CriterionProposal,
    DecisionKindProposal,
    Proposal,
    ReviewingHabits,
)

# %% the model's answer


class EntryDraft(ValidatedJSONModel, config=ConfigDict(extra="forbid")):
    """
    What a model says of any entry it drafts.
    """

    name: Annotated[str, Field(min_length=1)]
    """
    The entry's name.
    """

    proposed_reach: CatalogueReach
    """
    Which repositories the model believes it holds for.
    """

    concern_numbers: Annotated[tuple[int, ...], Field(min_length=1)]
    """
    The concerns it came from, by their number in the question.
    """

    def evidence(self, concerns: Sequence[Concern]) -> tuple[CommentLink, ...]:
        """
        :param concerns: The concerns shown to the model, in order.
        :return: The links of the comments it came from, each once.
        :raises UnknownAnswerReferenceError: If it names a concern not shown.
        """
        for number in self.concern_numbers:
            if not 1 <= number <= len(concerns):
                raise UnknownAnswerReferenceError(str(number), "concern")
        return tuple(
            concerns[number - 1].comment
            for number in dict.fromkeys(self.concern_numbers)
        )


class CriterionDraft(CriterionWording, EntryDraft):
    """
    A criterion as the model drafts it.
    """


class DecisionKindDraft(EntryDraft):
    """
    A decision kind as the model drafts it, always one the owner takes.
    """

    recognised_by: str
    """
    The question that tells whether a point is of this kind.
    """


class CatalogueDraft(ValidatedJSONModel, config=ConfigDict(extra="forbid")):
    """
    Everything the model drafts from the concerns.
    """

    criteria: tuple[CriterionDraft, ...]
    """
    What the owner looks for in a change.
    """

    decision_kinds: tuple[DecisionKindDraft, ...]
    """
    The kinds of choice the owner wants to take.
    """

    habits: tuple[str, ...]
    """
    How the owner reviews, each in one sentence.
    """


# %% learning


@dataclass(frozen=True)
class LearnedProposals:
    """
    What was learned from the owner's comments, unconfirmed.
    """

    criteria: tuple[CriterionProposal, ...]
    """
    The criteria proposed.
    """

    decision_kinds: tuple[DecisionKindProposal, ...]
    """
    The decision kinds proposed.
    """

    habits: ReviewingHabits
    """
    How the owner reviews.
    """

    def __post_init__(self) -> None:
        """
        :raises DuplicateEntryNameError: If two proposals of a kind share a name.
        """
        self._ensure_names_differ(self.criteria)
        self._ensure_names_differ(self.decision_kinds)

    @classmethod
    def _ensure_names_differ(cls, proposals: Sequence[Proposal]) -> None:
        """
        :param proposals: Proposals of one kind.
        :raises DuplicateEntryNameError: If two of them share a name.
        """
        names: set[str] = set()
        for proposal in proposals:
            if proposal.name in names:
                raise DuplicateEntryNameError(proposal)
            names.add(proposal.name)


@dataclass(frozen=True)
class CatalogueLearner:
    """
    Generalises the concerns behind an owner's comments into proposals.
    """

    model: LanguageModel
    """
    Drafts the entries.
    """

    def learn(
        self,
        concerns: Sequence[Concern],
        answered_questions: Mapping[str, str] | None = None,
    ) -> LearnedProposals:
        """
        :param concerns: The concerns to learn from; one without a sentence is not
            shown.
        :param answered_questions: What the entries the owner confirmed or refused ask,
            by name; they are not proposed again.
        :return: What they teach.
        :raises UnknownAnswerReferenceError: If the model cites a concern not shown.
        """
        stated = [concern for concern in concerns if concern.concern is not None]
        draft = self.model.answer(
            ModelQuestion(
                f"learning from {len(stated)} concerns",
                JudgeTemplate.LEARNING_INSTRUCTIONS.render(
                    answered_questions=answered_questions or {}
                ),
                JudgeTemplate.CONCERNS.render(concerns=stated),
                CatalogueDraft,
            )
        )
        return LearnedProposals(
            tuple(
                CriterionProposal(
                    name=entry.name,
                    evidence=entry.evidence(stated),
                    proposed_reach=entry.proposed_reach,
                    status=ConfirmationStatus.UNCONFIRMED,
                    question=entry.question,
                    passes_when=entry.passes_when,
                    applies_when=entry.applies_when,
                )
                for entry in draft.criteria
            ),
            tuple(
                DecisionKindProposal(
                    name=entry.name,
                    evidence=entry.evidence(stated),
                    proposed_reach=entry.proposed_reach,
                    status=ConfirmationStatus.UNCONFIRMED,
                    recognised_by=entry.recognised_by,
                    settled_by=Decider.OWNER,
                )
                for entry in draft.decision_kinds
            ),
            ReviewingHabits(draft.habits, ConfirmationStatus.UNCONFIRMED),
        )
