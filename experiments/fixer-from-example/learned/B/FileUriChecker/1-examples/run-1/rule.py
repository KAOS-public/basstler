from __future__ import annotations

from collections.abc import Iterator
from enum import Enum

import libcst
from libcst import matchers
from libcst.metadata import (
    Assignment,
    ParentNodeProvider,
    QualifiedNameProvider,
    ScopeProvider,
)

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

FILE_SCHEME = "file://"
METHODS_MAKING_ABSOLUTE = {"resolve", "absolute"}
METHODS_KEEPING_KIND = {"joinpath", "with_name", "with_suffix", "expanduser"}
ABSOLUTE_CONSTRUCTORS = {"pathlib.Path.cwd", "pathlib.Path.home"}


class PathKind(Enum):
    UNKNOWN = "not known to be a path"
    PATH = "a path not known to be absolute, for which as_uri() could raise"
    ABSOLUTE = "an absolute path"


class PathKinds:
    """
    Tells from the code of a module which expressions are paths, and which are absolute.
    """

    def __init__(self, module: PositionedModule) -> None:
        self.parents = module.metadata.resolve(ParentNodeProvider)
        self.scopes = module.metadata.resolve(ScopeProvider)
        self.qualified_names = module.metadata.resolve(QualifiedNameProvider)

    def kind_of(
        self, node: libcst.CSTNode | None, followed: frozenset[str] = frozenset()
    ) -> PathKind:
        if node is None:
            return PathKind.UNKNOWN
        if isinstance(node, libcst.Name):
            return self._kind_of_name(node, followed)
        if isinstance(node, libcst.Call):
            return self._kind_of_call(node, followed)
        if matchers.matches(node, matchers.Attribute(attr=matchers.Name("parent"))):
            return self.kind_of(node.value, followed)
        if matchers.matches(node, matchers.BinaryOperation(operator=matchers.Divide())):
            return self.kind_of(node.left, followed)
        return PathKind.UNKNOWN

    def _kind_of_call(self, call: libcst.Call, followed: frozenset[str]) -> PathKind:
        if self._is_named(call.func, {"pathlib.Path"}):
            return PathKind.PATH
        if self._is_named(call.func, ABSOLUTE_CONSTRUCTORS):
            return PathKind.ABSOLUTE
        if not isinstance(call.func, libcst.Attribute):
            return PathKind.UNKNOWN
        receiver_kind = self.kind_of(call.func.value, followed)
        method = call.func.attr.value
        if method in METHODS_MAKING_ABSOLUTE and receiver_kind is not PathKind.UNKNOWN:
            return PathKind.ABSOLUTE
        return receiver_kind if method in METHODS_KEEPING_KIND else PathKind.UNKNOWN

    def _kind_of_name(self, name: libcst.Name, followed: frozenset[str]) -> PathKind:
        scope = self.scopes.get(name)
        if scope is None or name.value in followed:
            return PathKind.UNKNOWN
        assignments = list(scope[name.value])
        if len(assignments) != 1 or not isinstance(assignments[0], Assignment):
            return PathKind.UNKNOWN

        bound = assignments[0].node
        binding = bound if isinstance(bound, libcst.Param) else self.parents.get(bound)
        followed = followed | {name.value}
        if isinstance(binding, libcst.Param):
            return self._kind_of_parameter(binding)
        if isinstance(binding, libcst.AssignTarget):
            return self.kind_of(self.parents[binding].value, followed)
        if isinstance(binding, libcst.AnnAssign):
            value_kind = self.kind_of(binding.value, followed)
            if value_kind is PathKind.UNKNOWN:
                return self._kind_of_annotation(binding.annotation)
            return value_kind
        return PathKind.UNKNOWN

    def _kind_of_parameter(self, parameter: libcst.Param) -> PathKind:
        if parameter.star in ("*", "**"):
            return PathKind.UNKNOWN
        function = self.parents.get(self.parents.get(parameter))
        is_pytest_directory = (
            parameter.name.value == "tmp_path"
            and isinstance(function, libcst.FunctionDef)
            and function.name.value.startswith("test")
        )
        if is_pytest_directory:
            return PathKind.ABSOLUTE
        return self._kind_of_annotation(parameter.annotation)

    def _kind_of_annotation(self, annotation: libcst.Annotation | None) -> PathKind:
        if annotation and self._is_named(annotation.annotation, {"pathlib.Path"}):
            return PathKind.PATH
        return PathKind.UNKNOWN

    def _is_named(self, node: libcst.CSTNode, names: set[str]) -> bool:
        found_names = self.qualified_names.get(node, ())
        # The provider stores its names as lazy values, which are called to be computed.
        if callable(found_names):
            found_names = found_names()
        return any(found.name in names for found in found_names)


def puts_value_after_scheme(string: libcst.FormattedString) -> bool:
    return any(
        isinstance(text, libcst.FormattedStringText)
        and text.value.endswith((FILE_SCHEME, FILE_SCHEME + "/"))
        and isinstance(value, libcst.FormattedStringExpression)
        for text, value in zip(string.parts, string.parts[1:])
    )


def only_value_after_scheme(string: libcst.FormattedString) -> libcst.BaseExpression | None:
    """
    The expression of ``f"file://{expression}"``, or None for a string of another form.
    """
    if len(string.parts) != 2:
        return None
    text, value = string.parts
    is_plain = (
        text.value == FILE_SCHEME
        and value.conversion in (None, "s")
        and value.format_spec is None
        and value.equal is None
    )
    return value.expression if is_plain else None


def as_uri_call(path: libcst.BaseExpression) -> libcst.Call:
    if isinstance(path, libcst.BinaryOperation) and not path.lpar:
        path = path.with_changes(lpar=[libcst.LeftParen()], rpar=[libcst.RightParen()])
    return libcst.Call(func=libcst.Attribute(value=path, attr=libcst.Name("as_uri")))


class FileUrlFromPath(MatcherRule):
    """
    Corrects ``f"file://{path}"`` to ``path.as_uri()``, which also escapes the path.

    ``as_uri()`` exists only on paths and raises for a relative one, so the correction is made
    only where the code shows that the value is an absolute ``pathlib.Path``.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        kinds = PathKinds(module)
        for string in matchers.findall(module.module, matchers.FormattedString()):
            if puts_value_after_scheme(string):
                yield self._corrected(string, kinds)

        additions = matchers.BinaryOperation(
            left=matchers.SimpleString(), operator=matchers.Add()
        )
        for addition in matchers.findall(module.module, additions):
            text = addition.left.evaluated_value
            if isinstance(text, str) and text.endswith(FILE_SCHEME):
                yield RefusedNode(node=addition, reason="the file URL is built by addition")

    def _corrected(
        self, string: libcst.FormattedString, kinds: PathKinds
    ) -> RewrittenNode | RefusedNode:
        if isinstance(kinds.parents.get(string), libcst.ConcatenatedString):
            return RefusedNode(node=string, reason="the string is joined to a neighbouring one")
        path = only_value_after_scheme(string)
        if path is None:
            return RefusedNode(node=string, reason="the string is more than a scheme and a path")
        kind = kinds.kind_of(path)
        if kind is not PathKind.ABSOLUTE:
            return RefusedNode(node=string, reason=f"the value is {kind.value}")
        return RewrittenNode(
            node=string,
            replacement=as_uri_call(path),
            imports=(),
            kind="file URL of an absolute path",
        )


RULE = FileUrlFromPath()
