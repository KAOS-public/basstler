from __future__ import annotations

from collections.abc import Iterator

import libcst
from libcst import matchers
from libcst.metadata import (
    Assignment,
    ExpressionContext,
    ExpressionContextProvider,
    ParentNodeProvider,
    ScopeProvider,
)

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

PATH_CLASS = "pathlib.Path"
ABSOLUTE_PATH_FACTORIES = {"pathlib.Path.cwd", "pathlib.Path.home"}
METHODS_MAKING_ABSOLUTE = {"resolve", "absolute"}
METHODS_GIVING_A_PATH = {"expanduser", "joinpath", "with_name", "with_stem", "with_suffix"}
PROPERTY_DECORATORS = {"builtins.property", "functools.cached_property"}


class PathExpressions:
    """
    Tells which expressions of a module are certainly a `pathlib.Path`.

    A path visibly built from a relative literal counts only where `may_be_relative`,
    because `as_uri` raises on a relative path.
    """

    def __init__(self, module: PositionedModule) -> None:
        self._scopes = module.metadata.resolve(ScopeProvider)
        self._parents = module.metadata.resolve(ParentNodeProvider)
        self._contexts = module.metadata.resolve(ExpressionContextProvider)
        self._targets_in_progress: set[libcst.CSTNode] = set()

    def is_path(self, node: libcst.CSTNode, *, may_be_relative: bool = False) -> bool:
        if isinstance(node, libcst.Call):
            return self._call_gives_path(node, may_be_relative)
        if isinstance(node, libcst.BinaryOperation):
            return isinstance(node.operator, libcst.Divide) and self.is_path(
                node.left, may_be_relative=may_be_relative
            )
        if isinstance(node, libcst.Name):
            return self._name_is_path(node, may_be_relative)
        if isinstance(node, libcst.Attribute):
            if matchers.matches(node.value, matchers.Name("self")):
                return self._own_attribute_is_path(node, may_be_relative)
            return node.attr.value == "parent" and self.is_path(
                node.value, may_be_relative=may_be_relative
            )
        return False

    def _call_gives_path(self, call: libcst.Call, may_be_relative: bool) -> bool:
        if self._is_named(call.func, {PATH_CLASS}):
            return may_be_relative or not self._is_built_relative(call)
        if self._is_named(call.func, ABSOLUTE_PATH_FACTORIES):
            return True
        if not isinstance(call.func, libcst.Attribute):
            return False
        method = call.func.attr.value
        if method in METHODS_MAKING_ABSOLUTE:
            return self.is_path(call.func.value, may_be_relative=True)
        return method in METHODS_GIVING_A_PATH and self.is_path(
            call.func.value, may_be_relative=may_be_relative
        )

    @staticmethod
    def _is_built_relative(call: libcst.Call) -> bool:
        if not call.args:
            return True
        first = call.args[0].value
        return isinstance(first, libcst.SimpleString) and not str(
            first.evaluated_value
        ).startswith("/")

    def _name_is_path(self, name: libcst.Name, may_be_relative: bool) -> bool:
        scope = self._scopes.get(name)
        assignments = scope[name.value] if scope is not None else ()
        return bool(assignments) and all(
            isinstance(assignment, Assignment)
            and self._target_is_path(assignment.node, may_be_relative)
            for assignment in assignments
        )

    def _own_attribute_is_path(self, attribute: libcst.Attribute, may_be_relative: bool) -> bool:
        """
        Whether everything the enclosing class binds to `self.<name>` is a path.
        """
        owner = self._parents.get(attribute)
        while owner is not None and not isinstance(owner, libcst.ClassDef):
            owner = self._parents.get(owner)
        if owner is None:
            return False
        name = attribute.attr.value
        class_scope = self._scopes.get(owner.body.body[0])
        declared = class_scope.assignments[name] if class_scope is not None else ()
        bindings = [assignment.node for assignment in declared]
        bindings += [
            found
            for found in matchers.findall(
                owner,
                matchers.Attribute(value=matchers.Name("self"), attr=matchers.Name(name)),
            )
            if self._contexts.get(found) is ExpressionContext.STORE
        ]
        return bool(bindings) and all(
            self._is_path_property(binding) or self._target_is_path(binding, may_be_relative)
            for binding in bindings
        )

    def _is_path_property(self, node: libcst.CSTNode) -> bool:
        return (
            isinstance(node, libcst.FunctionDef)
            and any(
                self._is_named(decorator.decorator, PROPERTY_DECORATORS)
                for decorator in node.decorators
            )
            and self._is_path_annotation(node.returns)
        )

    def _target_is_path(self, target: libcst.CSTNode, may_be_relative: bool) -> bool:
        if target in self._targets_in_progress:
            # As in `path = path.resolve()`: the other bindings decide.
            return True
        self._targets_in_progress.add(target)
        try:
            parent = self._parents.get(target)
            if isinstance(parent, libcst.AssignTarget):
                assign = self._parents[parent]
                return self.is_path(assign.value, may_be_relative=may_be_relative)
            if isinstance(parent, libcst.NamedExpr):
                return self.is_path(parent.value, may_be_relative=may_be_relative)
            if isinstance(parent, libcst.AnnAssign):
                return self._is_path_annotation(parent.annotation)
            if isinstance(parent, libcst.Param):
                return parent.star not in ("*", "**") and self._is_path_annotation(
                    parent.annotation
                )
            return False
        finally:
            self._targets_in_progress.discard(target)

    def _is_path_annotation(self, annotation: libcst.Annotation | None) -> bool:
        return annotation is not None and self._is_named(annotation.annotation, {PATH_CLASS})

    def _is_named(self, node: libcst.CSTNode, qualified_names: set[str]) -> bool:
        scope = self._scopes.get(node)
        if scope is None or not isinstance(node, (libcst.Name, libcst.Attribute)):
            return False
        found = {name.name for name in scope.get_qualified_names_for(node)}
        return bool(found) and found <= qualified_names


class PathAsUri(MatcherRule):
    """
    Corrects a file URL built by putting a path after `file://` in an f-string:
    `f"file://{path}"` becomes `path.as_uri()`.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        paths = PathExpressions(module)
        parents = module.metadata.resolve(ParentNodeProvider)
        file_url = matchers.FormattedString(
            parts=[
                matchers.FormattedStringText("file://"),
                matchers.FormattedStringExpression(),
                matchers.ZeroOrMore(),
            ]
        )
        for url in matchers.findall(module.module, file_url):
            inserted = url.parts[1]
            if not paths.is_path(inserted.expression):
                yield RefusedNode(
                    node=url,
                    reason="cannot tell that the value after file:// is a Path `as_uri` accepts",
                )
            elif len(url.parts) > 2 or isinstance(parents.get(url), libcst.ConcatenatedString):
                yield RefusedNode(node=url, reason="the URL has more text than the path")
            elif inserted.conversion or inserted.format_spec or inserted.equal:
                yield RefusedNode(node=url, reason="the path is formatted in a special way")
            else:
                yield RewrittenNode(
                    node=url,
                    replacement=self._as_uri(inserted.expression),
                    imports=(),
                    kind="path after file://",
                )

    @staticmethod
    def _as_uri(path: libcst.BaseExpression) -> libcst.Call:
        if isinstance(path, libcst.BinaryOperation) and not path.lpar:
            path = path.with_changes(lpar=[libcst.LeftParen()], rpar=[libcst.RightParen()])
        return libcst.Call(func=libcst.Attribute(value=path, attr=libcst.Name("as_uri")))


RULE = PathAsUri()
