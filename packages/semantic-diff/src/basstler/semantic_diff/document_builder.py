"""
Builds the document of a comparison.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from functools import cached_property

from basstler.locations import FileSuffix
from basstler.semantic_diff.change_cards import ChangeCards
from basstler.semantic_diff.code_part import CodePart
from basstler.semantic_diff.code_rows import CodeRows, VersionLines
from basstler.semantic_diff.comparison import CommitComparison
from basstler.semantic_diff.document import (
    CardReading,
    MovedFile,
    OtherFile,
    PartCount,
    SectionReading,
    SemanticDiffDocument,
    UnitReading,
)
from basstler.semantic_diff.git_baseline import GitBaseline
from basstler.semantic_diff.reading_order import (
    PlacedCard,
    ReadingOrder,
    ReadingSection,
)
from basstler.semantic_diff.verdicts import (
    FileComparison,
    ReadingReason,
    UnitComparison,
)


@dataclass(frozen=True)
class ChangeDescription:
    """
    What a change is called and where it is discussed.
    """

    title: str
    """
    Its title.
    """

    url: str | None = None
    """
    The page of its pull request, ``None`` for two commits.
    """


@dataclass(frozen=True, eq=False)
class DocumentBuilder:
    """
    Writes a comparison as a document.
    """

    comparison: CommitComparison
    """
    The comparison.
    """

    description: ChangeDescription
    """
    What the change is called.
    """

    def document(self) -> SemanticDiffDocument:
        """
        :return: The document.
        """
        changes = self.comparison.pair.changes
        return SemanticDiffDocument(
            title=self.description.title,
            url=self.description.url,
            base=changes.git.commit_at(changes.base_commit),
            head=changes.git.commit_at(changes.head_commit),
            counts=self.counts(),
            sections=self.sections,
            proven=tuple(
                self.unit_reading(unit)
                for file in self.comparison.files
                for unit in file.units
                if unit.verdict.is_proven
            ),
            moved_files=tuple(
                MovedFile(file.base, file.head) for file in self.moved_files
            ),
            other_files=tuple(
                OtherFile(change.path, change.insertions, change.deletions)
                for change in self.comparison.pair.file_changes
                if FileSuffix.PYTHON
                not in (
                    change.path.suffix,
                    (change.previous_path or change.path).suffix,
                )
            ),
        )

    # what is left to read

    @cached_property
    def sections(self) -> tuple[SectionReading, ...]:
        """
        The sections holding something, those of files that do not parse last.
        """
        placed = ReadingOrder(ChangeCards(self.comparison)).in_order()
        found = [
            SectionReading(
                section.value.title,
                section.value.explanation,
                tuple(
                    self.card_reading(card)
                    for card in placed
                    if card.section is section
                ),
            )
            for section in ReadingSection
        ]
        found.append(
            SectionReading(
                "Files that do not parse",
                "Their changed lines as they stand; nothing is proven about them.",
                tuple(
                    self.unparsed_card(file)
                    for file in self.comparison.unreadable_files
                ),
            )
        )
        return tuple(section for section in found if section.cards)

    def card_reading(self, placed: PlacedCard) -> CardReading:
        """
        :param placed: A card in its place.
        :return: Its part of the document.
        """
        place = placed.card.place
        return CardReading(
            identifier=f"{place.file.as_posix()}:{place.name}",
            name=place.name,
            file=place.file,
            part=placed.card.part,
            depth=placed.depth,
            connection=placed.connection,
            units=tuple(self.unit_reading(unit) for unit in placed.card.units),
        )

    @staticmethod
    def unit_reading(unit: UnitComparison) -> UnitReading:
        """
        :param unit: What is decided about a unit.
        :return: Its part of the document.
        """
        return UnitReading(
            kind=unit.kind,
            name=unit.name if unit.present.defines_name else "",
            is_proven=unit.verdict.is_proven,
            verdict=unit.verdict.kind,
            detail=unit.verdict.detail,
            base_file=unit.base.file if unit.base else None,
            head_file=unit.head.file if unit.head else None,
            base_lines_left=tuple(sorted(unit.left.base)),
            head_lines_left=tuple(sorted(unit.left.head)),
            rows=() if unit.left.is_empty else CodeRows.of_comparison(unit).rows(),
        )

    def unparsed_card(self, file: FileComparison) -> CardReading:
        """
        :param file: A file that does not parse.
        :return: The card of its changed lines.
        """
        version = self.comparison.pair.changes
        left = file.left_unparsed
        texts = [
            (tree.git.file_at(commit, path) or "") if path else ""
            for tree, commit, path in (
                (version, version.base_commit, file.base),
                (version, version.head_commit, file.head),
            )
        ]
        rows = CodeRows(
            VersionLines(tuple(texts[0].split("\n")), left=left.base),
            VersionLines(tuple(texts[1].split("\n")), left=left.head),
        ).rows()
        unit = UnitReading(
            kind="file",
            name="",
            is_proven=False,
            verdict=ReadingReason.NOT_PYTHON,
            base_file=file.base,
            head_file=file.head,
            base_lines_left=tuple(sorted(left.base)),
            head_lines_left=tuple(sorted(left.head)),
            rows=rows,
        )
        return CardReading(
            identifier=file.path.as_posix(),
            name="",
            file=file.path,
            part=CodePart.of_file(file.path),
            depth=0,
            connection="",
            units=(unit,),
        )

    # how much it is

    @property
    def moved_files(self) -> tuple[FileComparison, ...]:
        """
        The files at another path than before.
        """
        return tuple(file for file in self.comparison.files if file.is_moved)

    def counts(self) -> tuple[PartCount, ...]:
        """
        :return: How much is left of each part, beside what git shows.
        """
        git_lines = GitBaseline(self.comparison.pair.changes).changed_lines()
        lines = Counter(CodePart.of_file(file.path) for file in self.moved_files)
        for section in self.sections:
            for card in section.cards:
                lines[card.part] += card.lines_left
        units = Counter(
            (CodePart.of_file(file.path), unit.verdict.is_proven)
            for file in self.comparison.files
            for unit in file.units
        )
        return tuple(
            PartCount(
                part=part,
                git_lines=git_lines[part].with_text,
                git_blank_lines=git_lines[part].blank,
                lines_left=lines[part],
                units_left=units[part, False],
                units_proven=units[part, True],
            )
            for part in CodePart
        )
