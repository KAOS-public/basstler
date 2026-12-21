"""
Tests for the JSON documents a catalogue is written as.
"""

from __future__ import annotations

import json

import pytest
from pydantic import TypeAdapter

from basstler.code_catalogue.catalogue import CommitCatalogueReader
from basstler.code_catalogue.comparison import CatalogueComparison
from basstler.code_catalogue.document import (
    FORMAT_VERSION,
    CatalogueDocument,
    CommitDocument,
    ComparisonDocument,
    DocumentHeader,
)
from basstler.code_catalogue.exceptions import UnsupportedCatalogueFormat
from basstler.code_catalogue.format_page import DocumentRecords, FormatPage
from basstler.code_catalogue.references import Basis

from basstler_testing.constants.paths import RepositoryLocation

from basstler_testing.code_catalogue_sample import SampleCommits

from .samples import CatalogueLookup

# %% writing and reading back


@pytest.fixture(scope="module")
def documents(
    base: CatalogueLookup, head: CatalogueLookup
) -> tuple[CatalogueDocument, ...]:
    """
    :return: One document of each kind.
    """
    return (
        CommitDocument.from_catalogue(base.catalogue),
        ComparisonDocument.from_comparison(
            CatalogueComparison(base.catalogue, head.catalogue)
        ),
    )


def test_a_document_read_back_is_the_one_written(
    documents: tuple[CatalogueDocument, ...],
):
    """
    Each record comes back as the class it was written from.
    """
    for document in documents:
        assert type(document).from_json(json.loads(document.text)) == document


def test_one_commit_gives_the_same_bytes_each_time_it_is_read(
    commits: SampleCommits, base: CatalogueLookup
):
    """
    Nothing of a reading but the commit is in the document.
    """
    again = CommitCatalogueReader.at_revision(commits.git, commits.base).catalogue()
    assert again is not base.catalogue
    assert (
        CommitDocument.from_catalogue(again).text
        == CommitDocument.from_catalogue(base.catalogue).text
    )


@pytest.mark.parametrize(
    "header",
    [{"format_version": FORMAT_VERSION + 1}, {"format": "another format"}],
)
def test_a_document_of_another_format_or_version_is_refused(
    documents: tuple[CatalogueDocument, ...], header: dict[str, str | int]
):
    """
    It is refused by its header alone, whatever the rest of it looks like.
    """
    named = TypeAdapter(DocumentHeader).dump_python(
        DocumentHeader(documents[0].format, documents[0].format_version)
    )
    with pytest.raises(UnsupportedCatalogueFormat):
        CommitDocument.from_json({**named, **header})


def test_a_summary_counts_what_is_unknown(base: CatalogueLookup):
    """
    The counts add up to the facts listed as unknown.
    """
    summary = CommitDocument.from_catalogue(base.catalogue).commit
    facts = [
        fact
        for definition in base.catalogue.definitions
        for fact in (*definition.references, *definition.declared_types)
    ]
    assert sum(summary.unknown_counts.values()) == sum(
        fact.basis is Basis.UNKNOWN for fact in facts
    )


# %% the page describing the format


def test_the_page_describes_every_field_a_document_holds(
    documents: tuple[CatalogueDocument, ...],
):
    """
    Every key of a written document is a field of a record the page lists.
    """
    described = {
        entry.name for record in DocumentRecords().records for entry in record.entries
    }
    counts = {"definition_counts", "reference_counts", "unknown_counts"}

    pending: list[object] = [document.to_json() for document in documents]
    written: set[str] = set()
    while pending:
        value = pending.pop()
        if isinstance(value, dict):
            written |= value.keys()
            pending.extend(held for key, held in value.items() if key not in counts)
        elif isinstance(value, list):
            pending.extend(value)
    assert written - described == set()


def test_the_page_in_the_documentation_is_the_one_generated():
    """
    A record changed without generating the page again fails here.
    """
    assert FormatPage(RepositoryLocation.ROOT).is_current()
