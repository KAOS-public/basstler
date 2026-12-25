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
from basstler.code_modification.exceptions import ImportRelocationUnsupportedError
from basstler.code_modification.positions import PositionedModule
from basstler.code_modification.specification import Specification
from basstler.code_modification.syntax import NameText

# %% the places


@dataclass(frozen=True, kw_only=True)
class ImportOccurrence(Specification):
    """
    One ``from <module> import <name>`` statement of the name being relocated.
    """

    node: libcst.ImportFrom
    """
    The statement.
    """

    @property
    def names_others(self) -> bool:
        """
        Whether the statement imports other names beside the one relocated.
        """
        return len(self.node.names) > 1


# %% the relocation


@dataclass(frozen=True, kw_only=True)
class ImportRelocation(Action[libcst.Module]):
    """
    Imports a name from the module it moved to, wherever a module imports it from the
    module it moved out of.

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

    def __post_init__(self) -> None:
        """
        :raises InvalidPythonNameError: If :attr:`name` is no identifier, or a module is
            not given by an absolute dotted name.
        """
        NameText(text=self.name).require_identifier()
        NameText(text=self.old_module).require_module_name()
        NameText(text=self.new_module).require_module_name()

    def apply(self, *, target: libcst.Module) -> AppliedAction[libcst.Module]:
        """
        :raises ImportRelocationUnsupportedError: If a statement importing :attr:`name`
            from :attr:`old_module` also imports other names.
        """
        occurrences = self.occurrences(module=PositionedModule(module=target))
        for occurrence in occurrences:
            if occurrence.names_others:
                raise ImportRelocationUnsupportedError(location=occurrence.location)
        replacements = [
            NodeReplacement(
                location=occurrence.location,
                original=occurrence.node,
                replacement=occurrence.node.with_changes(
                    module=libcst.parse_expression(self.new_module)
                ),
            )
            for occurrence in occurrences
        ]
        return NodeReplacements(replacements=tuple(replacements)).apply(target=target)

    def occurrences(self, *, module: PositionedModule) -> list[ImportOccurrence]:
        """
        :param module: The module to search.
        :return: Every statement of *module* importing :attr:`name` from
            :attr:`old_module` by its absolute name, in source order.
        """
        return [
            ImportOccurrence(location=module.positions[statement], node=statement)
            for statement in matchers.findall(module.module, self.matcher)
        ]

    @property
    def matcher(self) -> matchers.ImportFrom:
        """
        The matcher a statement importing :attr:`name` from :attr:`old_module`
        satisfies.
        """
        return matchers.ImportFrom(
            relative=[],
            module=matchers.MatchIfTrue(
                lambda module: get_full_name_for_node(module) == self.old_module
            ),
            names=[
                matchers.ZeroOrMore(),
                matchers.ImportAlias(name=matchers.Name(value=self.name)),
                matchers.ZeroOrMore(),
            ],
        )
