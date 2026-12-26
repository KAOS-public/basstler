"""
How the documents of the owner's page are named: the collection holding one and its name
there.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import PurePosixPath
from typing import Annotated, Any

from basstler.github.repository import HasRepository
from basstler.github.wire_form import WireForm
from basstler.recommender.exceptions import MalformedPageDocumentPath
from basstler.recommender.priority_policy import UNSET_LEFT_OUT, PolicySection
from basstler.recommender.work_reference import WorkReference, WorkReferenceText
from basstler.regular_expression import CharacterRange, CharacterSet

# %% the names the database accepts


class DocumentNameMark(StrEnum):
    """
    The characters a document's name may hold beside ASCII letters and digits.
    """

    UNDERSCORE = "_"
    HYPHEN = "-"
    PERIOD = "."
    TILDE = "~"
    COLON = ":"
    AT_SIGN = "@"
    PLUS = "+"


class AddressSeparator(StrEnum):
    """
    What separates the parts of a piece of work's address.
    """

    SLASH = "/"
    COLON = ":"
    HASH = "#"


DOCUMENT_NAME = CharacterSet.any_of(
    CharacterRange.ASCII_ALPHANUMERIC, *DocumentNameMark
).one_or_more()
"""
A name the page's database accepts.
"""

REFUSED_IN_DOCUMENT_NAME = CharacterSet.any_except(
    CharacterRange.ASCII_ALPHANUMERIC, *DocumentNameMark
).one_or_more()
"""
Characters the page's database refuses in a name.
"""

# %% the collections


class PageCollection(StrEnum):
    """
    The collections of documents the page shows or stores answers in.
    """

    TODAY = "today"
    RECOMMENDATIONS = "recommendations"
    FEEDBACK = "feedback"
    NEEDS = "needs"
    PAIRS = "pairs"
    PAIR_ANSWERS = "pair_answers"
    PREFERENCES = "preferences"
    QUESTIONS = "questions"
    QUESTION_ANSWERS = "question_answers"
    WEEKS = "weeks"
    FINDINGS = "findings"
    FINDING_ANSWERS = "finding_answers"
    NEED_COUNTS = "need_counts"
    SETTINGS = "settings"
    SETTING_ANSWERS = "setting_answers"
    WORK_NOTES = "work_notes"
    REMARKS = "remarks"

    @property
    def is_made_for_page(self) -> bool:
        """
        Whether a morning's run writes its documents, rather than the owner.
        """
        return self in (
            PageCollection.TODAY,
            PageCollection.RECOMMENDATIONS,
            PageCollection.PAIRS,
            PageCollection.QUESTIONS,
            PageCollection.WEEKS,
            PageCollection.FINDINGS,
            PageCollection.NEED_COUNTS,
            PageCollection.SETTINGS,
        )


# %% one document


@dataclass(frozen=True, kw_only=True, order=True)
class PageDocumentPath:
    """
    One document of the page.
    """

    collection: PageCollection
    """
    The collection holding it.
    """

    identifier: str
    """
    Its name in the collection.
    """

    def __post_init__(self) -> None:
        """
        :raises MalformedPageDocumentPath: If the database refuses the name.
        """
        if DOCUMENT_NAME.compiled().fullmatch(self.identifier) is None:
            raise MalformedPageDocumentPath(text=self.text)

    @property
    def text(self) -> str:
        """
        The document as the database names it, ``needs/lost-key``.
        """
        return f"{self.collection}/{self.identifier}"

    @property
    def file(self) -> PurePosixPath:
        """
        The file holding it, relative to a folder of documents.
        """
        return PurePosixPath(self.collection) / f"{self.identifier}.json"

    @classmethod
    def of_work(
        cls, *, collection: PageCollection, work: WorkReference
    ) -> PageDocumentPath:
        """
        :param collection: A collection with at most one document for a piece of work.
        :param work: A piece of work.
        :return: The work's document, the same every day.
        """
        return cls.of_name(
            collection=collection,
            name=WorkReferenceText().caseless_name_of(reference=work),
        )

    @classmethod
    def of_name(cls, *, collection: PageCollection, name: str) -> PageDocumentPath:
        """
        :param collection: A collection.
        :param name: What a document is about.
        :return: The document, without what separates the parts of an address. Where the
            database refuses more of the name, a digest of it keeps the document apart
            from others.
        """
        parts = CharacterSet.any_of(*AddressSeparator).compiled().sub("--", name)
        identifier = REFUSED_IN_DOCUMENT_NAME.compiled().sub("-", parts)
        if identifier != parts:
            digest = hashlib.sha256(name.encode()).hexdigest()[:8]
            identifier = f"{identifier}-{digest}"
        return cls(collection=collection, identifier=identifier)


class PageDocumentPathText(WireForm[PageDocumentPath]):
    """
    A document written as the database names it, ``needs/lost-key``.
    """

    def read(self, *, value: Any, read: HasRepository | None) -> PageDocumentPath:
        """
        :raises MalformedPageDocumentPath: If the text names no document of the page.
        """
        collection_name, _, identifier = str(value).partition("/")
        if collection_name in PageCollection and identifier:
            return PageDocumentPath(
                collection=PageCollection(collection_name), identifier=identifier
            )
        raise MalformedPageDocumentPath(text=str(value))

    def write(self, *, owned: PageDocumentPath) -> str:
        return owned.text


type PageDocumentNamed = Annotated[PageDocumentPath, PageDocumentPathText()]
"""
A document as a file names it.
"""


class HasPageAnswer(PolicySection):
    """
    A private input that may come from an answer of the page, which then keeps it up to
    date.
    """

    page_answer: Annotated[
        PageDocumentPath | None, PageDocumentPathText(), UNSET_LEFT_OUT
    ] = field(default=None, kw_only=True)
    """
    The answer it was made from, ``None`` for one written by hand.
    """
