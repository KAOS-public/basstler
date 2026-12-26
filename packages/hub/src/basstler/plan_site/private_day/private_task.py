"""
One task of the owner's own day, short enough to take in at once.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from basstler.json_model import ValidatedJSONModel
from basstler.plan_site.daily_list import ListedGoal
from basstler.plan_site.daily_page.facts import PageFacts
from basstler.plan_site.daily_page.work_links import WorkLinks
from basstler.plan_site.private_day.state_chip import StateChip, TaskState
from basstler.plan_site.private_day.task_actions import (
    AnyTaskAction,
    QuestionToAnswer,
    TaskAtHand,
)
from basstler.recommender.assessed_task import AssessedTask
from basstler.recommender.day_plan import FindOutQuestion
from basstler.recommender.new_ideas import BASIS_WORDS, BENEFICIARY_WORDS
from basstler.recommender.page_words import PLAIN_SIZES
from basstler.recommender.private_inputs import (
    Beneficiary,
    BenefitJudgement,
    BenefitSize,
    EvidenceBasis,
)
from basstler.recommender.short_texts import FoldedTaskLimits
from basstler.recommender.wording import BeginningOfText, CountedNoun, SentenceStart
from basstler.recommender.work_reference import WorkNamedInFile, WorkReferenceText
from basstler.recommender.work_task import TaskKind

# %% whom it helps


class JudgedHelp(ValidatedJSONModel):
    """
    How much a task helps one part of the owner's life.
    """

    beneficiary: Beneficiary
    """
    Whom it helps.
    """

    size: BenefitSize
    """
    How much.
    """

    basis: EvidenceBasis
    """
    What that rests on.
    """

    @property
    def text(self) -> str:
        """
        Such as ``your PhD a little (this is an opinion)``.
        """
        return (
            f"{BENEFICIARY_WORDS[self.beneficiary]} {PLAIN_SIZES[self.size]} "
            f"({BASIS_WORDS[self.basis]})"
        )


# %% the task


class PrivateTask(ValidatedJSONModel):
    """
    A task as the owner's own hub page shows it.
    """

    work: WorkNamedInFile
    """
    The work.
    """

    title: str
    """
    What it is, in the few words there is room for.
    """

    full_title: str
    """
    What it is, in all its words.
    """

    task_kind: TaskKind
    """
    What the owner does.
    """

    size_text: str
    """
    The time or else the points it takes, empty when nobody knows.
    """

    state: StateChip
    """
    How it stands.
    """

    reason: str
    """
    Why it is worth doing.
    """

    action: AnyTaskAction
    """
    How it is taken up.
    """

    helps: tuple[JudgedHelp, ...]
    """
    Whom it helps, the one it helps most first.
    """

    counter_argument: str | None
    """
    What speaks against it, ``None`` when nothing was written down.
    """

    first_step: str
    """
    What to do first.
    """

    @property
    def written_name(self) -> str:
        """
        The work as a private file names it.
        """
        return WorkReferenceText().write(owned=self.work)


# %% making one


@dataclass(frozen=True, kw_only=True)
class PrivateTaskMaker:
    """
    Says everything one morning knows of a task in few words.
    """

    facts: PageFacts
    """
    What the morning knows.
    """

    limits: FoldedTaskLimits = field(default_factory=FoldedTaskLimits)
    """
    How many words a task shows.
    """

    def task_from(
        self,
        *,
        task: AssessedTask,
        question: FindOutQuestion | None = None,
        goal: ListedGoal | None = None,
    ) -> PrivateTask:
        """
        :param task: What is known of a task.
        :param question: What to find out about it first, ``None`` to work on it.
        :param goal: How what it is a step of stands, ``None`` without any.
        :return: The task as the page shows it.
        """
        at_hand = TaskAtHand(
            task=task,
            question=question,
            links=WorkLinks(facts=self.facts).links_of(work=task.work_reference),
        )
        action = at_hand.action
        state = TaskState(at_hand=at_hand, day=self.facts.day, goal=goal).chip
        size_text = self._size_text_of(task=task)
        benefits = self._benefits_of(task=task)
        reason = self._reason_from(benefits=benefits)
        shown_beside = (size_text, state.text, reason, *action.button_labels)
        return PrivateTask(
            work=task.work_reference,
            title=self._title_beside(title=task.plain_title, others=shown_beside),
            full_title=task.plain_title,
            task_kind=TaskKind.ANSWER if question else task.task_kind,
            size_text=size_text,
            state=state,
            reason=reason,
            action=action,
            helps=tuple(
                JudgedHelp(
                    beneficiary=benefit.beneficiary,
                    size=benefit.size,
                    basis=benefit.basis,
                )
                for benefit in benefits
            ),
            counter_argument=next(
                (benefit.counter_argument for benefit in benefits), None
            ),
            first_step=self._first_step_of(task=task, action=action),
        )

    def _title_beside(self, *, title: str, others: tuple[str, ...]) -> str:
        """
        :param title: What the task is.
        :param others: What else it shows, apart from its kind and the button opening
            the rest, which are one word each.
        :return: As much of the title as there is room for.
        """
        taken = 2 + sum(len(text.split()) for text in others)
        return BeginningOfText(
            words=title, most_words=self.limits.most_words - taken
        ).text

    @staticmethod
    def _size_text_of(*, task: AssessedTask) -> str:
        """
        :param task: A task.
        :return: What it takes, empty when nobody knows.
        """
        minutes = task.minutes
        if minutes is None:
            points = task.ledger_points if task.is_effort_known else 0
            return CountedNoun(count=points, singular="point").text if points else ""
        hours, minutes_over = divmod(minutes, 60)
        if minutes_over:
            return f"{minutes} min"
        return CountedNoun(count=hours, singular="hour").text

    @staticmethod
    def _benefits_of(*, task: AssessedTask) -> tuple[BenefitJudgement, ...]:
        """
        :param task: A task.
        :return: What it was judged to help, the most helped first.
        """
        sizes = tuple(BenefitSize)
        return tuple(
            sorted(
                (
                    benefit
                    for benefit in task.benefits
                    if benefit.size is not BenefitSize.NONE
                ),
                key=lambda benefit: sizes.index(benefit.size),
            )
        )

    @staticmethod
    def _reason_from(*, benefits: tuple[BenefitJudgement, ...]) -> str:
        """
        :param benefits: What a task was judged to help, the most helped first.
        :return: Why it is worth doing.
        """
        if not benefits:
            return "Nobody knows yet whom it helps."
        most_helped = benefits[0]
        return (
            f"Helps {BENEFICIARY_WORDS[most_helped.beneficiary]} "
            f"{PLAIN_SIZES[most_helped.size]}."
        )

    @staticmethod
    def _first_step_of(*, task: AssessedTask, action: AnyTaskAction) -> str:
        """
        :param task: A task.
        :param action: How it is taken up.
        :return: What to do first: the question where one is asked, else what is written
            down, else what the action says.
        """
        if isinstance(action, QuestionToAnswer) or task.start.text is None:
            return action.first_step
        return SentenceStart(words=task.start.text).text
