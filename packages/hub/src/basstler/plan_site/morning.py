"""
The run that makes the owner's own day: each step is what a command of its own does.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import cached_property
from pathlib import Path
from types import TracebackType

from basstler.plan_site.__main__ import HubSite, SiteFile
from basstler.plan_site.exceptions import MorningStep, MorningStepFailed
from basstler.plan_site.hub import SiteAddress
from basstler.plan_site.local_build import build_local_site, pull_requests_as_viewer
from basstler.plan_site.local_repositories import RepositorySelection
from basstler.plan_site.morning_settings import MorningSettings
from basstler.plan_site.private_day.answer_collection import AnswerCollection
from basstler.plan_site.private_day.kept_day import DayFiles, KeptDay
from basstler.plan_site.private_day.owner_policy import OwnerPolicy
from basstler.plan_site.private_day.private_place import PrivateDayFolder
from basstler.plan_site.private_ranking_command import (
    PrivateRankingSettings,
    write_daily_list,
)
from basstler.plan_site.state_gathering_command import gather_state
from basstler.recommender.observations import Observations
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which names each step as it starts.
"""

# %% one step


@dataclass(frozen=True, kw_only=True)
class StepUnderWay:
    """
    The time a step runs, which an error ends by naming the step.
    """

    step: MorningStep
    """
    The step.
    """

    def __enter__(self) -> None:
        """
        Say that the step starts.
        """
        logger.info(f"{self.step}...")

    def __exit__(
        self,
        error_type: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """
        :raises MorningStepFailed: If the step raised an error.
        """
        if isinstance(error, Exception):
            raise MorningStepFailed(step=self.step, reason=error) from error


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
    How old the last look at the state may be before the run looks again.
    """

    def run(self) -> None:
        """
        Collect the answers, look at the state when it is old, rank, choose the day's
        list, and show the day on the site's hub page.

        :raises MorningStepFailed: If a step fails, and then no later one runs.
        """
        with StepUnderWay(step=MorningStep.COLLECT_ANSWERS):
            self._collect_answers()
        with StepUnderWay(step=MorningStep.LOOK_AT_STATE):
            self._look_at_state()
        with StepUnderWay(step=MorningStep.RANK_WORK):
            site = self._build_site()
        with StepUnderWay(step=MorningStep.CHOOSE_LIST):
            self._choose_list()
        with StepUnderWay(step=MorningStep.MAKE_PAGE):
            self._show_day(site=site)

    @cached_property
    def settings(self) -> MorningSettings:
        """
        What the owner wants of the run.
        """
        return MorningSettings.read_from(folder=self.place.private_folder)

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
        export = self.place.read_documents()
        AnswerCollection(
            private_folder=self.place.private_folder,
            policy=self.policy_file,
            export=export,
            time_zone=self.settings.time_zone,
            day=self.day,
        ).run()

    def _look_at_state(self) -> None:
        """
        Gather the state unless it is fresh.
        """
        folder = self.place.private_folder
        last_look = Observations.read_from(folder=folder).made_at
        if (
            last_look is not None
            and self.made_at - last_look <= self.state_stays_fresh_for
        ):
            logger.info(f"seen at {last_look:%Y-%m-%d %H:%M}, which is recent enough")
            return
        gather_state(
            private_folder=folder,
            registry=self.selection.registry,
            landing_repository=self.settings.landing_repositories,
            remote_root=self.selection.remote_root,
            skipped_plan_version=tuple(
                commit.object_hash for commit in self.settings.skipped_plan_versions
            ),
            made_at=self.made_at,
        )

    def _build_site(self) -> HubSite:
        """
        :return: The site with its ranking, built.
        """
        return build_local_site(
            self.selection,
            self.address,
            pull_requests_as_viewer(is_ranked=True),
            self.site_directory,
            priority_policy=PriorityPolicy.from_yaml(
                text=TextFile(path=self.policy_file).read()
            ),
            built_at=self.made_at,
        )

    def _choose_list(self) -> None:
        """
        Write the day's list into the private folder.
        """
        write_daily_list(
            PrivateRankingSettings(
                private_folder=self.place.private_folder,
                policy=self.policy_file,
                day=self.day,
            ),
            recommendations=self.recommendations,
            output=self.place.list_file,
        )

    def _show_day(self, *, site: HubSite) -> None:
        """
        Make the day, keep it in the private folder and show it on the hub page.

        :param site: The site as built.
        """
        kept = KeptDay.made_from(
            files=DayFiles(
                daily_list=self.place.list_file,
                recommendations=self.recommendations,
                private_folder=self.place.private_folder,
                policy=self.policy_file,
                made_at=self.made_at,
                time_zone=self.settings.time_zone,
                export=self.place.read_documents(),
            )
        )
        kept.keep_in(place=self.place)
        site.show_private_day(output=self.site_directory, private_day=kept.private_day)
