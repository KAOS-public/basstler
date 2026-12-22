"""
Predicting what the owner would write and want to decide on a pull request.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from functools import partial
from pathlib import Path
from typing import Annotated, Self

from pydantic import ConfigDict, Field

from basstler.github.repository import PullRequestReference, Repository
from basstler.github.wire_form import PullRequestNumber
from basstler.json_model import ValidatedJSONModel
from basstler.review_criteria.catalogue import (
    CatalogueEntry,
    CriterionWording,
    EvidencedEntry,
)
from basstler.review_criteria.decision_kinds import DecisionKindWording
from basstler.review_judge.change import ChangeReader, PullRequestChange
from basstler.review_judge.concerns import ConcernSubject
from basstler.review_judge.exceptions import (
    NothingLearnedError,
    UnknownAnswerReferenceError,
    UnknownProposalError,
)
from basstler.review_judge.language_model import LanguageModel, ModelQuestion
from basstler.review_judge.owner_comments import OwnerComment
from basstler.review_judge.prompts import JudgeTemplate
from basstler.review_judge.standing import CriterionStanding
from basstler.review_judge.store import JudgeStore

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
    How many comments raise it.
    """

    examples: tuple[str, ...] = ()
    """
    The owner's words in some of those comments.
    """

    subject: ConcernSubject | None = None
    """
    What it is about, ``None`` when no comment was counted for it.
    """

    pull_request_count: int = 0
    """
    On how many of the owner's reviews it was raised.
    """

    @classmethod
    def from_entry(
        cls,
        entry: EvidencedEntry,
        texts: Mapping[str, str],
        standings: Mapping[str, CriterionStanding],
        example_count: int,
    ) -> Self:
        """
        :param entry: A confirmed or proposed entry.
        :param texts: The owner's words that may be quoted, by the link to them.
        :param standings: How often each criterion was raised, by its name.
        :param example_count: How many of the owner's words to quote.
        :return: The entry as the judge reads it.
        """
        standing = standings.get(entry.name)
        evidence = entry.evidence if standing is None else standing.evidence
        own = [texts[link.web_url] for link in evidence if link.web_url in texts]
        return cls(
            entry.name,
            entry,
            isinstance(entry, CatalogueEntry),
            len(own),
            tuple(own[:example_count]),
            None if standing is None else standing.subject,
            0 if standing is None else standing.pull_request_count,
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

    review_count: int = 0
    """
    How many of the owner's reviews were learned from.
    """

    def ensure_holds(self, names: Iterable[str]) -> None:
        """
        :param names: The entries a model says it judged by.
        :raises UnknownAnswerReferenceError: If one is no entry of this brief.
        """
        known = {entry.name for entry in (*self.criteria, *self.decision_kinds)}
        for name in names:
            if name not in known:
                raise UnknownAnswerReferenceError(name, "criterion or decision kind")

    @classmethod
    def from_store(
        cls,
        store: JudgeStore,
        repository: Repository,
        comments: Sequence[OwnerComment],
        unconfirmed_names: Collection[str] = (),
        example_count: int = 3,
    ) -> Self:
        """
        :param store: What was learned.
        :param repository: The repository judged.
        :param comments: The owner's comments that may be quoted and counted.
        :param unconfirmed_names: The proposals to judge by as if the owner had
            confirmed them.
        :param example_count: How many comments to quote for one entry.
        :return: What the owner confirmed for every repository and for this one, and the
            proposals named.
        :raises UnknownProposalError: If a name is no proposal's.
        :raises NothingLearnedError: If there is no criterion among them.
        """
        sets = (store.general, store.of_repository(repository))
        proposal_names = tuple(
            entry.name for entry_set in sets for entry in entry_set.proposals
        )
        for name in unconfirmed_names:
            if name not in proposal_names:
                raise UnknownProposalError(name, proposal_names)
        brief_entry = partial(
            BriefEntry.from_entry,
            texts={comment.link.web_url: comment.text for comment in comments},
            standings={standing.name: standing for standing in store.standings.read()},
            example_count=example_count,
        )
        criteria = (
            *(
                entry
                for entry_set in sets
                for entry in entry_set.criteria.effective_entries()
            ),
            *(
                proposal
                for entry_set in sets
                for proposal in entry_set.criterion_proposals
                if proposal.name in unconfirmed_names
            ),
        )
        if not criteria:
            raise NothingLearnedError(repository, store.root)
        return cls(
            tuple(map(brief_entry, criteria)),
            tuple(
                map(
                    brief_entry,
                    (
                        *(
                            entry
                            for entry_set in sets
                            for entry in entry_set.decision_kinds.effective_entries()
                        ),
                        *(
                            proposal
                            for entry_set in sets
                            for proposal in entry_set.decision_kind_proposals
                            if proposal.name in unconfirmed_names
                        ),
                    ),
                )
            ),
            store.general.habits,
            len({comment.pull_request for comment in comments}),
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

    @classmethod
    def joining(cls, drafts: Sequence[Self]) -> Self:
        """
        :param drafts: What was said of each part of a change.
        :return: What was said of the whole change, each sensitive area once.
        """
        return cls(
            comments=tuple(comment for draft in drafts for comment in draft.comments),
            decisions=tuple(
                decision for draft in drafts for decision in draft.decisions
            ),
            sensitive_areas=tuple(
                area
                for area in SensitiveArea
                if any(area in draft.sensitive_areas for draft in drafts)
            ),
        )

    def ensure_names_are_of(self, brief: JudgeBrief) -> None:
        """
        :param brief: What the judge was told.
        :raises UnknownAnswerReferenceError: If a prediction names no entry of it.
        """
        brief.ensure_holds(comment.criterion for comment in self.comments)
        brief.ensure_holds(decision.decision_kind for decision in self.decisions)


# %% what the judge raises


class PlaceInChange(ValidatedJSONModel, config=ConfigDict(extra="forbid")):
    """
    One line of a change.
    """

    path: str
    """
    The file.
    """

    code: str
    """
    The line, as the change leaves it.
    """


class RaisedPoint(ValidatedJSONModel, config=ConfigDict(extra="forbid")):
    """
    One way the change breaks a criterion, or one decision the owner would want to take.
    """

    entry: str
    """
    The name of the criterion or decision kind it rests on.
    """

    places: Annotated[tuple[PlaceInChange, ...], Field(min_length=1)]
    """
    Every place with this problem and this fix, the clearest first.
    """

    text: str
    """
    What the author should change, or what the owner is asked to decide.
    """

    reason: str
    """
    Why these places break the criterion, as found in the files.
    """

    chance_in_ten: Annotated[int, Field(ge=0, le=10)]
    """
    In how many of ten reviews like this one the owner would raise it, as the model
    judges.
    """


class PointsDraft(ValidatedJSONModel, config=ConfigDict(extra="forbid")):
    """
    The points the model is sure of.
    """

    points: tuple[RaisedPoint, ...]
    """
    The points, the surest first; none when there is nothing to raise.
    """


class Judgement(ValidatedJSONModel):
    """
    What the judge raises on one pull request, kept to compare with the review.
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

    judged_by: tuple[str, ...]
    """
    The names of the entries it was judged by.
    """

    sensitive_areas: tuple[SensitiveArea, ...]
    """
    The sensitive areas the change touches.
    """

    points: tuple[RaisedPoint, ...]
    """
    What is raised, the surest first.
    """

    held_back: tuple[RaisedPoint, ...]
    """
    What holds in the files, but the owner would hardly raise.
    """

    candidate_count: int
    """
    How many comments and decisions were considered.
    """

    @property
    def report(self) -> str:
        """
        The judgement as Markdown.
        """
        return JudgeTemplate.JUDGEMENT_REPORT.render(judgement=self)


@dataclass(frozen=True)
class CheckedPoints:
    """
    The points that hold when looked up in the files.
    """

    raised: tuple[RaisedPoint, ...]
    """
    Those to raise, the surest first.
    """

    held_back: tuple[RaisedPoint, ...]
    """
    Those the owner would hardly raise, or beyond the limit.
    """


@dataclass(frozen=True)
class PointChecker:
    """
    Keeps, out of everything the owner might write, the few points that hold when looked
    up in the files.
    """

    model: LanguageModel
    """
    Looks them up.
    """

    brief: JudgeBrief
    """
    What the owner judges by, and how often each concern was raised.
    """

    point_limit: int = 5
    """
    How many points to raise at most.
    """

    least_chance_in_ten: int = 4
    """
    The least :attr:`RaisedPoint.chance_in_ten` a point is raised with.
    """

    def check(
        self, change: PullRequestChange, candidates: JudgementDraft, files: Path
    ) -> CheckedPoints:
        """
        :param change: The change judged.
        :param candidates: Everything the owner might write on it.
        :param files: The directory holding the files of its commit.
        :return: The points that hold, none without a candidate.
        :raises UnknownAnswerReferenceError: If a point rests on no entry of
            :attr:`brief`.
        """
        if not candidates.comments and not candidates.decisions:
            return CheckedPoints((), ())
        draft = self.model.answer(
            ModelQuestion(
                f"checking the points for #{change.pull_request.number}",
                JudgeTemplate.CHECKING_INSTRUCTIONS.render(
                    brief=self.brief, point_limit=self.point_limit
                ),
                JudgeTemplate.CANDIDATES.render(
                    title=change.title,
                    comments=candidates.comments,
                    decisions=candidates.decisions,
                ),
                PointsDraft,
                files,
            )
        )
        self.brief.ensure_holds(point.entry for point in draft.points)
        surest_first = sorted(
            draft.points, key=lambda point: point.chance_in_ten, reverse=True
        )
        raised = [
            point
            for point in surest_first
            if point.chance_in_ten >= self.least_chance_in_ten
        ][: self.point_limit]
        return CheckedPoints(
            tuple(raised), tuple(point for point in surest_first if point not in raised)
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

    part_character_limit: int = field(default=50_000, kw_only=True)
    """
    How much of the diff the model reads for one answer.
    """

    point_limit: int = field(default=5, kw_only=True)
    """
    How many points to raise at most.
    """

    least_chance_in_ten: int = field(default=4, kw_only=True)
    """
    The least chance of the owner raising it that a point is raised with.
    """

    parts_at_once: int = field(default=4, kw_only=True)
    """
    How many parts of one change are read side by side.
    """

    def judge(self, change: PullRequestChange, now: datetime) -> Judgement:
        """
        :param change: The change to judge.
        :param now: When it is judged.
        :return: The points to raise, if any.
        :raises UnknownAnswerReferenceError: If a prediction names no entry of
            :attr:`brief`.
        """
        with (
            self.changes.files_at(change.commit) as files,
            ThreadPoolExecutor(self.parts_at_once) as executor,
        ):
            design = executor.submit(self._judge_design, change, files)
            drafts = list(
                executor.map(
                    partial(self._judge_part, change),
                    change.parts(self.part_character_limit),
                )
            )
            candidates = JudgementDraft.joining([design.result(), *drafts])
            checked = PointChecker(
                self.model, self.brief, self.point_limit, self.least_chance_in_ten
            ).check(change, candidates, files)
        return Judgement(
            pull_request=change.pull_request,
            title=change.title,
            commit_hash=change.commit.object_hash,
            judged_at=now,
            judged_by=tuple(
                entry.name
                for entry in (*self.brief.criteria, *self.brief.decision_kinds)
            ),
            sensitive_areas=candidates.sensitive_areas,
            points=checked.raised,
            held_back=checked.held_back,
            candidate_count=len(candidates.comments) + len(candidates.decisions),
        )

    def _judge_design(self, change: PullRequestChange, files: Path) -> JudgementDraft:
        """
        :param change: The change judged.
        :param files: The directory holding the files of its commit.
        :return: What the owner is expected to write and want to decide on the design of
            the whole change.
        :raises UnknownAnswerReferenceError: See :meth:`judge`.
        """
        return self._predict(
            change,
            files,
            JudgeTemplate.DESIGN_INSTRUCTIONS,
            change.outline(self.part_character_limit),
        )

    def _judge_part(self, change: PullRequestChange, part: str) -> JudgementDraft:
        """
        :param change: The change judged.
        :param part: The part of its diff to judge.
        :return: What the owner is expected to write and want to decide on that part.
        :raises UnknownAnswerReferenceError: See :meth:`judge`.
        """
        return self._predict(
            change,
            None,
            JudgeTemplate.PREDICTION_INSTRUCTIONS,
            JudgeTemplate.CHANGE.render(change=change, part=part),
        )

    def _predict(
        self,
        change: PullRequestChange,
        files: Path | None,
        instructions: JudgeTemplate,
        material: str,
    ) -> JudgementDraft:
        """
        :param change: The change judged.
        :param files: The directory holding the files of its commit, ``None`` to judge
            by what is shown alone.
        :param instructions: What the model is asked to look for.
        :param material: What it is shown of the change.
        :return: What the owner is expected to write and want to decide.
        :raises UnknownAnswerReferenceError: See :meth:`judge`.
        """
        draft = self.model.answer(
            ModelQuestion(
                f"judging #{change.pull_request.number}",
                instructions.render(brief=self.brief),
                material,
                JudgementDraft,
                files,
            )
        )
        draft.ensure_names_are_of(self.brief)
        return draft
