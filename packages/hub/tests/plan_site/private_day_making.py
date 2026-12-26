"""
An invented person's own day, made from the daily-list dataset.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

from basstler.plan_site.daily_page.facts import PageFacts
from basstler.plan_site.private_day.private_day import PrivateDay, PrivateDayMaker
from basstler.plan_site.private_ranking_command import (
    PrivateRankingSettings,
    write_daily_list,
)
from basstler.recommender.outside_work import (
    OutsideWork,
    OutsideWorks,
    OutsideWorkState,
)
from basstler.recommender.short_texts import ShortTexts
from basstler.recommender.work_reference import WorkReferenceText
from basstler.recommender.work_task import TaskKind

from basstler_testing.constants.paths import DailyListDataset, PriorityPolicyFile

MONDAY = date(2030, 1, 21)
"""
The day of the list.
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
