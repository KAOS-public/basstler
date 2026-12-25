"""
The comparisons the page asks.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from basstler.class_property import classproperty
from basstler.plan_site.daily_page.facts import PageSection
from basstler.recommender.comparison_sets import ComparisonSets
from basstler.recommender.page_document import PageCollection, PageDocumentPath
from basstler.recommender.page_documents import PairDocument


class ComparisonsSection(PageSection):
    """
    Every comparison the page has, as it is, and the next set before the last begun one
    is used up.
    """

    @classproperty
    def collection(cls) -> PageCollection:
        return PageCollection.PAIRS

    def made_documents(self) -> Iterator[tuple[PageDocumentPath, PairDocument]]:
        if self.facts.export is None:
            return
        sets = ComparisonSets(
            drawn=self.facts.drawn_comparisons,
            shown=self.facts.documents_in(
                collection=self.collection, kind=PairDocument
            ),
            answered_identifiers=frozenset(
                path.identifier
                for path in self.facts.exported_in(
                    collection=PageCollection.PAIR_ANSWERS
                )
            ),
        )
        yield from sets.next_on(day=self.facts.day).items()

    def kept_documents(self) -> dict[PageDocumentPath, dict[str, Any]]:
        """
        Extends :meth:`PageSection.kept_documents` with every comparison there is: one
        asked once stays as it was asked.
        """
        return self.facts.exported_in(collection=self.collection)
