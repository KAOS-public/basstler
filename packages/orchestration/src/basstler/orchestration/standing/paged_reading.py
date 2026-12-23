"""
What a tool answers page by page, put together again.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from functools import cached_property


@dataclass(frozen=True, kw_only=True)
class ReadPage(ABC):
    """
    One page a tool answered, readable or not.
    """

    asked_for_by: str | None
    """
    What the page before it said this one is asked for by, ``None`` for the first.
    """

    read_at: datetime
    """
    When it was read.
    """

    is_damaged: bool
    """
    Whether part of it could not be read.
    """

    @property
    @abstractmethod
    def next_page_key(self) -> str | None:
        """
        What the next page is asked for by, ``None`` when none is known.
        """


@dataclass(frozen=True)
class PagedReading[Page: ReadPage]:
    """
    The pages read since the first one was last asked for.
    """

    pages: tuple[Page, ...]
    """
    The pages in the order they were read, at least one.
    """

    @classmethod
    def split(cls, *, pages: Iterable[Page]) -> list[PagedReading[Page]]:
        """
        :param pages: Every page read of one thing, oldest first.
        :return: The readings they belong to, each begun by a first page.
        """
        readings: list[list[Page]] = []
        for page in pages:
            if page.asked_for_by is None or not readings:
                readings.append([])
            readings[-1].append(page)
        return [cls(pages=tuple(reading)) for reading in readings]

    @property
    def begun_at(self) -> datetime:
        """
        When its first page was read.
        """
        return self.pages[0].read_at

    @cached_property
    def connected_pages(self) -> tuple[Page, ...]:
        """
        The newest copy of each page reached from the first one without a gap.
        """
        by_key = {page.asked_for_by: page for page in self.pages}
        connected = []
        key = None
        while key in by_key:
            page = by_key.pop(key)
            connected.append(page)
            key = page.next_page_key
        return tuple(connected)

    @property
    def missing_page_key(self) -> str | None:
        """
        What the first page still missing is asked for by, ``None`` when none is known
        to be.
        """
        return self.connected_pages[-1].next_page_key if self.connected_pages else None

    @property
    def is_damaged(self) -> bool:
        """
        Whether part of a page that counts could not be read, or no first page was.
        """
        return not self.connected_pages or any(
            page.is_damaged for page in self.connected_pages
        )

    @property
    def is_complete(self) -> bool:
        """
        Whether everything was read, to the last page.
        """
        return not self.is_damaged and self.missing_page_key is None
