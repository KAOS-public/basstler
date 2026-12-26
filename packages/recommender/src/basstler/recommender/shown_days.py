"""
What the page showed the owner day by day, and what rests because they passed it over.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, replace
from datetime import date, timedelta
from functools import cached_property
from typing import Annotated, Self

from pydantic import AfterValidator, ConfigDict, Field

from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.noted_work import CountedPiece, CountOrigin
from basstler.recommender.page_answers import QuestionKind
from basstler.recommender.page_document import PageDocumentPath
from basstler.recommender.page_documents import (
    QuestionDocument,
    RecommendationDocument,
)
from basstler.recommender.priority_policy import UNSET_LEFT_OUT, NamedPolicyEntry
from basstler.recommender.private_inputs import (
    CalendarDayText,
    HasWorkReference,
    PrivateInputs,
    WorkDone,
)
from basstler.recommender.weekly_ledger import WeeklyRhythm
from basstler.recommender.work_reference import (
    IssueReference,
    WorkNamedInFile,
    WorkReference,
    WorkReferenceText,
)
from basstler.recommender.work_task import TaskKind, WrittenTaskKind

# %% a rest


@dataclass(frozen=True, kw_only=True)
class Rest:
    """
    A time something is not shown because the owner passed it over again and again.
    """

    shown_day_count: int
    """
    On how many working days it was shown before.
    """

    last_day: date
    """
    The last day it is not shown.
    """

    def holds_on(self, *, day: date) -> bool:
        """
        :param day: A day after the rest began.
        :return: Whether it still rests then.
        """
        return day <= self.last_day


@dataclass(frozen=True, kw_only=True)
class RestRule:
    """
    When something shown without any answer rests, and for how long.
    """

    rhythm: WeeklyRhythm = WeeklyRhythm()
    """
    Which days the owner works on.
    """

    most_days_shown: int = 3
    """
    On how many working days it is shown before it rests.
    """

    rest_day_count: int = 7
    """
    How many days it rests.
    """

    def last_rest(
        self, *, shown_on: Iterable[date], last_sign: date | None
    ) -> Rest | None:
        """
        :param shown_on: The days something was shown.
        :param last_sign: The last day the owner answered or worked on it, ``None`` when
            they never did.
        :return: The last rest begun since then, over or not, ``None`` without any.
        """
        rest = None
        days_shown = 0
        for day in sorted(shown_on):
            is_counted = (
                self.rhythm.is_working_day(day=day)
                and (last_sign is None or day > last_sign)
                and (rest is None or not rest.holds_on(day=day))
            )
            if not is_counted:
                continue
            days_shown += 1
            if days_shown == self.most_days_shown:
                rest = Rest(
                    shown_day_count=days_shown,
                    last_day=day + timedelta(days=self.rest_day_count),
                )
                days_shown = 0
        return rest


# %% one day


class ListedTask(NamedPolicyEntry, HasWorkReference):
    """
    A task a day's list gave the owner to do.
    """

    task_kind: TaskKind
    """
    What they were to do.
    """

    points_by_area: dict[str, float]
    """
    How many points it counted for each area.
    """

    @property
    def distinguishing_name(self) -> str:
        return self.work_name

    def pieces_done(
        self, *, day: date, origin: CountOrigin, text: str | None
    ) -> Iterator[CountedPiece]:
        """
        :param day: The day it was done.
        :param origin: What says so.
        :param text: What it was, ``None`` when nothing says.
        :return: Its points for each area.
        """
        for area_name, points in self.points_by_area.items():
            yield CountedPiece(
                done=WorkDone(
                    focus_area_name=area_name,
                    day=day,
                    points=points,
                    task_kind=self.task_kind,
                    work=self.work,
                ),
                origin=origin,
                text=text,
            )


class ShownDay(NamedPolicyEntry):
    """
    What the page showed on one day.
    """

    day: Annotated[date, CalendarDayText()]
    """
    The day.
    """

    works: tuple[WorkNamedInFile, ...] = ()
    """
    The work of its list, asked about or to be done.
    """

    tasks: Annotated[
        tuple[ListedTask, ...],
        AfterValidator(NamedPolicyEntry.refuse_repeated_names),
        Field(exclude_if=lambda given: not given),
    ] = ()
    """
    Those of :attr:`works` that were to be done.
    """

    questions: tuple[str, ...] = ()
    """
    The name of each question, the same on every day it is asked.
    """

    @property
    def distinguishing_name(self) -> str:
        return self.day.isoformat()


# %% what an answer can still be about


class ShownDocument(NamedPolicyEntry):
    """
    A document the page showed, kept so that an answer to it is understood after the
    page lost it.
    """

    identifier: Annotated[str, Field(alias="id")]
    """
    Its name in its collection.
    """

    last_day: Annotated[date, CalendarDayText()]
    """
    The last day it was shown.
    """

    @property
    def distinguishing_name(self) -> str:
        return self.identifier

    @classmethod
    def latest_among(cls, *, documents: Iterable[Self]) -> tuple[Self, ...]:
        """
        :param documents: Documents, one perhaps several times.
        :return: Each as last shown.
        """
        latest: dict[str, Self] = {}
        for document in documents:
            earlier = latest.get(document.identifier)
            if earlier is None or earlier.last_day <= document.last_day:
                latest[document.identifier] = document
        return tuple(latest.values())


class ShownEntry(ShownDocument):
    """
    What an answer needs of an entry of a day's list.
    """

    title: str
    """
    What it is called.
    """

    work: Annotated[WorkNamedInFile | None, UNSET_LEFT_OUT] = None
    """
    The work, ``None`` for one the page was given without.
    """

    task_kind: WrittenTaskKind = None
    """
    What kind of work it is, ``None`` when nothing says.
    """

    question: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    What it asked, ``None`` for an entry to work on.
    """

    points_by_area: Annotated[dict[str, float] | None, UNSET_LEFT_OUT] = None
    """
    How many points it counts for each area, ``None`` when nothing says.
    """

    @classmethod
    def of_document(
        cls, *, path: PageDocumentPath, document: RecommendationDocument, day: date
    ) -> ShownEntry:
        """
        :param path: The entry's document.
        :param document: What it holds.
        :param day: The day it was shown if it names none itself.
        :return: What an answer needs of it.
        """
        return cls(
            identifier=path.identifier,
            last_day=document.day or day,
            title=document.title,
            work=document.work,
            task_kind=document.task_kind,
            question=document.question,
            points_by_area=document.points_by_area,
        )


class ShownQuestion(ShownDocument):
    """
    A question as the page asked it.
    """

    document: QuestionDocument
    """
    The whole question, since every part of it can matter to the answer.
    """

    @classmethod
    def of_document(
        cls, *, path: PageDocumentPath, document: QuestionDocument
    ) -> ShownQuestion:
        """
        :param path: The question's document.
        :param document: What it holds.
        :return: It with the last day it was asked.
        """
        return cls(identifier=path.identifier, last_day=document.day, document=document)


# %% the file


class ShownDays(PrivateInputs, config=ConfigDict(title=PrivateInputFile.SHOWN.name)):
    """
    Every day the page was made for.
    """

    days: Annotated[
        tuple[ShownDay, ...], AfterValidator(NamedPolicyEntry.refuse_repeated_names)
    ] = ()
    """
    Each of them, the earliest first.
    """

    entries: Annotated[
        tuple[ShownEntry, ...], AfterValidator(NamedPolicyEntry.refuse_repeated_names)
    ] = ()
    """
    Every entry shown so far.
    """

    questions: Annotated[
        tuple[ShownQuestion, ...],
        AfterValidator(NamedPolicyEntry.refuse_repeated_names),
    ] = ()
    """
    Every question asked so far.
    """

    @cached_property
    def entry_by_id(self) -> dict[str, ShownEntry]:
        """
        Each of :attr:`entries` by its document.
        """
        return {entry.identifier: entry for entry in self.entries}

    @cached_property
    def question_by_id(self) -> dict[str, ShownQuestion]:
        """
        Each of :attr:`questions` by its document.
        """
        return {question.identifier: question for question in self.questions}

    def with_documents(
        self,
        *,
        entries: Mapping[PageDocumentPath, RecommendationDocument],
        questions: Mapping[PageDocumentPath, QuestionDocument],
        day: date,
    ) -> ShownDays:
        """
        :param entries: The entries a page has.
        :param questions: The questions it has.
        :param day: The day it is made for.
        :return: The days with them, those the page does not have any more included.
        """
        return replace(
            self,
            entries=ShownEntry.latest_among(
                documents=(
                    *self.entries,
                    *(
                        ShownEntry.of_document(path=path, document=document, day=day)
                        for path, document in entries.items()
                        if document.day is not None
                        or path.identifier not in self.entry_by_id
                    ),
                )
            ),
            questions=ShownQuestion.latest_among(
                documents=(
                    *self.questions,
                    *(
                        ShownQuestion.of_document(path=path, document=document)
                        for path, document in questions.items()
                    ),
                )
            ),
        )

    def with_day(self, *, shown: ShownDay) -> ShownDays:
        """
        :param shown: What the page shows on a day.
        :return: The days with it, in place of what was made for that day before.
        """
        others = (day for day in self.days if day.day != shown.day)
        return replace(
            self, days=tuple(sorted((*others, shown), key=lambda day: day.day))
        )

    @cached_property
    def _days_by_work_name(self) -> dict[str, tuple[date, ...]]:
        """
        The days each piece of work was on the list, by its name in lower case.
        """
        days: defaultdict[str, tuple[date, ...]] = defaultdict(tuple)
        for shown in self.days:
            for work in shown.works:
                name = WorkReferenceText().caseless_name_of(reference=work)
                days[name] += (shown.day,)
        return dict(days)

    def days_of_work(self, *, work_name: str, before: date) -> tuple[date, ...]:
        """
        :param work_name: A piece of work, its name in lower case.
        :param before: The day a list is made for.
        :return: The earlier days the list held it.
        """
        return tuple(
            day for day in self._days_by_work_name.get(work_name, ()) if day < before
        )

    @cached_property
    def _task_by_day_by_work_name(self) -> dict[str, dict[date, ListedTask]]:
        """
        Each task as each day's list gave it, by its name in lower case.
        """
        tasks: defaultdict[str, dict[date, ListedTask]] = defaultdict(dict)
        for shown in self.days:
            for task in shown.tasks:
                tasks[task.work_name][shown.day] = task
        return dict(tasks)

    @property
    def listed_issues(self) -> frozenset[IssueReference]:
        """
        Each issue and pull request that a list gave the owner to do.
        """
        return frozenset(
            task.work
            for shown in self.days
            for task in shown.tasks
            if isinstance(task.work, IssueReference)
        )

    @property
    def review_days_by_work(self) -> dict[WorkReference, tuple[date, ...]]:
        """
        The days a list gave the owner each piece of work to review, the earliest first.
        """
        days: defaultdict[WorkReference, tuple[date, ...]] = defaultdict(tuple)
        for shown in self.days:
            for task in shown.tasks:
                if task.task_kind is TaskKind.REVIEW:
                    days[task.work] += (shown.day,)
        return dict(days)

    def last_listed(
        self,
        *,
        work_names: Iterable[str],
        until: date,
        task_kind: TaskKind | None = None,
        after: date | None = None,
    ) -> ListedTask | None:
        """
        :param work_names: The names of a piece of work in lower case.
        :param until: The last day of a list that matters.
        :param task_kind: The only step that matters, ``None`` for any.
        :param after: The day whose lists and all before do not matter, ``None`` for
            none.
        :return: The task as last listed, a step that ends the work before one that
            leaves it open; ``None`` when no such list held it.
        """
        listed = [
            (not task.task_kind.leaves_work_open, day, task)
            for name in work_names
            for day, task in self._task_by_day_by_work_name.get(name, {}).items()
            if day <= until
            and (after is None or day > after)
            and task_kind in (None, task.task_kind)
        ]
        if not listed:
            return None
        _, _, task = max(listed, key=lambda entry: entry[:2])
        return task

    def first_day_asked(
        self, *, kind: QuestionKind, work_name: str, after: date | None
    ) -> date | None:
        """
        :param kind: What a question settles.
        :param work_name: The piece of work it is about, its name in lower case.
        :param after: The day after which asking counts, ``None`` to count all.
        :return: The first day it was asked since, ``None`` when it never was.
        """
        days = (
            question.document.asked_on or question.document.day
            for question in self.questions
            if question.document.kind is kind
            and question.document.work is not None
            and WorkReferenceText().caseless_name_of(reference=question.document.work)
            == work_name
        )
        return min((day for day in days if after is None or day > after), default=None)

    def names_asked_on(self, *, day: date) -> tuple[str, ...]:
        """
        :param day: A day.
        :return: The name in lower case of each piece of work its list only asked about,
            the first one asked leading.
        """
        return tuple(
            name
            for shown in self.days
            if shown.day == day
            for work in shown.works
            if (name := WorkReferenceText().caseless_name_of(reference=work))
            not in {task.work_name for task in shown.tasks}
        )

    def days_of_question(self, *, name: str, before: date) -> tuple[date, ...]:
        """
        :param name: The name of a question.
        :param before: The day the page is made for.
        :return: The earlier days it was asked.
        """
        return tuple(
            shown.day
            for shown in self.days
            if shown.day < before and name in shown.questions
        )
