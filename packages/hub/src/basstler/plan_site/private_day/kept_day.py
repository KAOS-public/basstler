"""
Making the owner's own day from their files, and keeping it where their answers go.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import UTC, datetime, tzinfo
from functools import cached_property
from pathlib import Path

from basstler.plan_site.daily_page.facts import PageFacts
from basstler.plan_site.daily_page.questions_section import QuestionSubject
from basstler.plan_site.private_day.answer_desk import AnswerDesk
from basstler.plan_site.private_day.private_day import PrivateDay, PrivateDayMaker
from basstler.plan_site.private_day.private_place import (
    PrivateDayFolder,
    ReplacedDay,
)
from basstler.plan_site.private_day.private_task import PrivateTask
from basstler.plan_site.private_day.task_actions import QuestionToAnswer
from basstler.plan_site.private_ranking_command import PrivateRankingSettings
from basstler.recommender.page_document import PageDocumentPath
from basstler.recommender.page_documents import QuestionDocument
from basstler.recommender.page_export import PageExport
from basstler.recommender.short_texts import ShortTexts
from basstler.recommender.shown_days import (
    ShownDay,
    ShownDays,
    ShownEntry,
    ShownQuestion,
)

# %% what a day is made from


@dataclass(frozen=True, kw_only=True)
class DayFiles:
    """
    The files one morning left, and when.
    """

    daily_list: Path
    """
    The day's list, as ``daily-list`` wrote it.
    """

    recommendations: Path
    """
    The ranking the list was made from.
    """

    private_folder: Path
    """
    The folder with the owner's private inputs.
    """

    policy: Path
    """
    The priority policy file.
    """

    made_at: datetime
    """
    The moment of the run.
    """

    time_zone: tzinfo | None = UTC
    """
    Where the owner's days begin; ``None`` for the computer's own time zone.
    """

    export: PageExport | None = None
    """
    The questions asked and the answers given so far, ``None`` where none are kept.
    """

    first_entry_count: int = 0
    """
    How many entries the first list of a day chosen again had, 0 for a day that was not.
    """

    @cached_property
    def facts(self) -> PageFacts:
        """
        What the files say.

        :raises PrivateFolderMissing: If there is no private folder.
        :raises pydantic.ValidationError: If a file read is broken.
        """
        return PageFacts.from_files(
            daily_list=self.daily_list,
            recommendations=self.recommendations,
            private_folder=self.private_folder,
            policy=self.policy,
            made_at=self.made_at,
            time_zone=self.time_zone,
            export=self.export,
        )

    @cached_property
    def day_maker(self) -> PrivateDayMaker:
        """
        What makes the day, which can be answered where answers are kept.

        :raises ShortTextOverLimit: If a written text is too long for the page.
        """
        settings = PrivateRankingSettings(
            private_folder=self.private_folder, policy=self.policy, day=self.facts.day
        )
        return PrivateDayMaker(
            facts=self.facts,
            benefit_order=settings.order_catalogue().benefit_order,
            short_texts=ShortTexts.read_from(folder=self.private_folder),
            are_answers_kept=self.export is not None,
        )

    @cached_property
    def private_day(self) -> PrivateDay:
        """
        The day.

        :raises ListedWorkUnknown: If the list was made from other files.
        """
        day = self.day_maker.private_day
        if len(day.today) >= self.first_entry_count:
            return day
        return replace(day, free_place_text=day.reason_for_free_place)

    @property
    def day_without_answers(self) -> PrivateDay:
        """
        The day for a page that nothing keeps an answer to.
        """
        return replace(self.day_maker, are_answers_kept=False).private_day


# %% the day as it is kept


@dataclass(frozen=True, kw_only=True)
class KeptDay:
    """
    A day with everything a later reading of its answers needs.
    """

    files: DayFiles
    """
    What it is made from.
    """

    def keep_in(self, *, place: PrivateDayFolder) -> None:
        """
        Store the day and its questions, and note what it shows.

        What was answered on an earlier page of the same day can still be taken back,
        and the buttons of the day before still work.

        :param place: The owner's private folder.
        """
        for path, question in self._questions.items():
            place.write_question(path=path, question=question)
        earlier = ShownDays.read_from(folder=place.private_folder)
        self._noted_in(earlier=earlier).write_to(folder=place.private_folder)
        shown_before = place.read_day()
        day = self.files.private_day
        if shown_before is not None and shown_before.day == day.day:
            day = day.following(answered=AnswerDesk(place=place).answered_groups)
        elif shown_before is not None:
            place.write_replaced_day(
                replaced=ReplacedDay(day=shown_before, collected_at=self.files.made_at),
                replaced_by=day.day,
            )
        place.write_day(day=day)

    @cached_property
    def _questions(self) -> dict[PageDocumentPath, QuestionDocument]:
        """
        Each question the day asks.
        """
        return {**dict(self._task_questions()), **self._goal_questions}

    @cached_property
    def _goal_questions(self) -> dict[PageDocumentPath, QuestionDocument]:
        """
        The question about a goal, none on a day without one.
        """
        asked = self.files.day_maker.goal_question_maker.asked
        return {} if asked is None else dict([asked])

    def _task_questions(self) -> Iterator[tuple[PageDocumentPath, QuestionDocument]]:
        """
        :return: The question of each task that asks whether it is still wanted.
        """
        for task in self.files.private_day.tasks:
            if isinstance(task.action, QuestionToAnswer):
                answers = self.files.day_maker.task_maker.answers_of(task=task)
                yield (
                    answers.question_path,
                    answers.question_document(question=task.action),
                )

    def _noted_in(self, *, earlier: ShownDays) -> ShownDays:
        """
        :param earlier: What was shown before, on this day too.
        :return: It with everything the day shows.
        """
        day = self.files.private_day.day
        before = next((shown for shown in earlier.days if shown.day == day), None)
        shown = before or ShownDay(day=day)
        works = (*shown.works, *(task.work for task in self.files.private_day.today))
        tasks = (*shown.tasks, *self.files.facts.daily_list.tasks)
        names = (
            QuestionSubject.of_document(document=question).text
            for question in self._goal_questions.values()
        )
        return replace(
            earlier,
            entries=ShownEntry.latest_among(
                documents=(
                    *earlier.entries,
                    *(
                        self._entry_of(task=task)
                        for task in self.files.private_day.tasks
                    ),
                )
            ),
            questions=ShownQuestion.latest_among(
                documents=(
                    *earlier.questions,
                    *(
                        ShownQuestion.of_document(path=path, document=question)
                        for path, question in self._questions.items()
                    ),
                )
            ),
        ).with_day(
            shown=ShownDay(
                day=day,
                works=tuple(dict.fromkeys(works)),
                tasks=tuple({task.work_name: task for task in tasks}.values()),
                questions=tuple(dict.fromkeys((*shown.questions, *names))),
            )
        )

    def _entry_of(self, *, task: PrivateTask) -> ShownEntry:
        """
        :param task: A task of the day.
        :return: What an answer to it needs.
        """
        assessed = self.files.facts.task_of(work=task.work)
        return ShownEntry(
            identifier=self.files.facts.entry_path_of(work=task.work).identifier,
            last_day=self.files.private_day.day,
            title=task.full_title,
            work=task.work,
            task_kind=task.task_kind,
            points_by_area=None if assessed is None else assessed.points_by_area,
        )
