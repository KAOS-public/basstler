"""
The experimental ``basstler recommender`` commands between the engine's private files and
the documents of the owner's page, which only ever read and write files.
"""

from __future__ import annotations

from collections import Counter
from datetime import UTC, date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from cyclopts import App

from basstler.plan_site.daily_page.comparisons_section import ComparisonsSection
from basstler.plan_site.daily_page.facts import PageFacts, PageSection
from basstler.plan_site.daily_page.knowledge_sections import (
    NeedCountsSection,
    SettingsSection,
    WeeklyFindingsSection,
)
from basstler.plan_site.daily_page.list_sections import (
    RecommendationsSection,
    TodaySection,
)
from basstler.plan_site.daily_page.questions_section import QuestionsSection
from basstler.plan_site.daily_page.weeks_section import WeeksSection
from basstler.plan_site.private_day.answer_collection import AnswerCollection
from basstler.recommender.comparison_sets import DrawnComparison
from basstler.recommender.page_document import PageCollection
from basstler.recommender.page_documents import (
    QuestionDocument,
    RecommendationDocument,
)
from basstler.recommender.page_edition import DocumentChange, PageEdition
from basstler.recommender.page_export import PageExport
from basstler.recommender.shown_days import ShownDay, ShownDays
from basstler.standard_streams import StandardStreamHandler

PAGE_SECTIONS: tuple[type[PageSection], ...] = (
    SettingsSection,
    WeeklyFindingsSection,
    NeedCountsSection,
    ComparisonsSection,
    WeeksSection,
    QuestionsSection,
    RecommendationsSection,
    TodaySection,
)
"""
What a morning makes for the page, in the order to copy it.
"""

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its commands print through.
"""

daily_page_app = App(name="daily-page")
"""
The commands, which the ``recommender`` group mounts beside its own.
"""


@daily_page_app.command(name="collect-answers")
def collect_answers(
    *,
    private_folder: Path,
    policy: Path,
    exported: Path,
    pair_key: Path | None = None,
    time_zone: str = "UTC",
    day: date | None = None,
) -> None:
    """
    Bring the page's answers into the private folder, and print what became of each.

    A second run over the same export changes nothing. An answer that cannot be used is
    named with the reason, and what it said earlier stays.

    :param private_folder: The folder with the owner's private inputs.
    :param policy: The priority policy file.
    :param exported: A folder of the page's documents, ``<collection>/<id>.json``.
    :param pair_key: The key written when the comparisons were drawn; without it none
        is used.
    :param time_zone: Where the owner's days begin, such as ``Europe/Berlin``.
    :param day: The day of the run, by default today in that time zone.
    :raises PrivateFolderMissing: If there is no private folder.
    :raises PageExportMissing: If there is no exported folder.
    :raises PageExportUnreadable: If a document was not copied to its end.
    :raises PageExportIncomplete: If the export is not known to hold every document.
    :raises pydantic.ValidationError: If another file read is broken.
    """
    zone = ZoneInfo(time_zone)
    AnswerCollection(
        private_folder=private_folder,
        policy=policy,
        export=PageExport.read_whole_page_from(folder=exported),
        time_zone=zone,
        day=day or datetime.now(tz=zone).date(),
        pair_key=pair_key,
    ).run()


@daily_page_app.command(name="daily-page")
def write_daily_page(
    *,
    daily_list: Path,
    recommendations: Path,
    private_folder: Path,
    policy: Path,
    output: Path,
    exported: Path | None = None,
    comparisons: Path | None = None,
    time_zone: str = "UTC",
    made_at: datetime | None = None,
) -> None:
    """
    Write the documents of the owner's page, ``<collection>/<id>.json``, with a manifest
    naming each and what copying it changes.

    Only what the page shows is written, never an answer. What it shows is also noted in
    the private folder, so that what was passed over again and again can rest.

    :param daily_list: The day's list, as ``daily-list`` wrote it.
    :param recommendations: The ranking the list was made from.
    :param private_folder: The folder with the owner's private inputs.
    :param policy: The priority policy file.
    :param output: The folder to write, whose earlier documents are replaced.
    :param exported: A folder of the page's documents as they are; without it every
        document is new and nothing of an earlier morning is known.
    :param comparisons: The drawn comparisons as the page shows them, of which the next
        set is written ahead; only over an export, which says those already asked.
    :param time_zone: Where the owner's days begin, such as ``Europe/Berlin``.
    :param made_at: The moment of the run, by default now.
    :raises PrivateFolderMissing: If there is no private folder.
    :raises PageExportMissing: If there is no exported folder.
    :raises PageExportUnreadable: If a document was not copied to its end.
    :raises PageExportIncomplete: If the export is not known to hold every document.
    :raises EditionOverExport: If both folders are the same.
    :raises pydantic.ValidationError: If a file read is broken.
    """
    facts = PageFacts.from_files(
        daily_list=daily_list,
        recommendations=recommendations,
        private_folder=private_folder,
        policy=policy,
        made_at=made_at or datetime.now(tz=UTC),
        time_zone=ZoneInfo(time_zone),
        export=(
            None
            if exported is None
            else PageExport.read_whole_page_from(folder=exported)
        ),
        drawn_comparisons=(
            ()
            if comparisons is None
            else DrawnComparison.every_one_in(file=comparisons)
        ),
    )
    sections = [section(facts=facts) for section in PAGE_SECTIONS]
    contents = {
        path: content
        for section in sections
        for path, content in section.contents().items()
    }
    manifest = PageEdition(
        made_at=facts.made_at,
        contents=contents,
        deleted=frozenset(
            path
            for section in sections
            for path in facts.exported_in(collection=section.collection)
            if path not in contents
        ),
        export=facts.export,
    ).write_to(folder=output)
    questions = QuestionsSection(facts=facts)
    ShownDays.read_from(folder=private_folder).with_documents(
        entries={
            **facts.documents_in(
                collection=PageCollection.RECOMMENDATIONS, kind=RecommendationDocument
            ),
            **dict(RecommendationsSection(facts=facts).made_documents()),
        },
        questions={
            **facts.documents_in(
                collection=PageCollection.QUESTIONS, kind=QuestionDocument
            ),
            **dict(questions.made_documents()),
        },
        day=facts.day,
    ).with_day(
        shown=ShownDay(
            day=facts.day,
            works=tuple(entry.work for entry in facts.daily_list.entries),
            tasks=facts.daily_list.tasks,
            questions=questions.asked_names,
        )
    ).write_to(folder=private_folder)
    counts = Counter(document.change for document in manifest.documents)
    logger.info(
        ", ".join(f"{counts[change]} {change}" for change in DocumentChange)
        + f", in {output.as_posix()}"
    )
    for finding in facts.daily_list.findings:
        logger.info(f"finding: {finding.message}")
