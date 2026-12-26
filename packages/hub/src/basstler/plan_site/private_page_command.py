"""
The experimental ``basstler recommender`` command writing the owner's own day as one
file, to be looked at on any device.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from cyclopts import App

from basstler.class_property import classproperty
from basstler.plan_site.__main__ import SiteFile
from basstler.plan_site.daily_page.facts import PageFacts
from basstler.plan_site.exceptions import PrivatePageInSite
from basstler.plan_site.hub_page import HubPageVocabulary
from basstler.plan_site.locations import SiteTemplate
from basstler.plan_site.private_day.private_day import PrivateDayMaker
from basstler.plan_site.private_day.private_day_panel import PrivateDayPanel
from basstler.plan_site.private_ranking_command import PrivateRankingSettings
from basstler.plan_site.recommendations import Recommendations
from basstler.recommender.short_texts import ShortTexts
from basstler.render_common import TemplatePage
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""

# %% the page


@dataclass(kw_only=True)
class PrivatePage(TemplatePage):
    """
    The owner's own day as one page that reads nothing else.
    """

    private_day_panel: PrivateDayPanel
    """
    The day.
    """

    recommendations: Recommendations
    """
    The ranking the day was made from, for when the plans were read and how much waits
    for a review.
    """

    vocabulary: HubPageVocabulary = field(default_factory=HubPageVocabulary, init=False)
    """
    The names the page shares with the hub.
    """

    @classproperty
    def template(cls) -> str:
        return SiteTemplate.PRIVATE_PAGE.name

    def render(self) -> str:
        """
        :return: The rendered HTML page.
        """
        return self.render_template(
            vocabulary=self.vocabulary,
            recommendations=self.recommendations,
            stylesheet_template=SiteTemplate.STYLESHEET.name,
            copy_command_script_template=SiteTemplate.COPY_COMMAND_SCRIPT.name,
            **self.private_day_panel.template_context,
        )

    def write_to(self, *, file: Path) -> None:
        """
        :param file: The file to write, replaced if it is there.
        :raises PrivatePageInSite: If a site was built into a folder around it.
        """
        for folder in file.absolute().parents:
            if any(
                (folder / marker).exists()
                for marker in (SiteFile.NO_JEKYLL, SiteFile.DIGEST)
            ):
                raise PrivatePageInSite(file=file, site_folder=folder)
        file.parent.mkdir(parents=True, exist_ok=True)
        TextFile(path=file).write(text=self.render())


# %% the command

private_page_app = App(name="private-page")
"""
The command, which the ``recommender`` group mounts beside its own.
"""


@private_page_app.command(name="hub-page")
def write_private_page(
    *,
    daily_list: Path,
    recommendations: Path,
    private_folder: Path,
    policy: Path,
    output: Path,
    time_zone: str = "UTC",
    made_at: datetime | None = None,
) -> None:
    """
    Write your own day as one file that opens on any device.

    The file holds private data. It is refused inside a site's folder; keep it out of
    every public place.

    :param daily_list: The day's list, as ``daily-list`` wrote it.
    :param recommendations: The ranking the list was made from.
    :param private_folder: The folder with the owner's private inputs.
    :param policy: The priority policy file.
    :param output: The file to write.
    :param time_zone: Where the owner's days begin, such as ``Europe/Berlin``.
    :param made_at: The moment of the run, by default now.
    :raises PrivateFolderMissing: If there is no private folder.
    :raises PrivatePageInSite: If the file would be inside a built site.
    :raises ShortTextOverLimit: If a written text is too long for the page.
    :raises ListedWorkUnknown: If the list was made from other files.
    :raises pydantic.ValidationError: If a file read is broken.
    """
    facts = PageFacts.from_files(
        daily_list=daily_list,
        recommendations=recommendations,
        private_folder=private_folder,
        policy=policy,
        made_at=made_at or datetime.now(tz=UTC),
        time_zone=ZoneInfo(time_zone),
    )
    settings = PrivateRankingSettings(
        private_folder=private_folder, policy=policy, day=facts.day
    )
    day = PrivateDayMaker(
        facts=facts,
        benefit_order=settings.order_catalogue().benefit_order,
        short_texts=ShortTexts.read_from(folder=private_folder),
    ).private_day
    PrivatePage(
        private_day_panel=PrivateDayPanel(private_day=day),
        recommendations=Recommendations.read_from(file=recommendations),
    ).write_to(file=output)
    logger.info(
        f"{len(day.today)} today and {day.other_task_count} more, "
        f"in {output.as_posix()}"
    )
