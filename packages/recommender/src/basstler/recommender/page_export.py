"""
The page's documents as a folder of files holds them, one file per document under its
collection's name.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any

from basstler.json_model import ValidatedJSONModel
from basstler.recommender.exceptions import PageExportMissing
from basstler.recommender.page_document import PageCollection, PageDocumentPath
from basstler.text_file import TextFile

LIST_DOCUMENT = PageDocumentPath(collection=PageCollection.TODAY, identifier="list")
"""
The document every page has once a list was made.
"""

WEEKS_DOCUMENT = PageDocumentPath(collection=PageCollection.WEEKS, identifier="plan")
"""
The document showing the coming weeks.
"""


@dataclass(frozen=True, kw_only=True)
class PageExport:
    """
    A folder of the page's documents.
    """

    folder: Path
    """
    The folder.
    """

    @classmethod
    def read_from(cls, *, folder: Path) -> PageExport:
        """
        :param folder: A folder of documents.
        :raises PageExportMissing: If there is no such folder.
        :return: What it holds, read when asked for.
        """
        if not folder.is_dir():
            raise PageExportMissing(folder=folder)
        return cls(folder=folder)

    @cached_property
    def contents(self) -> dict[PageDocumentPath, dict[str, Any]]:
        """
        What each document holds, empty for one that was claimed and never written.
        """
        return {
            PageDocumentPath(
                collection=collection, identifier=file.name.removesuffix(".json")
            ): json.loads(TextFile(path=file).read())
            for collection in PageCollection
            for file in sorted((self.folder / collection).glob("*.json"))
        }

    @property
    def unknown_names(self) -> tuple[str, ...]:
        """
        What else the folder holds, which no collection of the page is named after.
        """
        return tuple(
            sorted(
                entry.name
                for entry in self.folder.iterdir()
                if entry.name not in PageCollection and entry.is_dir()
            )
        )

    def documents_in(
        self, *, collection: PageCollection
    ) -> dict[PageDocumentPath, dict[str, Any]]:
        """
        :param collection: A collection.
        :return: Each of its documents.
        """
        return {
            path: content
            for path, content in self.contents.items()
            if path.collection is collection
        }

    def read[Document: ValidatedJSONModel](
        self, *, path: PageDocumentPath, kind: type[Document]
    ) -> Document | None:
        """
        :param path: A document.
        :param kind: What it holds.
        :raises pydantic.ValidationError: If it holds something else.
        :return: The document, ``None`` when it is missing or empty.
        """
        content = self.contents.get(path)
        return kind.from_json(data=content) if content else None

    def shows_deletions_in(self, *, collection: PageCollection) -> bool:
        """
        :param collection: A collection.
        :return: Whether a document it lacks was deleted, rather than left out of an
            export of a part of the page.
        """
        return LIST_DOCUMENT in self.contents and (self.folder / collection).is_dir()
