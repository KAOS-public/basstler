"""
Actions that change a module or a source tree and know their exact inverse, and plans
composing them.
"""

from __future__ import annotations

import sys
from abc import ABC, abstractmethod
from collections import defaultdict
from collections.abc import Iterable, Mapping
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
        original = self.original_among(
            nodes=(
                node
                for node, code_range in positions.items()
                if code_range == self.location
            )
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

    def original_among(self, *, nodes: Iterable[libcst.CSTNode]) -> libcst.CSTNode:
        """
        :param nodes: The nodes a module holds at :attr:`location`.
        :return: The one of them that is the node replaced.
        :raises ActionTargetMissingError: If none of them is.
        """
        for node in nodes:
            if node.deep_equals(self.original):
                return node
        raise ActionTargetMissingError(
            location=self.location, node_type=type(self.original).__name__
        )


class NodeSubstitution(libcst.CSTTransformer):
    """
    Puts nodes of a module in the place of others.
    """

    def __init__(self, *, substitutes: Mapping[libcst.CSTNode, libcst.CSTNode]) -> None:
        """
        :param substitutes: The node put in the place of each node replaced.
        """
        super().__init__()
        self.substitutes = substitutes

    def on_visit(self, node: libcst.CSTNode) -> bool:
        """
        :meth:`libcst.CSTTransformer.on_visit`, but for the nodes inside a node
        replaced, which go with it.
        """
        return node not in self.substitutes

    def on_leave(
        self, original_node: libcst.CSTNode, updated_node: libcst.CSTNode
    ) -> libcst.CSTNode:
        """
        :return: The node put in the place of *original_node*; *updated_node* where
            none is.
        """
        return self.substitutes.get(original_node, updated_node)


@dataclass(frozen=True, kw_only=True)
class NodeReplacements(Action[libcst.Module]):
    """
    Replaces several nodes of one module at once, none of them inside another.
    """

    replacements: tuple[NodeReplacement, ...] = ()
    """
    The replacements, each located in the module as it is before any of them.
    """

    def apply(self, *, target: libcst.Module) -> AppliedAction[libcst.Module]:
        if not self.replacements:
            return AppliedAction(result=target, inverse=self)
        nodes_by_location: defaultdict[CodeRange, list[libcst.CSTNode]] = defaultdict(
            list
        )
        for node, location in PositionedModule(module=target).positions.items():
            nodes_by_location[location].append(node)
        substitution = NodeSubstitution(
            substitutes={
                replacement.original_among(
                    nodes=nodes_by_location[replacement.location]
                ): replacement.replacement
                for replacement in self.replacements
            }
        )
        replaced = libcst.ensure_type(target.visit(substitution), libcst.Module)
        positions = PositionedModule(module=replaced).positions
        return AppliedAction(
            result=replaced,
            inverse=NodeReplacements(
                replacements=tuple(
                    NodeReplacement(
                        location=positions[replacement.replacement],
                        original=replacement.replacement,
                        replacement=replacement.original,
                    )
                    for replacement in self.replacements
                )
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

    def apply(self, *, target: Target) -> AppliedAction[Target]:
        inverses: list[Action[Target]] = []
        for action in self.actions:
            applied = action.apply(target=target)
            target = applied.result
            inverses.append(applied.inverse)
        return AppliedAction(
            result=target, inverse=ActionPlan(actions=tuple(reversed(inverses)))
        )
