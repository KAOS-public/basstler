"""
Tests for basstler.recommender.page_document: every document has a name the page's
database accepts, and a name of its own.
"""

from __future__ import annotations

import pytest

from basstler.recommender.exceptions import MalformedPageDocumentPath
from basstler.recommender.page_document import PageCollection, PageDocumentPath

# %% names the database accepts


@pytest.mark.parametrize(
    "name", ["lost-key", "need-lost--key", "2030-01-08:lost-key:done", "a_b.c~d@e+f"]
)
def test_a_name_the_database_accepts_stays_as_it_is(name: str):
    """
    A document written before is found again under its name.
    """
    path = PageDocumentPath(collection=PageCollection.NEED_COUNTS, identifier=name)

    assert path.text == f"{PageCollection.NEED_COUNTS}/{name}"


@pytest.mark.parametrize(
    "name", ["lost key", "lost/key", "lost,key", "schlüssel", "lost?", "“lost”", ""]
)
def test_a_name_the_database_refuses_names_no_document(name: str):
    """
    It is refused where the document is named, before any file exists.
    """
    with pytest.raises(MalformedPageDocumentPath):
        PageDocumentPath(collection=PageCollection.NEED_COUNTS, identifier=name)


# %% names made of what a document is about


def name_of(text: str) -> str:
    """
    :param text: What a document is about.
    :return: The name it gets.
    """
    return PageDocumentPath.of_name(
        collection=PageCollection.NEED_COUNTS, name=text
    ).identifier


def test_the_name_of_work_only_loses_what_separates_an_address():
    """
    Documents about work keep the names they were written under.
    """
    assert name_of("someone/project:plan/item") == "someone--project--plan--item"
    assert name_of("someone/project#12") == "someone--project--12"


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("Find the key", "Find the key!"),
        ("Find the key, now", "Find the key now"),
        ("Find: the key", "Find/ the key"),
        ("Größe", "Gräße"),
    ],
)
def test_two_sentences_alike_but_for_their_marks_have_two_names(
    first: str, second: str
):
    """
    Neither document takes the other's place.
    """
    assert name_of(first) != name_of(second)


def test_a_sentence_has_the_same_readable_name_in_every_run():
    """
    The part telling it from other sentences depends on nothing but its words.
    """
    assert name_of("reviews Find the key") == "reviews-Find-the-key-9a60fabb"
