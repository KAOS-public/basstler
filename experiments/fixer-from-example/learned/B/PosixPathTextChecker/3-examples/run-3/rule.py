"""
Writes a repository path into text with forward slashes on every platform.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

import libcst
from libcst import matchers
from libcst.helpers import parse_template_expression
from libcst.metadata import Assignment, ParentNodeProvider, QualifiedNameProvider, ScopeProvider

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

LOCATION_MEMBER = re.compile(r"basstler\.locations\.ProjectLocation\.[A-Z][A-Z0-9_]*")
"""
The qualified name of a repository path.
"""

METHODS_GIVING_A_PATH = frozenset(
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
"""
The methods of a path that return another path.
"""


class RepositoryPaths:
    """
    Tells which expressions of a module are repository paths.
    """

    def __init__(self, module: PositionedModule) -> None:
        self.module = module.module
        self.qualified_names = module.metadata.resolve(QualifiedNameProvider)
        self.parents = module.metadata.resolve(ParentNodeProvider)
        self.scopes = module.metadata.resolve(ScopeProvider)

    def names_of(self, node: libcst.CSTNode) -> set[str]:
        """
        :return: The qualified names *node* may stand for.
        """
        names = self.qualified_names.get(node, ())
        if callable(names):  # libcst may compute metadata lazily
            names = names()
        return {name.name for name in names}

    def is_path(self, node: libcst.CSTNode) -> bool:
        """
        :return: Whether *node* is a repository path, or a variable only ever assigned one.
        """
        if isinstance(node, libcst.Name):
            value = self.only_value_of(node)
            return value is not None and self.is_path_expression(value)
        return self.is_path_expression(node)

    def is_path_expression(self, node: libcst.CSTNode) -> bool:
        """
        :return: Whether *node* is a location, or a path derived from one or from a variable
            holding one.
        """
        if isinstance(node, libcst.Attribute):
            if any(LOCATION_MEMBER.fullmatch(name) for name in self.names_of(node)):
                return True
            return node.attr.value == "parent" and self.is_path_expression(node.value)
        if isinstance(node, libcst.BinaryOperation):
            return isinstance(node.operator, libcst.Divide) and self.is_path_expression(node.left)
        if isinstance(node, libcst.Call) and isinstance(node.func, libcst.Attribute):
            return node.func.attr.value in METHODS_GIVING_A_PATH and self.is_path_expression(
                node.func.value
            )
        if matchers.matches(
            node,
            matchers.Subscript(
                value=matchers.Attribute(attr=matchers.Name("parents")),
                slice=[matchers.SubscriptElement(slice=matchers.Index())],
            ),
        ):
            return self.is_path_expression(node.value.value)
        return False

    def only_value_of(self, name: libcst.Name) -> libcst.BaseExpression | None:
        """
        :return: The value of the variable *name* if it is assigned exactly once.
        """
        scope = self.scopes.get(name)
        assignments = tuple(scope[name.value]) if scope is not None else ()
        if len(assignments) != 1 or not isinstance(assignments[0], Assignment):
            return None
        statement = self.parents.get(assignments[0].node)
        if isinstance(statement, libcst.AssignTarget):
            statement = self.parents.get(statement)
        if isinstance(statement, (libcst.Assign, libcst.AnnAssign)):
            return statement.value
        return None

    def is_argument_of_pathlib(self, call: libcst.Call) -> bool:
        """
        :return: Whether *call* is already wrapped in a path, as in ``Path(call)``.
        """
        argument = self.parents.get(call)
        if not isinstance(argument, libcst.Arg):
            return False
        outer = self.parents.get(argument)
        return isinstance(outer, libcst.Call) and any(
            name.startswith("pathlib.") for name in self.names_of(outer.func)
        )

    def as_posix(self, path: libcst.BaseExpression) -> libcst.BaseExpression:
        """
        :return: The call of ``as_posix`` on *path*, in parentheses where it needs them.
        """
        needs_parentheses = isinstance(
            path, libcst.BinaryOperation
        ) or "\n" in self.module.code_for_node(path)
        if needs_parentheses and not path.lpar:
            path = path.with_changes(
                lpar=[libcst.LeftParen()], rpar=[libcst.RightParen()]
            )
        return libcst.Call(
            func=libcst.Attribute(value=path, attr=libcst.Name("as_posix"))
        )


class RepositoryPathAsPosix(MatcherRule):
    """
    Turns a repository path into text with ``as_posix`` where an f-string field, ``str`` or
    ``os.path.relpath`` would use the separator of the platform.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        paths = RepositoryPaths(module)
        for field in matchers.findall(module.module, matchers.FormattedStringExpression()):
            if paths.is_path(field.expression):
                yield self.correct_field(field, paths)
        for call in matchers.findall(module.module, matchers.Call()):
            names = paths.names_of(call.func)
            if names == {"builtins.str"}:
                yield from self.correct_str(call, paths)
            elif names == {"os.path.relpath"}:
                yield from self.correct_relpath(call, paths)

    def correct_field(
        self, field: libcst.FormattedStringExpression, paths: RepositoryPaths
    ) -> RewrittenNode | RefusedNode:
        """
        :return: The correction of an f-string field that holds a repository path.
        """
        if field.equal is not None or field.conversion in ("r", "a"):
            return RefusedNode(
                node=field.expression, reason="the field shows the repr of the path"
            )
        if field.format_spec is not None and field.conversion is None:
            return RefusedNode(
                node=field.expression, reason="a path does not support a format specification"
            )
        return RewrittenNode(
            node=field.expression,
            replacement=paths.as_posix(field.expression),
            imports=(),
            kind="f-string field",
        )

    def correct_str(
        self, call: libcst.Call, paths: RepositoryPaths
    ) -> Iterator[RewrittenNode | RefusedNode]:
        """
        :return: The correction of ``str(path)``, if its argument is a repository path.
        """
        if not matchers.matches(
            call, matchers.Call(args=[matchers.Arg(keyword=None, star="")])
        ):
            return
        path = call.args[0].value
        if not paths.is_path(path):
            return
        if matchers.findall(call, matchers.Comment()):
            yield RefusedNode(node=call, reason="a comment inside the call could be lost")
            return
        replacement = paths.as_posix(path)
        yield RewrittenNode(
            node=call,
            replacement=replacement.with_changes(lpar=call.lpar, rpar=call.rpar),
            imports=(),
            kind="str of a path",
        )

    def correct_relpath(
        self, call: libcst.Call, paths: RepositoryPaths
    ) -> Iterator[RewrittenNode | RefusedNode]:
        """
        :return: The correction of ``os.path.relpath``, if it is given a repository path.
        """
        if paths.is_argument_of_pathlib(call):
            return
        path_arguments = [argument for argument in call.args if paths.is_path(argument.value)]
        if not path_arguments:
            return
        first = call.args[0]
        if first is not path_arguments[0] or first.star or first.keyword is not None:
            yield RefusedNode(
                node=call, reason="the path made relative is not known to be a repository path"
            )
            return
        yield RewrittenNode(
            node=call,
            replacement=parse_template_expression("Path({call}).as_posix()", call=call),
            imports=("from pathlib import Path",),
            kind="relative path",
        )


RULE = RepositoryPathAsPosix()
