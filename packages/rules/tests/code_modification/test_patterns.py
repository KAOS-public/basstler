"""
Tests for :mod:`basstler.code_modification.patterns`: finding the nodes of a module that
have the shape a pattern declares.
"""

from __future__ import annotations

from typing import override

import libcst
import pytest
from libcst import matchers
from libcst.metadata import (
    BaseMetadataProvider,
    BatchableMetadataProvider,
    ExpressionContextProvider,
    MetadataWrapper,
    PositionProvider,
    QualifiedNameProvider,
)

from basstler.class_property import classproperty
from basstler.code_modification.patterns import CodePattern
from basstler.code_modification.positions import PositionedModule
from basstler.code_modification.source_file import EditablePythonSourceFile

from basstler_testing.constants.paths import CodeModificationSnippet

# %% a pattern

FIRST_ARGUMENT_SAVED_AS = "first"


class RunCallWithArgument(CodePattern):
    """
    A call of ``run`` given at least one argument, the first of which is saved.

        >>> RunCallWithArgument.sources_in(source="run(command); run()")
        ['run(command)']
    """

    @classproperty
    def matcher(cls) -> matchers.Call:
        return matchers.Call(
            func=matchers.Name("run"),
            args=[
                matchers.SaveMatchedNode(matchers.Arg(), FIRST_ARGUMENT_SAVED_AS),
                matchers.ZeroOrMore(),
            ],
        )


class AnyName(CodePattern):
    """
    A name.

        >>> AnyName.sources_in(source="run(command)")
        ['run', 'command']
    """

    @classproperty
    def matcher(cls) -> matchers.Name:
        return matchers.Name()


class RunCallOfBoth(CodePattern):
    """
    A call of ``run``, as two matchers that both have to hold.

        >>> RunCallOfBoth.sources_in(source="run(); walk()")
        ['run()']
    """

    @classproperty
    def matcher(cls) -> matchers.AllOf:
        return matchers.AllOf(matchers.Call(), matchers.Call(func=matchers.Name("run")))


def module() -> PositionedModule:
    """
    :return: The module of calls without arguments, with one, and with a trailing comma.
    """
    return PositionedModule(
        module=EditablePythonSourceFile(
            path=CodeModificationSnippet.CALL_ARGUMENTS
        ).parse()
    )


# %% finding


def source_of(node: libcst.CSTNode) -> str:
    """
    :return: The source text of *node*.
    """
    return libcst.Module([]).code_for_node(node)


def test_the_nodes_with_the_shape_are_found_in_the_order_of_the_source():
    """
    Of the three calls of ``run``, the one given nothing is not found.
    """
    occurrences = list(RunCallWithArgument.found_in(module=module()))

    assert [source_of(occurrence.node) for occurrence in occurrences] == [
        "run(command)",
        "run(\n    command,\n)",
    ]


def test_an_occurrence_is_the_node_and_its_code_range():
    """
    The code range is the one the module records for the node.
    """
    positioned = module()

    for occurrence in RunCallWithArgument.found_in(module=positioned):
        assert occurrence.location == positioned.positions[occurrence.node]


def test_a_pattern_of_matchers_that_all_have_to_hold_is_found():
    """
    Each of the three calls of ``run`` satisfies both matchers.
    """
    assert [source_of(node) for node in RunCallOfBoth.nodes_in(module=module())] == [
        "run()",
        "run(command)",
        "run(\n    command,\n)",
    ]


def test_the_tree_is_walked_once_however_many_patterns_search_it(monkeypatch):
    """
    Every pattern searches the nodes one walk of the module collected.
    """
    walked = []
    visit = libcst.Module.visit

    def record_walk(tree: libcst.Module, visitor: libcst.CSTVisitor) -> libcst.Module:
        """
        Walk *tree* and remember it.
        """
        walked.append(tree)
        return visit(tree, visitor)

    positioned = module()
    positions = positioned.positions
    monkeypatch.setattr(libcst.Module, "visit", record_walk)
    assert walked == []

    calls = RunCallWithArgument.nodes_in(module=positioned)
    names = AnyName.nodes_in(module=positioned)

    assert len(calls) == 2
    assert all(node in positions for node in (*calls, *names))
    assert walked == [positioned.module]


class NameLengthProvider(BatchableMetadataProvider[int]):
    """
    Gives each name its length, for which it visits the nodes below the module.
    """

    @override
    def visit_Name(self, node: libcst.Name) -> None:
        self.set_metadata(node, len(node.value))


class LeftModuleProvider(BatchableMetadataProvider[bool]):
    """
    Says of the module whether it was left again, which ends the walk of its tree.
    """

    @override
    def visit_Module(self, node: libcst.Module) -> None:
        self.set_metadata(node, False)

    @override
    def leave_Module(self, original_node: libcst.Module) -> None:
        self.set_metadata(original_node, True)


def test_a_provider_leaves_the_module_after_visiting_it():
    """
    What it does on leaving holds in the end.
    """
    positioned = module()

    assert positioned.metadata.resolve(LeftModuleProvider) == {positioned.module: True}


def test_only_metadata_found_below_the_module_needs_a_walk_of_the_tree(monkeypatch):
    """
    The library's providers that only visit the module itself walk nothing, a provider
    that visits names walks once.
    """
    walking_providers = []
    visit_batched = MetadataWrapper.visit_batched

    def record_walk(
        metadata: MetadataWrapper, visitors: list[BatchableMetadataProvider], *hooks
    ) -> libcst.CSTNode:
        """
        Walk the tree and remember for which providers.
        """
        walking_providers.append([type(visitor) for visitor in visitors])
        return visit_batched(metadata, visitors, *hooks)

    monkeypatch.setattr(MetadataWrapper, "visit_batched", record_walk)
    positioned = module()

    positioned.metadata.resolve_many([PositionProvider, QualifiedNameProvider])
    assert walking_providers == []

    lengths = positioned.metadata.resolve(NameLengthProvider)
    assert walking_providers == [[NameLengthProvider]]
    assert lengths == {
        name: len(name.value) for name in AnyName.nodes_in(module=positioned)
    }


def test_a_hook_on_every_node_is_called_without_any_visitor():
    """
    A walk asked for only through its hook takes place.
    """
    positioned = module()
    visited = []

    positioned.metadata.visit_batched([], before_visit=visited.append)

    assert visited == list(positioned.nodes)


def test_a_hook_on_leaving_every_node_is_called_without_any_visitor():
    """
    The module, which is visited first, is left last.
    """
    positioned = module()
    left = []

    positioned.metadata.visit_batched([], after_leave=left.append)

    assert set(left) == set(positioned.nodes)
    assert left[-1] is positioned.nodes[0]


@pytest.mark.parametrize(
    "provider", [ExpressionContextProvider, PositionProvider, QualifiedNameProvider]
)
def test_the_metadata_is_that_of_the_library(
    provider: type[BaseMetadataProvider[object]],
):
    """
    Leaving walks out changes what no node is given.
    """
    tree = module().module
    metadata, expected = (
        {
            node: value() if callable(value) else value
            for node, value in resolver.resolve(provider).items()
        }
        for resolver in (
            PositionedModule(module=tree).metadata,
            MetadataWrapper(tree, unsafe_skip_copy=True),
        )
    )

    assert expected != {}
    assert metadata == expected


# %% which nodes a pattern is tried on


@pytest.mark.parametrize(
    ("matcher", "tried_classes"),
    [
        (matchers.Call(), {libcst.Call}),
        (matchers.OneOf(matchers.Call(), matchers.Arg()), {libcst.Call, libcst.Arg}),
        ((matchers.Name | matchers.Call)(), {libcst.Name, libcst.Call}),
        (matchers.AllOf(matchers.Call(), matchers.Call()), {libcst.Call}),
        (matchers.AllOf(matchers.Call(), matchers.Arg()), set()),
        (
            matchers.AllOf(matchers.Call(), matchers.MatchIfTrue(lambda node: True)),
            {libcst.Call},
        ),
        (matchers.Lambda(), set()),
    ],
)
def test_a_pattern_is_tried_on_the_classes_its_matcher_names(
    matcher: matchers.BaseMatcherNode, tried_classes: set[type[libcst.CSTNode]]
):
    """
    A class that the module has no node of is not tried either.
    """
    present = frozenset(module().node_indices_by_class_name)

    assert CodePattern.candidate_class_names(matcher=matcher, present=present) == {
        tried_class.__name__ for tried_class in tried_classes
    }


@pytest.mark.parametrize(
    "matcher",
    [
        matchers.DoesNotMatch(matchers.Call()),
        matchers.MatchIfTrue(lambda node: True),
        matchers.MatchMetadataIfTrue(PositionProvider, lambda position: True),
        matchers.OneOf(matchers.Call(), matchers.DoesNotMatch(matchers.Call())),
        matchers.SaveMatchedNode(matchers.Call(), FIRST_ARGUMENT_SAVED_AS),
    ],
)
def test_a_pattern_naming_no_class_is_tried_on_every_node(
    matcher: matchers.BaseMatcherNode,
):
    """
    A matcher that is not plainly one of a class may match a node of any.
    """
    present = frozenset(module().node_indices_by_class_name)
    assert len(present) > 1

    assert (
        CodePattern.candidate_class_names(matcher=matcher, present=present) == present
    )


def test_the_nodes_of_several_classes_are_in_the_order_of_the_source():
    """
    The nodes of one class do not come before those of another.
    """
    positioned = module()
    expected = [
        node for node in positioned.nodes if isinstance(node, libcst.Name | libcst.Call)
    ]
    assert {type(node) for node in expected} == {libcst.Name, libcst.Call}

    assert (
        list(
            positioned.nodes_of(
                class_names=frozenset({libcst.Call.__name__, libcst.Name.__name__})
            )
        )
        == expected
    )


# %% matching


@pytest.mark.parametrize(
    ("source", "has_the_shape"),
    [
        ("run(command)", True),
        ("run(command, check)", True),
        ("run()", False),
        ("walk(command)", False),
        ("run", False),
    ],
)
def test_a_node_matches_only_the_pattern_it_has_the_shape_of(
    source: str, has_the_shape: bool
):
    """
    A call of ``run`` given an argument matches; a call given none, and a name, do not.
    """
    assert (
        RunCallWithArgument.matches(node=libcst.parse_expression(source))
        is has_the_shape
    )


# %% capturing


def test_the_nodes_the_matcher_saves_are_captured_by_name():
    """
    The first argument is captured; a node of another shape captures nothing.
    """
    call = libcst.ensure_type(
        libcst.parse_expression("run(command, check)"), libcst.Call
    )

    assert RunCallWithArgument.captures(node=call) == {
        FIRST_ARGUMENT_SAVED_AS: call.args[0]
    }
    assert RunCallWithArgument.captures(node=libcst.Name("run")) is None
