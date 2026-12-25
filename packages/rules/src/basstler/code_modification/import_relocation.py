"""
Importing a name from the module it moved to.
"""

from __future__ import annotations

import keyword
from dataclasses import dataclass

import libcst
from libcst import matchers
from libcst.helpers import get_full_name_for_node

from basstler.code_modification.actions import (
    Action,
    ActionPlan,
    AppliedAction,
    NodeReplacement,
)
from basstler.code_modification.exceptions import (
    ImportRelocationUnsupportedError,
    InvalidPythonNameError,
)
from basstler.code_modification.positions import PositionedModule
from basstler.python_module import PythonModule


@dataclass(frozen=True, kw_only=True)
class ImportRelocation(Action[libcst.Module]):
    """
    Imports a name from the module it moved to, wherever a module imports it from the
    module it moved out of, keeping an alias.

    A relative import, ``module.name`` and a string naming either are left as they are.
    """

    name: str
    """
    The name that moved.
    """

    old_module: PythonModule
    """
    The module it moved out of.
    """

    new_module: PythonModule
    """
    The module it moved to.
    """

    def __post_init__(self) -> None:
        """
        :raises InvalidPythonNameError: If :attr:`name` is no identifier, or a module is
            not given by an absolute dotted name.
        """
        old_names, new_names = (
            module.parts or ("",) for module in (self.old_module, self.new_module)
        )
        for text in (self.name, *old_names, *new_names):
            if not text.isidentifier() or keyword.iskeyword(text):
                raise InvalidPythonNameError(text=text)

    def apply(self, *, target: libcst.Module) -> AppliedAction[libcst.Module]:
        """
        :raises ImportRelocationUnsupportedError: If a statement importing :attr:`name`
            from :attr:`old_module` imports other names too, listed or by ``*``.
        """
        positioned = PositionedModule(module=target)
        statements = self.statements(module=target)
        unsupported = tuple(
            positioned.positions[statement]
            for statement in statements
            if isinstance(statement.names, libcst.ImportStar)
            or len(statement.names) > 1
        )
        if unsupported:
            raise ImportRelocationUnsupportedError(
                module=self.old_module, locations=unsupported
            )
        # From the last to the first, so each is still where it was found.
        replacements = tuple(
            NodeReplacement(
                location=positioned.positions[statement],
                original=statement,
                replacement=statement.with_changes(
                    module=libcst.parse_expression(self.new_module.dotted_name)
                ),
            )
            for statement in reversed(statements)
        )
        return ActionPlan(actions=replacements).apply(target=target)

    def statements(self, *, module: libcst.Module) -> list[libcst.ImportFrom]:
        """
        :param module: The module to search.
        :return: Every statement of *module* importing :attr:`name`, or every name, from
            :attr:`old_module` by its absolute name, in source order.
        """
        return [
            statement
            for statement in matchers.findall(module, matchers.ImportFrom(relative=[]))
            if get_full_name_for_node(statement.module) == self.old_module.dotted_name
            and (
                isinstance(statement.names, libcst.ImportStar)
                or self.name in (alias.evaluated_name for alias in statement.names)
            )
        ]
