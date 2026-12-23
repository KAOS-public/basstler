"""
What the comparison says about each unit: proven the same and how, or left to read and
why.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import PurePosixPath

from basstler.semantic_diff.residue import LinesLeft
from basstler.semantic_diff.units import SourceUnit, UnitKind

# %% the two kinds of verdict


class Proof(StrEnum):
    """
    Why a unit whose lines changed does the same, in the words of the page.
    """

    LAYOUT = "Only the layout changed"
    """
    Line breaks, spaces, quotes or brackets.
    """

    SPELLING = "Only how names are spelled changed; each still means the same thing"
    """
    The same definitions reached through other imports, or under their new place.
    """

    LOCAL_NAMES = "Only names of local variables, or how arguments are passed, changed"
    """
    Local variables renamed throughout a function, or an argument given by its name.
    """

    MOVED = "Moved, and otherwise the same"
    """
    The definition is in another file and nothing can tell.
    """

    REORDERED = "Only its place in the file changed"
    """
    The definitions it passed do not use each other while the file loads.
    """

    IMPORT_SAME = "The import gives the same names as before"
    """
    Each name the statement binds means what it meant.
    """

    IMPORT_ADDED = "The added import changes nothing for the code that was there"
    """
    The name was free, and loading what it names does nothing new.
    """

    IMPORT_REMOVED = "The removed import was no longer used"
    """
    No code reads the name, and what it loaded is loaded anyway or did nothing.
    """


class ReadingReason(StrEnum):
    """
    Why a unit is left to read, in the words of the page.
    """

    NEW = "New"
    """
    The base has nothing like it.
    """

    REMOVED = "Removed"
    """
    The head has nothing like it.
    """

    CHANGED = "Its code changed"
    """
    Both commits have it, and it does not do the same.
    """

    TEXT_CHANGED = "Only its comments or documentation changed"
    """
    The code is proven the same, the words around it are not.
    """

    MOVED_AND_CHANGED = "Moved and changed; only what changed is shown"
    """
    The move is proven harmless, the change in it is not.
    """

    MOVE_NOT_PROVEN = "Moved, and the move may matter"
    """
    A condition for a harmless move does not hold.
    """

    ORDER = "Moved within the file, and the order may matter"
    """
    What it passed may use it while the file loads, or do something then.
    """

    IMPORT = "The import may matter"
    """
    A name means something else, or loading what it names does something.
    """

    MEANING = "Its text is the same, but a name in it now means something else"
    """
    Something elsewhere was moved, removed or replaced.
    """

    SPELLED_IN_TEXT = "Spelled another way, and code elsewhere reaches the name as text"
    """
    A patched attribute or a name built at run time may depend on the spelling.
    """

    FILE_MOVED = "The file moved"
    """
    Whoever imports it from outside the project must follow.
    """

    NOT_PYTHON = "The file does not parse as Python"
    """
    Its changed lines are shown as git has them.
    """


@dataclass(frozen=True)
class Verdict:
    """
    What is decided about one unit.
    """

    kind: Proof | ReadingReason
    """
    The proof, or the reason to read it.
    """

    detail: str = ""
    """
    What the sentence leaves out, such as the name that decided.
    """

    @property
    def is_proven(self) -> bool:
        """
        Whether it is proven the same.
        """
        return isinstance(self.kind, Proof)

    @property
    def sentence(self) -> str:
        """
        The verdict in words.
        """
        return f"{self.kind}: {self.detail}" if self.detail else str(self.kind)


# %% what is decided


@dataclass(frozen=True)
class UnitComparison:
    """
    One unit whose lines or meaning changed.
    """

    base: SourceUnit | None
    """
    The unit in the base, ``None`` when it is new.
    """

    head: SourceUnit | None
    """
    The unit in the head, ``None`` when it is removed.
    """

    verdict: Verdict
    """
    What is decided about it.
    """

    left: LinesLeft = LinesLeft()
    """
    The lines left to read.
    """

    @property
    def present(self) -> SourceUnit:
        """
        The unit in the head, or in the base when the head has none.
        """
        return self.head or self.base

    @property
    def kind(self) -> UnitKind:
        """
        What the unit is.
        """
        return self.present.key.kind

    @property
    def name(self) -> str:
        """
        Its path within its file.
        """
        return self.present.key.name


@dataclass(frozen=True)
class FileComparison:
    """
    One Python file the change touches, or whose names mean something else.
    """

    base: PurePosixPath | None
    """
    Its path in the base, ``None`` when it is new.
    """

    head: PurePosixPath | None
    """
    Its path in the head, ``None`` when it is removed.
    """

    units: tuple[UnitComparison, ...]
    """
    Its units whose lines or meaning changed, in the order of the head.
    """

    left_unparsed: LinesLeft = LinesLeft()
    """
    The lines left to read of a file that does not parse, which has no units.
    """

    @property
    def path(self) -> PurePosixPath:
        """
        Its path in the head, or in the base when the head has none.
        """
        return self.head or self.base

    @property
    def is_moved(self) -> bool:
        """
        Whether both commits have it, at different paths.
        """
        return (
            self.base is not None and self.head is not None and self.base != self.head
        )
