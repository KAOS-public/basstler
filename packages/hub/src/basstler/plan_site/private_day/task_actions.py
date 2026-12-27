"""
What the owner presses to take one task up.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import Field

from basstler.class_property import classproperty
from basstler.github.repository import PullRequestReference, Repository
from basstler.github.wire_form import RepositoryFullName
from basstler.json_model import ValidatedJSONModel
from basstler.plan.contribution import AddPlanItemSkill
from basstler.plan.dependencies import ItemReference
from basstler.plan_site.cards import (
    ResolveAction,
    ResolveLabel,
    StartLabel,
    StartNowAction,
)
from basstler.plan_site.daily_page.facts import PageSection
from basstler.plan_site.published_task import PublishedTask
from basstler.playbook.skill import SkillInvocation
from basstler.recommender.assessed_task import AssessedTask
from basstler.recommender.page_answers import StillWantedOption
from basstler.recommender.page_documents import LinkKind, PageLink
from basstler.recommender.wording import FullSentence, SentenceStart
from basstler.recommender.work_state import WorkState
from basstler.recommender.work_task import TaskKind

# %% what a button reads


class ActionLabel(StrEnum):
    """
    What the buttons read that no plan item's card has.
    """

    KEEP = "Keep"
    DROP = "Drop"
    PLAN = "Plan it"
    PREPARE = "Prepare it"
    DRAFT = "Draft it"
    REVIEW = "Review"
    READ = "Read"
    OPEN = "Open"


class QuietLabel(StrEnum):
    """
    What the buttons beside every action read, which take a task out of sight.
    """

    LATER = "Later"
    DONE = "Done"


class AnsweringLabel(StrEnum):
    """
    What the buttons around an answer read.
    """

    SAVE = "Save"
    UNDO = "Undo"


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

    @property
    @abstractmethod
    def button_labels(self) -> tuple[str, ...]:
        """
        What its buttons read.
        """


class OfferedAction(TaskAction, ABC):
    """
    An action that some tasks to work on offer.
    """

    label: str
    """
    What its button reads.
    """

    @classmethod
    @abstractmethod
    def offered_for(cls, *, at_hand: TaskAtHand) -> Self | None:
        """
        :param at_hand: A task to work on.
        :return: The action for it, ``None`` when this is no way to take it up.
        """

    @property
    def button_labels(self) -> tuple[str, ...]:
        return (self.label,)


# %% answering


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

    options: tuple[AnswerOption, ...] = (
        AnswerOption(option=StillWantedOption.KEEP, label=ActionLabel.KEEP),
        AnswerOption(option=StillWantedOption.DROP, label=ActionLabel.DROP),
    )
    """
    What can be answered.
    """

    kind: Literal["question"] = "question"
    """
    Tells the action's shape apart in a file.
    """

    @property
    def button_labels(self) -> tuple[str, ...]:
        return tuple(option.label for option in self.options)


# %% reviewing


class ReviewChoices(TaskAction):
    """
    Choosing how the review page of its pull request is built.
    """

    kind: Literal["review"] = "review"
    """
    Tells the action's shape apart in a file.
    """

    @property
    def button_labels(self) -> tuple[str, ...]:
        """
        None of its own: the task's review button is the one.
        """
        return ()


# %% opening a page

LABEL_BY_OPENED_KIND: dict[TaskKind, ActionLabel] = {
    TaskKind.REVIEW: ActionLabel.REVIEW,
    TaskKind.READ: ActionLabel.READ,
}
"""
What the button opening a task's page reads, for the kinds the owner does there.
"""


class PageToOpen(OfferedAction):
    """
    Opening the page the task is done on.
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
        if label is None or at_hand.url is None:
            return None
        return cls(label=label, url=at_hand.url)

    def beside_review(
        self, *, pull_request: PullRequestReference, chip_url: str | None
    ) -> PageToOpen | ReviewChoices:
        """
        :param pull_request: The pull request the task's review button is for.
        :param chip_url: The page the task's state chip opens, ``None`` without one.
        :return: The action beside that button: none of its own where the chip opens
            the same pull request, else a link not reading as the button does.
        """
        if self.label != ActionLabel.REVIEW:
            return self
        pages = {url.lower() for url in (self.url, chip_url) if url is not None}
        if chip_url is not None and pages == {pull_request.url.lower()}:
            return ReviewChoices()
        return replace(self, label=ActionLabel.OPEN)


# %% telling a session


class TextToPaste(OfferedAction, ABC):
    """
    Copying a text that tells a session what to do.
    """

    copied_text: str
    """
    The text.
    """

    repository: Annotated[Repository | None, RepositoryFullName()] = None
    """
    The repository whose session it is for, ``None`` when any will do.
    """

    @property
    def pasting_hint(self) -> str:
        """
        Where the text goes.
        """
        if self.repository is None:
            return "Paste it in any session."
        return f"Paste it in a {self.repository.name} session."


class WorkCommand(TextToPaste):
    """
    The command the work itself says starts it or settles what holds it.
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
        return cls(
            label=cls._label_of(task=at_hand.task),
            copied_text=command,
            repository=at_hand.repository,
        )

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


class PlanItemCommand(TextToPaste):
    """
    The command for an item of a plan the ranking does not cover.
    """

    kind: Literal["item"] = "item"
    """
    Tells the action's shape apart in a file.
    """

    @classmethod
    def offered_for(cls, *, at_hand: TaskAtHand) -> Self | None:
        item = at_hand.task.work_reference
        if not isinstance(item, ItemReference) or (
            at_hand.task.task_kind is TaskKind.DECIDE
        ):
            return None
        is_begun = at_hand.task.state is WorkState.HALF_FINISHED
        action_type = ResolveAction if is_begun else StartNowAction
        action = action_type(
            label=ResolveLabel.RESUME if is_begun else StartLabel.START_NOW,
            plan_id=item.plan_id,
            item_identifier=item.item_identifier,
        )
        return cls(
            label=action.label,
            copied_text=action.command,
            repository=at_hand.repository,
        )


class PlanningCommand(TextToPaste):
    """
    The command that gives an issue its place in a plan.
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
        return cls(
            label=ActionLabel.PLAN,
            copied_text=addition.command_line,
            repository=at_hand.repository,
        )


# %% telling a session in plain words


class SessionRequest(StrEnum):
    """
    How a request to a session begins.
    """

    DO = "Do this for me"
    PREPARE = "Prepare this decision for me"


class SessionReply(StrEnum):
    """
    What a request asks a session to come back with.
    """

    RESULT = "Show me the result and what it rests on. Ask me only what I must decide."
    OPTIONS = (
        "Show me the options, recommend one, and ask me before anything is posted."
    )


class SessionPrompt(TextToPaste):
    """
    What a session is told where no command covers the work.
    """

    kind: Literal["prompt"] = "prompt"
    """
    Tells the action's shape apart in a file.
    """

    @classmethod
    def offered_for(cls, *, at_hand: TaskAtHand) -> Self:
        task_kind = at_hand.task.task_kind
        if at_hand.is_question or task_kind in (TaskKind.DECIDE, TaskKind.ANSWER):
            return cls._asking(
                at_hand=at_hand,
                label=ActionLabel.PREPARE,
                request=SessionRequest.PREPARE,
                reply=SessionReply.OPTIONS,
            )
        return cls._asking(
            at_hand=at_hand,
            label=(
                ActionLabel.DRAFT
                if task_kind is TaskKind.WRITE
                else StartLabel.START_NOW
            ),
            request=SessionRequest.DO,
            reply=SessionReply.RESULT,
        )

    @classmethod
    def _asking(
        cls,
        *,
        at_hand: TaskAtHand,
        label: str,
        request: SessionRequest,
        reply: SessionReply,
    ) -> Self:
        """
        :param at_hand: A task.
        :param label: What the button reads.
        :param request: How the text begins.
        :param reply: How it ends.
        :return: The text, with the task's title, first step and page between the two.
        """
        first_step = (
            "Is it still wanted?" if at_hand.is_question else at_hand.task.start.text
        )
        parts = (
            f"{request}: {FullSentence(words=at_hand.task.plain_title).text}",
            FullSentence(words=SentenceStart(words=first_step).text).text
            if first_step
            else None,
            at_hand.url,
            reply,
        )
        return cls(
            label=label,
            copied_text=" ".join(part for part in parts if part),
            repository=at_hand.repository,
        )


# %% choosing one

AnyOfferedAction = (
    WorkCommand | PageToOpen | PlanItemCommand | PlanningCommand | SessionPrompt
)
"""
Every way to take up a task to work on, the first that is offered being its action.
"""

AnyTaskAction = Annotated[
    QuestionToAnswer | ReviewChoices | AnyOfferedAction, Field(discriminator="kind")
]
"""
Every action a task can have.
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

    repository: Repository | None = None
    """
    The repository it belongs to, ``None`` when none is known.
    """

    is_question: bool = False
    """
    Whether the owner is asked if the work is still wanted, instead of doing it.
    """

    @property
    def url(self) -> str | None:
        """
        The page it starts on, ``None`` when the owner can open none.
        """
        return PageSection.shown_url(url=self.task.start.url)

    def action_where(self, *, are_answers_kept: bool) -> AnyTaskAction:
        """
        :param are_answers_kept: Whether anything keeps what the owner answers.
        :return: How it is taken up. A question whose answer nothing would keep is
            prepared by a session.
        """
        if self.is_question:
            return (
                QuestionToAnswer()
                if are_answers_kept
                else SessionPrompt.offered_for(at_hand=self)
            )
        return next(
            action
            for kind in ValidatedJSONModel.nested_models(annotation=AnyOfferedAction)
            if (action := kind.offered_for(at_hand=self)) is not None
        )
