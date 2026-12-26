"""
The page's documents as a folder of files holds them, one file per document under its
collection's name.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Annotated, Any

from pydantic import ConfigDict, Field, Json, TypeAdapter
from pydantic.alias_generators import to_camel

from basstler.json_model import ValidatedJSONModel
from basstler.recommender.exceptions import (
    PageExportIncomplete,
    PageExportMissing,
    PageExportUnreadable,
)
from basstler.recommender.locations import PageExportFile
from basstler.recommender.page_document import PageCollection, PageDocumentPath

LIST_DOCUMENT = PageDocumentPath(collection=PageCollection.TODAY, identifier="list")
"""
The document every page has once a list was made.
"""

WEEKS_DOCUMENT = PageDocumentPath(collection=PageCollection.WEEKS, identifier="plan")
"""
The document showing the coming weeks.
"""

# %% what whoever copied the page says of it


class StatedCollection(ValidatedJSONModel, config=ConfigDict(alias_generator=to_camel)):
    """
    How one collection was copied.
    """

    documents: int
    """
    How many documents its pages held together.
    """

    next_cursor: str | None
    """
    Where the page after the last one copied begins, empty when there is none.
    """

    def problem_with(self, *, copied: int) -> str | None:
        """
        :param copied: How many documents of the collection were copied.
        :return: What is missing of it, ``None`` when nothing.
        """
        if self.next_cursor:
            return "has a page that was not copied"
        if self.documents != copied:
            return f"has {self.documents} documents, and {copied} were copied"
        return None


class ExportStatement(ValidatedJSONModel):
    """
    What was copied of each collection, so that a part of the page is never taken for
    all of it.
    """

    collections: dict[PageCollection, StatedCollection]
    """
    Each collection, an empty one included.
    """


# %% the folder


@dataclass(frozen=True, kw_only=True)
class PageExport:
    """
    A folder of the page's documents.
    """

    folder: Path
    """
    The folder.
    """

    is_whole: bool = True
    """
    Whether an answer it lacks is on the page no more, rather than on another page.
    """

    @classmethod
    def read_from(cls, *, folder: Path, is_whole: bool = True) -> PageExport:
        """
        :param folder: A folder of documents.
        :param is_whole: As :attr:`is_whole`.
        :raises PageExportMissing: If there is no such folder.
        :raises PageExportUnreadable: If a file of it was not written to its end.
        :return: What it holds.
        """
        if not folder.is_dir():
            raise PageExportMissing(folder=folder)
        export = cls(folder=folder, is_whole=is_whole)
        broken = [
            path.file.as_posix()
            for path, value in export._value_by_path.items()
            if isinstance(value, bytes)
        ]
        if broken:
            raise PageExportUnreadable(folder=folder, file_names=tuple(broken))
        return export

    @classmethod
    def read_whole_page_from(cls, *, folder: Path) -> PageExport:
        """
        :param folder: A folder of documents with an :class:`ExportStatement`.
        :raises PageExportMissing: If there is no such folder.
        :raises PageExportUnreadable: If a file of it was not written to its end.
        :raises PageExportIncomplete: If it is not known to hold every document.
        :return: What it holds.
        """
        export = cls.read_from(folder=folder)
        missing = tuple(export._missing_parts())
        if missing:
            raise PageExportIncomplete(folder=folder, missing=missing)
        return export

    def _missing_parts(self) -> Iterator[str]:
        """
        :return: What the folder's statement leaves open or what differs from it.
        """
        file = self.folder / PageExportFile.STATEMENT
        if not file.exists():
            yield f"there is no {file.name}"
            return
        statement = self._shaped(
            content=self._value_in(file=file), kind=ExportStatement
        )
        if statement is None:
            yield f"{file.name} does not hold what a statement holds"
            return
        for collection in PageCollection:
            stated = statement.collections.get(collection)
            problem = (
                "is not stated"
                if stated is None
                else stated.problem_with(
                    copied=sum(
                        path.collection is collection for path in self._value_by_path
                    )
                )
            )
            if problem is not None:
                yield f"{collection} {problem}"

    @staticmethod
    def _value_in(*, file: Path) -> Any:
        """
        :param file: A file.
        :return: The value written in it, its bytes when it holds none.
        """
        return TypeAdapter(
            Annotated[Json[Any] | bytes, Field(union_mode="left_to_right")]
        ).validate_python(file.read_bytes())

    @staticmethod
    def _shaped[Document: ValidatedJSONModel](
        *, content: Any, kind: type[Document]
    ) -> Document | None:
        """
        :param content: What a file holds.
        :param kind: What it should hold.
        :return: It, ``None`` when it holds something else.
        """
        shaped = TypeAdapter(
            Annotated[kind | Any, Field(union_mode="left_to_right")]
        ).validate_python(content)
        return shaped if isinstance(shaped, kind) else None

    @cached_property
    def _value_by_path(self) -> dict[PageDocumentPath, Any]:
        """
        What the file of each document holds, whatever it is.
        """
        return {
            PageDocumentPath(
                collection=collection, identifier=file.name.removesuffix(".json")
            ): self._value_in(file=file)
            for collection in PageCollection
            for file in sorted((self.folder / collection).glob("*.json"))
        }

    @cached_property
    def contents(self) -> dict[PageDocumentPath, dict[str, Any]]:
        """
        What each document holds, empty for one that was claimed and never written; a
        file holding no document is left out.
        """
        return {
            path: value
            for path, value in self._value_by_path.items()
            if isinstance(value, dict)
        }

    @property
    def paths_without_document(self) -> tuple[PageDocumentPath, ...]:
        """
        Each file that holds something else than a document, such as a list.
        """
        return tuple(path for path in self._value_by_path if path not in self.contents)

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
        :param kind: What it should hold.
        :return: The document, ``None`` when it is missing, empty or holds something
            else.
        """
        return self._shaped(content=self.contents.get(path) or None, kind=kind)

    def every_document_in[Document: ValidatedJSONModel](
        self, *, collection: PageCollection, kind: type[Document]
    ) -> dict[PageDocumentPath, Document]:
        """
        :param collection: A collection.
        :param kind: What its documents should hold.
        :return: Each of its documents that holds it.
        """
        return {
            path: document
            for path in self.documents_in(collection=collection)
            if (document := self.read(path=path, kind=kind)) is not None
        }
