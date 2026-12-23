"""
Compares every definition of two commits and says which are proven the same.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import cached_property
from pathlib import PurePosixPath

from basstler.git.commands import GitCommandRunner
from basstler.semantic_diff.commit_pair import CommitPair, FilePair
from basstler.semantic_diff.definition_moves import (
    DefinitionMove,
    MoveConditions,
    MoveFinder,
)
from basstler.semantic_diff.forms import UnitForm
from basstler.semantic_diff.import_changes import ImportComparison
from basstler.semantic_diff.lost_names import LostNames
from basstler.semantic_diff.residue import LinesLeft, UnitResidue
from basstler.semantic_diff.unit_matching import UnitMatch, UnitMatcher
from basstler.semantic_diff.unit_order import UnitOrder
from basstler.semantic_diff.units import SourceUnit, UnitKind
from basstler.semantic_diff.verdicts import (
    FileComparison,
    Proof,
    ReadingReason,
    UnitComparison,
    Verdict,
)

# %% two versions of a file or class


@dataclass(frozen=True)
class ContainerPair:
    """
    A file or class in the two commits.
    """

    base_file: PurePosixPath
    """
    The file in the base.
    """

    head_file: PurePosixPath
    """
    The file in the head.
    """

    base_owner: str = ""
    """
    The path of the class in the base, empty for the file itself.
    """

    head_owner: str = ""
    """
    The path of the class in the head, empty for the file itself.
    """

    is_moved: bool = False
    """
    Whether it is a class that moved to another file.
    """

    def member(self, match: UnitMatch) -> ContainerPair:
        """
        :param match: A class in both.
        :return: The class.
        """
        return ContainerPair(
            self.base_file,
            self.head_file,
            match.base.key.name,
            match.head.key.name,
            self.is_moved,
        )


# %% the comparison


@dataclass(frozen=True, eq=False)
class CommitComparison:
    """
    Compares two commits, definition by definition.
    """

    pair: CommitPair
    """
    The commits, knowing where each moved definition is.
    """

    moves: tuple[DefinitionMove, ...]
    """
    The definitions that moved to another file.
    """

    @classmethod
    def between(
        cls, git: GitCommandRunner, base_commit: str, head_commit: str
    ) -> CommitComparison:
        """
        :param git: The checkout holding both commits.
        :param base_commit: The commit the change starts from.
        :param head_commit: The commit it ends at.
        :return: Their comparison.
        """
        finder = MoveFinder(CommitPair.between(git, base_commit, head_commit))
        return cls(finder.with_successors(), finder.moves)

    @cached_property
    def files(self) -> tuple[FileComparison, ...]:
        """
        Every Python file with something changed, by path.
        """
        changed = [self.compared_file(files) for files in self.pair.file_pairs]
        touched = {files.head for files in self.pair.file_pairs}
        for file in self.pair.head.version.modules:
            if file not in touched and file in self.pair.base.version.modules:
                changed.append(self.compared_file(FilePair(file, file)))
        return tuple(
            sorted(
                (file for file in changed if file.units or file.is_moved),
                key=lambda file: file.path,
            )
        )

    @cached_property
    def moves_by_place(self) -> dict[tuple[bool, PurePosixPath, str], DefinitionMove]:
        """
        Each moved definition, by whether the base's place is meant, file and name.
        """
        return {
            (is_base, unit.file, unit.key.name): move
            for move in self.moves
            for is_base, unit in ((True, move.base), (False, move.head))
        }

    def compared_file(self, files: FilePair) -> FileComparison:
        """
        :param files: A file in the two commits.
        :return: What changed in it.
        """
        units = tuple(self.units_of(files))
        if files.head is not None:
            units = tuple(self.lost_names.added_to(files.head, units))
        return FileComparison(files.base, files.head, units)

    @cached_property
    def lost_names(self) -> LostNames:
        """
        Finds what is still read though it is gone.
        """
        return LostNames(self.pair)

    def units_of(self, files: FilePair) -> Iterator[UnitComparison]:
        """
        :param files: A file in the two commits.
        :return: Each of its units with something changed; a moved definition belongs
            to its new file.
        """
        if files.base is None or files.head is None:
            is_base = files.head is None
            version = (self.pair.base if is_base else self.pair.head).version
            for unit in version.units_of(files.head or files.base).members_of(""):
                yield from self.one_sided(unit, is_base)
            return
        if files.base != files.head or not self.is_same_text(files):
            container = ContainerPair(files.base, files.head)
            yield from ImportComparison(self.pair, files.base, files.head).comparisons()
            yield from self.compared_members(container)
            return
        yield from ImportComparison(self.pair, files.base, files.head).led_elsewhere()

    def is_same_text(self, files: FilePair) -> bool:
        """
        :param files: A file in the two commits.
        :return: Whether its text did not change.
        """
        base = self.pair.base.version.modules[files.base]
        head = self.pair.head.version.modules[files.head]
        return base.source.text == head.source.text

    # units of one commit only

    def one_sided(self, unit: SourceUnit, is_base: bool) -> Iterator[UnitComparison]:
        """
        :param unit: A unit whose file or class in the other commit lacks it.
        :param is_base: Whether it is the base's.
        :return: What is decided about it and, for a class, each unit in it.
        """
        move = self.moves_by_place.get((is_base, unit.file, unit.key.name))
        if move is not None and unit in (move.base, move.head):
            if not is_base:
                yield from self.compared_move(move)
            return
        version = (self.pair.base if is_base else self.pair.head).version
        for inner in version.units_of(unit.file).within(unit):
            yield self.whole(inner, is_base)

    @staticmethod
    def whole(unit: SourceUnit, is_base: bool) -> UnitComparison:
        """
        :param unit: A unit of one commit only.
        :param is_base: Whether it is the base's.
        :return: That all of it is left to read.
        """
        lines = LinesLeft.every_line(unit, is_base)
        if is_base:
            return UnitComparison(unit, None, Verdict(ReadingReason.REMOVED), lines)
        return UnitComparison(None, unit, Verdict(ReadingReason.NEW), lines)

    def compared_move(self, move: DefinitionMove) -> Iterator[UnitComparison]:
        """
        :param move: A definition that moved.
        :return: What is decided about it and, for a class, each unit in it.
        """
        reason = MoveConditions(self.pair, move).why_not_proven()
        base_units = self.pair.base.version.units_of(move.base.file)
        head_units = self.pair.head.version.units_of(move.head.file)
        if reason:
            verdict = Verdict(ReadingReason.MOVE_NOT_PROVEN, reason)
            for unit in base_units.within(move.base):
                yield UnitComparison(
                    unit, None, verdict, LinesLeft.every_line(unit, True)
                )
            for unit in head_units.within(move.head):
                yield UnitComparison(
                    None, unit, verdict, LinesLeft.every_line(unit, False)
                )
            return
        container = ContainerPair(move.base.file, move.head.file, is_moved=True)
        yield from self.compared_units(UnitMatch(move.base, move.head), container, None)

    # units of both commits

    def compared_members(self, container: ContainerPair) -> Iterator[UnitComparison]:
        """
        :param container: A file or class in both commits.
        :return: What is decided about each unit in it that changed, imports aside.
        """
        base = self.pair.base.version.units_of(container.base_file)
        head = self.pair.head.version.units_of(container.head_file)
        matches = UnitMatcher(
            self.pair.base_forms(container.base_file),
            self.pair.head_forms(container.head_file),
            base.members_of(container.base_owner),
            head.members_of(container.head_owner),
        ).matches
        moved = UnitOrder(self.pair.head, self.pair.base, matches).moved()
        for match in matches:
            if match.base is None or match.head is None:
                yield from self.one_sided(
                    match.base or match.head, is_base=match.head is None
                )
                continue
            place = moved.get(match.head.lines.first)
            yield from self.compared_units(match, container, place)

    def compared_units(
        self, match: UnitMatch, container: ContainerPair, order: str | None
    ) -> Iterator[UnitComparison]:
        """
        :param match: A unit in both commits.
        :param container: The file or class holding it.
        :param order: What its new place among the others may matter for, empty when it
            does not matter, ``None`` when it kept its place.
        :return: What is decided about it and, for a class, each unit in it.
        """
        base, head = match.base, match.head
        if order:
            verdict = Verdict(ReadingReason.ORDER, order)
            units = (
                self.pair.base.version.units_of(base.file).within(base),
                self.pair.head.version.units_of(head.file).within(head),
            )
            for number, unit in enumerate((*units[0], *units[1])):
                is_base = number < len(units[0])
                yield UnitComparison(
                    unit if is_base else None,
                    None if is_base else unit,
                    verdict,
                    LinesLeft.every_line(unit, is_base),
                )
            return
        found = self.compared(base, head, container)
        if found is not None:
            yield found
        elif order is not None or container.is_moved:
            kind = Proof.MOVED if container.is_moved else Proof.REORDERED
            yield UnitComparison(base, head, Verdict(kind))
        if head.key.kind is UnitKind.CLASS and base.key.kind is UnitKind.CLASS:
            yield from self.compared_members(container.member(match))

    def compared(
        self, base: SourceUnit, head: SourceUnit, container: ContainerPair
    ) -> UnitComparison | None:
        """
        :param base: A unit of the base.
        :param head: The same in the head.
        :param container: The file or class holding it.
        :return: What is decided about it, ``None`` when its text is the same.
        """
        is_same_text = base.stripped_lines == head.stripped_lines
        if is_same_text and not container.is_moved:
            return None
        base_forms = self.pair.base_forms(base.file)
        head_forms = self.pair.head_forms(head.file)
        before, after = base_forms.form(base), head_forms.form(head)
        if before == after:
            if is_same_text:
                return None
            return self.compared_spelling(base, head, container)
        if before.code == after.code:
            kind = ReadingReason.TEXT_CHANGED
        elif self.is_same_leniently(base, head):
            return UnitComparison(base, head, Verdict(Proof.LOCAL_NAMES))
        elif is_same_text:
            kind = ReadingReason.MEANING
        elif container.is_moved:
            kind = ReadingReason.MOVED_AND_CHANGED
        else:
            kind = ReadingReason.CHANGED
        residue = UnitResidue.of_units(base_forms, base, head_forms, head)
        return UnitComparison(base, head, Verdict(kind), residue.lines_left)

    def is_same_leniently(self, base: SourceUnit, head: SourceUnit) -> bool:
        """
        :param base: A unit of the base.
        :param head: The same in the head.
        :return: Whether they are equal but for the names of local variables and how
            arguments are passed.
        """
        before: UnitForm = self.pair.base_forms(base.file, is_lenient=True).form(base)
        after: UnitForm = self.pair.head_forms(head.file, is_lenient=True).form(head)
        return before == after

    def compared_spelling(
        self, base: SourceUnit, head: SourceUnit, container: ContainerPair
    ) -> UnitComparison:
        """
        :param base: A unit of the base.
        :param head: The same in the head, doing the same and written otherwise.
        :param container: The file or class holding it.
        :return: That it is proven, unless a name it spells otherwise is reached as text.
        """
        spelled = self.names_in(base.nodes) ^ self.names_in(head.nodes)
        reached = self.pair.base.reach.any_reached(
            spelled
        ) or self.pair.head.reach.any_reached(spelled)
        if reached:
            residue = UnitResidue.of_units(
                self.pair.base_forms(base.file),
                base,
                self.pair.head_forms(head.file),
                head,
            )
            verdict = Verdict(ReadingReason.SPELLED_IN_TEXT, reached)
            return UnitComparison(base, head, verdict, residue.lines_left)
        if container.is_moved:
            return UnitComparison(base, head, Verdict(Proof.MOVED))
        kind = Proof.SPELLING if spelled else Proof.LAYOUT
        return UnitComparison(base, head, Verdict(kind))

    @staticmethod
    def names_in(nodes: Iterable[ast.stmt]) -> frozenset[str]:
        """
        :param nodes: Statements.
        :return: Every name and attribute in them.
        """
        return frozenset(
            part.id if isinstance(part, ast.Name) else part.attr
            for node in nodes
            for part in ast.walk(node)
            if isinstance(part, (ast.Name, ast.Attribute))
        )

    # files that do not parse

    @cached_property
    def unreadable_files(self) -> tuple[FileComparison, ...]:
        """
        The changed Python files one of whose versions does not parse, each as one unit.
        """
        found: list[FileComparison] = []
        for versions in self.pair.changes.file_versions(
            frozenset(change.path for change in self.pair.python_changes)
        ):
            base = versions.previous_path or versions.path
            if self.pair.is_readable(base, versions.path):
                continue
            before = (versions.base_text or "").split("\n")
            after = (versions.head_text or "").split("\n")
            found.append(
                FileComparison(
                    None if versions.base_text is None else base,
                    None if versions.head_text is None else versions.path,
                    (),
                    self.differing(before, after),
                )
            )
        return tuple(found)

    @staticmethod
    def differing(base: list[str], head: list[str]) -> LinesLeft:
        """
        :param base: The lines of a file in the base.
        :param head: Its lines in the head.
        :return: Those that differ and are not blank.
        """
        matcher = SequenceMatcher(None, base, head, autojunk=False)
        before: set[int] = set()
        after: set[int] = set()
        for tag, base_start, base_end, head_start, head_end in matcher.get_opcodes():
            if tag != "equal":
                before |= {
                    n + 1 for n in range(base_start, base_end) if base[n].strip()
                }
                after |= {n + 1 for n in range(head_start, head_end) if head[n].strip()}
        return LinesLeft(frozenset(before), frozenset(after))
