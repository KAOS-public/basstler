"""
A folder the owner's page was copied to, for tests of the commands that read one.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from basstler.directory_tree import DirectoryTree
from basstler.recommender.locations import PageExportFile
from basstler.recommender.page_document import PageCollection, PageDocumentPathText
from basstler.recommender.page_export import ExportStatement, StatedCollection
from basstler.text_file import TextFile


@dataclass(frozen=True, kw_only=True)
class CopiedPage:
    """
    The folder.
    """

    folder: Path
    """
    Where the documents are.
    """

    def hold_only(self, *, documents: dict[str, Any]) -> None:
        """
        Copy a page in place of the one held so far, and state it whole.

        :param documents: What each document holds, by its path.
        """
        if self.folder.exists():
            DirectoryTree(root=self.folder).remove()
        self.folder.mkdir(parents=True)
        for name, content in documents.items():
            self.write(name=name, text=json.dumps(content))
        self.state_whole()

    def write(self, *, name: str, text: str) -> None:
        """
        :param name: A document, as the database names it.
        :param text: What its file is to hold.
        """
        path = PageDocumentPathText().read(value=name, read=None)
        file = self.folder / path.file
        file.parent.mkdir(exist_ok=True)
        TextFile(path=file).write(text=text)

    @property
    def whole(self) -> dict[PageCollection, StatedCollection]:
        """
        What copying every document the folder holds would state.
        """
        return {
            collection: StatedCollection(
                documents=len(list((self.folder / collection).glob("*.json"))),
                next_cursor=None,
            )
            for collection in PageCollection
        }

    def state_whole(self) -> None:
        """
        Say of every collection that all of it was copied.
        """
        self.state(collections=self.whole)

    def state(self, *, collections: dict[PageCollection, StatedCollection]) -> None:
        """
        :param collections: What was copied of each collection.
        """
        statement = ExportStatement(collections=collections).to_json()
        TextFile(path=self.folder / PageExportFile.STATEMENT).write(
            text=json.dumps(statement)
        )
