"""
The experimental ``basstler recommender`` commands between the engine's private files and
the documents of the owner's page, which only ever read and write files.
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import UTC, date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from cyclopts import App

from basstler.plan_site.daily_list import DailyList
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
from basstler.plan_site.published_task import PublishedTask
from basstler.plan_site.recommendations import Recommendations
from basstler.recommender.comparison_sets import DrawnComparison
from basstler.recommender.answer_collection import (
    AnswerContext,
    AskedPair,
    CollectedAnswers,
)
from basstler.recommender.assessed_task import OwnerKnowledge
from basstler.recommender.page_document import PageCollection
from basstler.recommender.page_documents import (
    QuestionDocument,
    RecommendationDocument,
)
from basstler.recommender.page_edition import DocumentChange, PageEdition
from basstler.recommender.page_export import PageExport
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.private_files import AnsweredFiles
from basstler.recommender.shown_days import ShownDay, ShownDays
from basstler.recommender.work_findings import WorkFindings
from basstler.recommender.work_renames import WorkRenames
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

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
    knowledge = OwnerKnowledge.read_from(folder=private_folder)
    files = AnsweredFiles.read_from(folder=private_folder)
    export = PageExport.read_whole_page_from(folder=exported)
    collected = CollectedAnswers.collected(
        context=AnswerContext(
            export=export,
            policy=PriorityPolicy.from_yaml(text=TextFile(path=policy).read()),
            settings=knowledge.settings,
            judgements_by_work_name=knowledge.benefits_by_work_name,
            asked_pairs=(
                () if pair_key is None else AskedPair.every_pair_in(file=pair_key)
            ),
            time_zone=ZoneInfo(time_zone),
            shown=knowledge.shown,
            renames=WorkRenames.seen_in(observations=knowledge.observations),
            work_by_entry_id=knowledge.work_by_entry_id,
            points_of_extra_work={
                extra.reference: {extra.focus_area_name: extra.effort_points}
                for extra in knowledge.extra_work.works
            },
        ),
        files=files,
        day=day or datetime.now(tz=ZoneInfo(time_zone)).date(),
    )
    written = collected.files.write_changed(folder=private_folder, earlier=files)
    for line in collected.report_lines():
        logger.info(line)
    for name in export.unknown_names:
        logger.info(f"not used: {name} - the page has no collection of that name")
    logger.info(f"written: {', '.join(written) or 'nothing changed'}")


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
    ranking = Recommendations.read_from(file=recommendations)
    written_list = DailyList.from_json(
        data=json.loads(TextFile(path=daily_list).read())
    )
    knowledge = OwnerKnowledge.read_from(folder=private_folder)
    written_policy = PriorityPolicy.from_yaml(text=TextFile(path=policy).read())
    facts = PageFacts(
        daily_list=written_list,
        knowledge=knowledge,
        findings=WorkFindings.read_from(folder=private_folder),
        policy=written_policy,
        tasks=knowledge.assess(
            tasks=knowledge.own_tasks(
                ranked=PublishedTask.every_task_of(recommendations=ranking),
                waiting=ranking.waiting,
            ),
            policy=knowledge.settings.applied_to(policy=written_policy),
            day=written_list.day,
        ),
        ranked_at=ranking.built_at,
        made_at=made_at or datetime.now(tz=UTC),
        time_zone=ZoneInfo(time_zone),
        read_answers=AnsweredFiles.read_from(folder=private_folder).known_answers,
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
            works=tuple(entry.work for entry in written_list.entries),
            questions=questions.asked_names,
        )
    ).write_to(folder=private_folder)
    counts = Counter(document.change for document in manifest.documents)
    logger.info(
        ", ".join(f"{counts[change]} {change}" for change in DocumentChange)
        + f", in {output.as_posix()}"
    )
    for finding in written_list.findings:
        logger.info(f"finding: {finding.message}")
