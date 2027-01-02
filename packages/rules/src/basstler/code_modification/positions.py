"""
A parsed Python module, its nodes and where each of them lies in its source.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property, lru_cache
from itertools import chain
from typing import override

import libcst
from libcst import matchers
from libcst.metadata import CodeRange, MetadataWrapper, PositionProvider

# %% metadata


class ModuleMetadata(MetadataWrapper):
    """
    Resolves the metadata of a module's nodes, walking its tree only for the providers
    that visit the nodes below the module.
    """

    @override
    def visit_batched(
        self,
        visitors: Iterable[libcst.BatchableCSTVisitor],
        before_visit: Callable[[libcst.CSTNode], None] | None = None,
        after_leave: Callable[[libcst.CSTNode], None] | None = None,
    ) -> libcst.CSTNode:
        """
        :meth:`libcst.metadata.MetadataWrapper.visit_batched`, which visits the module
        alone where nothing asks for the nodes below it.
        """
        visitors = list(visitors)
        if (
            before_visit
            or after_leave
            or self.any_visits_below_module(visitors=visitors)
        ):
            return super().visit_batched(visitors, before_visit, after_leave)
        for visitor in visitors:
            with visitor.resolve(self):
                for visit in visitor.get_visitors().values():
                    visit(self.module)
        return self.module

    @staticmethod
    def any_visits_below_module(
        *, visitors: Sequence[libcst.BatchableCSTVisitor]
    ) -> bool:
        """
        :param visitors: The visitors of one walk.
        :return: Whether one of them does more than visit the module itself.
        """
        visit_module_name = libcst.CSTVisitor.visit_Module.__name__
        return any(
            method_name != visit_module_name
            for visitor in visitors
            for method_name in visitor.get_visitors()
        )


# %% the module


@dataclass(frozen=True, kw_only=True)
class PositionedModule:
    """
    A module's concrete syntax tree, with the code range each of its nodes spans.
    """

    module: libcst.Module
    """
    The tree, which keeps every comment and all whitespace of the source.
    """

    @staticmethod
    @lru_cache(maxsize=1)
    def from_source(*, source: str) -> PositionedModule:
        """
        :param source: The source text of a module.
        :return: The module, the same one until another source is asked for, so that
            everything read from one file shares its tree and positions.
        """
        return PositionedModule(module=libcst.parse_module(source))

    @cached_property
    def nodes(self) -> Sequence[libcst.CSTNode]:
        """
        Every node of :attr:`module`, a parent before its children, in source order.
        """
        return matchers.findall(self.module, matchers.MatchIfTrue(lambda node: True))

    @cached_property
    def node_indices_by_class_name(self) -> Mapping[str, Sequence[int]]:
        """
        The indices in :attr:`nodes` of the nodes of each class that has any.
        """
        indices = defaultdict(list)
        for index, node in enumerate(self.nodes):
            indices[type(node).__name__].append(index)
        return dict(indices)

    def nodes_of(self, *, class_names: frozenset[str]) -> Sequence[libcst.CSTNode]:
        """
        :param class_names: Names of classes that the module has nodes of.
        :return: The nodes of those classes, in the order of :attr:`nodes`.
        """
        indices = chain.from_iterable(
            self.node_indices_by_class_name[class_name] for class_name in class_names
        )
        return [self.nodes[index] for index in sorted(indices)]

    @cached_property
    def metadata(self) -> MetadataWrapper:
        """
        Resolves the metadata of the nodes of :attr:`module` itself, not of a copy.
        """
        return ModuleMetadata(self.module, unsafe_skip_copy=True)

    @cached_property
    def positions(self) -> Mapping[libcst.CSTNode, CodeRange]:
        """
        The code range of each node of :attr:`module`, keyed by the node itself; lines
        count from one, columns from zero.
        """
        return self.metadata.resolve(PositionProvider)
