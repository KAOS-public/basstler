"""
Turning the owner's comments into proposed criteria and decision kinds.
"""

from __future__ import annotations

from collections.abc import Sequence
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
from basstler.review_judge.owner_comments import OwnerComment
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

    comment_numbers: Annotated[tuple[int, ...], Field(min_length=1)]
    """
    The comments it came from, by their number in the question.
    """

    def evidence(self, comments: Sequence[OwnerComment]) -> tuple[CommentLink, ...]:
        """
        :param comments: The comments shown to the model, in order.
        :return: The links of those it came from, each once.
        :raises UnknownAnswerReferenceError: If it names a comment not shown.
        """
        for number in self.comment_numbers:
            if not 1 <= number <= len(comments):
                raise UnknownAnswerReferenceError(str(number), "comment")
        return tuple(
            comments[number - 1].link for number in dict.fromkeys(self.comment_numbers)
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
    Everything the model drafts from the comments.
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
    What was learned from one repository's comments, unconfirmed.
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

    def without_lesson(self, comments: Sequence[OwnerComment]) -> list[CommentLink]:
        """
        :param comments: The comments learned from.
        :return: Those no proposal cites, in their order.
        """
        cited = {
            link
            for proposal in (*self.criteria, *self.decision_kinds)
            for link in proposal.evidence
        }
        return [comment.link for comment in comments if comment.link not in cited]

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
    Generalises an owner's comments into proposals.
    """

    model: LanguageModel
    """
    Drafts the entries.
    """

    quoted_line_count: int = 12
    """
    How many lines of the commented code the model is shown.
    """

    def learn(
        self, comments: Sequence[OwnerComment], confirmed_names: Sequence[str] = ()
    ) -> LearnedProposals:
        """
        :param comments: The comments to learn from.
        :param confirmed_names: The entries the owner confirmed already, which are not
            proposed again.
        :return: What they teach.
        :raises UnknownAnswerReferenceError: If the model cites a comment not shown.
        """
        draft = self.model.answer(
            ModelQuestion(
                f"learning from {len(comments)} comments",
                JudgeTemplate.LEARNING_INSTRUCTIONS.render(
                    confirmed_names=confirmed_names
                ),
                JudgeTemplate.COMMENTS.render(
                    comments=comments, quoted_line_count=self.quoted_line_count
                ),
                CatalogueDraft,
            )
        )
        return LearnedProposals(
            tuple(
                CriterionProposal(
                    name=entry.name,
                    evidence=entry.evidence(comments),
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
                    evidence=entry.evidence(comments),
                    proposed_reach=entry.proposed_reach,
                    status=ConfirmationStatus.UNCONFIRMED,
                    recognised_by=entry.recognised_by,
                    settled_by=Decider.OWNER,
                )
                for entry in draft.decision_kinds
            ),
            ReviewingHabits(draft.habits, ConfirmationStatus.UNCONFIRMED),
        )
