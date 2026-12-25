"""
Tests for basstler.recommender.page_edition: which files a morning writes, what it says
of each, and that it never touches an answer.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from basstler.recommender.exceptions import AnswerWouldBeOverwritten, EditionOverExport
from basstler.recommender.locations import PageEditionFile
from basstler.recommender.page_document import PageCollection, PageDocumentPath
from basstler.recommender.page_edition import (
    DocumentChange,
    PageEdition,
    PageManifest,
)
from basstler.recommender.page_export import LIST_DOCUMENT, PageExport
from basstler.text_file import TextFile

KEPT = PageDocumentPath(collection=PageCollection.SETTINGS, identifier="kept")
CHANGED = PageDocumentPath(collection=PageCollection.SETTINGS, identifier="other")
NEW = PageDocumentPath(collection=PageCollection.QUESTIONS, identifier="first")
GONE = PageDocumentPath(collection=PageCollection.QUESTIONS, identifier="gone")
ANSWER = PageDocumentPath(collection=PageCollection.FEEDBACK, identifier="answer")


def write_page(folder: Path, contents: dict[PageDocumentPath, dict[str, Any]]) -> None:
    """
    :param folder: The folder to hold the documents.
    :param contents: What each holds.
    """
    for path, content in contents.items():
        file = folder / path.file
        file.parent.mkdir(parents=True, exist_ok=True)
        TextFile(path=file).write(text=json.dumps(content))


@pytest.fixture
def edition(tmp_path: Path) -> PageEdition:
    """
    An edition over a page that holds an answer beside older documents.
    """
    exported = tmp_path / "exported"
    write_page(
        exported,
        {
            LIST_DOCUMENT: {"shown": 1},
            KEPT: {"value": 1},
            CHANGED: {"value": 1},
            GONE: {"order": 1},
            ANSWER: {"action": "done"},
        },
    )
    return PageEdition(
        made_at=datetime(2030, 1, 21, 5, tzinfo=UTC),
        contents={
            LIST_DOCUMENT: {"shown": 2},
            KEPT: {"value": 1},
            CHANGED: {"value": 2},
            NEW: {"order": 1},
        },
        deleted=frozenset({GONE}),
        export=PageExport.read_from(folder=exported),
    )


def written_files(folder: Path) -> set[str]:
    """
    :param folder: A folder.
    :return: Every file in it, relative to it.
    """
    return {
        file.relative_to(folder).as_posix()
        for file in folder.rglob("*")
        if file.is_file()
    }


def test_the_manifest_says_what_becomes_of_each_document(edition: PageEdition):
    """
    With the day's list last, whatever was given first.
    """
    assert [
        (document.path, document.change) for document in edition.manifest.documents
    ] == [
        (KEPT, DocumentChange.UNCHANGED),
        (CHANGED, DocumentChange.CHANGED),
        (NEW, DocumentChange.NEW),
        (GONE, DocumentChange.DELETE),
        (LIST_DOCUMENT, DocumentChange.CHANGED),
    ]


def test_every_document_is_written_as_a_file(edition: PageEdition, tmp_path: Path):
    """
    But the deleted one, beside the manifest.
    """
    manifest = edition.write_to(folder=tmp_path / "page")

    assert written_files(tmp_path / "page") == {
        PageEditionFile.MANIFEST.value.as_posix(),
        *(path.file.as_posix() for path in edition.contents),
    }
    assert (
        PageManifest.from_json(
            data=json.loads(
                TextFile(path=tmp_path / "page" / PageEditionFile.MANIFEST).read()
            )
        )
        == manifest
    )


def test_an_earlier_edition_leaves_no_document_behind(
    edition: PageEdition, tmp_path: Path
):
    """
    An answer that lies in the folder stays.
    """
    write_page(tmp_path / "page", {GONE: {}, ANSWER: {}})

    edition.write_to(folder=tmp_path / "page")

    assert GONE.file.as_posix() not in written_files(tmp_path / "page")
    assert ANSWER.file.as_posix() in written_files(tmp_path / "page")


@pytest.mark.parametrize("collection", PageCollection)
def test_only_a_collection_made_for_the_page_is_written(collection: PageCollection):
    """
    The owner's answers and the comparisons are refused, to write or to delete.
    """
    path = PageDocumentPath(collection=collection, identifier="any")
    made_at = datetime(2030, 1, 21, tzinfo=UTC)
    if collection.is_made_for_page:
        assert PageEdition(made_at=made_at, contents={path: {}}).manifest.documents
        return

    with pytest.raises(AnswerWouldBeOverwritten):
        PageEdition(made_at=made_at, contents={path: {}})
    with pytest.raises(AnswerWouldBeOverwritten):
        PageEdition(made_at=made_at, contents={}, deleted=frozenset({path}))


def test_the_exported_page_is_never_written_over(edition: PageEdition):
    """
    It is what the next run compares with, and holds the answers.
    """
    with pytest.raises(EditionOverExport):
        edition.write_to(folder=edition.export.folder)
