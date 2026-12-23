"""
Corrects file URLs built by putting a path after ``file://``.
"""

from __future__ import annotations

from collections.abc import Iterator

import libcst
from libcst import matchers
from libcst.metadata import (
    ExpressionContext,
    ExpressionContextProvider,
    ParentNodeProvider,
    ScopeProvider,
)

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

SCHEME = "file://"

METHODS_MAKING_ABSOLUTE = {"absolute", "expanduser", "resolve"}
METHODS_KEEPING_A_PATH = {"joinpath", "with_name", "with_stem", "with_suffix"}

STRING_OF_ONE_VALUE = matchers.Call(
    func=matchers.Name("str"), args=[matchers.Arg(keyword=None, star="")]
)
POSIX_STRING = matchers.Call(func=matchers.Attribute(attr=matchers.Name("as_posix")), args=[])
PROPERTY_DECORATOR = matchers.Decorator(
    decorator=matchers.Name("property")
    | matchers.Name("cached_property")
    | matchers.Attribute(attr=matchers.Name("cached_property"))
)


class PathEvidence:
    """
    Tells which expressions of a module are shown by its code to be a `pathlib.Path`.

    A path spelled out as a relative one does not count until it is made absolute,
    because `Path.as_uri` raises an error for it.
    """

    def __init__(self, module: PositionedModule) -> None:
        self.scopes = module.metadata.resolve(ScopeProvider)
        self.parents = module.metadata.resolve(ParentNodeProvider)
        self.contexts = module.metadata.resolve(ExpressionContextProvider)

    def is_path(
        self,
        expression: libcst.BaseExpression,
        *,
        relative_allowed: bool = False,
        tracing: frozenset[libcst.CSTNode] = frozenset(),
    ) -> bool:
        def also_path(other: libcst.BaseExpression, *, allowed: bool = relative_allowed) -> bool:
            return self.is_path(other, relative_allowed=allowed, tracing=tracing)

        def all_bind_paths(targets: list[libcst.CSTNode]) -> bool:
            return bool(targets) and all(
                self._binds_path(target, relative_allowed=relative_allowed, tracing=tracing)
                for target in targets
            )

        match expression:
            case libcst.Name():
                return all_bind_paths(self._bindings(expression))
            case libcst.Attribute(value=libcst.Name(value="self"), attr=attribute):
                owner = self._enclosing_class(expression)
                if owner is None:
                    return False
                properties = self._methods(owner, attribute.value)
                if properties:
                    return all(self._is_path_property(method) for method in properties)
                return all_bind_paths(self._attribute_targets(owner, attribute.value))
            case libcst.Attribute(value=value, attr=libcst.Name(value="parent")):
                return also_path(value)
            case libcst.BinaryOperation(left=left, operator=libcst.Divide()):
                return also_path(left)
            case libcst.Call(func=function):
                if self._is_named(function, "pathlib.Path"):
                    return relative_allowed or not _is_spelled_relative(expression)
                if self._is_named(function, "pathlib.Path.cwd", "pathlib.Path.home"):
                    return True
                if isinstance(function, libcst.Name):
                    definitions = self._bindings(function)
                    return bool(definitions) and all(
                        isinstance(definition, libcst.FunctionDef)
                        and not definition.decorators
                        and self._returns_path(definition)
                        for definition in definitions
                    )
                if isinstance(function, libcst.Attribute):
                    if function.attr.value in METHODS_MAKING_ABSOLUTE:
                        return also_path(function.value, allowed=True)
                    if function.attr.value in METHODS_KEEPING_A_PATH:
                        return also_path(function.value)
        return False

    def _binds_path(
        self,
        target: libcst.CSTNode,
        *,
        relative_allowed: bool,
        tracing: frozenset[libcst.CSTNode],
    ) -> bool:
        """
        Whether a parameter or an assignment's target is given a path.
        """
        if target in tracing:
            return True
        binder = target if isinstance(target, libcst.Param) else self.parents.get(target)
        match binder:
            case libcst.Param(annotation=libcst.Annotation(annotation=annotation)):
                return binder.star not in ("*", "**") and self._is_named(
                    annotation, "pathlib.Path"
                )
            case libcst.AnnAssign(annotation=libcst.Annotation(annotation=annotation)):
                return self._is_named(annotation, "pathlib.Path")
            case libcst.AssignTarget():
                return self.is_path(
                    self.parents[binder].value,
                    relative_allowed=relative_allowed,
                    tracing=tracing | {target},
                )
        return False

    def _bindings(self, name: libcst.Name) -> list[libcst.CSTNode]:
        scope = self.scopes.get(name)
        if scope is None:
            return []
        return [getattr(assignment, "node", name) for assignment in scope[name.value]]

    def _is_named(self, node: libcst.CSTNode, *qualified_names: str) -> bool:
        scope = self.scopes.get(node)
        if scope is None:
            return False
        found = {qualified.name for qualified in scope.get_qualified_names_for(node)}
        return bool(found) and found <= set(qualified_names)

    def _enclosing_class(self, node: libcst.CSTNode) -> libcst.ClassDef | None:
        parent = self.parents.get(node)
        while parent is not None and not isinstance(parent, libcst.ClassDef):
            parent = self.parents.get(parent)
        return parent

    def _methods(self, owner: libcst.ClassDef, name: str) -> list[libcst.FunctionDef]:
        return [
            statement
            for statement in owner.body.body
            if isinstance(statement, libcst.FunctionDef) and statement.name.value == name
        ]

    def _attribute_targets(self, owner: libcst.ClassDef, name: str) -> list[libcst.CSTNode]:
        """
        Where the class body or ``self.name = ...`` binds an attribute.
        """
        mentions = [
            mention
            for statement in owner.body.body
            if isinstance(statement, libcst.SimpleStatementLine)
            for mention in matchers.findall(statement, matchers.Name(name))
        ]
        mentions += matchers.findall(
            owner,
            matchers.Attribute(value=matchers.Name("self"), attr=matchers.Name(name)),
        )
        return [
            mention
            for mention in mentions
            if self.contexts.get(mention) is ExpressionContext.STORE
        ]

    def _is_path_property(self, method: libcst.FunctionDef) -> bool:
        return (
            len(method.decorators) == 1
            and matchers.matches(method.decorators[0], PROPERTY_DECORATOR)
            and self._returns_path(method)
        )

    def _returns_path(self, function: libcst.FunctionDef) -> bool:
        return (
            function.asynchronous is None
            and function.returns is not None
            and self._is_named(function.returns.annotation, "pathlib.Path")
        )


class FileUrlFromPath(MatcherRule):
    """
    Replaces ``f"file://{path}"`` and ``"file://" + str(path)`` by ``path.as_uri()``,
    where the code shows that ``path`` is a `pathlib.Path`.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        evidence = PathEvidence(module)
        candidates = matchers.findall(
            module.module,
            matchers.FormattedString() | matchers.BinaryOperation(operator=matchers.Add()),
        )
        for node in candidates:
            if not _starts_with_scheme(node):
                continue
            location = _sole_location(node)
            if location is None:
                yield RefusedNode(
                    node=node, reason="more than a plainly formatted path follows `file://`"
                )
            elif isinstance(evidence.parents.get(node), libcst.ConcatenatedString):
                yield RefusedNode(
                    node=node, reason="the URL is implicitly concatenated with another string"
                )
            elif not evidence.is_path(location):
                yield RefusedNode(
                    node=node,
                    reason="the code does not show a `Path` that can be absolute after `file://`",
                )
            else:
                yield RewrittenNode(
                    node=node,
                    replacement=_as_uri(location).with_changes(lpar=node.lpar, rpar=node.rpar),
                    imports=(),
                    kind="path after file://",
                )


def _starts_with_scheme(node: libcst.FormattedString | libcst.BinaryOperation) -> bool:
    if isinstance(node, libcst.BinaryOperation):
        return (
            isinstance(node.left, libcst.SimpleString) and node.left.evaluated_value == SCHEME
        )
    return (
        len(node.parts) > 1
        and isinstance(node.parts[0], libcst.FormattedStringText)
        and node.parts[0].value == SCHEME
    )


def _sole_location(
    node: libcst.FormattedString | libcst.BinaryOperation,
) -> libcst.BaseExpression | None:
    """
    The expression that alone makes up the URL after its scheme.
    """
    if isinstance(node, libcst.BinaryOperation):
        return _without_string_conversion(node.right)
    formatted = node.parts[1]
    if (
        len(node.parts) != 2
        or not isinstance(formatted, libcst.FormattedStringExpression)
        or formatted.conversion not in (None, "s")
        or formatted.format_spec
        or formatted.equal is not None
    ):
        return None
    return _without_string_conversion(formatted.expression)


def _without_string_conversion(expression: libcst.BaseExpression) -> libcst.BaseExpression:
    if matchers.matches(expression, STRING_OF_ONE_VALUE):
        return expression.args[0].value
    if matchers.matches(expression, POSIX_STRING):
        return expression.func.value
    return expression


def _is_spelled_relative(construction: libcst.Call) -> bool:
    """
    Whether ``Path(...)`` is given no argument or a literal that is not absolute.
    """
    if not construction.args:
        return True
    first = construction.args[0].value
    return isinstance(first, libcst.SimpleString) and not str(first.evaluated_value).startswith("/")


def _as_uri(path: libcst.BaseExpression) -> libcst.Call:
    if isinstance(path, libcst.BinaryOperation) and not path.lpar:
        path = path.with_changes(lpar=[libcst.LeftParen()], rpar=[libcst.RightParen()])
    return libcst.Call(func=libcst.Attribute(value=path, attr=libcst.Name("as_uri")))


RULE = FileUrlFromPath()
