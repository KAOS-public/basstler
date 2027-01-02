"""
Choosing the owner's day again after they answered about a task, from what the last
Refresh left.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from abc import ABC, abstractmethod
from dataclasses import dataclass, replace
from datetime import date, datetime
from functools import cached_property
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import AwareDatetime

from basstler.directory_tree import DirectoryTree
from basstler.json_model import ValidatedJSONModel
from basstler.plan_site.daily_list import DailyList
from basstler.plan_site.locations import PrivateFolderLocation, RefreshedDayLocation
from basstler.plan_site.morning_settings import MorningSettings
from basstler.plan_site.private_day.answer_collection import AnswerCollection
from basstler.plan_site.private_day.kept_day import DayFiles, KeptDay
from basstler.plan_site.private_day.private_place import PrivateDayFolder
from basstler.plan_site.private_ranking_command import (
    DailyListMaker,
    PrivateRankingSettings,
)
from basstler.recommender.page_answers import QuestionKind
from basstler.recommender.page_document import PageCollection, PageDocumentPath
from basstler.recommender.page_documents import (
    FeedbackDocument,
    HasAnswerTimes,
    QuestionAnswerDocument,
    QuestionDocument,
)
from basstler.recommender.page_export import PageExport
from basstler.recommender.private_files import AnsweredFiles
from basstler.recommender.shown_days import ShownDays, ShownEntry, ShownQuestion
from basstler.text_file import TextFile

# %% the answers since


@dataclass(frozen=True, kw_only=True)
class TaskAnswer:
    """
    What the owner answered about one task.
    """

    path: PageDocumentPath
    """
    The document holding it.
    """

    document: HasAnswerTimes
    """
    The answer.
    """


# %% what a Refresh left


class RefreshMoment(ValidatedJSONModel):
    """
    When a Refresh ran.
    """

    made_at: AwareDatetime
    """
    The moment, before which every answer was collected.
    """


@dataclass(frozen=True, kw_only=True)
class RefreshedDay:
    """
    A folder of what a Refresh made its list from.
    """

    folder: Path
    """
    The folder.
    """

    @classmethod
    def of_place(cls, *, place: PrivateDayFolder) -> RefreshedDay:
        """
        :param place: The owner's private folder.
        :return: What the last Refresh left there.
        """
        return cls(folder=place.private_folder / PrivateFolderLocation.REFRESHED_DAY)

    @property
    def place(self) -> PrivateDayFolder:
        """
        The private folder as it was, with the answers that were collected.
        """
        return PrivateDayFolder(
            private_folder=self.folder / RefreshedDayLocation.PRIVATE_FOLDER
        )

    @property
    def recommendations(self) -> Path:
        """
        The ranking.
        """
        return self.folder / RefreshedDayLocation.RECOMMENDATIONS

    @property
    def policy(self) -> Path:
        """
        The priority policy.
        """
        return self.folder / RefreshedDayLocation.PRIORITY_POLICY

    @property
    def lists_folder(self) -> Path:
        """
        The lists chosen since.
        """
        return self.folder / RefreshedDayLocation.LISTS

    @property
    def moment(self) -> RefreshMoment | None:
        """
        When it ran, ``None`` before the first one.
        """
        return PrivateDayFolder.read_content(
            file=self.folder / RefreshedDayLocation.MOMENT, kind=RefreshMoment
        )

    def is_newer_than(self, *, moment: datetime) -> bool:
        """
        :param moment: When another run began.
        :return: Whether this one began later.
        """
        return self.moment is not None and self.moment.made_at > moment

    @property
    def day_files(self) -> DayFiles:
        """
        What its day was made from, once one was kept.
        """
        return DayFiles(
            daily_list=self.place.list_file,
            recommendations=self.recommendations,
            private_folder=self.place.private_folder,
            policy=self.policy,
            made_at=self.moment.made_at,
            time_zone=MorningSettings.read_from(
                folder=self.place.private_folder
            ).time_zone,
            export=self.place.read_documents(),
        )

    @classmethod
    def keep(cls, *, files: DayFiles, place: PrivateDayFolder) -> None:
        """
        Copy what a list was made from, in place of what an earlier Refresh left.

        :param files: What the day is made from, before anything notes it as shown.
        :param place: The owner's private folder.
        """
        kept = cls.of_place(place=place)
        coming = cls(folder=kept.folder.with_name(f"{kept.folder.name}-coming"))
        DirectoryTree(root=coming.folder).remove()
        coming.lists_folder.mkdir(parents=True)
        coming.place.documents_folder.mkdir(parents=True)
        for file in place.private_folder.iterdir():
            if file.is_file() and not TextFile(path=file).is_unfinished:
                shutil.copy2(file, coming.place.private_folder)
        shutil.copyfile(files.daily_list, coming.place.list_file)
        shutil.copyfile(files.recommendations, coming.recommendations)
        shutil.copyfile(files.policy, coming.policy)
        collected = files.export or PageExport()
        for answer in cls._task_answers_in(documents=collected):
            coming.place.keep_answer(path=answer.path, answer=answer.document)
        # Without its question, an answer to it is not known to be about a task.
        coming.place.write_questions_of(documents=collected)
        PrivateDayFolder.write_content(
            file=coming.folder / RefreshedDayLocation.MOMENT,
            content=RefreshMoment(made_at=files.made_at),
        )
        DirectoryTree(root=kept.folder).remove()
        coming.folder.rename(kept.folder)

    def answers_since(self, *, place: PrivateDayFolder) -> tuple[TaskAnswer, ...]:
        """
        :param place: The owner's private folder.
        :return: Each answer about a task that changes something of what was collected,
            the first given leading.
        """
        collected = {
            answer.path: answer.document
            for answer in self._task_answers_in(documents=self.place.read_documents())
        }
        changed = (
            answer
            for answer in self._task_answers_in(documents=place.read_documents())
            if answer.document != collected.get(answer.path)
            and not (answer.document.undone and answer.path not in collected)
        )
        return tuple(
            sorted(
                changed, key=lambda answer: (answer.document.last_change, answer.path)
            )
        )

    @staticmethod
    def _task_answers_in(*, documents: PageExport) -> tuple[TaskAnswer, ...]:
        """
        :param documents: Questions and answers.
        :return: Every answer to a task among them, those taken back included.
        """
        questions = documents.every_document_in(
            collection=PageCollection.QUESTIONS, kind=QuestionDocument
        )
        asked_about_tasks = {
            path.identifier
            for path, question in questions.items()
            if question.kind is QuestionKind.STILL_WANTED
        }
        return tuple(
            TaskAnswer(path=path, document=document)
            for collection, kind in (
                (PageCollection.FEEDBACK, FeedbackDocument),
                (PageCollection.QUESTION_ANSWERS, QuestionAnswerDocument),
            )
            for path, document in documents.every_document_in(
                collection=collection, kind=kind
            ).items()
            if collection is PageCollection.FEEDBACK
            or path.identifier in asked_about_tasks
        )


# %% one state of the answers


@dataclass(frozen=True, kw_only=True)
class AnsweredState:
    """
    A Refresh's files with some answers brought into a copy of them.
    """

    refreshed: RefreshedDay
    """
    What the Refresh left.
    """

    refresh_moment: RefreshMoment
    """
    When it ran.
    """

    place: PrivateDayFolder
    """
    The owner's private folder, which holds what was shown since.
    """

    answers: tuple[TaskAnswer, ...]
    """
    The answers, the first given leading.
    """

    scratch: Path
    """
    An existing directory for the copies.
    """

    @property
    def day_files(self) -> DayFiles:
        """
        What the day of this state is made from.
        """
        folder = self._answered_folder
        return replace(
            self.refreshed.day_files,
            daily_list=self.list_file,
            private_folder=folder.private_folder,
            made_at=self.refresh_moment.made_at,
            export=folder.read_documents(),
            first_entry_count=self._first_list.shown,
        )

    @cached_property
    def list_file(self) -> Path:
        """
        The file of its list, chosen first where no earlier look chose it.
        """
        if not self.answers:
            return self.refreshed.place.list_file
        file = self.refreshed.lists_folder / f"{self._digest}.json"
        if not file.exists():
            earlier = replace(self, answers=self.answers[:-1])
            DailyListMaker(
                settings=PrivateRankingSettings(
                    private_folder=self._answered_folder.private_folder,
                    policy=self.refreshed.policy,
                    day=self._day,
                ),
                recommendations=self.refreshed.recommendations,
                standing=DailyList.read_from(file=earlier.list_file).entries,
            ).daily_list.write_to(file=file)
        return file

    @cached_property
    def _answered_folder(self) -> PrivateDayFolder:
        """
        A copy of the Refresh's private folder with the answers collected.
        """
        folder = self.scratch / str(len(self.answers))
        shutil.copytree(self.refreshed.place.private_folder, folder)
        copy = PrivateDayFolder(private_folder=folder)
        copy.write_questions_of(documents=self.place.read_documents())
        for answer in self.answers:
            copy.keep_answer(path=answer.path, answer=answer.document)
        self._shown_since(earlier=ShownDays.read_from(folder=folder)).write_to(
            folder=folder
        )
        files = AnsweredFiles.read_from(folder=folder)
        AnswerCollection(
            private_folder=folder,
            policy=self.refreshed.policy,
            export=copy.read_documents(),
            time_zone=self._settings.time_zone,
            day=self._day,
        ).answers_into(files=files).files.write_changed(folder=folder, earlier=files)
        return copy

    def _shown_since(self, *, earlier: ShownDays) -> ShownDays:
        """
        :param earlier: What was shown before the Refresh.
        :return: The same days, with all that answers to what came in since need.
        """
        since = ShownDays.read_from(folder=self.place.private_folder)
        return replace(
            earlier,
            entries=ShownEntry.latest_among(
                documents=(*earlier.entries, *since.entries)
            ),
            questions=ShownQuestion.latest_among(
                documents=(*earlier.questions, *since.questions)
            ),
        )

    @cached_property
    def _settings(self) -> MorningSettings:
        """
        What the owner wants of a Refresh.
        """
        return MorningSettings.read_from(folder=self.refreshed.place.private_folder)

    @cached_property
    def _first_list(self) -> DailyList:
        """
        The Refresh's own list.
        """
        return DailyList.read_from(file=self.refreshed.place.list_file)

    @property
    def _day(self) -> date:
        """
        The day the list is for.
        """
        return self._first_list.day

    @property
    def _digest(self) -> str:
        """
        What tells this state from every other one of the same Refresh.
        """
        content = [
            [answer.path.text, answer.document.to_json()] for answer in self.answers
        ]
        return hashlib.sha256(json.dumps(content).encode()).hexdigest()


# %% choosing the day


class DayChooser(ABC):
    """
    Chooses the owner's day anew once they answered about a task of it.
    """

    @abstractmethod
    def choose(self) -> bool:
        """
        Put the day that follows from the answers in place of the one shown.

        :return: Whether it did; not before a Refresh, nor while one brings a new day.
        """


@dataclass(frozen=True, kw_only=True)
class RefreshedDayChooser(DayChooser):
    """
    Chooses it from what the last Refresh left, so that the same answers always give the
    same day.
    """

    place: PrivateDayFolder
    """
    The owner's private folder.
    """

    def choose(self) -> bool:
        with self.place.changing():
            refreshed = RefreshedDay.of_place(place=self.place)
            moment = refreshed.moment
            shown = self.place.read_day()
            if moment is None or shown is None:
                return False
            with TemporaryDirectory() as scratch:
                files = AnsweredState(
                    refreshed=refreshed,
                    refresh_moment=moment,
                    place=self.place,
                    answers=refreshed.answers_since(place=self.place),
                    scratch=Path(scratch),
                ).day_files
                # A Refresh of an earlier release does not wait for the place.
                if files.private_day.day != shown.day or refreshed.moment != moment:
                    return False
                KeptDay(files=files).keep_in(place=self.place)
            return True
