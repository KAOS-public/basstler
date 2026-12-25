"""
The trial page as its tests open it: the database behind it and the ways it is shown.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any

from playwright.sync_api import Error, Locator, Page, ViewportSize

from basstler.recommender.locations import RecommenderPageFile
from basstler.text_file import TextFile

# %% the page's database

TEST_FILES = Path(__file__).parent
"""
The directory of the scripts and sample documents these tests read.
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
    The database's collections the page writes or the tests change.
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


@dataclass
class FakeDatabase:
    """
    The documents behind the page, kept in the test's process so a reload keeps them.
    """

    collections: dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)
    """
    Each collection's documents by their identifier.
    """

    availability: Availability = Availability.OPEN
    """
    How the page asking for the database is answered.
    """

    refuses_writes: bool = False
    """
    Whether every write fails.
    """

    write_count: int = 0
    """
    How many writes the page has tried.
    """

    @classmethod
    def with_samples(cls, *, age: timedelta = timedelta(hours=1)) -> FakeDatabase:
        """
        :param age: How long ago the day's list was made.
        :return: A database holding the sample documents.
        """
        collections = json.loads(
            TextFile(path=TEST_FILES / "sample_documents.json").read()
        )
        made_at = (datetime.now(tz=UTC) - age).isoformat()
        collections[Collection.TODAY]["list"]["madeAt"] = made_at
        return cls(collections=collections)

    def documents(self, *, collection: str) -> dict[str, dict[str, Any]]:
        """
        :return: The documents of *collection* by their identifier.
        """
        return self.collections.setdefault(collection, {})

    def only_document(self, *, collection: Collection) -> dict[str, Any]:
        """
        :return: The one document *collection* holds, without the time it was saved at.
        """
        (document,) = self.documents(collection=collection).values()
        return {name: value for name, value in document.items() if name != "at"}

    def write(self, kind: str, path: str, body: dict[str, Any] | None) -> str | None:
        """
        :param kind: What the page does to the document: set, update or delete it.
        :param path: The document's collection and identifier.
        :param body: What the page writes.
        :return: The code the write is refused with, or nothing when it is done.
        """
        self.write_count += 1
        collection, identifier = path.split("/")
        documents = self.documents(collection=collection)
        if self.refuses_writes:
            return "unavailable"
        if kind == "delete":
            documents.pop(identifier, None)
        elif kind == "set":
            documents[identifier] = body
        elif identifier not in documents:
            return "invalid_argument"
        else:
            self.merge(document=documents[identifier], change=body)
        return None

    def merge(self, *, document: dict[str, Any], change: dict[str, Any]) -> None:
        """
        Change *document* as the real database's update does: objects field by field.
        """
        for name, value in change.items():
            if isinstance(value, dict) and isinstance(document.get(name), dict):
                self.merge(document=document[name], change=value)
            else:
                document[name] = value


# %% the page in the browser


class Viewport(StrEnum):
    """
    The screens the page is shown on.
    """

    PHONE = "phone"
    """
    A narrow phone.
    """

    DESKTOP = "desktop"
    """
    A desktop's window.
    """

    @property
    def size(self) -> ViewportSize:
        """
        The screen's size in pixels.
        """
        if self is Viewport.PHONE:
            return ViewportSize(width=360, height=740)
        return ViewportSize(width=1280, height=900)


@dataclass(kw_only=True)
class TrialPage:
    """
    The trial page open in a browser, with its database.
    """

    page: Page
    """
    The browser's page.
    """

    database: FakeDatabase
    """
    The documents behind it.
    """

    errors: list[Error] = field(default_factory=list)
    """
    The errors the page's scripts raised and did not handle.
    """

    carried_state: dict[str, Any] = field(default_factory=dict)
    """
    What the viewer carries over a reload for the page, once it does so.
    """

    def load(
        self, *, viewport: Viewport = Viewport.PHONE, color_scheme: str = "light"
    ) -> TrialPage:
        """
        :param viewport: The screen the page is shown on.
        :param color_scheme: The viewer's theme, light or dark.
        :return: This page, loaded.
        """
        self.page.set_viewport_size(viewport.size)
        self.page.emulate_media(color_scheme=color_scheme)
        self.page.on("pageerror", lambda error: self.errors.append(error))
        self.page.expose_function(
            "readFakeCollection",
            lambda name: deepcopy(self.database.documents(collection=name)),
        )
        self.page.expose_function("writeFakeDocument", self.database.write)
        self.page.expose_function(
            "fakeDatabaseAvailability", lambda: self.database.availability
        )
        self.page.add_init_script(path=TEST_FILES / "fake_database.js")
        self.page.goto(RecommenderPageFile.TRIAL.as_uri())
        return self

    def let_viewer_carry_state(self) -> None:
        """
        Reload the page in a viewer that carries its state over every further reload, and
        whose browser keeps nothing for it.
        """
        self.page.expose_function("carryState", self.carry_state)
        self.page.expose_function("readCarriedState", lambda: self.carried_state)
        self.page.add_init_script(path=TEST_FILES / "fake_hot_reload.js")
        self.page.reload()

    def carry_state(self, state: dict[str, Any]) -> None:
        """
        :param state: What the page wants back after a reload.
        """
        self.carried_state = state

    def deliver_changes(self) -> None:
        """
        Send the page the documents as the test changed them.
        """
        self.page.evaluate("deliverFakeDatabase()")

    def button(self, *, name: str) -> Locator:
        """
        :return: The first button on the page reading *name*.
        """
        return self.page.get_by_role("button", name=name, exact=True).first

    def entries(self) -> Iterator[Locator]:
        """
        :return: The list's entries, in the order shown.
        """
        yield from self.page.locator("#recommendations > li").all()
