"""
Bringing the answers given on a page into the owner's private files.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, tzinfo
from pathlib import Path

from basstler.recommender.answer_collection import (
    AnswerContext,
    AskedPair,
    CollectedAnswers,
)
from basstler.recommender.assessed_task import OwnerKnowledge
from basstler.recommender.page_export import PageExport
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.private_files import AnsweredFiles
from basstler.recommender.work_renames import WorkRenames
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what a collection prints through.
"""


@dataclass(frozen=True, kw_only=True)
class AnswerCollection:
    """
    One run over a page's documents.
    """

    private_folder: Path
    """
    The folder with the owner's private inputs.
    """

    policy: Path
    """
    The priority policy file.
    """

    export: PageExport
    """
    The page's documents.
    """

    time_zone: tzinfo | None
    """
    Where the owner's days begin; ``None`` for the computer's own time zone.
    """

    day: date
    """
    The day of the run.
    """

    pair_key: Path | None = None
    """
    The key written when the comparisons were drawn; without it none is used.
    """

    def run(self) -> None:
        """
        Bring the answers in, and print what became of each. A second run changes
        nothing.

        :raises PrivateFolderMissing: If there is no private folder.
        :raises pydantic.ValidationError: If a file read is broken.
        """
        files = AnsweredFiles.read_from(folder=self.private_folder)
        collected = self.answers_into(files=files)
        written = collected.files.write_changed(
            folder=self.private_folder, earlier=files
        )
        for line in collected.report_lines():
            logger.info(line)
        for name in self.export.unknown_names:
            logger.info(f"not used: {name} - the page has no collection of that name")
        logger.info(f"written: {', '.join(written) or 'nothing changed'}")

    def answers_into(self, *, files: AnsweredFiles) -> CollectedAnswers:
        """
        :param files: The files as they are.
        :raises PrivateFolderMissing: If there is no private folder.
        :raises pydantic.ValidationError: If a file read is broken.
        :return: The answers brought into them, with nothing written yet.
        """
        return CollectedAnswers.collected(
            context=self._context, files=files, day=self.day
        )

    @property
    def _context(self) -> AnswerContext:
        """
        What is needed to understand the answers.
        """
        knowledge = OwnerKnowledge.read_from(folder=self.private_folder)
        return AnswerContext(
            export=self.export,
            policy=PriorityPolicy.from_yaml(text=TextFile(path=self.policy).read()),
            settings=knowledge.settings,
            judgements_by_work_name=knowledge.benefits_by_work_name,
            asked_pairs=(
                ()
                if self.pair_key is None
                else AskedPair.every_pair_in(file=self.pair_key)
            ),
            time_zone=self.time_zone,
            shown=knowledge.shown,
            renames=WorkRenames.seen_in(observations=knowledge.observations),
            work_by_entry_id=knowledge.work_by_entry_id,
            points_of_extra_work={
                extra.reference: {extra.focus_area_name: extra.effort_points}
                for extra in knowledge.extra_work.works
            },
        )
