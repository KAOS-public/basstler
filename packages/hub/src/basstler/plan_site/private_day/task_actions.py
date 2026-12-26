"""
What the owner presses to take one task up.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import Field

from basstler.class_property import classproperty
from basstler.json_model import ValidatedJSONModel
from basstler.plan.contribution import AddPlanItemSkill
from basstler.plan_site.cards import ResolveLabel, StartLabel
from basstler.plan_site.daily_page.facts import PageSection
from basstler.plan_site.published_task import PublishedTask
from basstler.playbook.skill import SkillInvocation
from basstler.recommender.assessed_task import AssessedTask
from basstler.recommender.day_plan import FindOutQuestion
from basstler.recommender.page_answers import StillWantedOption
from basstler.recommender.page_documents import LinkKind, PageLink
from basstler.recommender.work_task import TaskKind

# %% what a button reads


class ActionLabel(StrEnum):
    """
    What the buttons read that no plan item's card has.
    """

    KEEP = "Keep it"
    CLOSE = "Close it"
    PLAN = "Plan it"
    REVIEW = "Review"
    DECIDE = "Decide"
    READ = "Read"
    ANSWER = "Answer"
    OPEN = "Open"
    YOURS = "yours"
    """
    Not a button but the mark of work only the owner can do.
    """


# %% giving an issue its place


@dataclass(frozen=True, kw_only=True)
class PlanItemAddition(SkillInvocation):
    """
    A session that finds the plan a piece of work belongs to.
    """

    title: str
    """
    What the work is.
    """

    page_url: str
    """
    The page describing it.
    """

    @classproperty
    def skill(cls) -> type[AddPlanItemSkill]:
        return AddPlanItemSkill

    @property
    def arguments(self) -> tuple[str, ...]:
        return (self.title, self.page_url)


# %% the actions


class TaskAction(ValidatedJSONModel, ABC):
    """
    One way to take a task up.
    """

    @classmethod
    @abstractmethod
    def offered_for(cls, *, at_hand: TaskAtHand) -> Self | None:
        """
        :param at_hand: A task.
        :return: The action for it, ``None`` when this is no way to take it up.
        """

    @property
    @abstractmethod
    def button_labels(self) -> tuple[str, ...]:
        """
        What its buttons read, or the mark standing in their place.
        """

    @property
    @abstractmethod
    def first_step(self) -> str:
        """
        What to do first where nothing says more, in one sentence.
        """


class AnswerOption(ValidatedJSONModel):
    """
    One answer to a question.
    """

    option: StillWantedOption
    """
    The answer.
    """

    label: str
    """
    What its button reads.
    """


class QuestionToAnswer(TaskAction):
    """
    Answering whether the work is still wanted.
    """

    question: FindOutQuestion
    """
    What is asked.
    """

    options: tuple[AnswerOption, ...] = (
        AnswerOption(option=StillWantedOption.KEEP, label=ActionLabel.KEEP),
        AnswerOption(option=StillWantedOption.DROP, label=ActionLabel.CLOSE),
    )
    """
    What can be answered.
    """

    kind: Literal["question"] = "question"
    """
    Tells the action's shape apart in a file.
    """

    @classmethod
    def offered_for(cls, *, at_hand: TaskAtHand) -> Self | None:
        if at_hand.question is None:
            return None
        return cls(question=at_hand.question)

    @property
    def button_labels(self) -> tuple[str, ...]:
        return tuple(option.label for option in self.options)

    @property
    def first_step(self) -> str:
        return self.question


class CommandAction(TaskAction, ABC):
    """
    Copying a command to paste into a session.
    """

    label: str
    """
    What its button reads.
    """

    command: str
    """
    The command.
    """

    @property
    def button_labels(self) -> tuple[str, ...]:
        return (self.label,)


class WorkCommand(CommandAction):
    """
    Copying the command that starts the work or settles what holds it.
    """

    kind: Literal["work"] = "work"
    """
    Tells the action's shape apart in a file.
    """

    @classmethod
    def offered_for(cls, *, at_hand: TaskAtHand) -> Self | None:
        command = at_hand.task.start.command
        if command is None:
            return None
        return cls(label=cls._label_of(task=at_hand.task), command=command)

    @staticmethod
    def _label_of(*, task: AssessedTask) -> str:
        """
        :param task: A task with a command.
        :return: The label its plan's page gives the same command, else what it does.
        """
        entity = task.root_persistent_entity
        if isinstance(entity, PublishedTask):
            published = entity.published
            if published.command == task.start.command and published.action_label:
                return published.action_label
        return (
            StartLabel.START_NOW
            if task.open_pull_request is None
            else ResolveLabel.RESOLVE
        )

    @property
    def first_step(self) -> str:
        return "Paste the command into a session."


class PlanningCommand(CommandAction):
    """
    Copying the command that gives an issue its place in a plan.
    """

    kind: Literal["planning"] = "planning"
    """
    Tells the action's shape apart in a file.
    """

    @classmethod
    def offered_for(cls, *, at_hand: TaskAtHand) -> Self | None:
        first_link = next(iter(at_hand.links), None)
        if first_link is None or first_link.kind is not LinkKind.ISSUE:
            return None
        addition = PlanItemAddition(
            title=at_hand.task.plain_title, page_url=first_link.url
        )
        return cls(label=ActionLabel.PLAN, command=addition.command_line)

    @property
    def first_step(self) -> str:
        return "Paste the command: it finds the right plan."


LABEL_BY_OPENED_KIND: dict[TaskKind, ActionLabel] = {
    TaskKind.REVIEW: ActionLabel.REVIEW,
    TaskKind.DECIDE: ActionLabel.DECIDE,
    TaskKind.READ: ActionLabel.READ,
    TaskKind.ANSWER: ActionLabel.ANSWER,
    TaskKind.BUILD: ActionLabel.OPEN,
}
"""
What the button opening a task's page reads, for the kinds of task done there.
"""


class PageToOpen(TaskAction):
    """
    Opening the page the task is done on.
    """

    label: str
    """
    What its button reads.
    """

    url: str
    """
    The page.
    """

    kind: Literal["page"] = "page"
    """
    Tells the action's shape apart in a file.
    """

    @classmethod
    def offered_for(cls, *, at_hand: TaskAtHand) -> Self | None:
        label = LABEL_BY_OPENED_KIND.get(at_hand.task.task_kind)
        url = PageSection.shown_url(url=at_hand.task.start.url)
        if label is None or url is None:
            return None
        return cls(label=label, url=url)

    @property
    def button_labels(self) -> tuple[str, ...]:
        return (self.label,)

    @property
    def first_step(self) -> str:
        return "Open the page."


class OwnersOwnWork(TaskAction):
    """
    Work no button starts, because only the owner can do it.
    """

    mark: ActionLabel = ActionLabel.YOURS
    """
    What stands in place of a button.
    """

    kind: Literal["own"] = "own"
    """
    Tells the action's shape apart in a file.
    """

    @classmethod
    def offered_for(cls, *, at_hand: TaskAtHand) -> Self | None:
        return cls()

    @property
    def button_labels(self) -> tuple[str, ...]:
        return (self.mark,)

    @property
    def first_step(self) -> str:
        return "Not written down yet."


# %% choosing one

AnyTaskAction = Annotated[
    QuestionToAnswer | WorkCommand | PlanningCommand | PageToOpen | OwnersOwnWork,
    Field(discriminator="kind"),
]
"""
Every action, the first that is offered for a task taking it up.
"""


@dataclass(frozen=True, kw_only=True)
class TaskAtHand:
    """
    One task, seen by somebody about to take it up.
    """

    task: AssessedTask
    """
    What is known of it.
    """

    links: tuple[PageLink, ...]
    """
    Each page that shows its work.
    """

    question: FindOutQuestion | None = None
    """
    What to find out about it first, ``None`` for a task to work on.
    """

    @property
    def action(self) -> AnyTaskAction:
        """
        The first action offered for it.
        """
        return next(
            action
            for kind in ValidatedJSONModel.nested_models(annotation=AnyTaskAction)
            if (action := kind.offered_for(at_hand=self)) is not None
        )
