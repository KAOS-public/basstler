"""
The versioned JSON documents a catalogue, or the comparison of two, is written as.
"""

from __future__ import annotations

import json
from collections import Counter
from enum import StrEnum
from pathlib import PurePosixPath
from typing import Annotated, Any, Literal, Self

from pydantic import Field, TypeAdapter

from basstler.code_catalogue.catalogue import CommitCatalogue, UnreadableFile
from basstler.code_catalogue.comparison import (
    CatalogueComparison,
    DefinitionChange,
    RelatedDefinition,
    UncoveredLines,
)
from basstler.code_catalogue.definitions import DefinitionKind, DefinitionRecord
from basstler.code_catalogue.exceptions import UnsupportedCatalogueFormat
from basstler.code_catalogue.references import (
    Basis,
    UnknownReason,
)
from basstler.json_model import ValidatedJSONModel

FORMAT_NAME = "basstler code catalogue"
"""
What every document names as its format.
"""

FORMAT_VERSION = 1
"""
The version of the format this release writes and reads. It rises whenever a reader of
the version before could misread a document; a field added beside the others leaves it.
"""


class DocumentContents(StrEnum):
    """
    What a document holds.
    """

    COMMIT = "commit"
    """
    Every definition of one commit.
    """

    COMPARISON = "comparison"
    """
    The definitions two commits hold differently.
    """


# %% what every document says first


class DocumentHeader(ValidatedJSONModel):
    """
    What a reader checks before it reads the rest of a document.
    """

    format: str
    """
    The name of the format, always ``basstler code catalogue``.
    """

    format_version: int
    """
    The version of the format; a reader refuses one it does not know.
    """

    def raise_if_unsupported(self) -> None:
        """
        :raises UnsupportedCatalogueFormat: If this release does not read the format.
        """
        if (self.format, self.format_version) != (FORMAT_NAME, FORMAT_VERSION):
            raise UnsupportedCatalogueFormat(
                self.format, self.format_version, FORMAT_VERSION
            )


class CommitSummary(ValidatedJSONModel):
    """
    Which commit was read, and how much of it is unknown.
    """

    commit: str
    """
    The commit's full hash.
    """

    definition_counts: dict[DefinitionKind, int]
    """
    How many definitions it has of each kind, kinds without one left out.
    """

    reference_counts: dict[Basis, int]
    """
    How many references its definitions make to another, by whether what they refer to
    is derived or unknown.
    """

    unknown_counts: dict[UnknownReason, int]
    """
    How many facts are unknown for each reason, reasons without one left out.
    """

    unreadable_files: tuple[UnreadableFile, ...]
    """
    The Python files whose definitions are missing, ordered by path.
    """

    unreadable_project_files: tuple[PurePosixPath, ...] = ()
    """
    The ``pyproject.toml`` files that cannot be read, so whose import roots are missing,
    ordered by path.
    """

    @classmethod
    def from_catalogue(cls, catalogue: CommitCatalogue) -> CommitSummary:
        """
        :param catalogue: A commit's catalogue.
        :return: Its summary.
        """
        references = [
            reference
            for definition in catalogue.definitions
            for reference in definition.references
        ]
        unknown = Counter(
            fact.reason
            for definition in catalogue.definitions
            for fact in (*definition.references, *definition.declared_types)
            if fact.basis is Basis.UNKNOWN
        )
        kinds = Counter(definition.kind for definition in catalogue.definitions)
        bases = Counter(reference.basis for reference in references)
        return cls(
            catalogue.commit,
            {kind: kinds[kind] for kind in DefinitionKind if kinds[kind]},
            {basis: bases[basis] for basis in Basis},
            {reason: unknown[reason] for reason in UnknownReason if unknown[reason]},
            catalogue.unreadable_files,
            catalogue.unreadable_project_files,
        )


# %% the documents


class CatalogueDocument(DocumentHeader):
    """
    A document of the format, written the same bytes for the same commits.
    """

    @classmethod
    def from_json(cls, data: dict[str, Any], read: object = None) -> Self:
        """
        :meth:`ValidatedJSONModel.from_json`, refusing a version this release does not
        read.

        :raises UnsupportedCatalogueFormat: If the document is of another format or
            version.
        """
        TypeAdapter(DocumentHeader).validate_python(data).raise_if_unsupported()
        return super().from_json(data, read)

    @property
    def text(self) -> str:
        """
        The document's JSON text, in ASCII so any string of a source can be written.
        """
        return f"{json.dumps(self.to_json(), indent=1)}\n"


class CommitDocument(CatalogueDocument):
    """
    Every definition of one commit.
    """

    contents: Literal[DocumentContents.COMMIT]
    """
    That the document holds one commit's definitions.
    """

    commit: CommitSummary
    """
    The commit read.
    """

    definitions: tuple[DefinitionRecord, ...]
    """
    Every definition of its Python files, ordered by file, then as written, a file's
    module first.
    """

    @classmethod
    def from_catalogue(cls, catalogue: CommitCatalogue) -> CommitDocument:
        """
        :param catalogue: A commit's catalogue.
        :return: The document holding it.
        """
        return cls(
            FORMAT_NAME,
            FORMAT_VERSION,
            DocumentContents.COMMIT,
            CommitSummary.from_catalogue(catalogue),
            catalogue.definitions,
        )


class ComparisonDocument(CatalogueDocument):
    """
    The definitions two commits hold differently, with those around them.
    """

    contents: Literal[DocumentContents.COMPARISON]
    """
    That the document holds the comparison of two commits.
    """

    base: CommitSummary
    """
    The commit the change starts from.
    """

    head: CommitSummary
    """
    The commit the change ends at.
    """

    changes: tuple[DefinitionChange, ...]
    """
    Every definition the commits hold differently, ordered by file, then as written.
    """

    uncovered: tuple[UncoveredLines, ...]
    """
    Every changed line of the two commits that is in no changed definition other than a
    module, with the reason, ordered by file; ``changes`` and this account for every
    line git finds changed, a moved file counting as one removed and one added.
    """

    related: tuple[RelatedDefinition, ...]
    """
    The unchanged definitions of the head commit that hold a changed one, or that a
    changed one refers to outside its body, a module's imports aside.
    """

    @classmethod
    def from_comparison(cls, comparison: CatalogueComparison) -> ComparisonDocument:
        """
        :param comparison: Two commits' catalogues, compared.
        :return: The document holding what differs.
        """
        return cls(
            FORMAT_NAME,
            FORMAT_VERSION,
            DocumentContents.COMPARISON,
            CommitSummary.from_catalogue(comparison.base),
            CommitSummary.from_catalogue(comparison.head),
            comparison.changes,
            comparison.uncovered,
            comparison.related,
        )


# %% the schema of both


class DocumentSchema:
    """
    The JSON Schema a document of either kind conforms to.
    """

    @property
    def text(self) -> str:
        """
        The schema's JSON text.
        """
        schema = TypeAdapter(
            Annotated[
                CommitDocument | ComparisonDocument, Field(discriminator="contents")
            ]
        ).json_schema(mode="serialization")
        return f"{json.dumps(schema, indent=1, sort_keys=True)}\n"
