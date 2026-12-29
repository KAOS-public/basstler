"""
Finding the class attributes a pull request moves from one class into another, under
their own names, as renames of their dotted paths.
"""

from __future__ import annotations

import ast
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass

from basstler.class_property import classproperty
from basstler.git.commit_range import FileVersions
from basstler.github.pull_request_changes import PullRequestChanges
from basstler.locations import FileSuffix
from basstler.review_triage.class_behaviour import (
    AttributeReadSearch,
    ClassBehaviour,
    ClassVersion,
)
from basstler.review_triage.commit_tree import CommitModules
from basstler.review_triage.definition_moves import DefinitionMoveDetection
from basstler.review_triage.member_resolver import MemberResolver
from basstler.review_triage.module_moves import ModuleMoveDetection
from basstler.review_triage.python_source import PythonSource
from basstler.review_triage.rename_sources import RenameSource
from basstler.review_triage.renames import (
    AttributeMove,
    ClassAttribute,
    ModuleMember,
    RenameDecisions,
    RenameMap,
)

# %% the classes a pull request changes


@dataclass(frozen=True, kw_only=True)
class ClassChange:
    """
    A module's top-level class the head commit defines, with its base version.
    """

    base: ClassVersion | None
    """
    The class the base commit defines, ``None`` where it defines none.
    """

    head: ClassVersion
    """
    The class the head commit defines.
    """

    @property
    def lost(self) -> frozenset[str]:
        """
        The names its base version assigns and its head version no longer binds.
        """
        if self.base is None:
            return frozenset()
        return frozenset(self.base.assignments.keys() - self.head.scope.bindings.keys())

    @property
    def gained(self) -> frozenset[str]:
        """
        The names its head version assigns and its base version did not bind.
        """
        if self.base is None:
            return frozenset(self.head.assignments)
        return frozenset(self.head.assignments.keys() - self.base.scope.bindings.keys())


@dataclass(frozen=True, kw_only=True)
class ClassChangeReader:
    """
    Reads the classes a pull request's files define.
    """

    base: MemberResolver
    """
    What the base commit's names refer to.
    """

    head: MemberResolver
    """
    What the head commit's names refer to.
    """

    def class_changes(self, *, change: FileVersions) -> Iterator[ClassChange]:
        """
        :param change: A file the pull request changes.
        :return: Each top-level class its head version defines, none for a file that is
            no Python module or has a version that does not parse.
        """
        if (
            change.path.suffix != FileSuffix.PYTHON
            or change.head_text is None
            or not PythonSource.every_version_parses(change=change)
        ):
            return
        base_module = self.base.modules.module_path(
            path=change.previous_path or change.path
        )
        head_module = self.head.modules.module_path(path=change.path)
        for statement in PythonSource.from_text(text=change.head_text).tree.body:
            if not isinstance(statement, ast.ClassDef):
                continue
            head = ClassVersion.from_member(
                member=ModuleMember(module=head_module, member_name=statement.name),
                resolver=self.head,
            )
            if head is None:
                continue
            yield ClassChange(
                base=ClassVersion.from_member(
                    member=ModuleMember(module=base_module, member_name=statement.name),
                    resolver=self.base,
                ),
                head=head,
            )


# %% one attribute and the classes it may move between


@dataclass(frozen=True, kw_only=True)
class PossibleMove:
    """
    An attribute one class loses and another gains under the same name.
    """

    name: str
    """
    The attribute's name.
    """

    source: ClassVersion
    """
    The class losing it, as the base commit defines it.
    """

    remaining: ClassVersion
    """
    The class losing it, as the head commit defines it.
    """

    destination: ClassVersion
    """
    The class gaining it, as the head commit defines it.
    """

    def attribute_move(self, *, found_by: RenameSource) -> AttributeMove:
        """
        :param found_by: The rename source finding it.
        :return: The move of the attribute between the two classes.
        """
        return AttributeMove.from_attribute(
            attribute=ClassAttribute(
                owner=self.source.member, attribute_name=self.name
            ),
            new_owner=self.destination.member,
            found_by=found_by,
        )

    def is_proven(self, *, moves: RenameMap, reads: AttributeReadSearch) -> bool:
        """
        :param moves: The pull request's module, definition and attribute moves.
        :param reads: Where the head commit reads attributes.
        :return: Whether reading the attribute from the new class gives what reading it
            from the old one gave.
        """
        return self.keeps_value(moves=moves) and self.keeps_behaviour(
            moves=moves, reads=reads
        )

    def keeps_value(self, *, moves: RenameMap) -> bool:
        """
        :param moves: As in :meth:`is_proven`.
        :return: Whether both classes assign it the same value, which the new one
            assigns no other name: that would make one an alias of the other.
        """
        values = {
            name: self.destination.proven_value(name=name, renames=RenameMap())
            for name in self.destination.assignments
        }
        value = values.pop(self.name)
        return (
            value is not None
            and value not in values.values()
            and value == self.source.proven_value(name=self.name, renames=moves)
        )

    def keeps_behaviour(self, *, moves: RenameMap, reads: AttributeReadSearch) -> bool:
        """
        :param moves: As in :meth:`is_proven`.
        :param reads: As in :meth:`is_proven`.
        :return: Whether the new class gives the attribute what the old one gave, other
            than what the head commit never reads from the new class, by methods that
            read none of either class's own attributes from an unproven place.
        """
        given = ClassBehaviour.from_class(version=self.source, renames=moves)
        still_given = ClassBehaviour.from_class(
            version=self.destination, renames=RenameMap()
        )
        if given is None or still_given is None:
            return False
        missing = given.missing_from(successor=still_given)
        own_names = self.source.assignments.keys() | self.destination.assignments.keys()
        if missing is None or still_given.names_read & own_names:
            return False
        return all(
            reads.is_read_only_outside(
                name=name,
                owner=self.destination.member,
                former_owner=self.remaining.member,
            )
            for name in sorted(missing)
        )


# %% detection


@dataclass(frozen=True, kw_only=True)
class AttributeMoveDetection(RenameSource):
    """
    Detects a class attribute that leaves a class the head commit keeps and that another
    class gains under the same name, as a rename of its dotted path, when only that
    class gives what the old one gave.
    """

    @classproperty
    def finds_moves(cls) -> bool:
        """
        :meth:`RenameSource.finds_moves`: a moved attribute keeps its name.
        """
        return True

    @classproperty
    def label(cls) -> str:
        return "attribute move"

    def decisions(self, *, changes: PullRequestChanges) -> RenameDecisions:
        head = MemberResolver(modules=CommitModules(tree=changes.commits.head_tree))
        reader = ClassChangeReader(
            base=MemberResolver(modules=CommitModules(tree=changes.commits.base_tree)),
            head=head,
        )
        candidates = self.possible_moves(
            class_changes=[
                class_change
                for change in changes.files
                for class_change in reader.class_changes(change=change)
            ]
        )
        other_moves = [
            ModuleMoveDetection().decisions(changes=changes),
            DefinitionMoveDetection().decisions(changes=changes),
        ]
        reads = AttributeReadSearch(resolver=head)
        assumed = self.unambiguous(candidates=candidates)
        proven = self.proven_moves(
            candidates=candidates, assumed=assumed, others=other_moves, reads=reads
        )
        while not {move.name for move in assumed} <= {move.name for move in proven}:
            assumed = proven
            proven = self.proven_moves(
                candidates=proven, assumed=assumed, others=other_moves, reads=reads
            )
        return self.accepted(moves=proven)

    @staticmethod
    def possible_moves(*, class_changes: list[ClassChange]) -> tuple[PossibleMove, ...]:
        """
        :param class_changes: The classes a pull request changes.
        :return: Each pair of a class losing a name and one gaining it, by the name.
        """
        gaining: dict[str, list[ClassChange]] = {}
        for class_change in class_changes:
            for name in class_change.gained:
                gaining.setdefault(name, []).append(class_change)
        return tuple(
            PossibleMove(
                name=name,
                source=losing.base,
                remaining=losing.head,
                destination=gainer.head,
            )
            for losing in class_changes
            for name in sorted(losing.lost)
            for gainer in gaining.get(name, [])
        )

    @staticmethod
    def unambiguous(
        *, candidates: tuple[PossibleMove, ...]
    ) -> tuple[PossibleMove, ...]:
        """
        :param candidates: Possible moves.
        :return: Those of a name no other of them moves.
        """
        counts = Counter(candidate.name for candidate in candidates)
        return tuple(
            candidate for candidate in candidates if counts[candidate.name] == 1
        )

    def proven_moves(
        self,
        *,
        candidates: tuple[PossibleMove, ...],
        assumed: tuple[PossibleMove, ...],
        others: list[RenameDecisions],
        reads: AttributeReadSearch,
    ) -> tuple[PossibleMove, ...]:
        """
        :param candidates: Possible moves.
        :param assumed: The moves the values of other attributes may follow.
        :param others: The pull request's moves of modules and definitions.
        :param reads: Where the head commit reads attributes.
        :return: The candidates proven under those moves, each the only one of its name.
        """
        moves = RenameMap.from_decisions(
            decisions=[*others, self.accepted(moves=assumed)]
        )
        return self.unambiguous(
            candidates=tuple(
                candidate
                for candidate in candidates
                if candidate.is_proven(moves=moves, reads=reads)
            )
        )

    def accepted(self, *, moves: tuple[PossibleMove, ...]) -> RenameDecisions:
        """
        :param moves: Possible moves.
        :return: The decision accepting them, by the attribute's name.
        """
        return RenameDecisions(
            accepted=tuple(
                move.attribute_move(found_by=self)
                for move in sorted(moves, key=lambda move: move.name)
            )
        )
