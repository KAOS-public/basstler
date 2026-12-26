"""
What a morning's documents of the owner's page are made from, and what every
collection's documents have in common.
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, tzinfo
from functools import cached_property
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from basstler.class_property import classproperty
from basstler.json_model import ValidatedJSONModel
from basstler.plan_site.daily_list import DailyList
from basstler.plan_site.published_task import PublishedTask
from basstler.plan_site.recommendations import Recommendations
from basstler.recommender.comparison_sets import DrawnComparison
from basstler.recommender.assessed_task import AssessedTask, OwnerKnowledge
from basstler.recommender.extra_work import ExtraWork, ExtraWorkTask
from basstler.recommender.goal_outlook import GoalReview
from basstler.recommender.owner_settings import SnoozeDays
from basstler.recommender.page_document import PageCollection, PageDocumentPath
from basstler.recommender.page_export import PageExport
from basstler.recommender.page_words import AreaWords
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.private_files import AnsweredFiles
from basstler.recommender.weekly_ledger import WeeklyLedger, WeeklyRhythm
from basstler.recommender.work_findings import WorkFindings
from basstler.recommender.work_reference import WorkReference, WorkReferenceText
from basstler.text_file import TextFile


@dataclass(frozen=True, kw_only=True)
class PageFacts:
    """
    Everything one morning knows.
    """

    daily_list: DailyList
    """
    The day's list.
    """

    knowledge: OwnerKnowledge
    """
    The owner's private inputs.
    """

    findings: WorkFindings
    """
    What was noticed about how they work.
    """

    policy: PriorityPolicy
    """
    The policy as written, before their settings.
    """

    tasks: tuple[AssessedTask, ...]
    """
    What they could do, extra work included, listed or not.
    """

    ranked_at: datetime
    """
    When the plans were last read.
    """

    made_at: datetime
    """
    When the documents are made.
    """

    read_answers: frozenset[PageDocumentPath]
    """
    The answers the private files hold already.
    """

    time_zone: tzinfo | None = UTC
    """
    Where the owner's days begin; ``None`` for the computer's own time zone.
    """

    export: PageExport | None = None
    """
    The page as it is, ``None`` when nothing says.
    """

    drawn_comparisons: tuple[DrawnComparison, ...] = ()
    """
    Every comparison described for the page, asked already or not.
    """

    @classmethod
    def from_files(
        cls,
        *,
        daily_list: Path,
        recommendations: Path,
        private_folder: Path,
        policy: Path,
        made_at: datetime,
        time_zone: tzinfo | None,
        export: PageExport | None = None,
        drawn_comparisons: tuple[DrawnComparison, ...] = (),
    ) -> PageFacts:
        """
        :param daily_list: The day's list, as ``daily-list`` wrote it.
        :param recommendations: The ranking the list was made from.
        :param private_folder: The folder with the owner's private inputs.
        :param policy: The priority policy file.
        :param made_at: When the documents are made.
        :param time_zone: Where the owner's days begin; ``None`` for the computer's own
            time zone.
        :param export: The page as it is, ``None`` when nothing says.
        :param drawn_comparisons: Every comparison described for the page.
        :raises PrivateFolderMissing: If there is no private folder.
        :raises pydantic.ValidationError: If a file read is broken.
        :return: What the files say.
        """
        ranking = Recommendations.read_from(file=recommendations)
        written_list = DailyList.from_json(
            data=json.loads(TextFile(path=daily_list).read())
        )
        knowledge = OwnerKnowledge.read_from(folder=private_folder)
        written_policy = PriorityPolicy.from_yaml(text=TextFile(path=policy).read())
        return cls(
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
            made_at=made_at,
            time_zone=time_zone,
            read_answers=AnsweredFiles.read_from(folder=private_folder).known_answers,
            export=export,
            drawn_comparisons=drawn_comparisons,
        )

    @property
    def day(self) -> date:
        """
        The day of the list.
        """
        return self.daily_list.day

    @property
    def monday(self) -> date:
        """
        The first day of its week.
        """
        return self.day - timedelta(days=self.day.weekday())

    def day_of(self, *, moment: datetime) -> date:
        """
        :param moment: A moment.
        :return: The owner's day it falls on.
        """
        return moment.astimezone(self.time_zone).date()

    @property
    def snooze_days(self) -> int:
        """
        For how many days work is put off without a date.
        """
        return self.knowledge.settings.in_effect(kind=SnoozeDays).value

    @cached_property
    def settled_policy(self) -> PriorityPolicy:
        """
        The policy with the owner's settings.
        """
        return self.knowledge.settings.applied_to(policy=self.policy)

    @property
    def areas(self) -> AreaWords:
        """
        The page's words for the areas.
        """
        return AreaWords(policy=self.settled_policy)

    @property
    def ledger(self) -> WeeklyLedger:
        """
        The work done, seen from :attr:`day`.
        """
        return self.goal_review.ledger

    @cached_property
    def goal_review(self) -> GoalReview:
        """
        What the owner aims at, seen from :attr:`day`.
        """
        return GoalReview.from_assessed(
            knowledge=self.knowledge,
            tasks=self.tasks,
            policy=self.settled_policy,
            day=self.day,
            rhythm=WeeklyRhythm(),
        )

    @cached_property
    def _task_by_work_name(self) -> dict[str, AssessedTask]:
        """
        Each of :attr:`tasks` by the name the private files know its work by.
        """
        return {
            WorkReferenceText().caseless_name_of(reference=task.work_reference): task
            for task in self.tasks
        }

    def task_of(self, *, work: WorkReference) -> AssessedTask | None:
        """
        :param work: A piece of work.
        :return: What is known of it, ``None`` when it is none of :attr:`tasks`.
        """
        return self._task_by_work_name.get(
            WorkReferenceText().caseless_name_of(reference=work)
        )

    @property
    def last_resorts(self) -> tuple[AssessedTask, ...]:
        """
        What a list holds that would be empty, which is none of :attr:`tasks`.
        """
        next_step = ExtraWork.next_step_under(policy=self.settled_policy)
        return self.knowledge.assess(
            tasks=() if next_step is None else (ExtraWorkTask(extra=next_step),),
            policy=self.settled_policy,
            day=self.day,
        )

    def entry_path_of(self, *, work: WorkReference) -> PageDocumentPath:
        """
        :param work: A piece of work.
        :return: The document of its entry: the one written by hand about the work, else
            its own.
        """
        written_by_hand = self.knowledge.entry_id_by_work_name.get(
            WorkReferenceText().caseless_name_of(reference=work)
        )
        if written_by_hand is None:
            return PageDocumentPath.of_work(
                collection=PageCollection.RECOMMENDATIONS, work=work
            )
        return PageDocumentPath(
            collection=PageCollection.RECOMMENDATIONS, identifier=written_by_hand
        )

    def exported_in(
        self, *, collection: PageCollection
    ) -> dict[PageDocumentPath, dict[str, Any]]:
        """
        :param collection: A collection.
        :return: Its documents on the page, none when nothing says; one that was claimed
            and never written is left out.
        """
        if self.export is None:
            return {}
        return {
            path: content
            for path, content in self.export.documents_in(collection=collection).items()
            if content
        }

    def documents_in[Document: ValidatedJSONModel](
        self, *, collection: PageCollection, kind: type[Document]
    ) -> dict[PageDocumentPath, Document]:
        """
        :param collection: A collection.
        :param kind: What its documents should hold.
        :return: Its documents on the page that hold it, none when nothing says.
        """
        if self.export is None:
            return {}
        return self.export.every_document_in(collection=collection, kind=kind)


@dataclass(frozen=True, kw_only=True)
class PageSection(ABC):
    """
    The documents of one collection.
    """

    facts: PageFacts
    """
    What they are made from.
    """

    days_kept: int = 14
    """
    How long a document stays after the last day it was shown, so that an answer given
    to it late still finds it.
    """

    @classproperty
    @abstractmethod
    def collection(cls) -> PageCollection:
        """
        The collection.
        """

    @abstractmethod
    def made_documents(self) -> Iterator[tuple[PageDocumentPath, ValidatedJSONModel]]:
        """
        :return: Each document made anew.
        """

    def kept_documents(self) -> dict[PageDocumentPath, dict[str, Any]]:
        """
        What the page already shows and goes on showing, none by default; the page's
        other documents of the collection are to be deleted.
        """
        return {}

    def _is_kept_since(self, *, last_day: date) -> bool:
        """
        :param last_day: The last day a document was shown.
        :return: Whether that is less than :attr:`days_kept` whole days ago.
        """
        return last_day >= self.facts.day - timedelta(days=self.days_kept)

    def contents(self) -> dict[PageDocumentPath, dict[str, Any]]:
        """
        :return: What every document of the collection is to hold.
        """
        return {
            **self.kept_documents(),
            **{path: document.to_json() for path, document in self.made_documents()},
        }

    def _path_of(self, *, identifier: str) -> PageDocumentPath:
        """
        :param identifier: A document's name.
        :return: The document.
        """
        return PageDocumentPath(collection=self.collection, identifier=identifier)

    @staticmethod
    def shown_url(*, url: str | None) -> str | None:
        """
        :param url: An address, ``None`` without one.
        :return: The address if the page can open it.
        """
        if url is None or urlsplit(url).scheme != "https":
            return None
        return url
