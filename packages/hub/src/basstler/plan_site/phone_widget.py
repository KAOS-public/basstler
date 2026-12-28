"""
What a phone's home screen widget shows of the ranking of what to work on next, as the
small file the site publishes for it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Annotated

from pydantic import Field

from basstler.json_model import ValidatedJSONModel
from basstler.plan_site.hub import SiteAddress
from basstler.plan_site.recommendations import (
    HubTab,
    Recommendations,
    RecommendedTask,
)
from basstler.recommender.work_task import OwnerStep

# %% the file


class WidgetLink(ValidatedJSONModel):
    """
    A page the widget opens.
    """

    url: str
    """
    The page's address, always on the plan site.
    """


class WidgetAction(WidgetLink):
    """
    A button of the widget.
    """

    label: str
    """
    The button's text.
    """


class WidgetTask(ValidatedJSONModel):
    """
    One task of the day, in texts short enough for a phone.
    """

    title: str
    """
    The task's title.
    """

    place: str
    """
    The name of the task's repository, without its owner.
    """

    owner_step: Annotated[OwnerStep, Field(alias="time")]
    """
    What the owner has to do.
    """

    actions: tuple[WidgetAction, ...]
    """
    What takes the task up.
    """


class WidgetInsight(ValidatedJSONModel):
    """
    One fact about the work as a whole, never about a person.
    """

    headline: Annotated[str, Field(alias="big")]
    """
    The number the fact is about, shown large.
    """

    text: str
    """
    What :attr:`headline` counts.
    """

    tip: str
    """
    The title of the task to start with.
    """

    actions: tuple[WidgetAction, ...]
    """
    What takes the task of :attr:`tip` up.
    """


class PhoneWidget(ValidatedJSONModel):
    """
    The published file, each key spelled as the widget reads it.
    """

    built_at: Annotated[datetime, Field(alias="at")]
    """
    When the site build ranked the work.
    """

    tasks: tuple[WidgetTask, ...]
    """
    The day's first tasks, in the day's order.
    """

    waiting_work_count: Annotated[int, Field(alias="waiting")]
    """
    How many pieces of work wait on someone else or are held by a blocker.
    """

    see_all: Annotated[WidgetAction, Field(alias="more")]
    """
    The button opening the whole ranking.
    """

    home: WidgetLink
    """
    What a tap beside every button opens.
    """

    insight: Annotated[
        WidgetInsight | None, Field(exclude_if=lambda value: value is None)
    ] = None
    """
    The fact shown beside the tasks, ``None`` when there is none to tell.
    """


# %% composing it


@dataclass(frozen=True, kw_only=True)
class TextLimit:
    """
    The room a text has.
    """

    maximum_length: int
    """
    The most characters shown, the ellipsis included.
    """

    def shorten(self, *, text: str) -> str:
        """
        :param text: A text of any length, which may hold line breaks and half a
            surrogate pair.
        :return: The text on one line without such a half; one that is too long is cut
            at a word's end, or inside its first word if that alone is too long.
        """
        whole = " ".join(text.encode(errors="ignore").decode().split())
        if len(whole) <= self.maximum_length:
            return whole
        words, _, _ = whole[: self.maximum_length].rpartition(" ")
        return f"{words or whole[: self.maximum_length - 1]}…"


@dataclass(frozen=True, kw_only=True)
class PhoneWidgetComposer:
    """
    Picks what the widget shows out of the published ranking.
    """

    address: SiteAddress
    """
    The address of the site publishing the ranking.
    """

    maximum_task_count: int = 5
    """
    The most tasks shown.
    """

    title_limit: TextLimit = TextLimit(maximum_length=50)
    """
    The room a task's title has.
    """

    place_limit: TextLimit = TextLimit(maximum_length=14)
    """
    The room a repository's name has.
    """

    label_without_action: str = "Open"
    """
    The label of a task's button when the task has no command.
    """

    def compose(self, *, recommendations: Recommendations) -> PhoneWidget:
        """
        :param recommendations: The ranking as the site publishes it.
        :return: What the widget shows of it.
        """
        return PhoneWidget(
            built_at=recommendations.built_at,
            tasks=tuple(
                WidgetTask(
                    title=self.title_limit.shorten(text=task.title),
                    place=self.place_limit.shorten(text=task.repository.name),
                    owner_step=task.owner_step,
                    actions=self.actions_of(task=task),
                )
                for task in recommendations.diverse_day.tasks[: self.maximum_task_count]
            ),
            waiting_work_count=len(recommendations.waiting),
            see_all=WidgetAction(label="See all", url=self.ranking_url),
            home=WidgetLink(url=self.ranking_url),
            insight=self.merge_insight(recommendations=recommendations),
        )

    @property
    def ranking_url(self) -> str:
        """
        The address the hub shows the whole ranking at.
        """
        return self.address.hub_tab_url(tab=HubTab.RECOMMENDED)

    def merge_insight(
        self, *, recommendations: Recommendations
    ) -> WidgetInsight | None:
        """
        :param recommendations: The ranking as the site publishes it.
        :return: How many tasks only need merging, ``None`` when none does.
        """
        ready = [
            task for task in recommendations.tasks if task.owner_step is OwnerStep.MERGE
        ]
        if not ready:
            return None
        return WidgetInsight(
            headline=str(len(ready)),
            text="ready to merge",
            tip=self.title_limit.shorten(text=ready[0].title),
            actions=self.actions_of(task=ready[0]),
        )

    def actions_of(self, *, task: RecommendedTask) -> tuple[WidgetAction, ...]:
        """
        :param task: A published task.
        :return: The button taking it up on the site.
        """
        return (
            WidgetAction(
                label=task.action_label or self.label_without_action,
                url=self.site_url_of(task=task),
            ),
        )

    def site_url_of(self, *, task: RecommendedTask) -> str:
        """
        :param task: A published task.
        :return: Its own page if the site serves it, else the copy page holding its
            command, else the whole ranking.
        """
        if self.address.serves(page_url=task.page_url):
            return task.page_url
        if task.command is not None:
            return self.address.copy_page_url(command=task.command)
        return self.ranking_url
