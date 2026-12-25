"""
Actions that change a module or a source tree and know their exact inverse, and plans
composing them.
"""

from __future__ import annotations

import sys
from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import takewhile
from types import ModuleType

import libcst
from libcst.codemod import CodemodContext
from libcst.codemod.visitors import AddImportsVisitor
from libcst.metadata import CodeRange

from basstler.code_modification.exceptions import ActionTargetMissingError
from basstler.code_modification.positions import PositionedModule

# %% actions


class Action[Target](ABC):
    """
    A change to a target that can be undone exactly.
    """

    @abstractmethod
    def apply(self, *, target: Target) -> AppliedAction[Target]:
        """
        :param target: The target to change, which is left as it is.
        :return: The changed target, and the action that turns it back into *target*.
        :raises ActionTargetMissingError: If *target* lacks what the action changes.
        """


@dataclass(frozen=True, kw_only=True)
class AppliedAction[Target]:
    """
    The outcome of applying an action.
    """

    result: Target
    """
    The changed target.
    """

    inverse: Action[Target]
    """
    The action that turns :attr:`result` back into the target the action was applied to.
    """


@dataclass(frozen=True, kw_only=True)
class NodeReplacement(Action[libcst.Module]):
    """
    Replaces the node at one location by another.
    """

    location: CodeRange
    """
    The code range of :attr:`original` in the module the action is applied to.
    """

    original: libcst.CSTNode
    """
    The node replaced, which the module must hold at :attr:`location`.
    """

    replacement: libcst.CSTNode
    """
    The node put in its place.
    """

    def apply(self, *, target: libcst.Module) -> AppliedAction[libcst.Module]:
        positions = PositionedModule(module=target).positions
        original = next(
            (
                node
                for node, code_range in positions.items()
                if code_range == self.location and node.deep_equals(self.original)
            ),
            None,
        )
        if original is None:
            raise ActionTargetMissingError(
                location=self.location, node_type=type(self.original).__name__
            )
        replaced = libcst.ensure_type(
            target.deep_replace(original, self.replacement), libcst.Module
        )
        replacement_location = PositionedModule(module=replaced).positions[
            self.replacement
        ]
        return AppliedAction(
            result=replaced,
            inverse=NodeReplacement(
                location=replacement_location,
                original=self.replacement,
                replacement=self.original,
            ),
        )


# %% imports


class ModuleTransformation(Action, ABC):
    """
    Changes a whole module, which the action that restores the module undoes.
    """

    @abstractmethod
    def transform(self, *, module: libcst.Module) -> libcst.Module:
        """
        :param module: The module the action is applied to.
        :return: The module with the change made.
        """

    def apply(self, *, target: libcst.Module) -> AppliedAction:
        return AppliedAction(
            result=self.transform(module=target),
            inverse=ModuleReplacement(replacement=target),
        )


@dataclass(frozen=True, kw_only=True)
class ModuleReplacement(ModuleTransformation):
    """
    Replaces a module with another one.
    """

    replacement: libcst.Module
    """
    The module that takes the place of the one the action is applied to.
    """

    def transform(self, *, module: libcst.Module) -> libcst.Module:
        return self.replacement


@dataclass(frozen=True, kw_only=True)
class ImportInsertion(ModuleTransformation):
    """
    Imports a class or a module in a module, left out where the module imports it
    already; a class is merged into an import of its module where there is one.
    """

    imported: type | ModuleType
    """
    The class or module to import.
    """

    def transform(self, *, module: libcst.Module) -> libcst.Module:
        context = CodemodContext()
        if isinstance(self.imported, ModuleType):
            AddImportsVisitor.add_needed_import(context, self.imported.__name__)
        else:
            AddImportsVisitor.add_needed_import(
                context,
                self.exporting_module(imported=self.imported),
                self.imported.__name__,
            )
        return AddImportsVisitor(context).transform_module(module)

    @staticmethod
    def exporting_module(*, imported: type) -> str:
        """
        :param imported: A class to import.
        :return: The public module above the private one *imported* is defined in, when
            it exports *imported*; otherwise the module it is defined in.
        """
        components = imported.__module__.split(".")
        public = list(
            takewhile(lambda component: not component.startswith("_"), components)
        )
        if not public or len(public) == len(components):
            return imported.__module__
        public_module = sys.modules[".".join(public)]
        if public_module.__dict__.get(imported.__name__) is not imported:
            return imported.__module__
        return public_module.__name__


# %% plans


@dataclass(frozen=True, kw_only=True)
class ActionPlan[Target](Action[Target]):
    """
    Actions applied in order, each to the target the one before it produced, and undone
    in the reverse order.
    """

    actions: tuple[Action[Target], ...] = ()
    """
    The actions, in the order they are applied.
    """

    @staticmethod
    def from_replacements(
        *, replacements: Iterable[NodeReplacement]
    ) -> ActionPlan[libcst.Module]:
        """
        :param replacements: Replacements of nodes of one module, none inside another.
        :return: The plan making them from the end of the module towards its start, so
            that each leaves the location of the next unchanged.
        """
        return ActionPlan(
            actions=tuple(
                sorted(
                    replacements,
                    key=lambda replacement: (
                        replacement.location.start.line,
                        replacement.location.start.column,
                    ),
                    reverse=True,
                )
            )
        )

    def apply(self, *, target: Target) -> AppliedAction[Target]:
        inverses: list[Action[Target]] = []
        for action in self.actions:
            applied = action.apply(target=target)
            target = applied.result
            inverses.append(applied.inverse)
        return AppliedAction(
            result=target, inverse=ActionPlan(actions=tuple(reversed(inverses)))
        )
