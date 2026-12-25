"""
One morning's documents of the owner's page, written as files with a list of what
changed since the page was exported.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import AwareDatetime

from basstler.directory_tree import DirectoryTree
from basstler.json_model import ValidatedJSONModel
from basstler.recommender.exceptions import AnswerWouldBeOverwritten, EditionOverExport
from basstler.recommender.locations import PageEditionFile
from basstler.recommender.page_document import (
    PageCollection,
    PageDocumentNamed,
    PageDocumentPath,
)
from basstler.recommender.page_export import LIST_DOCUMENT, PageExport
from basstler.text_file import TextFile

# %% what changed


class DocumentChange(StrEnum):
    """
    What copying an edition to the page does to one document.
    """

    NEW = "new"
    CHANGED = "changed"
    UNCHANGED = "unchanged"
    DELETE = "delete"


class ListedDocument(ValidatedJSONModel):
    """
    One document an edition holds or deletes.
    """

    path: PageDocumentNamed
    """
    The document.
    """

    change: DocumentChange
    """
    What becomes of it.
    """


class PageManifest(ValidatedJSONModel):
    """
    The list of an edition's documents.
    """

    made_at: AwareDatetime
    """
    When the edition was made.
    """

    documents: tuple[ListedDocument, ...]
    """
    Each document in the order to copy them; the day's list is last, so that the page
    never shows a list whose entries are not there yet.
    """


# %% the edition


@dataclass(frozen=True, kw_only=True)
class PageEdition:
    """
    Every document one morning makes for the page.
    """

    made_at: AwareDatetime
    """
    When it was made.
    """

    contents: dict[PageDocumentPath, dict[str, Any]]
    """
    What each document holds.
    """

    deleted: frozenset[PageDocumentPath] = frozenset()
    """
    The documents of the page that nothing shows any more.
    """

    export: PageExport | None = None
    """
    The page as it is, ``None`` when nothing says.
    """

    def __post_init__(self) -> None:
        """
        :raises AnswerWouldBeOverwritten: If a document is one the owner writes.
        """
        written_by_owner = sorted(
            path.text
            for path in (*self.contents, *self.deleted)
            if not path.collection.is_made_for_page
        )
        if written_by_owner:
            raise AnswerWouldBeOverwritten(document_names=tuple(written_by_owner))

    def change_of(self, *, path: PageDocumentPath) -> DocumentChange:
        """
        :param path: One of :attr:`contents`.
        :return: What copying it does to the page.
        """
        earlier = {} if self.export is None else self.export.contents
        if path not in earlier:
            return DocumentChange.NEW
        if earlier[path] == self.contents[path]:
            return DocumentChange.UNCHANGED
        return DocumentChange.CHANGED

    @property
    def manifest(self) -> PageManifest:
        """
        The list of its documents.
        """
        return PageManifest(
            made_at=self.made_at, documents=tuple(self._listed_documents())
        )

    def _listed_documents(self) -> Iterator[ListedDocument]:
        """
        :return: Each document to write, then to delete, then the day's list.
        """
        for path in self.contents:
            if path != LIST_DOCUMENT:
                yield ListedDocument(path=path, change=self.change_of(path=path))
        for path in sorted(self.deleted):
            yield ListedDocument(path=path, change=DocumentChange.DELETE)
        if LIST_DOCUMENT in self.contents:
            yield ListedDocument(
                path=LIST_DOCUMENT, change=self.change_of(path=LIST_DOCUMENT)
            )

    def write_to(self, *, folder: Path) -> PageManifest:
        """
        :param folder: The folder to write it in, where it replaces an earlier edition.
        :raises EditionOverExport: If the folder is the export it is compared with.
        :return: The list of its documents, which the folder holds too.
        """
        if self.export is not None and folder.resolve() == self.export.folder.resolve():
            raise EditionOverExport(folder=folder)
        for collection in PageCollection:
            earlier = folder / collection
            if collection.is_made_for_page and earlier.is_dir():
                DirectoryTree(root=earlier).remove()
        manifest = self.manifest
        for document in manifest.documents:
            if document.change is not DocumentChange.DELETE:
                self._write(
                    file=folder / document.path.file,
                    content=self.contents[document.path],
                )
        self._write(file=folder / PageEditionFile.MANIFEST, content=manifest.to_json())
        return manifest

    @staticmethod
    def _write(*, file: Path, content: dict[str, Any]) -> None:
        """
        :param file: A file, whose folder may be missing.
        :param content: What it is to hold.
        """
        file.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(content, indent=2, ensure_ascii=False)
        TextFile(path=file).write_whole(text=f"{text}\n")
