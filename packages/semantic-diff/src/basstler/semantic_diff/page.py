"""
The document as one page that needs nothing beside it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from basstler.class_property import classproperty
from basstler.render_common import TemplatePage
from basstler.semantic_diff.document import (
    CardReading,
    RowKind,
    SemanticDiffDocument,
)

ROW_MARKS = {RowKind.REMOVED: "−", RowKind.ADDED: "+", RowKind.SAME: ""}
"""
What each kind of row starts with, as in a diff.
"""


@dataclass(frozen=True)
class SemanticDiffPage(TemplatePage):
    """
    The page of one document.
    """

    document: SemanticDiffDocument
    """
    The document.
    """

    introduction: str = ""
    """
    A paragraph above the counts, empty for none.
    """

    @classproperty
    def template(cls) -> str:
        return "semantic_diff.html"

    def html(self) -> str:
        """
        :return: The page.
        """
        return self.render_template(**self.context)

    @property
    def context(self) -> dict[str, Any]:
        """
        What the template shows.
        """
        return {
            "document": self.document,
            "introduction": self.introduction,
            "marks": ROW_MARKS,
            "anchors": self.anchors,
            "bars": self.bars,
        }

    @property
    def anchors(self) -> dict[str, str]:
        """
        What links to each card, by its identifier.
        """
        cards: list[CardReading] = [
            card for section in self.document.sections for card in section.cards
        ]
        return {card.identifier: f"card-{n}" for n, card in enumerate(cards, 1)}

    @property
    def bars(self) -> dict[int, int]:
        """
        The width of the bar of each count shown, in hundredths of the space for the
        largest.
        """
        counts = {
            lines
            for count in self.document.counts
            for lines in (count.git_lines, count.lines_left)
        }
        widest = max(*counts, 1)
        return {lines: round(lines * 80 / widest) for lines in counts}
