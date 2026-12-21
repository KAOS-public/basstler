"""
Predicting what the owner would write and want to decide on a pull request.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from functools import partial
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

    @property
    def report(self) -> str:
        """
        The judgement as Markdown.
        """
        return JudgeTemplate.JUDGEMENT_REPORT.render(judgement=self)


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

    def judge(self, change: PullRequestChange, now: datetime) -> Judgement:
        """
        :param change: The change to judge.
        :param now: When it is judged.
        :return: What the owner is expected to write and want to decide.
        :raises UnknownAnswerReferenceError: If a prediction names no entry of
            :attr:`brief`.
        """
        with self.changes.files_at(change.commit) as files:
            draft = self.model.answer(
                ModelQuestion(
                    f"judging #{change.pull_request.number}",
                    JudgeTemplate.PREDICTION_INSTRUCTIONS.render(brief=self.brief),
                    JudgeTemplate.CHANGE.render(change=change),
                    JudgementDraft,
                    files,
                )
            )
        draft.ensure_names_are_of(self.brief)
        return Judgement(
            comments=draft.comments,
            decisions=draft.decisions,
            sensitive_areas=draft.sensitive_areas,
            pull_request=change.pull_request,
            title=change.title,
            commit_hash=change.commit.object_hash,
            judged_at=now,
        )
