"""
Having a session judge the ready work nobody judged yet.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, replace
from datetime import date
from functools import cached_property
from itertools import chain, islice, zip_longest
from typing import Annotated, Any

from pydantic import Field
from pydantic.json_schema import SkipJsonSchema

from basstler.json_model import ValidatedJSONModel
from basstler.plan.dependencies import ItemReference, PlanReference
from basstler.plan.structure import Plan
from basstler.recommender.assessed_task import AssessedTask, OwnerKnowledge
from basstler.recommender.claude_program import ClaudeProgram
from basstler.recommender.extra_work import ExtraWorkTask
from basstler.recommender.locations import RecommenderPromptFile
from basstler.recommender.phd_problem import PhdProblem
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.private_inputs import (
    BenefitJudgement,
    BenefitSize,
    DescribedIssues,
    HasWorkOrPlanReference,
)
from basstler.recommender.session_judgements import (
    CompleteWorkOpinion,
    NoAnswer,
    NoAnswerReason,
    SessionJudgement,
    SessionJudgements,
    SizeForBeneficiary,
    WorkNotJudged,
    WorkOpinion,
)
from basstler.recommender.work_reference import PlanReferenceText, WorkReferenceText
from basstler.recommender.work_task import WorkTask
from basstler.text_file import TextFile

# %% what is asked


class PieceToJudge(HasWorkOrPlanReference):
    """
    One piece of work or one whole plan with what was written about it.
    """

    title: str
    """
    What it is.
    """

    plan_title: str | None = None
    """
    The plan it is a step of, ``None`` for a whole plan and for other work.
    """

    notes: str = ""
    """
    What its plan or its issue says about it, empty when nothing does.
    """

    @property
    def judged_text(self) -> str:
        """
        The text whose change makes an earlier judgement of it worthless.
        """
        return f"{self.title}\n{self.notes}"


class JudgedExample(WorkOpinion):
    """
    Work the owner's own files judge, which shows how strictly they do.
    """

    title: str = Field(kw_only=True)
    """
    What it is.
    """


class JudgingQuestion(ValidatedJSONModel):
    """
    Everything a session is told to judge new work by.
    """

    problem: PhdProblem
    """
    The problem the owner's PhD solves.
    """

    focus_area_names: tuple[str, ...]
    """
    The areas to choose from.
    """

    examples: tuple[JudgedExample, ...]
    """
    Work judged before.
    """

    pieces: tuple[PieceToJudge, ...]
    """
    The work to judge.
    """


# %% what is answered


class JudgedPiece(CompleteWorkOpinion):
    """
    What the session says of one piece.
    """

    work: str = Field(kw_only=True)
    """
    The name the piece was asked about under.
    """


class JudgingAnswer(ValidatedJSONModel):
    """
    What the session says of every piece.
    """

    pieces: tuple[
        Annotated[JudgedPiece | SkipJsonSchema[Any], Field(union_mode="left_to_right")],
        ...,
    ]
    """
    Each piece; one that breaks a rule is left as it was said, so that it costs no other
    its judgement.
    """

    @property
    def readable_by_name(self) -> dict[str, JudgedPiece]:
        """
        Each piece that breaks no rule by its name in lower case.
        """
        return {
            piece.work.casefold(): piece
            for piece in self.pieces
            if isinstance(piece, JudgedPiece)
        }


# %% what was written about the work


@dataclass(frozen=True, kw_only=True)
class WorkTexts:
    """
    The titles and notes of the work, where its plans and issues hold them.
    """

    plans: Mapping[PlanReference, Plan] = field(default_factory=dict)
    """
    The plans of the site.
    """

    issues: DescribedIssues = DescribedIssues()
    """
    The descriptions of the open issues.
    """

    most_characters: int = 2000
    """
    How much of its notes a piece is judged by.
    """

    @cached_property
    def _plan_by_name(self) -> dict[str, Plan]:
        """
        Each of :attr:`plans` by its name in lower case.
        """
        return {
            PlanReferenceText().caseless_name_of(reference=reference): plan
            for reference, plan in self.plans.items()
        }

    @cached_property
    def title_by_item_name(self) -> dict[str, str]:
        """
        The title of each item of :attr:`plans`, finished ones too, by its name in lower
        case.
        """
        return {
            WorkReferenceText().caseless_name_of(
                reference=ItemReference(
                    notes_repository=reference.notes_repository,
                    plan_id=reference.plan_id,
                    item_identifier=item.identifier,
                )
            ): item.title
            for reference, plan in self.plans.items()
            for item in plan.items
        }

    def piece_of(self, *, task: WorkTask) -> PieceToJudge:
        """
        :param task: Something the owner could do.
        :return: Its work, by the task's own title where nothing else was written.
        """
        work = task.work_reference
        piece = PieceToJudge(work=work, title=task.title)
        if isinstance(work, ItemReference):
            plan_name = PlanReferenceText().caseless_name_holding(item=work)
            plan = self._plan_by_name.get(plan_name)
            item = plan and plan.items_by_identifier.get(work.item_identifier)
            if item is None:
                return piece
            return replace(
                piece,
                title=item.title,
                plan_title=plan.title,
                notes=self._cut(notes=item.notes),
            )
        issue = self.issues.by_url.get(piece.issue_url)
        if issue is None:
            return piece
        return replace(piece, title=issue.title, notes=self._cut(notes=issue.body))

    def plan_piece_of(self, *, piece: PieceToJudge) -> PieceToJudge | None:
        """
        :param piece: A piece of work.
        :return: The whole plan it is a step of, ``None`` when no known one holds it.
        """
        if not isinstance(piece.work, ItemReference):
            return None
        plan_name = PlanReferenceText().caseless_name_holding(item=piece.work)
        plan = self._plan_by_name.get(plan_name)
        if plan is None:
            return None
        return PieceToJudge(
            work=PlanReference(
                notes_repository=piece.work.notes_repository, plan_id=piece.work.plan_id
            ),
            title=plan.title,
            notes=self._cut(notes=plan.description),
        )

    def _cut(self, *, notes: str | None) -> str:
        """
        :param notes: What was written, ``None`` for nothing.
        :return: As much of it as is read.
        """
        return (notes or "").strip()[: self.most_characters]


# %% judging


@dataclass(frozen=True, kw_only=True)
class NewWorkJudging:
    """
    One round of judging before a day's list is chosen, which asks a session at most
    once.
    """

    knowledge: OwnerKnowledge
    """
    The owner's private inputs.
    """

    policy: PriorityPolicy
    """
    The policy in effect.
    """

    tasks: tuple[WorkTask, ...]
    """
    What the owner could do, first ranked first.
    """

    texts: WorkTexts
    """
    What was written about it.
    """

    day: date
    """
    The day of the list.
    """

    claude: ClaudeProgram | None
    """
    Who is asked, ``None`` where nobody can be.
    """

    most_pieces: int = 25
    """
    How many pieces are asked about at once; the others wait for the next round.
    """

    example_count: int = 6
    """
    How many judgements of the owner's files are shown.
    """

    @cached_property
    def _candidates(self) -> tuple[tuple[AssessedTask, PieceToJudge], ...]:
        """
        Every task a plan, a repository or an issue holds, with what was written of it.
        """
        return tuple(
            (task, self.texts.piece_of(task=task.root_persistent_entity))
            for task in self.knowledge.assess(
                tasks=self.tasks, policy=self.policy, day=self.day
            )
            if not isinstance(task.root_persistent_entity, ExtraWorkTask)
        )

    @cached_property
    def _known(self) -> OwnerKnowledge:
        """
        :attr:`knowledge` without what a session judged of a text that changed since.
        """
        pieces = [piece for _, piece in self._candidates]
        plan_pieces = [self.texts.plan_piece_of(piece=piece) for piece in pieces]
        return replace(
            self.knowledge,
            session_judgements=self.knowledge.session_judgements.still_true_of(
                text_by_work_name={
                    piece.work_name: piece.judged_text
                    for piece in (*pieces, *filter(None, plan_pieces))
                },
                area_names=self.policy.focus_area_names,
            ),
        )

    @cached_property
    def unjudged_pieces(self) -> tuple[PieceToJudge, ...]:
        """
        The ready work nobody judged, the nearest deadline first, each after its plan
        when nobody judged that either.
        """
        ready = sorted(
            (
                (task, piece)
                for task, piece in self._candidates
                if task.is_listable
                and not self._known.is_judged(work_name=piece.work_name)
            ),
            key=lambda candidate: candidate[0].deadline or date.max,
        )
        pieces: dict[str, PieceToJudge] = {}
        for _, piece in ready:
            plan = self.texts.plan_piece_of(piece=piece)
            if plan is not None and not self._known.is_judged(work_name=plan.work_name):
                pieces.setdefault(plan.work_name, plan)
            pieces[piece.work_name] = piece
        return tuple(pieces.values())

    @cached_property
    def _failed_today(self) -> tuple[WorkNotJudged, ...]:
        """
        The unjudged work a session was asked about on the day without an answer.
        """
        unjudged_names = {piece.work_name for piece in self.unjudged_pieces}
        return tuple(
            entry
            for entry in self._known.session_judgements.not_judged
            if entry.day == self.day
            and entry.cause.reason is not NoAnswerReason.NO_PROGRAM
            and entry.work_name in unjudged_names
        )

    @property
    def pieces_to_ask_about(self) -> tuple[PieceToJudge, ...]:
        """
        As much of the unjudged work as fits, without what failed on the day already.
        """
        failed_names = {entry.work_name for entry in self._failed_today}
        return tuple(
            piece
            for piece in self.unjudged_pieces
            if piece.work_name not in failed_names
        )[: self.most_pieces]

    def judged(self) -> SessionJudgements:
        """
        Ask about the unjudged work.

        :return: What a session judged so far, the new judgements included.
        """
        asked = self.pieces_to_ask_about
        answer = self._ask(pieces=asked) if asked else JudgingAnswer(pieces=())
        judged_by_name = {}
        cause = answer
        if isinstance(answer, JudgingAnswer):
            judged_by_name = answer.readable_by_name
            cause = NoAnswer(reason=NoAnswerReason.UNREADABLE)
        kept = self._known.session_judgements
        return replace(
            kept,
            judgements=(
                *kept.judgements,
                *(
                    self._judgement_of(
                        piece=piece, judged=judged_by_name[piece.work_name]
                    )
                    for piece in asked
                    if piece.work_name in judged_by_name
                ),
            ),
            not_judged=(
                *self._failed_today,
                *(
                    WorkNotJudged(work=piece.work, day=self.day, cause=cause)
                    for piece in asked
                    if piece.work_name not in judged_by_name
                ),
            ),
        )

    def _ask(self, *, pieces: tuple[PieceToJudge, ...]) -> JudgingAnswer | NoAnswer:
        """
        :param pieces: The work to judge.
        :return: What the session says of it, or why it says nothing.
        """
        if self.claude is None:
            return NoAnswer(reason=NoAnswerReason.NO_PROGRAM)
        return self.claude.ask(
            instructions=TextFile(
                path=RecommenderPromptFile.JUDGE_NEW_WORK.value
            ).read(),
            question=JudgingQuestion(
                problem=self.knowledge.phd_problem,
                focus_area_names=self.policy.focus_area_names,
                examples=tuple(islice(self._examples(), self.example_count)),
                pieces=pieces,
            ),
            answer_type=JudgingAnswer,
        )

    def _judgement_of(
        self, *, piece: PieceToJudge, judged: JudgedPiece
    ) -> SessionJudgement:
        """
        :param piece: Work asked about.
        :param judged: What the session says of it.
        :return: The judgement to keep, without an area the policy does not have.
        """
        area_name = judged.focus_area_name
        return SessionJudgement(
            work=piece.work,
            sizes=judged.sizes,
            reason=judged.reason,
            counter_argument=judged.counter_argument,
            focus_area_name=(
                area_name if area_name in self.policy.focus_area_names else None
            ),
            judged_on=self.day,
            judged_text=piece.judged_text,
        )

    def _examples(self) -> Iterator[JudgedExample]:
        """
        :return: The work the owner's files judge and whose title is known, by turns one
            of each size it helps at most.
        """
        titles = {
            **self.knowledge.title_by_work_name,
            **self.texts.title_by_item_name,
            **{piece.work_name: piece.title for _, piece in self._candidates},
        }
        benefits_by_name: defaultdict[str, list[BenefitJudgement]] = defaultdict(list)
        for benefit in self.knowledge.benefits.judgements:
            if benefit.work_name in titles:
                benefits_by_name[benefit.work_name].append(benefit)
        by_size: dict[BenefitSize, list[JudgedExample]] = {
            size: [] for size in BenefitSize
        }
        for work_name, benefits in benefits_by_name.items():
            largest = min(
                benefits, key=lambda given: tuple(BenefitSize).index(given.size)
            )
            correction = self.knowledge.correction_by_work_name.get(work_name)
            by_size[largest.size].append(
                JudgedExample(
                    title=titles[work_name],
                    sizes=tuple(
                        SizeForBeneficiary(
                            beneficiary=benefit.beneficiary, size=benefit.size
                        )
                        for benefit in benefits
                    ),
                    reason=largest.reason,
                    counter_argument=largest.counter_argument,
                    focus_area_name=correction and correction.focus_area_name,
                )
            )
        return filter(None, chain.from_iterable(zip_longest(*by_size.values())))
