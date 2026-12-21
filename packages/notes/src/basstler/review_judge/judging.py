"""
Predicting what the owner would write and want to decide on a pull request.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from functools import partial
from pathlib import Path
from typing import Annotated, Self

from pydantic import ConfigDict, Field

from basstler.github.repository import PullRequestReference
from basstler.github.wire_form import PullRequestNumber
from basstler.json_model import ValidatedJSONModel
from basstler.review_criteria.catalogue import (
    CatalogueEntry,
    CriterionWording,
    EvidencedEntry,
)
from basstler.review_criteria.decision_kinds import DecisionKindWording
from basstler.review_judge.change import ChangeReader, PullRequestChange
from basstler.review_judge.exceptions import (
    NothingLearnedError,
    UnknownAnswerReferenceError,
)
from basstler.review_judge.language_model import LanguageModel, ModelQuestion
from basstler.review_judge.owner_comments import OwnerComment
from basstler.review_judge.prompts import JudgeTemplate
from basstler.review_judge.store import JudgeStore
from basstler.github.repository import Repository

# %% what the judge is told


@dataclass(frozen=True)
class BriefEntry[WordingType]:
    """
    One entry the judge judges by.
    """

    name: str
    """
    The entry's name.
    """

    wording: WordingType
    """
    What it asks.
    """

    is_confirmed: bool
    """
    Whether the owner confirmed it.
    """

    evidence_count: int = 0
    """
    How many comments of the judged repository it was learned from.
    """

    examples: tuple[str, ...] = ()
    """
    The owner's words in some of those comments.
    """

    @classmethod
    def from_entry(
        cls, entry: EvidencedEntry, texts: Mapping[str, str], example_count: int
    ) -> Self:
        """
        :param entry: A confirmed or proposed entry.
        :param texts: The owner's words that may be quoted, by the link to them.
        :param example_count: How many of them to quote.
        :return: The entry as the judge reads it.
        """
        own = [texts[link.web_url] for link in entry.evidence if link.web_url in texts]
        return cls(
            entry.name,
            entry,
            isinstance(entry, CatalogueEntry),
            len(own),
            tuple(own[:example_count]),
        )


@dataclass(frozen=True)
class JudgeBrief:
    """
    Everything the judge of one repository judges by.
    """

    criteria: tuple[BriefEntry[CriterionWording], ...]
    """
    The questions to ask of a change.
    """

    decision_kinds: tuple[BriefEntry[DecisionKindWording], ...]
    """
    The kinds of decision to look for.
    """

    habits: tuple[str, ...] = ()
    """
    How the owner reviews, one sentence each.
    """

    @classmethod
    def from_store(
        cls,
        store: JudgeStore,
        repository: Repository,
        comments: Sequence[OwnerComment],
        example_count: int = 3,
    ) -> Self:
        """
        :param store: What was learned.
        :param repository: The repository judged.
        :param comments: The owner's comments on that repository, the only ones quoted.
        :param example_count: How many comments to quote for one entry.
        :return: The general set, the repository's own and its proposals, unconfirmed
            ones included since the judge decides nothing.
        :raises NothingLearnedError: If there is no criterion among them.
        """
        repository_set = store.of_repository(repository)
        brief_entry = partial(
            BriefEntry.from_entry,
            texts={comment.link.web_url: comment.text for comment in comments},
            example_count=example_count,
        )
        criteria = (
            *store.general.criteria.effective_entries(),
            *repository_set.criteria.effective_entries(),
            *repository_set.criterion_proposals,
        )
        if not criteria:
            raise NothingLearnedError(repository, store.root)
        return cls(
            tuple(map(brief_entry, criteria)),
            tuple(
                map(
                    brief_entry,
                    (
                        *store.general.decision_kinds.effective_entries(),
                        *repository_set.decision_kinds.effective_entries(),
                        *repository_set.decision_kind_proposals,
                    ),
                )
            ),
            repository_set.habits,
        )


# %% what the judge predicts


class Likelihood(StrEnum):
    """
    How sure the judge is that the owner would write a comment.
    """

    LIKELY = "likely"
    """
    The owner would probably write it.
    """

    POSSIBLE = "possible"
    """
    The owner might write it.
    """


class SensitiveArea(StrEnum):
    """
    A part of the project where a mistake costs more than elsewhere.
    """

    HOOKS = "hooks"
    STORED_FORMATS = "stored formats"
    DEFAULTS = "defaults"
    PERMISSIONS = "permissions"
    SESSION_START = "session start"


class PredictedComment(ValidatedJSONModel, config=ConfigDict(extra="forbid")):
    """
    A review comment the judge expects of the owner.
    """

    criterion: str
    """
    The name of the criterion it falls under.
    """

    path: str
    """
    The file it would be written on.
    """

    code: str
    """
    The line it would be written on.
    """

    text: str
    """
    The comment.
    """

    likelihood: Likelihood
    """
    How sure the judge is.
    """


class PredictedDecision(ValidatedJSONModel, config=ConfigDict(extra="forbid")):
    """
    A decision the judge expects the owner to want to take.
    """

    decision_kind: str
    """
    The name of the kind it is of.
    """

    point: str
    """
    What is being decided, and what the change chose.
    """

    options: tuple[str, ...]
    """
    The choices, the recommended one first.
    """


class JudgementDraft(ValidatedJSONModel, config=ConfigDict(extra="forbid")):
    """
    What the judge says of one change.
    """

    comments: tuple[PredictedComment, ...]
    """
    The comments it expects.
    """

    decisions: tuple[PredictedDecision, ...]
    """
    The decisions it expects.
    """

    sensitive_areas: tuple[SensitiveArea, ...]
    """
    The sensitive areas the change touches.
    """

    def ensure_names_are_of(self, brief: JudgeBrief) -> None:
        """
        :param brief: What the judge was told.
        :raises UnknownAnswerReferenceError: If a prediction names no entry of it.
        """
        criteria = {criterion.name for criterion in brief.criteria}
        kinds = {kind.name for kind in brief.decision_kinds}
        for comment in self.comments:
            if comment.criterion not in criteria:
                raise UnknownAnswerReferenceError(comment.criterion, "criterion")
        for decision in self.decisions:
            if decision.decision_kind not in kinds:
                raise UnknownAnswerReferenceError(
                    decision.decision_kind, "decision kind"
                )


@dataclass(frozen=True)
class PickedFirst[PredictionType]:
    """
    Predictions of one kind, those picked for the owner before the rest.
    """

    predictions: tuple[PredictionType, ...]
    """
    Every prediction.
    """

    picked_count: int
    """
    How many of the first ones were picked.
    """


class SelectionDraft(ValidatedJSONModel, config=ConfigDict(extra="forbid")):
    """
    The predictions picked out of the candidates, by their numbers.
    """

    comment_numbers: tuple[int, ...]
    """
    The comments the owner would write, the most likely first.
    """

    decision_numbers: tuple[int, ...]
    """
    The decisions the owner would want to take, the most important first.
    """

    @staticmethod
    def picked_first[PredictionType](
        numbers: Sequence[int], candidates: Sequence[PredictionType], limit: int
    ) -> PickedFirst[PredictionType]:
        """
        >>> SelectionDraft.picked_first([3, 1, 3, 2], ["a", "b", "c", "d"], limit=2)
        PickedFirst(predictions=('c', 'a', 'b', 'd'), picked_count=2)

        :param numbers: The candidates picked, counted from one, the likeliest first.
        :param candidates: The candidates.
        :param limit: How many to pick at most.
        :return: Every candidate, the picked ones first.
        :raises UnknownAnswerReferenceError: If a number is no candidate's.
        """
        picked = tuple(dict.fromkeys(numbers))[:limit]
        for number in picked:
            if not 1 <= number <= len(candidates):
                raise UnknownAnswerReferenceError(str(number), "candidate")
        rest = (
            number for number in range(1, len(candidates) + 1) if number not in picked
        )
        return PickedFirst(
            tuple(candidates[number - 1] for number in (*picked, *rest)), len(picked)
        )


class Judgement(JudgementDraft):
    """
    What the judge predicted for one pull request, kept to compare with the review.
    """

    pull_request: Annotated[
        PullRequestReference, Field(alias="number"), PullRequestNumber()
    ]
    """
    The pull request judged.
    """

    title: str
    """
    Its title.
    """

    commit_hash: str
    """
    The commit it was judged at.
    """

    judged_at: datetime
    """
    When it was judged.
    """

    picked_comment_count: int
    """
    How many of the first comments are the short list the owner most likely writes.
    """

    picked_decision_count: int
    """
    How many of the first decisions are the short list the owner most wants to take.
    """

    @property
    def prediction_numbers(self) -> frozenset[int]:
        """
        The numbers of its predictions: comments from one, then decisions.
        """
        return frozenset(range(1, len(self.comments) + len(self.decisions) + 1))

    @property
    def picked_numbers(self) -> frozenset[int]:
        """
        The numbers of the predictions on the short list.
        """
        first_decision = len(self.comments) + 1
        return frozenset(range(1, self.picked_comment_count + 1)) | frozenset(
            range(first_decision, first_decision + self.picked_decision_count)
        )

    @property
    def report(self) -> str:
        """
        The judgement as Markdown.
        """
        return JudgeTemplate.JUDGEMENT_REPORT.render(judgement=self)


# %% picking the likely ones


@dataclass(frozen=True)
class PredictionSelector:
    """
    Picks, out of everything the owner might write, what the owner most likely will.
    """

    model: LanguageModel
    """
    Picks them.
    """

    brief: JudgeBrief
    """
    What the owner judges by, and how often each concern was raised.
    """

    comment_limit: int = 20
    """
    How many comments to pick at most.
    """

    decision_limit: int = 4
    """
    How many decisions to pick at most.
    """

    def select(self, candidates: Judgement) -> Judgement:
        """
        :param candidates: Everything predicted for a pull request.
        :return: The judgement with the predictions picked put first.
        :raises UnknownAnswerReferenceError: If the model picks what is no candidate.
        """
        draft = self.model.answer(
            ModelQuestion(
                f"picking the predictions for #{candidates.pull_request.number}",
                JudgeTemplate.SELECTION_INSTRUCTIONS.render(
                    brief=self.brief,
                    comment_limit=self.comment_limit,
                    decision_limit=self.decision_limit,
                ),
                JudgeTemplate.CANDIDATES.render(
                    title=candidates.title,
                    comments=candidates.comments,
                    decisions=candidates.decisions,
                ),
                SelectionDraft,
            )
        )
        comments = draft.picked_first(
            draft.comment_numbers, candidates.comments, self.comment_limit
        )
        decisions = draft.picked_first(
            draft.decision_numbers, candidates.decisions, self.decision_limit
        )
        return replace(
            candidates,
            comments=comments.predictions,
            decisions=decisions.predictions,
            picked_comment_count=comments.picked_count,
            picked_decision_count=decisions.picked_count,
        )


# %% judging


@dataclass(frozen=True)
class Judge:
    """
    Judges changes by a brief, deciding and posting nothing.
    """

    model: LanguageModel
    """
    Reads the change.
    """

    changes: ChangeReader
    """
    Holds the files the model may read.
    """

    brief: JudgeBrief
    """
    What to judge by.
    """

    part_character_limit: int = field(default=25_000, kw_only=True)
    """
    How much of the diff the model reads for one answer.
    """

    parts_at_once: int = field(default=4, kw_only=True)
    """
    How many parts of one change are read side by side.
    """

    def judge(self, change: PullRequestChange, now: datetime) -> Judgement:
        """
        :param change: The change to judge.
        :param now: When it is judged.
        :return: What the owner is expected to write and want to decide.
        :raises UnknownAnswerReferenceError: If a prediction names no entry of
            :attr:`brief`.
        """
        with (
            self.changes.files_at(change.commit) as files,
            ThreadPoolExecutor(self.parts_at_once) as executor,
        ):
            drafts = list(
                executor.map(
                    partial(self._judge_part, change, files),
                    change.parts(self.part_character_limit),
                )
            )
        candidates = Judgement(
            comments=tuple(comment for draft in drafts for comment in draft.comments),
            decisions=tuple(
                decision for draft in drafts for decision in draft.decisions
            ),
            sensitive_areas=tuple(
                area
                for area in SensitiveArea
                if any(area in draft.sensitive_areas for draft in drafts)
            ),
            pull_request=change.pull_request,
            title=change.title,
            commit_hash=change.commit.object_hash,
            judged_at=now,
            picked_comment_count=0,
            picked_decision_count=0,
        )
        return PredictionSelector(self.model, self.brief).select(candidates)

    def _judge_part(
        self, change: PullRequestChange, files: Path, part: str
    ) -> JudgementDraft:
        """
        :param change: The change judged.
        :param files: The directory holding the files of its commit.
        :param part: The part of its diff to judge.
        :return: What the owner is expected to write and want to decide on that part.
        :raises UnknownAnswerReferenceError: See :meth:`judge`.
        """
        draft = self.model.answer(
            ModelQuestion(
                f"judging #{change.pull_request.number}",
                JudgeTemplate.PREDICTION_INSTRUCTIONS.render(brief=self.brief),
                JudgeTemplate.CHANGE.render(change=change, part=part),
                JudgementDraft,
                files,
            )
        )
        draft.ensure_names_are_of(self.brief)
        return draft
