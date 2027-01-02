"""
The patterns a syntax tree is searched for, each declared once as a libcst matcher.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from functools import partial

import libcst
from libcst import matchers
from libcst.metadata import CodeRange, MetadataWrapper

from basstler.class_property import classproperty
from basstler.code_modification.positions import PositionedModule

# %% occurrences


@dataclass(frozen=True, kw_only=True)
class Occurrence:
    """
    A node that satisfies a pattern, and where it lies in its module.
    """

    node: libcst.CSTNode
    """
    The node.
    """

    location: CodeRange
    """
    The code range of :attr:`node`.
    """


# %% patterns


@dataclass(frozen=True, kw_only=True)
class CodePattern(ABC):
    """
    A shape of code, which the nodes of a syntax tree either have or lack.
    """

    @classproperty
    @abstractmethod
    def matcher(cls) -> matchers.BaseMatcherNode | matchers.OneOf | matchers.AllOf:
        """
        The matcher the nodes of the pattern satisfy; one pattern builds on another
        through the other's matcher.
        """

    @classmethod
    def matches(
        cls, *, node: libcst.CSTNode, metadata: MetadataWrapper | None = None
    ) -> bool:
        """
        :param metadata: Resolves the metadata of *node*, which only a pattern matching
            on metadata needs.
        :return: Whether *node* has the shape of the pattern.
        """
        return matchers.matches(node, cls.matcher, metadata_resolver=metadata)

    @classmethod
    def captures(
        cls, *, node: libcst.CSTNode, metadata: MetadataWrapper | None = None
    ) -> Mapping[str, libcst.CSTNode | Sequence[libcst.CSTNode]] | None:
        """
        :param metadata: Resolves the metadata of *node*, which only a pattern matching
            on metadata needs.
        :return: The nodes *node* holds that the matcher saved by name; ``None`` where
            *node* lacks the shape of the pattern.
        """
        return matchers.extract(node, cls.matcher, metadata_resolver=metadata)

    @classmethod
    def nodes_in(cls, *, module: PositionedModule) -> Sequence[libcst.CSTNode]:
        """
        :return: Every node of *module* with the shape of the pattern, in the order of
            the source.
        """
        matcher, metadata = cls.matcher, module.metadata
        # matches() refuses a metadata matcher unless something holds it
        if not isinstance(matcher, (matchers.OneOf, matchers.AllOf)):
            matcher = matchers.OneOf(matcher)
        return [
            node
            for node in module.nodes_of(
                class_names=cls.candidate_class_names(
                    matcher=matcher,
                    present=frozenset(module.node_indices_by_class_name),
                )
            )
            if matchers.matches(node, matcher, metadata_resolver=metadata)
        ]

    @classmethod
    def candidate_class_names(
        cls, *, matcher: matchers.BaseMatcherNode, present: frozenset[str]
    ) -> frozenset[str]:
        """
        :param matcher: A matcher.
        :param present: The names of the classes that a module has nodes of.
        :return: Those of *present* whose nodes *matcher* may match, all of them where
            it does not plainly name its classes.
        """
        candidates = partial(cls.candidate_class_names, present=present)
        match matcher:
            case matchers.OneOf() | matchers.TypeOf():
                return frozenset().union(
                    *(candidates(matcher=option) for option in matcher.options)
                )
            case matchers.AllOf():
                return present.intersection(
                    *(candidates(matcher=option) for option in matcher.options)
                )
            case matchers.BaseMatcherNode():
                # libcst compares the two classes by name as well
                return present & {type(matcher).__name__}
            case _:
                return present

    @classmethod
    def found_in(cls, *, module: PositionedModule) -> Iterator[Occurrence]:
        """
        :return: Every node :meth:`nodes_in` gives, with where it lies in *module*.
        """
        for node in cls.nodes_in(module=module):
            yield Occurrence(node=node, location=module.positions[node])

    @classmethod
    def sources_in(cls, *, source: str) -> list[str]:
        """
        :param source: The source text of a module.
        :return: The source text of every node in it with the shape of the pattern.
        """
        module = PositionedModule.from_source(source=source)
        return [
            module.module.code_for_node(occurrence.node)
            for occurrence in cls.found_in(module=module)
        ]
