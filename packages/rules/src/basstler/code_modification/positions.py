"""
A parsed Python module and where each of its nodes lies in its source.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property, lru_cache

import libcst
from libcst import matchers
from libcst.metadata import CodeRange, MetadataWrapper, PositionProvider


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
    def metadata(self) -> MetadataWrapper:
        """
        Resolves the metadata of the nodes of :attr:`module` itself, not of a copy.
        """
        return MetadataWrapper(self.module, unsafe_skip_copy=True)

    @cached_property
    def positions(self) -> Mapping[libcst.CSTNode, CodeRange]:
        """
        The code range of each node of :attr:`module`, keyed by the node itself; lines
        count from one, columns from zero.
        """
        return self.metadata.resolve(PositionProvider)
