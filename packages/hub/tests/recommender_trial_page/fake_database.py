"""
The database behind the trial page, kept in the test's process, with the ways a real one
lets a page down.
"""

from __future__ import annotations

import json
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any

from basstler.text_file import TextFile

# %% fixed words

TEST_FILES = Path(__file__).parent
"""
The directory of the scripts and sample documents these tests read.
"""

type Document = dict[str, Any]
"""
One document as the page stores it: any plain JSON object.
"""

type Documents = dict[str, Document]
"""
Documents by their identifier.
"""


class Availability(StrEnum):
    """
    How the database answers the page asking for it.
    """

    OPEN = "open"
    """
    The page gets the database.
    """

    MISSING = "missing"
    """
    The page is told there is none.
    """

    SILENT = "silent"
    """
    The page is never answered.
    """


class Collection(StrEnum):
    """
    The database's collections.
    """

    TODAY = "today"
    """
    The one document describing the day's list.
    """

    RECOMMENDATIONS = "recommendations"
    """
    The entries of every day's list.
    """

    FEEDBACK = "feedback"
    """
    The answers to the list's entries.
    """

    NEEDS = "needs"
    """
    What was missing during other work.
    """

    PAIRS = "pairs"
    """
    The comparisons to answer.
    """

    PAIR_ANSWERS = "pair_answers"
    """
    The answers to the comparisons.
    """

    PREFERENCES = "preferences"
    """
    What the list should take into account.
    """

    QUESTIONS = "questions"
    """
    What the list asks its reader, at most two a day.
    """

    QUESTION_ANSWERS = "question_answers"
    """
    The answers to the questions.
    """

    WEEKS = "weeks"
    """
    The one document planning the coming weeks.
    """

    FINDINGS = "findings"
    """
    What was noticed about how the reader works, one a week.
    """

    FINDING_ANSWERS = "finding_answers"
    """
    What the reader says to the findings.
    """

    NEED_COUNTS = "need_counts"
    """
    How often each problem was met.
    """

    SETTINGS = "settings"
    """
    The values the list is made with.
    """

    SETTING_ANSWERS = "setting_answers"
    """
    The values the reader chose.
    """

    WORK_NOTES = "work_notes"
    """
    The reader's work that no repository shows.
    """


class WriteKind(StrEnum):
    """
    What a write does to its document.
    """

    SET = "set"
    """
    Replace it, or create it.
    """

    UPDATE = "update"
    """
    Merge into it; it has to exist.
    """

    DELETE = "delete"
    """
    Remove it.
    """


class Refusal(StrEnum):
    """
    The codes the database refuses a call with.
    """

    UNAVAILABLE = "unavailable"
    """
    It cannot be reached now.
    """

    INVALID_ARGUMENT = "invalid_argument"
    """
    The call can never succeed.
    """

    QUOTA_EXCEEDED = "quota_exceeded"
    """
    The storage is full.
    """

    RESOURCE_EXHAUSTED = "resource_exhausted"
    """
    There were too many calls at once.
    """

    REVOKED = "revoked"
    """
    The page lost its access.
    """


class TimeField(StrEnum):
    """
    The fields holding when a document was written, which no test can foresee.
    """

    AT = "at"
    """
    When the reader acted.
    """

    CHANGED_AT = "changedAt"
    """
    When the document was last changed.
    """


SAMPLE_LIST = "list"
"""
The identifier of the document describing the day's list.
"""

WEEK_PLAN = "plan"
"""
The identifier of the document planning the coming weeks.
"""


# %% the database


@dataclass(frozen=True)
class Lease:
    """
    A document one page keeps for itself for a while.
    """

    holder: str
    """
    The name the page gave itself.
    """

    expires_at: datetime
    """
    When any page may have the document again.
    """


@dataclass
class FakeDatabase:
    """
    The documents behind the page, kept in the test's process so a reload keeps them.
    """

    collections: dict[str, Documents] = field(default_factory=dict)
    """
    Each collection's documents.
    """

    cached_collections: dict[str, Documents] = field(default_factory=dict)
    """
    The collections a page is so far given only as a copy of an earlier visit.
    """

    availability: Availability = Availability.OPEN
    """
    How the page asking for the database is answered.
    """

    unreadable_collections: dict[Collection, Refusal] = field(default_factory=dict)
    """
    The collections whose listeners end with an error, and with which.
    """

    is_out_of_reach: bool = False
    """
    Whether no single document can be read.
    """

    write_refusal: Refusal | None = None
    """
    What every write is refused with, while they are.
    """

    refused_paths: set[str] = field(default_factory=set)
    """
    The collection and identifier of each document no write to which can ever succeed.
    """

    loses_replies: bool = False
    """
    Whether every write is done but reported as failed.
    """

    holds_writes: bool = False
    """
    Whether writes wait until the test lets them go.
    """

    holds_reads: bool = False
    """
    Whether reading a single document waits until the test lets it go.
    """

    read_count: int = 0
    """
    How many times a page's listener asked for its collection.
    """

    finished_write_count: int = 0
    """
    How many writes were done or refused.
    """

    write_count: int = 0
    """
    How many writes the page has tried.
    """

    documents_read: list[str] = field(default_factory=list)
    """
    The collection and identifier of every document read on its own, in turn.
    """

    leases: dict[str, Lease] = field(default_factory=dict)
    """
    The last lease of each document, by the document's collection and identifier.
    """

    writes_under_way: Counter[str] = field(default_factory=Counter)
    """
    How many writes each document is waiting for.
    """

    overlapping_paths: set[str] = field(default_factory=set)
    """
    The documents a second write was sent to before the first was answered.
    """

    @classmethod
    def with_samples(cls, *, age: timedelta = timedelta(hours=1)) -> FakeDatabase:
        """
        :param age: How long ago the day's list was made.
        :return: A database holding the sample documents.
        """
        database = cls(
            collections=json.loads(
                TextFile(path=TEST_FILES / "sample_documents.json").read()
            )
        )
        made_at = (datetime.now(tz=UTC) - age).isoformat()
        database.the_list()["madeAt"] = made_at
        return database

    @classmethod
    def with_daily_samples(cls, *, age: timedelta = timedelta(hours=1)) -> FakeDatabase:
        """
        :param age: How long ago the day's list and the plan of the weeks were made.
        :return: A database holding the sample documents and what the daily page adds.
        """
        database = cls.with_samples(age=age)
        database.add(file_name="daily_documents.json")
        database.the_week_plan()["madeAt"] = database.the_list()["madeAt"]
        return database

    @classmethod
    def with_further_samples(cls) -> FakeDatabase:
        """
        :return: A database holding the daily samples, with where work comes from, how
            fast it is finished and questions whose answers need a day or a sentence.
        """
        database = cls.with_daily_samples()
        database.add(file_name="further_documents.json")
        return database

    @classmethod
    def with_linked_samples(cls) -> FakeDatabase:
        """
        :return: A database holding the further samples, with links to the work they
            name, work the reader waits for and a preference held back by a limit.
        """
        database = cls.with_further_samples()
        database.add(file_name="linked_documents.json")
        return database

    @classmethod
    def with_full_samples(cls) -> FakeDatabase:
        """
        :return: A database holding five entries, whose first has a long title and all
            that an entry can have.
        """
        database = cls.with_linked_samples()
        database.add(file_name="full_documents.json")
        return database

    def add(self, *, file_name: str) -> None:
        """
        Add the fields of the documents in one of the tests' files to those held.
        """
        additions = json.loads(TextFile(path=TEST_FILES / file_name).read())
        for collection, documents in additions.items():
            stored = self.documents(collection=collection)
            for identifier, body in documents.items():
                stored[identifier] = stored.get(identifier, {}) | body

    def documents(self, *, collection: str) -> Documents:
        """
        :return: The documents of *collection*.
        """
        return self.collections.setdefault(collection, {})

    def the_list(self) -> Document:
        """
        :return: The document describing the day's list.
        """
        return self.documents(collection=Collection.TODAY)[SAMPLE_LIST]

    def the_week_plan(self) -> Document:
        """
        :return: The document planning the coming weeks.
        """
        return self.documents(collection=Collection.WEEKS)[WEEK_PLAN]

    def only_document(self, *, collection: Collection) -> Document:
        """
        :return: The one document *collection* holds, without the times it was written.
        """
        (document,) = self.documents(collection=collection).values()
        return {
            name: value for name, value in document.items() if name not in {*TimeField}
        }

    def make_new_list(self, *, day: str) -> None:
        """
        Replace the day's list by one of a single new entry.

        :param day: The new list's day.
        """
        self.documents(collection=Collection.RECOMMENDATIONS)["new-entry"] = {
            "day": day,
            "order": 1,
            "title": "Wash the blue teapot",
        }
        self.the_list().update(day=day, shown=1)

    def answer_everything_from(self, *, other: FakeDatabase) -> None:
        """
        Hold the documents of *other* instead of these.
        """
        self.collections = deepcopy(other.collections)
        self.availability = other.availability

    # what the page calls

    def read(self, collection: str) -> Document:
        """
        :return: What a listener of *collection* is told.
        """
        self.read_count += 1
        cached = self.cached_collections.get(collection)
        return {
            "documents": deepcopy(
                self.documents(collection=collection) if cached is None else cached
            ),
            "isFromCache": cached is not None,
            "refusal": self.unreadable_collections.get(Collection(collection)),
        }

    def read_document(self, path: str) -> Document:
        """
        :param path: The document's collection and identifier.
        :return: What reading the one document answers.
        """
        self.documents_read.append(path)
        collection, identifier = path.split("/")
        cached = self.cached_collections.get(collection)
        documents = self.documents(collection=collection) if cached is None else cached
        return {
            "body": deepcopy(documents.get(identifier)),
            "isFromCache": cached is not None,
            "refusal": Refusal.UNAVAILABLE if self.is_out_of_reach else None,
        }

    def lease(self, path: str, holder: str, milliseconds: int) -> Document:
        """
        Lend a document, which leaves an empty one where there was none.

        :param path: The document's collection and identifier.
        :param holder: The name the page gave itself.
        :param milliseconds: How long the page wants the document.
        :return: Whether the page has it now, or the code it is refused with.
        """
        refusal = Refusal.UNAVAILABLE if self.is_out_of_reach else self.write_refusal
        now = datetime.now(tz=UTC)
        earlier = self.leases.get(path)
        is_busy = earlier and earlier.holder != holder and earlier.expires_at > now
        if refusal or is_busy:
            return {"isAcquired": False, "refusal": refusal}
        collection, identifier = path.split("/")
        self.documents(collection=collection).setdefault(identifier, {})
        self.leases[path] = Lease(
            holder=holder, expires_at=now + timedelta(milliseconds=milliseconds)
        )
        return {"isAcquired": True, "refusal": None}

    def start_write(self, path: str) -> None:
        """
        :param path: The collection and identifier of the document a write is sent to.
        """
        self.write_count += 1
        self.writes_under_way[path] += 1
        if self.writes_under_way[path] > 1:
            self.overlapping_paths.add(path)

    def finish_write(self, kind: str, path: str, body: Document | None) -> str | None:
        """
        :param kind: What the page does to the document.
        :param path: The document's collection and identifier.
        :param body: What the page writes.
        :return: The code the write is refused with, or nothing when it is done.
        """
        self.writes_under_way[path] -= 1
        self.finished_write_count += 1
        collection, identifier = path.split("/")
        documents = self.documents(collection=collection)
        if self.write_refusal:
            return self.write_refusal
        is_missing = kind == WriteKind.UPDATE and identifier not in documents
        if is_missing or path in self.refused_paths:
            return Refusal.INVALID_ARGUMENT
        if kind == WriteKind.DELETE:
            documents.pop(identifier, None)
        elif kind == WriteKind.SET:
            documents[identifier] = body
        else:
            self.merge(document=documents[identifier], change=body)
        return Refusal.UNAVAILABLE if self.loses_replies else None

    def merge(self, *, document: Document, change: Document) -> None:
        """
        Change *document* as the real database's update does: objects field by field.
        """
        for name, value in change.items():
            if isinstance(value, dict) and isinstance(document.get(name), dict):
                self.merge(document=document[name], change=value)
            else:
                document[name] = value
