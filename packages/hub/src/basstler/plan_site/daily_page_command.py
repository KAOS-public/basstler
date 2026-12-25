"""
The experimental ``basstler recommender`` commands between the engine's private files and
the documents of the owner's page, which only ever read and write files.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo

from cyclopts import App

from basstler.recommender.answer_collection import (
    AnswerContext,
    AskedPair,
    CollectedAnswers,
)
from basstler.recommender.assessed_task import OwnerKnowledge
from basstler.recommender.page_export import PageExport
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.private_files import AnsweredFiles
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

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
    :param day: The day of the run, by default today.
    :raises PrivateFolderMissing: If there is no private folder.
    :raises PageExportMissing: If there is no exported folder.
    :raises pydantic.ValidationError: If a file read is broken.
    """
    knowledge = OwnerKnowledge.read_from(folder=private_folder)
    files = AnsweredFiles.read_from(folder=private_folder)
    export = PageExport.read_from(folder=exported)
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
        ),
        files=files,
        day=day or date.today(),
    )
    written = collected.files.write_changed(folder=private_folder, earlier=files)
    for line in collected.report_lines():
        logger.info(line)
    for name in export.unknown_names:
        logger.info(f"not used: {name} - the page has no collection of that name")
    logger.info(f"written: {', '.join(written) or 'nothing changed'}")
