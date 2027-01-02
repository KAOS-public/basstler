"""
Importing a name from the module it moved to.
"""

from __future__ import annotations

from dataclasses import dataclass

import libcst
from libcst import matchers
from libcst.helpers import get_full_name_for_node

from basstler.code_modification.actions import (
    Action,
    AppliedAction,
    NodeReplacement,
    NodeReplacements,
)
from basstler.code_modification.exceptions import SharedImportError
from basstler.code_modification.patterns import Occurrence
from basstler.code_modification.positions import PositionedModule
from basstler.old_and_new import OldAndNew


@dataclass(frozen=True, kw_only=True)
class ImportRelocation(Action[libcst.Module]):
    """
    Imports a name from the module it moved to, wherever a module imports it by an
    absolute ``from`` import from the module it moved out of.

    An alias is kept.
    """

    name: str
    """
    The name that moved.
    """

    old_module: str
    """
    The dotted name of the module it moved out of.
    """

    new_module: str
    """
    The dotted name of the module it moved to.
    """

    def apply(self, *, target: libcst.Module) -> AppliedAction[libcst.Module]:
        return NodeReplacements(
            replacements=tuple(
                NodeReplacement(
                    location=occurrence.location,
                    nodes=OldAndNew(
                        old=occurrence.node,
                        new=occurrence.node.with_changes(
                            module=libcst.parse_expression(self.new_module)
                        ),
                    ),
                )
                for occurrence in self.occurrences(
                    module=PositionedModule(module=target)
                )
            )
        ).apply(target=target)

    def occurrences(self, *, module: PositionedModule) -> list[Occurrence]:
        """
        :param module: The module to search.
        :return: Every statement of *module* importing :attr:`name` from
            :attr:`old_module`, in source order.
        :raises SharedImportError: If such a statement also imports other names.
        """
        occurrences = [
            Occurrence(node=statement, location=module.positions[statement])
            for statement in matchers.findall(module.module, matchers.ImportFrom())
            if self.name in self.names_from_old_module(statement=statement)
        ]
        for occurrence in occurrences:
            if len(occurrence.node.names) > 1:
                raise SharedImportError(name=self.name, location=occurrence.location)
        return occurrences

    def names_from_old_module(self, *, statement: libcst.ImportFrom) -> frozenset[str]:
        """
        :param statement: A ``from`` import.
        :return: The names it imports from :attr:`old_module`; none for a star import.
        """
        if (
            statement.relative
            or isinstance(statement.names, libcst.ImportStar)
            or get_full_name_for_node(statement.module) != self.old_module
        ):
            return frozenset()
        return frozenset(alias.evaluated_name for alias in statement.names)
