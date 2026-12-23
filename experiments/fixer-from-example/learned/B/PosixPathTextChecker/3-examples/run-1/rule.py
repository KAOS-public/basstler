"""
Writes repository paths into text with forward slashes, whatever the platform.
"""

from __future__ import annotations

from collections.abc import Iterator

import libcst
from libcst import matchers
from libcst.helpers import parse_template_expression
from libcst.metadata import QualifiedNameProvider

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

LOCATIONS_CLASS = "basstler.locations.ProjectLocation"
PATH_CLASSES = ("pathlib.Path", "pathlib.PurePath")
METHODS_RETURNING_A_PATH = frozenset(
    {
        "absolute",
        "expanduser",
        "joinpath",
        "relative_to",
        "resolve",
        "with_name",
        "with_stem",
        "with_suffix",
    }
)

STR_CALL = matchers.Call(
    func=matchers.Name("str"), args=[matchers.Arg(keyword=None, star="")]
)
PARENTS_ITEM = matchers.Subscript(
    value=matchers.Attribute(attr=matchers.Name("parents")),
    slice=[matchers.SubscriptElement(slice=matchers.Index())],
)


class _RepositoryPaths:
    """
    Tells which expressions of a module are paths built from a project location.
    """

    def __init__(self, module: PositionedModule) -> None:
        self._qualified_names = module.metadata.resolve(QualifiedNameProvider)
        self._variables: frozenset[str] = frozenset()
        variables: set[str] = set()
        for assignment in matchers.findall(
            module.module, matchers.Assign() | matchers.AnnAssign()
        ):
            if assignment.value is None or not self.is_path(assignment.value):
                continue
            if isinstance(assignment, libcst.Assign):
                targets = [target.target for target in assignment.targets]
            else:
                targets = [assignment.target]
            for target in targets:
                if isinstance(target, libcst.Name):
                    variables |= self._names_of(target)
        self._variables = frozenset(variables)

    def _names_of(self, node: libcst.CSTNode) -> set[str]:
        names = self._qualified_names.get(node, ())
        # The provider may store a lazy value, which gives the names when called.
        if callable(names):
            names = names()
        return {name.name for name in names}

    def is_named(self, node: libcst.CSTNode, *names: str) -> bool:
        """
        :return: Whether *node* can only refer to one of *names*.
        """
        found = self._names_of(node)
        return bool(found) and found <= set(names)

    def is_path(self, node: libcst.CSTNode, *, through_variables: bool = False) -> bool:
        """
        :return: Whether *node* is a path built from a project location, or, with
            *through_variables*, from a variable that was assigned such a path.
        """

        def is_path(inner: libcst.CSTNode) -> bool:
            return self.is_path(inner, through_variables=through_variables)

        if isinstance(node, libcst.Name):
            return through_variables and bool(self._names_of(node) & self._variables)
        if isinstance(node, libcst.BinaryOperation):
            return isinstance(node.operator, libcst.Divide) and is_path(node.left)
        if isinstance(node, libcst.Attribute):
            if node.attr.value == "parent":
                return is_path(node.value)
            return node.attr.value.isupper() and self.is_named(node.value, LOCATIONS_CLASS)
        if matchers.matches(node, PARENTS_ITEM):
            return is_path(node.value.value)
        if isinstance(node, libcst.Call):
            first = node.args[0].value if node.args else None
            if self.is_named(node.func, *PATH_CLASSES):
                return first is not None and (
                    is_path(first)
                    or (
                        self.is_relpath(first)
                        and any(is_path(argument.value) for argument in first.args[:1])
                    )
                )
            if isinstance(node.func, libcst.Attribute):
                method = node.func.attr.value
                if method == "relative_to" and first is not None and is_path(first):
                    return True
                return method in METHODS_RETURNING_A_PATH and is_path(node.func.value)
        return False

    def is_relpath(self, node: libcst.CSTNode) -> bool:
        """
        :return: Whether *node* calls ``os.path.relpath``.
        """
        return isinstance(node, libcst.Call) and self.is_named(node.func, "os.path.relpath")


def _as_posix(path: libcst.BaseExpression) -> libcst.Call:
    """
    :return: The call of ``as_posix`` on *path*.
    """
    if isinstance(path, libcst.BinaryOperation) and not path.lpar:
        path = path.with_changes(lpar=[libcst.LeftParen()], rpar=[libcst.RightParen()])
    return libcst.Call(func=libcst.Attribute(value=path, attr=libcst.Name("as_posix")))


class RepositoryPathAsPosixText(MatcherRule):
    """
    Turns a repository path into text with ``as_posix``, not with ``str``, a plain
    f-string field or the bare result of ``os.path.relpath``.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        paths = _RepositoryPaths(module)
        yield from self._paths_made_text(module, paths)
        yield from self._relative_paths(module, paths)

    def _paths_made_text(
        self, module: PositionedModule, paths: _RepositoryPaths
    ) -> Iterator[RewrittenNode | RefusedNode]:
        places = [
            (call, call.args[0].value, "str of a repository path")
            for call in matchers.findall(module.module, STR_CALL)
            if paths.is_named(call.func, "builtins.str")
        ]
        places += [
            (field.expression, field.expression, "repository path in an f-string")
            for field in matchers.findall(
                module.module, matchers.FormattedStringExpression()
            )
            # "!r", "!a" and "=" show something other than the text of the path.
            if field.conversion in (None, "s") and field.equal is None
        ]
        for place, path, kind in places:
            if paths.is_path(path):
                yield RewrittenNode(
                    node=place, replacement=_as_posix(path), imports=(), kind=kind
                )
            elif paths.is_path(path, through_variables=True):
                yield RefusedNode(
                    node=place,
                    reason="the variable was assigned a repository path, but may hold another value",
                )

    def _relative_paths(
        self, module: PositionedModule, paths: _RepositoryPaths
    ) -> Iterator[RewrittenNode | RefusedNode]:
        calls = matchers.findall(module.module, matchers.Call())
        made_paths_again = {
            argument.value
            for call in calls
            if paths.is_named(call.func, *PATH_CLASSES)
            for argument in call.args
        }
        for call in calls:
            if not paths.is_relpath(call) or call in made_paths_again:
                continue
            if any(
                paths.is_path(argument.value)
                for argument in call.args[:1]
                if argument.keyword is None or argument.keyword.value == "path"
            ):
                yield RewrittenNode(
                    node=call,
                    replacement=parse_template_expression(
                        "Path({relative}).as_posix()", relative=call
                    ),
                    imports=("from pathlib import Path",),
                    kind="relpath of a repository path",
                )
            elif any(
                paths.is_path(argument.value, through_variables=True) for argument in call.args
            ):
                yield RefusedNode(
                    node=call,
                    reason="it is not certain that the path made relative is a repository path",
                )


RULE = RepositoryPathAsPosixText()
