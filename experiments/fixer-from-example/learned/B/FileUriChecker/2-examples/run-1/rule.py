from __future__ import annotations

from collections.abc import Iterator

import libcst
from libcst import matchers
from libcst.metadata import Assignment, ParentNodeProvider, ScopeProvider

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

FILE_SCHEME = "file://"
PATH_CLASS = "pathlib.Path"
ABSOLUTE_CONSTRUCTORS = {"pathlib.Path.cwd", "pathlib.Path.home"}
METHODS_MAKING_ABSOLUTE = {"resolve", "absolute"}
METHODS_KEEPING_ABSOLUTE = {"joinpath", "with_name", "with_stem", "with_suffix"}
PYTEST_ABSOLUTE_FIXTURE = "tmp_path"


class PathKnowledge:
    """
    Tells which expressions of a module are certainly paths, and certainly absolute ones.
    """

    def __init__(self, module: PositionedModule) -> None:
        self.scopes = module.metadata.resolve(ScopeProvider)
        self.parents = module.metadata.resolve(ParentNodeProvider)

    def is_path(
        self,
        expression: libcst.BaseExpression,
        *,
        absolute: bool,
        assumed: frozenset[libcst.CSTNode] = frozenset(),
    ) -> bool:
        """
        `assumed` holds the bindings being examined, so that `path = path / "x"` ends.
        """
        match expression:
            case libcst.Name():
                return self._is_name_of_path(expression, absolute=absolute, assumed=assumed)
            case libcst.BinaryOperation(left=origin, operator=libcst.Divide()):
                return self.is_path(origin, absolute=absolute, assumed=assumed)
            case libcst.Attribute(value=origin, attr=libcst.Name(value="parent")):
                return self.is_path(origin, absolute=absolute, assumed=assumed)
            case libcst.Call(func=function):
                if self._is_named(function, ABSOLUTE_CONSTRUCTORS):
                    return True
                if self._is_named(function, {PATH_CLASS}):
                    return not absolute
                return self._is_method_giving_path(function, absolute=absolute, assumed=assumed)
        return False

    def _is_method_giving_path(
        self,
        function: libcst.BaseExpression,
        *,
        absolute: bool,
        assumed: frozenset[libcst.CSTNode],
    ) -> bool:
        if not isinstance(function, libcst.Attribute):
            return False
        method = function.attr.value
        if method in METHODS_MAKING_ABSOLUTE:
            # What is assumed absolute is also assumed to be a path.
            return self.is_path(function.value, absolute=False, assumed=assumed)
        if method in METHODS_KEEPING_ABSOLUTE:
            return self.is_path(function.value, absolute=absolute, assumed=assumed)
        return False

    def _is_name_of_path(
        self,
        name: libcst.Name,
        *,
        absolute: bool,
        assumed: frozenset[libcst.CSTNode],
    ) -> bool:
        scope = self.scopes.get(name)
        if scope is None:
            return False
        assignments = scope[name.value]
        return bool(assignments) and all(
            isinstance(assignment, Assignment)
            and (
                assignment.node in assumed
                or self._binds_path(
                    assignment.node,
                    absolute=absolute,
                    assumed=assumed | {assignment.node},
                )
            )
            for assignment in assignments
        )

    def _binds_path(
        self,
        target: libcst.CSTNode,
        *,
        absolute: bool,
        assumed: frozenset[libcst.CSTNode],
    ) -> bool:
        binding = self.parents.get(target)
        if isinstance(binding, libcst.AssignTarget):
            binding = self.parents.get(binding)
        match binding:
            case libcst.Param(annotation=libcst.Annotation(annotation=annotation)):
                return (
                    binding.star not in ("*", "**")
                    and self._is_named(annotation, {PATH_CLASS})
                    and (not absolute or binding.name.value == PYTEST_ABSOLUTE_FIXTURE)
                )
            case libcst.AnnAssign(annotation=libcst.Annotation(annotation=annotation)):
                if not absolute and self._is_named(annotation, {PATH_CLASS}):
                    return True
                return binding.value is not None and self.is_path(
                    binding.value, absolute=absolute, assumed=assumed
                )
            case libcst.Assign(value=value):
                return self.is_path(value, absolute=absolute, assumed=assumed)
        return False

    def _is_named(self, expression: libcst.BaseExpression, names: set[str]) -> bool:
        scope = self.scopes.get(expression)
        if scope is None:
            return False
        found = {qualified.name for qualified in scope.get_qualified_names_for(expression)}
        return bool(found) and found <= names


def call_as_uri(
    path: libcst.BaseExpression, *, replaced: libcst.FormattedString
) -> libcst.Call:
    if isinstance(path, libcst.BinaryOperation) and not path.lpar:
        path = path.with_changes(lpar=[libcst.LeftParen()], rpar=[libcst.RightParen()])
    return libcst.Call(
        func=libcst.Attribute(value=path, attr=libcst.Name("as_uri")),
        lpar=replaced.lpar,
        rpar=replaced.rpar,
    )


class FileUrlFromPath(MatcherRule):
    """
    Replaces `f"file://{path}"` by `path.as_uri()`, which also escapes the path.

    `as_uri` raises on a relative path, so the path must be seen to be absolute.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        knowledge = PathKnowledge(module)
        for string in matchers.findall(module.module, matchers.FormattedString()):
            match string.parts:
                case [
                    libcst.FormattedStringText(value=prefix),
                    libcst.FormattedStringExpression() as inserted,
                    *rest,
                ] if prefix.startswith(FILE_SCHEME):
                    pass
                case _:
                    continue
            path = inserted.expression
            if prefix != FILE_SCHEME or rest:
                if knowledge.is_path(path, absolute=False):
                    yield RefusedNode(
                        node=string, reason="the file URL holds more than the path"
                    )
            elif isinstance(knowledge.parents.get(string), libcst.ConcatenatedString):
                yield RefusedNode(
                    node=string, reason="the file URL is concatenated with another string"
                )
            elif inserted.conversion or inserted.format_spec or inserted.equal:
                yield RefusedNode(node=string, reason="the path is specially formatted")
            elif not knowledge.is_path(path, absolute=True):
                yield RefusedNode(
                    node=string, reason="the value is not known to be an absolute pathlib.Path"
                )
            else:
                yield RewrittenNode(
                    node=string,
                    replacement=call_as_uri(path, replaced=string),
                    imports=(),
                    kind="file URL of an absolute path",
                )


RULE = FileUrlFromPath()
