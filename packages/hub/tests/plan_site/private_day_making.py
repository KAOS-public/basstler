"""
An invented person's own day, made from the daily-list dataset.
"""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from itertools import count
from pathlib import Path

from basstler.plan_site.daily_page.facts import PageFacts
from basstler.plan_site.private_day.answer_collection import AnswerCollection
from basstler.plan_site.private_day.answer_desk import AnswerDesk, PostedAnswer
from basstler.plan_site.private_day.day_chooser import (
    RefreshedDay,
    RefreshedDayChooser,
)
from basstler.plan_site.private_day.kept_day import DayFiles, KeptDay
from basstler.plan_site.private_day.private_day import PrivateDay, PrivateDayMaker
from basstler.plan_site.private_day.private_place import PrivateDayFolder
from basstler.plan_site.private_day.private_task import PrivateTask
from basstler.plan_site.private_ranking_command import (
    DailyListMaker,
    PrivateRankingSettings,
    write_daily_list,
)
from basstler.recommender.outside_work import (
    OutsideWork,
    OutsideWorks,
    OutsideWorkState,
)
from basstler.recommender.owner_settings import EntriesADay, OwnerSettings
from basstler.recommender.short_texts import ShortTexts
from basstler.recommender.work_reference import WorkReferenceText
from basstler.recommender.work_task import TaskKind

from basstler_testing.constants.paths import DailyListDataset, PriorityPolicyFile

MONDAY = date(2030, 1, 21)
"""
The day of the list.
"""

REFRESHED_AT = datetime(MONDAY.year, MONDAY.month, MONDAY.day, 6, tzinfo=UTC)
"""
When the day's Refresh ran.
"""


@dataclass(frozen=True, kw_only=True)
class PrivateMorning:
    """
    The files one morning leaves, the day's list among them.
    """

    private_folder: Path
    """
    The person's private folder.
    """

    daily_list: Path
    """
    Their list of the day.
    """

    @classmethod
    def in_folder(cls, *, folder: Path) -> PrivateMorning:
        """
        :param folder: An empty folder.
        :return: The dataset's morning, its files copied there.
        """
        private_folder = folder / "private"
        for inputs in (
            DailyListDataset.PRIVATE_FOLDER,
            DailyListDataset.MORNING_INPUTS,
        ):
            shutil.copytree(inputs.value, private_folder, dirs_exist_ok=True)
        morning = cls(private_folder=private_folder, daily_list=folder / "list.json")
        write_daily_list(
            morning.settings,
            recommendations=morning.recommendations,
            output=morning.daily_list,
        )
        return morning

    def add_idea_without_a_page(self) -> OutsideWork:
        """
        :return: Work nobody judged and no page shows, now among the person's files.
        """
        idea = OutsideWork(
            work=WorkReferenceText().read(
                value="example/kitchen:menu/new-soup", read=None
            ),
            title="A new soup",
            focus_area_name="household",
            task_kind=TaskKind.BUILD,
            state=OutsideWorkState.IDEA,
        )
        OutsideWorks(items=(idea,)).write_to(folder=self.private_folder)
        return idea

    @property
    def recommendations(self) -> Path:
        """
        The ranking the list is made from.
        """
        return DailyListDataset.RECOMMENDATIONS.value

    @property
    def settings(self) -> PrivateRankingSettings:
        """
        What orders the work.
        """
        return PrivateRankingSettings(
            private_folder=self.private_folder,
            policy=PriorityPolicyFile.MORNING.value,
            day=MONDAY,
        )

    @property
    def facts(self) -> PageFacts:
        """
        What the files say.
        """
        return PageFacts.from_files(
            daily_list=self.daily_list,
            recommendations=self.recommendations,
            private_folder=self.private_folder,
            policy=self.settings.policy,
            made_at=datetime(MONDAY.year, MONDAY.month, MONDAY.day, 5, tzinfo=UTC),
            time_zone=UTC,
        )

    @property
    def short_texts(self) -> ShortTexts:
        """
        What was written in few words.
        """
        return ShortTexts.read_from(folder=self.private_folder)

    @property
    def day(self) -> PrivateDay:
        """
        The person's day.
        """
        return PrivateDayMaker(
            facts=self.facts,
            benefit_order=self.settings.order_catalogue().benefit_order,
            short_texts=self.short_texts,
        ).private_day

    @property
    def day_with_answers(self) -> PrivateDay:
        """
        The person's day where something keeps their answers.
        """
        return PrivateDayMaker(
            facts=self.facts,
            benefit_order=self.settings.order_catalogue().benefit_order,
            short_texts=self.short_texts,
            are_answers_kept=True,
        ).private_day


@dataclass(frozen=True, kw_only=True)
class RefreshedMorning:
    """
    An invented person's folder after a Refresh, and the presses since, a minute apart.
    """

    morning: PrivateMorning
    """
    The files the Refresh used.
    """

    minutes: Iterator[int] = field(default_factory=lambda: count(1))
    """
    The minutes after the Refresh at which something is pressed.
    """

    @classmethod
    def in_folder(cls, *, folder: Path) -> RefreshedMorning:
        """
        :param folder: An empty folder.
        :return: The dataset's morning refreshed there, its list of at most two tasks,
            fewer than are useful.
        """
        refreshed = cls(morning=PrivateMorning.in_folder(folder=folder))
        settings = OwnerSettings.read_from(folder=refreshed.morning.private_folder)
        others = (
            setting
            for setting in settings.settings
            if not isinstance(setting, EntriesADay)
        )
        replace(settings, settings=(*others, EntriesADay(value=2))).write_to(
            folder=refreshed.morning.private_folder
        )
        refreshed.refresh()
        return refreshed

    @property
    def place(self) -> PrivateDayFolder:
        """
        The folder.
        """
        return PrivateDayFolder(private_folder=self.morning.private_folder)

    @property
    def day(self) -> PrivateDay:
        """
        The day the page shows.
        """
        return self.place.read_day()

    @property
    def day_without_answers_given(self) -> PrivateDay:
        """
        The same, without the answers that can still be taken back.
        """
        return replace(self.day, answered_earlier=())

    @property
    def names(self) -> list[str]:
        """
        The work of the day, in its order.
        """
        return [task.written_name for task in self.day.today]

    @property
    def desk(self) -> AnswerDesk:
        """
        What takes the answers.
        """
        return AnswerDesk(
            place=self.place,
            clock=lambda: REFRESHED_AT + timedelta(minutes=next(self.minutes)),
        )

    @property
    def collection(self) -> AnswerCollection:
        """
        What a Refresh brings the answers into the files with.
        """
        return AnswerCollection(
            private_folder=self.morning.private_folder,
            policy=self.morning.settings.policy,
            export=self.place.read_documents(),
            time_zone=UTC,
            day=MONDAY,
        )

    def refresh(self) -> None:
        """
        Choose the day's list from everything and keep what it was made from.
        """
        self.place.documents_folder.mkdir(parents=True, exist_ok=True)
        DailyListMaker(
            settings=self.morning.settings, recommendations=self.morning.recommendations
        ).daily_list.write_to(file=self.place.list_file)
        files = DayFiles(
            daily_list=self.place.list_file,
            recommendations=self.morning.recommendations,
            private_folder=self.morning.private_folder,
            policy=self.morning.settings.policy,
            made_at=REFRESHED_AT,
            export=self.place.read_documents(),
        )
        RefreshedDay.keep(files=files, place=self.place)
        KeptDay(files=files).keep_in(place=self.place)

    def store(self, *, task: PrivateTask, label: str, undone: bool = False) -> None:
        """
        :param task: A task.
        :param label: What the pressed button reads.
        :param undone: Whether Undo is pressed instead.
        """
        [answer] = [answer for answer in task.answers if answer.label == label]
        posted = PostedAnswer(
            answer=answer.identifier, undone=undone, sentence="It works."
        )
        assert self.desk.take(posted=posted) is not None

    def choose(self) -> None:
        """
        Choose the day again.
        """
        assert RefreshedDayChooser(place=self.place).choose()

    def press(self, *, task: PrivateTask, label: str, undone: bool = False) -> None:
        """
        :meth:`store`, then :meth:`choose`.
        """
        self.store(task=task, label=label, undone=undone)
        self.choose()
