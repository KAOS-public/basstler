"""
One changed file as every part of a row leaves it.
"""

from __future__ import annotations

import difflib
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property

from cut_description import CutDescription, LinePlacement, Placement, PlacementKind
from import_block import ImportBlock
from source_units import SourceUnits, Unit, UnitName

# %% lines given to a part by their text


@dataclass(frozen=True, kw_only=True)
class PlacedLines:
    """
    Lines of a unit an entry of the description gives to a part.
    """

    part_index: int
    """
    The part's position in the row.
    """

    entry: LinePlacement
    """
    The entry.
    """

    positions: range
    """
    Where the lines are in the unit's version, empty when the entry's text is not there.
    """

    @classmethod
    def from_entry(
        cls, *, part_index: int, entry: LinePlacement, lines: tuple[str, ...]
    ) -> PlacedLines:
        """
        :param part_index: The part's position in the row.
        :param entry: An entry of the description.
        :param lines: The version of the unit it is looked for in.
        :return: The lines the entry gives to the part.
        """
        if entry.first is None:
            return cls(
                part_index=part_index, entry=entry, positions=range(0, len(lines))
            )
        start = cls.position_of(text=entry.first, lines=lines, after=-1)
        if start is None:
            return cls(part_index=part_index, entry=entry, positions=range(0))
        end = (
            start
            if entry.last is None
            else cls.position_of(text=entry.last, lines=lines, after=start)
        )
        return cls(
            part_index=part_index,
            entry=entry,
            positions=range(0) if end is None else range(start, end + 1),
        )

    @staticmethod
    def position_of(*, text: str, lines: tuple[str, ...], after: int) -> int | None:
        """
        :param text: An entry's text.
        :param lines: The version of the unit it is looked for in.
        :param after: The line it has to stand below.
        :return: The first line that is exactly the text, else the first one holding
            it, ``None`` when none does.
        """
        below = range(after + 1, len(lines))
        exact = next((index for index in below if lines[index] == text), None)
        if exact is not None:
            return exact
        return next((index for index in below if text in lines[index]), None)


# %% one unit in two versions


@dataclass(frozen=True, kw_only=True)
class UnitChange:
    """
    A unit as the base and the head hold it.
    """

    name: str
    """
    The unit's name.
    """

    base: tuple[str, ...] | None
    """
    Its lines in the base, ``None`` when the pull request adds it.
    """

    head: tuple[str, ...] | None
    """
    Its lines in the head, ``None`` when the pull request removes it.
    """

    placement: Placement
    """
    Where the description puts it.
    """

    entries: tuple[tuple[int, LinePlacement], ...] = ()
    """
    The entries placing its lines, each with its part's position.
    """

    since: tuple[int, ...] = ()
    """
    For each entry, the position of the part its stand-in starts at.
    """

    @cached_property
    def placed_lines(self) -> tuple[PlacedLines, ...]:
        """
        The lines each entry gives to its part.
        """
        return tuple(
            PlacedLines.from_entry(
                part_index=index,
                entry=entry,
                lines=(self.base if entry.removed else self.head) or (),
            )
            for index, entry in self.entries
        )

    @property
    def missing_entries(self) -> tuple[LinePlacement, ...]:
        """
        The entries whose text the unit does not hold.
        """
        return tuple(
            placed.entry for placed in self.placed_lines if not placed.positions
        )

    def part_of(self, *, position: int, removed: bool) -> int | None:
        """
        :param position: A line of the unit.
        :param removed: Whether it is a line of the base.
        :return: The part an entry gives the line to, ``None`` when none does.
        """
        return next(
            (
                placed.part_index
                for placed in self.placed_lines
                if placed.entry.first is not None
                and placed.entry.removed == removed
                and position in placed.positions
            ),
            None,
        )

    def stand_ins(self, *, position: int, after_part: int) -> Iterator[str]:
        """
        :param position: A line of the head.
        :param after_part: The position of the part the file is read after.
        :return: The temporary lines standing where the line will be.
        """
        for placed, since in zip(self.placed_lines, self.since, strict=True):
            if (
                placed.entry.meanwhile is not None
                and placed.positions
                and placed.positions.start == position
                and since <= after_part < placed.part_index
            ):
                yield from placed.entry.meanwhile.removesuffix("\n").splitlines()

    def arrival(self, *, position: int) -> int:
        """
        :param position: A line of the head.
        :return: The first part that puts the line, or its stand-in, there.
        """
        starts = [
            since
            for placed, since in zip(self.placed_lines, self.since, strict=True)
            if placed.entry.meanwhile is not None and position in placed.positions
        ]
        own = self.part_of(position=position, removed=False)
        return min([self.placement.part_index if own is None else own, *starts])

    def lines_after(self, *, part: int) -> tuple[str, ...]:
        """
        :param part: A part's position in the row.
        :return: The unit's lines once that part is in.
        """
        base = self.base or ()
        head = self.head or ()
        lines: list[str] = []
        matcher = difflib.SequenceMatcher(a=base, b=head, autojunk=False)
        for tag, base_start, base_end, head_start, head_end in matcher.get_opcodes():
            if tag == "equal":
                lines.extend(head[head_start:head_end])
                continue
            leaving = min(
                (
                    self.arrival(position=position)
                    for position in range(head_start, head_end)
                ),
                default=self.placement.part_index,
            )
            for position in range(base_start, base_end):
                own = self.part_of(position=position, removed=True)
                if part < (leaving if own is None else own):
                    lines.append(base[position])
            for position in range(head_start, head_end):
                lines.extend(self.stand_ins(position=position, after_part=part))
                own = self.part_of(position=position, removed=False)
                if (self.placement.part_index if own is None else own) <= part:
                    lines.append(head[position])
        return tuple(lines)

    @cached_property
    def changed_line_count(self) -> int:
        """
        How many lines the pull request adds to and removes from it.
        """
        matcher = difflib.SequenceMatcher(
            a=self.base or (), b=self.head or (), autojunk=False
        )
        return sum(
            base_end - base_start + head_end - head_start
            for tag, base_start, base_end, head_start, head_end in matcher.get_opcodes()
            if tag != "equal"
        )

    @property
    def last_part(self) -> int:
        """
        The position of the last part that changes the unit.
        """
        return max(
            [
                self.placement.part_index,
                *(
                    placed.part_index
                    for placed in self.placed_lines
                    if placed.positions
                ),
            ]
        )

    @property
    def kind(self) -> PlacementKind:
        """
        How the description names its changed lines.
        """
        if self.missing_entries:
            return PlacementKind.NOWHERE
        if self.name.partition("#")[0] == UnitName.IMPORTS:
            return PlacementKind.BY_USE
        return PlacementKind.BY_HAND if self.entries else self.placement.kind


# %% the file


@dataclass(frozen=True, kw_only=True)
class FileCut:
    """
    A changed file with the part each of its units goes into.
    """

    path: str
    """
    The file.
    """

    base_text: str | None
    """
    Its content in the base, ``None`` when the pull request adds it.
    """

    head_text: str | None
    """
    Its content in the head, ``None`` when the pull request removes it.
    """

    description: CutDescription
    """
    The description of the cut.
    """

    @property
    def is_python(self) -> bool:
        """
        Whether it is a Python module.
        """
        return self.path.endswith(".py")

    def units_of(self, *, text: str | None) -> tuple[Unit, ...]:
        """
        :param text: One version of the file, ``None`` when it does not exist.
        :return: Its units.
        """
        if text is None:
            return ()
        return SourceUnits(text=text, is_python=self.is_python).units()

    @cached_property
    def unit_changes(self) -> tuple[UnitChange, ...]:
        """
        The file's units, those of both versions paired by name, in the head's order.
        """
        base = self.units_of(text=self.base_text)
        head = self.units_of(text=self.head_text)
        matcher = difflib.SequenceMatcher(
            a=[unit.name for unit in base],
            b=[unit.name for unit in head],
            autojunk=False,
        )
        changes: list[UnitChange] = []
        for tag, base_start, base_end, head_start, head_end in matcher.get_opcodes():
            if tag == "equal":
                changes.extend(
                    self.unit_change(base=before, head=after)
                    for before, after in zip(
                        base[base_start:base_end],
                        head[head_start:head_end],
                        strict=True,
                    )
                )
                continue
            changes.extend(
                self.unit_change(base=unit, head=None)
                for unit in base[base_start:base_end]
            )
            changes.extend(
                self.unit_change(base=None, head=unit)
                for unit in head[head_start:head_end]
            )
        return self.with_followers_placed(changes=changes)

    def unit_change(self, *, base: Unit | None, head: Unit | None) -> UnitChange:
        """
        :param base: The unit in the base, if it is there.
        :param head: The unit in the head, if it is there.
        :return: The unit with its place.
        """
        name = (head or base).name
        entries = self.description.line_placements(path=self.path, definition=name)
        placement = self.description.placement(path=self.path, definition=name)
        return UnitChange(
            name=name,
            base=None if base is None else base.lines,
            head=None if head is None else head.lines,
            placement=placement,
            entries=entries,
            since=tuple(
                index
                if entry.since is None
                else self.description.part_index(name=entry.since)
                for index, entry in entries
            ),
        )

    def with_followers_placed(
        self, *, changes: list[UnitChange]
    ) -> tuple[UnitChange, ...]:
        """
        :param changes: The file's units, each with its own place.
        :return: Them with each section header, and the module's documentation and
            imports in a new file, put where the first unit below it is.
        """
        placed: list[UnitChange] = []
        for position, change in enumerate(changes):
            followed: list[UnitChange] = []
            if change.name.lstrip().startswith("# %%"):
                for later in changes[position + 1 :]:
                    if later.name.lstrip().startswith("# %%"):
                        break
                    followed.append(later)
            elif self.base_text is None and change.name in (
                UnitName.DOCUMENTATION,
                UnitName.IMPORTS,
            ):
                followed = [
                    later
                    for later in changes
                    if not later.name.startswith(("<", "# %%"))
                ]
            if not followed or change.placement.kind == PlacementKind.BY_HAND:
                placed.append(change)
                continue
            first = min(followed, key=lambda later: later.placement.part_index)
            placed.append(
                UnitChange(
                    name=change.name,
                    base=change.base,
                    head=change.head,
                    placement=first.placement,
                )
            )
        return tuple(placed)

    @cached_property
    def last_part(self) -> int:
        """
        The position of the last part that changes the file, the file's own when only
        its imports change.
        """
        return max(
            (
                unit.last_part
                for unit in self.unit_changes
                if unit.base != unit.head and unit.name != UnitName.IMPORTS
            ),
            default=self.description.placement(
                path=self.path, definition=""
            ).part_index,
        )

    def text_after(self, *, part: int) -> str | None:
        """
        :param part: A part's position in the row.
        :return: The file once that part is in, not formatted yet, ``None`` when it
            does not exist then.
        """
        if part >= self.last_part:
            return self.head_text
        lines: list[str] = []
        body: list[str] = []
        imports_at: int | None = None
        for unit in self.unit_changes:
            if unit.name == UnitName.IMPORTS:
                imports_at = len(lines)
                continue
            after = unit.lines_after(part=part)
            lines.extend(after)
            body.extend(after)
        if self.base_text is None and not any(line.strip() for line in lines):
            return None
        if self.is_python and imports_at is not None:
            lines[imports_at:imports_at] = [
                "",
                *self.imports_for(body="\n".join(body)).splitlines(),
            ]
        return "\n".join(lines) + "\n"

    def imports_for(self, *, body: str) -> str:
        """
        :param body: The module as it stands, without its imports.
        :return: The import statements it needs.
        """
        base = self.import_block(text=self.base_text)
        head = self.import_block(text=self.head_text)
        unused = [
            frozenset(block.aliases.values())
            - ImportBlock.used_names(text=self.body_of(text=text))
            for block, text in ((base, self.base_text), (head, self.head_text))
            if text is not None
        ]
        return base.serving(
            head=head, body=body, always_kept=frozenset().union(*unused)
        ).text

    def import_block(self, *, text: str | None) -> ImportBlock:
        """
        :param text: One version of the module.
        :return: The import statements at its top.
        """
        return ImportBlock.from_text(
            text="\n".join(
                line
                for unit in self.units_of(text=text)
                if unit.name == UnitName.IMPORTS
                for line in unit.lines
            )
        )

    def body_of(self, *, text: str) -> str:
        """
        :param text: One version of the module.
        :return: It without the import statements at its top.
        """
        return "\n".join(
            line
            for unit in self.units_of(text=text)
            if unit.name != UnitName.IMPORTS
            for line in unit.lines
        )

    def lines_by_kind(self) -> Counter[PlacementKind]:
        """
        :return: How many changed lines the description names in each way.
        """
        counts: Counter[PlacementKind] = Counter()
        for unit in self.unit_changes:
            counts[unit.kind] += unit.changed_line_count
        return counts
