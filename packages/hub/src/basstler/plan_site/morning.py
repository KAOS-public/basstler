"""
The run that makes the owner's own day: each step is what a command of its own does.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import StrEnum
from functools import cached_property
from pathlib import Path
from typing import Self

from basstler.github.client import GitHubFullClient
from basstler.github.remembering_client import RememberingGitHubClient
from basstler.plan_site.__main__ import HubSite, SiteFile
from basstler.plan_site.build_progress import BuildStep, ProgressLines, ProgressTeller
from basstler.plan_site.hub import SiteAddress
from basstler.plan_site.local_build import build_local_site, pull_requests_as_viewer
from basstler.plan_site.local_repositories import RepositorySelection
from basstler.plan_site.morning_settings import MorningSettings
from basstler.plan_site.private_day.answer_collection import AnswerCollection
from basstler.plan_site.private_day.day_chooser import (
    RefreshedDay,
    RefreshedDayChooser,
)
from basstler.plan_site.private_day.kept_day import DayFiles, KeptDay
from basstler.plan_site.private_day.owner_policy import OwnerPolicy
from basstler.plan_site.private_day.private_place import PrivateDayFolder
from basstler.plan_site.private_ranking_command import (
    PrivateRankingSettings,
    write_daily_list,
)
from basstler.plan_site.published_task import PublishedTask
from basstler.plan_site.recommendations import Recommendations
from basstler.plan_site.state_gathering_command import gather_state
from basstler.recommender.assessed_task import OwnerKnowledge
from basstler.recommender.claude_program import ClaudeProgram
from basstler.recommender.new_work_judging import NewWorkJudging, WorkTexts
from basstler.recommender.observations import Observations
from basstler.recommender.page_export import PageExport
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which names each step as it starts.
"""

# %% one step


class MorningStep(StrEnum):
    """
    The steps of the run that makes the owner's day, in order.
    """

    COLLECT_ANSWERS = "Collecting your answers"
    LOOK_AT_STATE = "Looking at the state of the work"
    RANK_WORK = BuildStep.RANK_WORK.value
    JUDGE_NEW_WORK = "Judging new work"
    CHOOSE_LIST = "Choosing the day's list"
    MAKE_PAGE = "Making the page"

    @classmethod
    def last_begun_in(cls, *, output: str) -> Self | BuildStep | None:
        """
        :param output: What a run printed, its :class:`ProgressLines` included.
        :return: The step it was at when it ended, one of building the site included,
            ``None`` when it was at none.
        """
        progress = ProgressLines().last_progress_in(output=output)
        running = None if progress is None else progress.running_step
        if running is None:
            return None
        return next(
            step for step in (*cls, *BuildStep) if step.value == running.description
        )


# %% the run


@dataclass(frozen=True, kw_only=True)
class Morning:
    """
    One run over the owner's private folder and the repositories they work in.
    """

    place: PrivateDayFolder
    """
    The owner's private folder.
    """

    selection: RepositorySelection
    """
    The repositories, with the registry.
    """

    address: SiteAddress
    """
    The address the site is served from.
    """

    site_directory: Path
    """
    Where to build the site.
    """

    made_at: datetime
    """
    The moment of the run.
    """

    state_stays_fresh_for: timedelta = timedelta(days=1)
    """
    How old the last look at everything may be before the run looks at everything again.
    """

    progress: ProgressTeller = field(
        default_factory=lambda: ProgressTeller(readers=(ProgressLines(),))
    )
    """
    What tells how far the run is, by default the process that started this one.
    """

    github: GitHubFullClient = field(
        default_factory=RememberingGitHubClient.for_many_reads
    )
    """
    What reads GitHub, which every step shares so that none asks what another did.
    """

    def run(self) -> DayFiles:
        """
        Take each :class:`MorningStep` in order.

        An error ends the run at the step :attr:`progress` told last.

        :return: What the day kept was made from, another run's where a newer one kept
            it meanwhile.
        """
        with self.progress:
            self.progress.begin(step=MorningStep.COLLECT_ANSWERS)
            self._collect_answers()
            self.progress.begin(step=MorningStep.LOOK_AT_STATE)
            self._look_at_state()
            site = self._build_site()
            self.progress.begin(step=MorningStep.JUDGE_NEW_WORK)
            self._judge_new_work(site=site)
            self.progress.begin(step=MorningStep.CHOOSE_LIST)
            with self.place.changing():
                self._choose_list()
                self.progress.begin(step=MorningStep.MAKE_PAGE)
                files = self._keep_day()
            self._show_day(site=site)
            self.progress.end()
        return files

    @cached_property
    def settings(self) -> MorningSettings:
        """
        What the owner wants of the run.
        """
        return MorningSettings.read_from(folder=self.place.private_folder)

    @cached_property
    def collected_documents(self) -> PageExport:
        """
        The questions and answers so far, read once: what comes later is brought in
        after the day is made.
        """
        return self.place.read_documents()

    @cached_property
    def policy_file(self) -> Path:
        """
        The priority policy, read once for every step.
        """
        return OwnerPolicy(
            private_folder=self.place.private_folder, selection=self.selection
        ).written_file()

    @property
    def recommendations(self) -> Path:
        """
        The ranking the run makes.
        """
        return self.site_directory / SiteFile.RECOMMENDATIONS

    @property
    def day(self) -> date:
        """
        The owner's day the run falls on.
        """
        return self.made_at.astimezone(self.settings.time_zone).date()

    def _collect_answers(self) -> None:
        """
        Bring in what the owner answered on the hub page since the last run.
        """
        export = self.collected_documents
        AnswerCollection(
            private_folder=self.place.private_folder,
            policy=self.policy_file,
            export=export,
            time_zone=self.settings.time_zone,
            day=self.day,
        ).run()

    def _look_at_state(self) -> None:
        """
        Gather the state, that of the work of the lists alone while the last look at
        everything is fresh.
        """
        folder = self.place.private_folder
        last_look = Observations.read_from(folder=folder).made_at
        is_fresh = (
            last_look is not None
            and self.made_at - last_look <= self.state_stays_fresh_for
        )
        if is_fresh:
            logger.info(
                f"everything was seen at {last_look:%Y-%m-%d %H:%M}, so only the work of "
                "your lists is looked at again"
            )
        gather_state(
            private_folder=folder,
            registry=self.selection.registry,
            landing_repository=self.settings.landing_repositories,
            remote_root=self.selection.remote_root,
            skipped_plan_version=tuple(
                commit.object_hash for commit in self.settings.skipped_plan_versions
            ),
            only_listed_work=is_fresh,
            progress=self.progress,
            made_at=self.made_at,
            client=self.github,
        )

    def _build_site(self) -> HubSite:
        """
        :return: The site with its ranking, built.
        """
        return build_local_site(
            self.selection,
            self.address,
            pull_requests_as_viewer(is_ranked=True, client=self.github),
            self.site_directory,
            priority_policy=PriorityPolicy.from_yaml(
                text=TextFile(path=self.policy_file).read()
            ),
            built_at=self.made_at,
            progress=self.progress,
        )

    def _judge_new_work(self, *, site: HubSite) -> None:
        """
        Have a session judge the ready work nobody judged, and keep what it says in the
        private folder.

        :param site: The site as built, whose plans say what the work is.
        """
        folder = self.place.private_folder
        knowledge = OwnerKnowledge.read_from(folder=folder)
        ranking = Recommendations.read_from(file=self.recommendations)
        judging = NewWorkJudging(
            knowledge=knowledge,
            policy=knowledge.settings.applied_to(
                policy=PriorityPolicy.from_yaml(
                    text=TextFile(path=self.policy_file).read()
                )
            ),
            tasks=knowledge.own_tasks(
                ranked=PublishedTask.every_task_of(recommendations=ranking),
                waiting=ranking.waiting,
            ),
            texts=WorkTexts(plans=site.plan_by_reference, issues=knowledge.issues),
            day=self.day,
            claude=ClaudeProgram.on_search_path(),
        )
        judged = judging.judged()
        if judged == knowledge.session_judgements:
            return
        judged.write_to(folder=folder)
        logger.info(
            f"{len(judged.judgements)} judged by a session so far, no answer today "
            f"about {len(judged.not_judged)}"
        )

    @property
    def _is_outdated(self) -> bool:
        """
        Whether a newer run kept its day while this one was under way.
        """
        return RefreshedDay.of_place(place=self.place).is_newer_than(
            moment=self.made_at
        )

    def _choose_list(self) -> None:
        """
        Write the day's list into the private folder, unless the run is outdated.

        .. note:: The caller holds :meth:`PrivateDayFolder.changing`.
        """
        if self._is_outdated:
            return
        write_daily_list(
            PrivateRankingSettings(
                private_folder=self.place.private_folder,
                policy=self.policy_file,
                day=self.day,
            ),
            recommendations=self.recommendations,
            output=self.place.list_file,
        )

    def _keep_day(self) -> DayFiles:
        """
        Make the day and keep it in the private folder, unless the run is outdated.

        .. note:: The caller holds :meth:`PrivateDayFolder.changing`.

        :return: What the day kept was made from.
        """
        if self._is_outdated:
            return RefreshedDay.of_place(place=self.place).day_files
        files = DayFiles(
            daily_list=self.place.list_file,
            recommendations=self.recommendations,
            private_folder=self.place.private_folder,
            policy=self.policy_file,
            made_at=self.made_at,
            time_zone=self.settings.time_zone,
            export=self.collected_documents,
        )
        RefreshedDay.keep(files=files, place=self.place)
        KeptDay(files=files).keep_in(place=self.place)
        return files

    def _show_day(self, *, site: HubSite) -> None:
        """
        Show the day kept on the hub page, with what was answered meanwhile.

        :param site: The site as built.
        """
        if RefreshedDay.of_place(place=self.place).answers_since(place=self.place):
            RefreshedDayChooser(place=self.place).choose()
        site.show_private_day(
            output=self.site_directory, private_day=self.place.read_day()
        )
