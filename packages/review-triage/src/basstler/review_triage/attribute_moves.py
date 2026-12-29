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
    A module's top-level class the head commit defines, with its version in the base
    commit.
    """

    class_in_base_commit: ClassVersion | None
    """
    The class the base commit defines, ``None`` where it defines none.
    """

    class_in_head_commit: ClassVersion
    """
    The class the head commit defines.
    """

    @property
    def lost_attribute_names(self) -> frozenset[str]:
        """
        The attributes the class assigns in the base commit and lacks in the head
        commit.
        """
        if self.class_in_base_commit is None:
            return frozenset()
        return frozenset(
            self.class_in_base_commit.assigned_values.keys()
            - self.class_in_head_commit.body_scope.bindings.keys()
        )

    @property
    def gained_attribute_names(self) -> frozenset[str]:
        """
        The attributes the class assigns in the head commit and lacks in the base
        commit.
        """
        assigned_names = frozenset(self.class_in_head_commit.assigned_values)
        if self.class_in_base_commit is None:
            return assigned_names
        return assigned_names - self.class_in_base_commit.body_scope.bindings.keys()


@dataclass(frozen=True, kw_only=True)
class ClassChangeReader:
    """
    Reads the classes a pull request's files define.
    """

    base_commit_resolver: MemberResolver
    """
    What the base commit's names refer to.
    """

    head_commit_resolver: MemberResolver
    """
    What the head commit's names refer to.
    """

    def read_class_changes(self, *, change: FileVersions) -> Iterator[ClassChange]:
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
        module_in_base_commit = self.base_commit_resolver.modules.module_path(
            path=change.previous_path or change.path
        )
        module_in_head_commit = self.head_commit_resolver.modules.module_path(
            path=change.path
        )
        for statement in PythonSource.from_text(text=change.head_text).tree.body:
            if not isinstance(statement, ast.ClassDef):
                continue
            class_in_head_commit = ClassVersion.from_member(
                module_member=ModuleMember(
                    module=module_in_head_commit, member_name=statement.name
                ),
                member_resolver=self.head_commit_resolver,
            )
            if class_in_head_commit is None:
                continue
            yield ClassChange(
                class_in_base_commit=ClassVersion.from_member(
                    module_member=ModuleMember(
                        module=module_in_base_commit, member_name=statement.name
                    ),
                    member_resolver=self.base_commit_resolver,
                ),
                class_in_head_commit=class_in_head_commit,
            )


# %% one attribute and the classes it may move between


@dataclass(frozen=True, kw_only=True)
class PossibleAttributeMove:
    """
    An attribute one class loses and another gains under the same name.
    """

    attribute_name: str
    """
    The name both classes give the attribute.
    """

    old_class_in_base_commit: ClassVersion
    """
    The class losing the attribute, which the base commit still gives it.
    """

    old_class_in_head_commit: ClassVersion
    """
    The class losing the attribute, once it is gone.
    """

    new_class_in_head_commit: ClassVersion
    """
    The class gaining the attribute.
    """

    def build_attribute_move(self, *, found_by: RenameSource) -> AttributeMove:
        """
        :param found_by: The rename source finding it.
        :return: The move of the attribute between the two classes.
        """
        return AttributeMove.from_attribute(
            attribute=ClassAttribute(
                owner=self.old_class_in_base_commit.module_member,
                attribute_name=self.attribute_name,
            ),
            new_owner=self.new_class_in_head_commit.module_member,
            found_by=found_by,
        )

    def is_proven(
        self, *, known_moves: RenameMap, attribute_read_search: AttributeReadSearch
    ) -> bool:
        """
        :param known_moves: The pull request's module, definition and attribute moves.
        :param attribute_read_search: Finds where the head commit reads attributes.
        :return: Whether reading the attribute from the new class gives what reading it
            from the old one gave.
        """
        return self.keeps_value(known_moves=known_moves) and self.keeps_behaviour(
            known_moves=known_moves, attribute_read_search=attribute_read_search
        )

    def keeps_value(self, *, known_moves: RenameMap) -> bool:
        """
        :param known_moves: As in :meth:`is_proven`.
        :return: Whether both classes assign it the same value, which the new one
            assigns no other name: that would make one an alias of the other.
        """
        new_class_values = {
            name: self.new_class_in_head_commit.proven_value(
                attribute_name=name, path_renames=RenameMap()
            )
            for name in self.new_class_in_head_commit.assigned_values
        }
        new_value = new_class_values.pop(self.attribute_name)
        if new_value is None or new_value in new_class_values.values():
            return False
        return new_value == self.old_class_in_base_commit.proven_value(
            attribute_name=self.attribute_name, path_renames=known_moves
        )

    def keeps_behaviour(
        self, *, known_moves: RenameMap, attribute_read_search: AttributeReadSearch
    ) -> bool:
        """
        :param known_moves: As in :meth:`is_proven`.
        :param attribute_read_search: As in :meth:`is_proven`.
        :return: Whether the new class gives the attribute what the old one gave, other
            than what the head commit never reads from the new class, by methods that
            read none of either class's own attributes from an unproven place.
        """
        old_behaviour = ClassBehaviour.from_class(
            class_version=self.old_class_in_base_commit, path_renames=known_moves
        )
        new_behaviour = ClassBehaviour.from_class(
            class_version=self.new_class_in_head_commit, path_renames=RenameMap()
        )
        if old_behaviour is None or new_behaviour is None:
            return False
        dropped_names = old_behaviour.names_dropped_by(new_behaviour=new_behaviour)
        assigned_names = (
            self.old_class_in_base_commit.assigned_values.keys()
            | self.new_class_in_head_commit.assigned_values.keys()
        )
        if dropped_names is None or new_behaviour.unproven_names_read & assigned_names:
            return False
        return all(
            attribute_read_search.is_read_only_outside(
                attribute_name=dropped_name,
                new_class=self.new_class_in_head_commit.module_member,
                old_class=self.old_class_in_head_commit.module_member,
            )
            for dropped_name in sorted(dropped_names)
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
        head_commit_resolver = MemberResolver(
            modules=CommitModules(tree=changes.commits.head_tree)
        )
        class_change_reader = ClassChangeReader(
            base_commit_resolver=MemberResolver(
                modules=CommitModules(tree=changes.commits.base_tree)
            ),
            head_commit_resolver=head_commit_resolver,
        )
        possible_moves = self.find_possible_moves(
            class_changes=[
                class_change
                for change in changes.files
                for class_change in class_change_reader.read_class_changes(
                    change=change
                )
            ]
        )
        module_and_definition_moves = [
            ModuleMoveDetection().decisions(changes=changes),
            DefinitionMoveDetection().decisions(changes=changes),
        ]
        attribute_read_search = AttributeReadSearch(
            member_resolver=head_commit_resolver
        )
        assumed_moves = self.keep_unambiguous(possible_moves=possible_moves)
        proven_moves = self.prove_moves(
            possible_moves=possible_moves,
            assumed_moves=assumed_moves,
            module_and_definition_moves=module_and_definition_moves,
            attribute_read_search=attribute_read_search,
        )
        while not {move.attribute_name for move in assumed_moves} <= {
            move.attribute_name for move in proven_moves
        }:
            assumed_moves = proven_moves
            proven_moves = self.prove_moves(
                possible_moves=proven_moves,
                assumed_moves=assumed_moves,
                module_and_definition_moves=module_and_definition_moves,
                attribute_read_search=attribute_read_search,
            )
        return self.accept(possible_moves=proven_moves)

    @staticmethod
    def find_possible_moves(
        *, class_changes: list[ClassChange]
    ) -> tuple[PossibleAttributeMove, ...]:
        """
        :param class_changes: The classes a pull request changes.
        :return: Each pair of a class losing an attribute and one gaining an attribute of
            that name.
        """
        gaining_classes: dict[str, list[ClassVersion]] = {}
        for class_change in class_changes:
            for attribute_name in class_change.gained_attribute_names:
                gaining_classes.setdefault(attribute_name, []).append(
                    class_change.class_in_head_commit
                )
        return tuple(
            PossibleAttributeMove(
                attribute_name=attribute_name,
                old_class_in_base_commit=class_change.class_in_base_commit,
                old_class_in_head_commit=class_change.class_in_head_commit,
                new_class_in_head_commit=gaining_class,
            )
            for class_change in class_changes
            for attribute_name in sorted(class_change.lost_attribute_names)
            for gaining_class in gaining_classes.get(attribute_name, [])
        )

    @staticmethod
    def keep_unambiguous(
        *, possible_moves: tuple[PossibleAttributeMove, ...]
    ) -> tuple[PossibleAttributeMove, ...]:
        """
        :param possible_moves: Possible moves.
        :return: Those of an attribute name no other of them moves.
        """
        moves_per_name = Counter(move.attribute_name for move in possible_moves)
        return tuple(
            move for move in possible_moves if moves_per_name[move.attribute_name] == 1
        )

    def prove_moves(
        self,
        *,
        possible_moves: tuple[PossibleAttributeMove, ...],
        assumed_moves: tuple[PossibleAttributeMove, ...],
        module_and_definition_moves: list[RenameDecisions],
        attribute_read_search: AttributeReadSearch,
    ) -> tuple[PossibleAttributeMove, ...]:
        """
        :param possible_moves: The moves to prove.
        :param assumed_moves: The moves the values of other attributes may follow.
        :param module_and_definition_moves: The pull request's other moves.
        :param attribute_read_search: Finds where the head commit reads attributes.
        :return: The moves proven under those, each the only one of its attribute name.
        """
        known_moves = RenameMap.from_decisions(
            decisions=[
                *module_and_definition_moves,
                self.accept(possible_moves=assumed_moves),
            ]
        )
        return self.keep_unambiguous(
            possible_moves=tuple(
                move
                for move in possible_moves
                if move.is_proven(
                    known_moves=known_moves,
                    attribute_read_search=attribute_read_search,
                )
            )
        )

    def accept(
        self, *, possible_moves: tuple[PossibleAttributeMove, ...]
    ) -> RenameDecisions:
        """
        :param possible_moves: Possible moves.
        :return: The decision accepting them, by the attribute's name.
        """
        return RenameDecisions(
            accepted=tuple(
                move.build_attribute_move(found_by=self)
                for move in sorted(possible_moves, key=lambda move: move.attribute_name)
            )
        )
