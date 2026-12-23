"""
The description of a cut: which part every changed file, definition and line goes into,
read from a TOML file.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from enum import StrEnum
from fnmatch import fnmatchcase
from pathlib import Path

from pydantic import ConfigDict, Field

from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile

DEFINITION_SEPARATOR = "::"
"""
What separates a file's path from the definition within it in a place.
"""


# %% one part


class Judgement(StrEnum):
    """
    What a part asks of its reader.
    """

    DECIDE = "decide"
    """
    It carries a decision the reader has to agree with.
    """

    LOOK = "look"
    """
    It follows from decisions made elsewhere; a look is enough.
    """

    NONE = "none"
    """
    It needs no judgement.
    """


class LinePlacement(ValidatedJSONModel, config=ConfigDict(extra="forbid")):
    """
    Lines of one definition, or a whole definition with a stand-in, given to a part.
    """

    path: str
    """
    The file.
    """

    definition: str = ""
    """
    The dotted name of the definition within the file, empty for a file that is not
    split into definitions.
    """

    first: str | None = None
    """
    Text on the first line placed, ``None`` for the whole definition.
    """

    last: str | None = None
    """
    Text on the last line placed, ``None`` when it is the first line too.
    """

    removed: bool = False
    """
    Whether the lines are ones the pull request removes.
    """

    meanwhile: str | None = None
    """
    The temporary code that stands there from the part :attr:`since` until this part.
    """

    since: str | None = None
    """
    The part from which :attr:`meanwhile` stands there.
    """


class Part(ValidatedJSONModel, config=ConfigDict(extra="forbid")):
    """
    One part of the row, as the description gives it.
    """

    name: str
    """
    The short name other entries refer to the part by.
    """

    title: str
    """
    What it does, as the title of a pull request would say it.
    """

    reason: str
    """
    Why it exists.
    """

    judgement: Judgement
    """
    What it asks of its reader.
    """

    look_at: tuple[str, ...] = ()
    """
    What a reader should look at.
    """

    frees: str = ""
    """
    What can go on once it lands, empty when only the next part can.
    """

    lets_more_go_unread: bool = False
    """
    Whether the tool the change is about tells its user of more files not to read them.
    """

    failing_check: str = ""
    """
    What it fails and why, empty when it passes every check.
    """

    places: tuple[str, ...] = ()
    """
    The files, file patterns and definitions it holds, a definition as
    ``path::Class.method``.
    """

    lines: tuple[LinePlacement, ...] = ()
    """
    The lines it holds of definitions that belong to several parts.
    """


class OpenPart(Part):
    """
    A part that is already open as a pull request of its own, which the source of the cut
    contains.
    """

    source: str = Field(kw_only=True)
    """
    The pull request, as the part's message names it.
    """


# %% the whole description


class PlacementKind(StrEnum):
    """
    How the description names a changed line.
    """

    BY_HAND = "by hand"
    """
    Through its definition or its lines.
    """

    BY_FILE = "by file"
    """
    Through its file, or a pattern matching it.
    """

    BY_USE = "by use"
    """
    An import, which goes where the name it binds is first used.
    """

    NOWHERE = "nowhere"
    """
    Not at all.
    """


@dataclass(frozen=True, kw_only=True)
class Placement:
    """
    The part a changed definition goes into, and how the description names it.
    """

    part_index: int
    """
    The part's position in the row.
    """

    kind: PlacementKind
    """
    How the description names the definition.
    """


class CutDescription(ValidatedJSONModel, config=ConfigDict(extra="forbid")):
    """
    An ordered row of parts.
    """

    source: str
    """
    The change the code comes from, as every part's message names it.
    """

    stop_after: str = ""
    """
    The short name of the last part anything in the change uses, empty when all are used.
    """

    below: tuple[OpenPart, ...] = ()
    """
    The parts the row stands on, each on the one before, read before all others.
    """

    parts: tuple[Part, ...] = Field(alias="part")
    """
    The parts, in the order they are read.
    """

    @classmethod
    def from_file(cls, *, path: Path) -> CutDescription:
        """
        :param path: A description's TOML file.
        :return: The description.
        """
        return cls.from_json(data=tomllib.loads(TextFile(path=path).read()))

    def parts_on(self, *, open_count: int) -> tuple[Part, ...]:
        """
        :param open_count: How many of the pull requests below are still open. They land
            from the lowest up.
        :return: The parts of the open ones, then those of the cut.
        """
        landed_count = len(self.below) - open_count
        return (*self.below[landed_count:], *self.parts)

    def part_index(self, *, name: str) -> int:
        """
        :param name: A part's short name.
        :return: The part's position in the row.
        """
        return [part.name for part in self.parts].index(name)

    def line_placements(
        self, *, path: str, definition: str
    ) -> tuple[tuple[int, LinePlacement], ...]:
        """
        :param path: A changed file.
        :param definition: A definition's dotted name within it.
        :return: Every entry placing lines of the definition, with its part's position.
        """
        return tuple(
            (index, lines)
            for index, part in enumerate(self.parts)
            for lines in part.lines
            if lines.path == path and lines.definition == definition
        )

    def placement(self, *, path: str, definition: str) -> Placement:
        """
        :param path: A changed file.
        :param definition: A definition's dotted name within it.
        :return: Where the most specific entry puts the definition: one naming it, one
            naming a class around it, its file, then the longest pattern matching the
            file; the last part when none does.
        """
        for index, lines in self.line_placements(path=path, definition=definition):
            if lines.first is None:
                return Placement(part_index=index, kind=PlacementKind.BY_HAND)
        names = definition.split(".")
        for length in range(len(names), 0, -1):
            place = path + DEFINITION_SEPARATOR + ".".join(names[:length])
            for index, part in enumerate(self.parts):
                if place in part.places:
                    return Placement(part_index=index, kind=PlacementKind.BY_HAND)
        patterns = sorted(
            (-len(place), index)
            for index, part in enumerate(self.parts)
            for place in part.places
            if DEFINITION_SEPARATOR not in place and fnmatchcase(path, place)
        )
        if patterns:
            return Placement(part_index=patterns[0][1], kind=PlacementKind.BY_FILE)
        return Placement(part_index=len(self.parts) - 1, kind=PlacementKind.NOWHERE)
