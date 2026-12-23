"""
Writes repository paths into text with forward slashes on every platform.
"""

from __future__ import annotations

from collections.abc import Iterator

import libcst
from libcst import matchers
from libcst.metadata import (
    Assignment,
    MetadataWrapper,
    ParentNodeProvider,
    QualifiedNameProvider,
    ScopeProvider,
)

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

LOCATIONS_CLASS = "basstler.locations.ProjectLocation"
METHODS_KEEPING_A_REPOSITORY_PATH = {
    "joinpath",
    "relative_to",
    "with_name",
    "with_stem",
    "with_suffix",
}
METHODS_MAKING_A_PATH_ABSOLUTE = {"absolute", "resolve"}
OTHER_CALLS_WRITING_A_PATH = {"builtins.format", "builtins.print", "os.fspath"}


class RepositoryPaths:
    """
    Tells which expressions of a module are paths made from `ProjectLocation`.
    """

    def __init__(self, metadata: MetadataWrapper) -> None:
        self._qualified_names = metadata.resolve(QualifiedNameProvider)
        self._scopes = metadata.resolve(ScopeProvider)
        self._parents = metadata.resolve(ParentNodeProvider)

    def qualified_name(self, node: libcst.CSTNode) -> str | None:
        """
        :return: The only qualified name of *node*, if it has exactly one.
        """
        found = self._qualified_names.get(node, ())
        # The provider may store a lazy value, which gives the names when called.
        names = {name.name for name in (found() if callable(found) else found)}
        return names.pop() if len(names) == 1 else None

    def is_repository_path(
        self, node: libcst.CSTNode, followed: frozenset[str] = frozenset()
    ) -> bool:
        """
        :param followed: The variables already followed to reach *node*.
        :return: Whether *node* is certainly a path object made from a location.
        """
        if isinstance(node, libcst.Name):
            return node.value not in followed and self._is_path_variable(
                node, followed | {node.value}
            )
        if isinstance(node, libcst.Attribute):
            if self.qualified_name(node.value) == LOCATIONS_CLASS:
                return node.attr.value.isupper()
            return node.attr.value == "parent" and self.is_repository_path(
                node.value, followed
            )
        if isinstance(node, libcst.BinaryOperation):
            return isinstance(
                node.operator, libcst.Divide
            ) and self.is_repository_path(node.left, followed)
        if isinstance(node, libcst.Call):
            if self.qualified_name(node.func) == "pathlib.Path":
                return len(node.args) == 1 and (
                    self.is_repository_path(node.args[0].value, followed)
                    or self.is_relative_link(node.args[0].value)
                )
            return (
                isinstance(node.func, libcst.Attribute)
                and node.func.attr.value in METHODS_KEEPING_A_REPOSITORY_PATH
                and self.is_repository_path(node.func.value, followed)
            )
        return False

    def _is_path_variable(self, name: libcst.Name, followed: frozenset[str]) -> bool:
        scope = self._scopes.get(name)
        assignments = list(scope[name.value]) if scope is not None else []
        return bool(assignments) and all(
            isinstance(assignment, Assignment)
            and self._is_assigned_a_path(assignment.node, followed)
            for assignment in assignments
        )

    def _is_assigned_a_path(
        self, target: libcst.CSTNode, followed: frozenset[str]
    ) -> bool:
        statement = self._parents.get(target)
        if isinstance(statement, libcst.AssignTarget):
            statement = self._parents.get(statement)
        return (
            isinstance(statement, (libcst.Assign, libcst.AnnAssign))
            and statement.value is not None
            and self.is_repository_path(statement.value, followed)
        )

    def is_path_elsewhere(self, node: libcst.CSTNode) -> bool:
        """
        :return: Whether *node* is a location made absolute or put under another root.
        """
        if isinstance(node, libcst.BinaryOperation):
            return isinstance(node.operator, libcst.Divide) and (
                self.is_repository_path(node.right) or self.is_path_elsewhere(node.left)
            )
        return (
            isinstance(node, libcst.Call)
            and isinstance(node.func, libcst.Attribute)
            and node.func.attr.value in METHODS_MAKING_A_PATH_ABSOLUTE
            and self.is_repository_path(node.func.value)
        )

    def is_relative_link(self, node: libcst.CSTNode) -> bool:
        """
        :return: Whether *node* is `os.path.relpath` of a repository path.
        """
        return (
            isinstance(node, libcst.Call)
            and self.qualified_name(node.func) == "os.path.relpath"
            and bool(node.args)
            and not node.args[0].star
            and (node.args[0].keyword is None or node.args[0].keyword.value == "path")
            and self._is_path_or_its_text(node.args[0].value)
        )

    def _is_path_or_its_text(self, node: libcst.CSTNode) -> bool:
        if matchers.matches(
            node,
            matchers.Call(
                func=matchers.Attribute(attr=matchers.Name("as_posix")), args=[]
            ),
        ):
            return self.is_repository_path(node.func.value)
        return self.is_repository_path(node)

    def is_given_to_pathlib(self, node: libcst.CSTNode) -> bool:
        """
        :return: Whether *node* is an argument of a class of `pathlib`.
        """
        argument = self._parents.get(node)
        call = self._parents.get(argument) if isinstance(argument, libcst.Arg) else None
        return isinstance(call, libcst.Call) and (
            self.qualified_name(call.func) or ""
        ).startswith("pathlib.")


def as_posix(path: libcst.BaseExpression) -> libcst.Call:
    """
    :return: The call of `as_posix` on *path*.
    """
    if isinstance(path, libcst.BinaryOperation) and not path.lpar:
        path = path.with_changes(
            lpar=[libcst.LeftParen()], rpar=[libcst.RightParen()]
        )
    return libcst.Call(
        func=libcst.Attribute(value=path, attr=libcst.Name("as_posix"))
    )


class RepositoryPathAsPosix(MatcherRule):
    """
    Turns a repository path into text with `as_posix`, not with the separator of the platform.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        paths = RepositoryPaths(module.metadata)
        for field in matchers.findall(module.module, matchers.FormattedStringExpression()):
            # `!r`, `!a` and `=` show the path object itself, for debugging.
            if field.conversion in (None, "s") and field.equal is None:
                yield from self._written_path(
                    paths,
                    place=field,
                    path=field.expression,
                    replacement=field.with_changes(expression=as_posix(field.expression)),
                    kind="f-string field",
                )
        for call in matchers.findall(module.module, matchers.Call()):
            yield from self._call(paths, call)

    def _call(
        self, paths: RepositoryPaths, call: libcst.Call
    ) -> Iterator[RewrittenNode | RefusedNode]:
        function = paths.qualified_name(call.func)
        if function == "builtins.str":
            if matchers.matches(call, matchers.Call(args=[matchers.Arg(keyword=None, star="")])):
                path = call.args[0].value
                yield from self._written_path(
                    paths,
                    place=call,
                    path=path,
                    replacement=as_posix(path).with_changes(lpar=call.lpar, rpar=call.rpar),
                    kind="str call",
                )
        elif function == "os.path.relpath":
            if paths.is_given_to_pathlib(call):
                return
            if paths.is_relative_link(call):
                wrapped = libcst.Call(func=libcst.Name("Path"), args=[libcst.Arg(call)])
                yield RewrittenNode(
                    node=call,
                    replacement=as_posix(wrapped),
                    imports=("from pathlib import Path",),
                    kind="relative path",
                )
            elif any(paths.is_repository_path(argument.value) for argument in call.args):
                yield RefusedNode(
                    node=call,
                    reason="only the start is known to be a repository path",
                )
        elif function in OTHER_CALLS_WRITING_A_PATH or matchers.matches(
            call.func,
            matchers.Attribute(
                value=matchers.SimpleString(), attr=matchers.Name("format")
            ),
        ):
            if any(paths.is_repository_path(argument.value) for argument in call.args):
                yield RefusedNode(
                    node=call,
                    reason="a repository path is written by a call the examples do not show",
                )

    def _written_path(
        self,
        paths: RepositoryPaths,
        *,
        place: libcst.CSTNode,
        path: libcst.BaseExpression,
        replacement: libcst.CSTNode,
        kind: str,
    ) -> Iterator[RewrittenNode | RefusedNode]:
        if paths.is_repository_path(path):
            yield RewrittenNode(node=place, replacement=replacement, imports=(), kind=kind)
        elif paths.is_path_elsewhere(path):
            yield RefusedNode(
                node=place,
                reason="the path is absolute or under another root, so may be meant for the platform",
            )


RULE = RepositoryPathAsPosix()
