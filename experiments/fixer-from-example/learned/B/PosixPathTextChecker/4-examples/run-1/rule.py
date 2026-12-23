"""
Writes a repository path into text with forward slashes on every platform.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

import libcst
from libcst import matchers
from libcst.helpers import parse_template_expression
from libcst.metadata import ParentNodeProvider, QualifiedNameProvider, ScopeProvider

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

LOCATION_NAME = re.compile(r"basstler\.locations\.ProjectLocation\.[A-Z][A-Z0-9_]*")
PATH_CLASSES = {"pathlib.Path", "pathlib.PurePath", "pathlib.PosixPath", "pathlib.PurePosixPath"}

JOINED_PATH = matchers.BinaryOperation(operator=matchers.Divide())
PARENT_PATH = matchers.Attribute(attr=matchers.Name("parent"))
ANCESTOR_PATH = matchers.Subscript(
    value=matchers.Attribute(attr=matchers.Name("parents")),
    slice=[matchers.SubscriptElement(slice=matchers.Index())],
)
DERIVED_PATH = matchers.Call(
    func=matchers.Attribute(
        attr=matchers.OneOf(
            *(
                matchers.Name(method)
                for method in (
                    "absolute",
                    "expanduser",
                    "joinpath",
                    "relative_to",
                    "resolve",
                    "with_name",
                    "with_stem",
                    "with_suffix",
                )
            )
        )
    )
)
POSIX_TEXT = matchers.Call(func=matchers.Attribute(attr=matchers.Name("as_posix")), args=[])
PLAIN_ARGUMENT = matchers.Arg(keyword=None, star="")


def start_of_path(node: libcst.BaseExpression) -> libcst.BaseExpression:
    """
    :return: The expression that the path *node* is derived from, or *node* itself.
    """
    while True:
        if matchers.matches(node, JOINED_PATH):
            node = node.left
        elif matchers.matches(node, PARENT_PATH):
            node = node.value
        elif matchers.matches(node, ANCESTOR_PATH):
            node = node.value.value
        elif matchers.matches(node, DERIVED_PATH):
            node = node.func.value
        else:
            return node


def posix_text(path: libcst.BaseExpression) -> libcst.BaseExpression:
    """
    :return: The call of ``as_posix`` on *path*.
    """
    if isinstance(path, libcst.BinaryOperation) and not path.lpar:
        path = path.with_changes(lpar=[libcst.LeftParen()], rpar=[libcst.RightParen()])
    return libcst.Call(func=libcst.Attribute(value=path, attr=libcst.Name("as_posix")))


class ModuleNames:
    """
    Answers what the expressions of one module refer to.
    """

    def __init__(self, module: PositionedModule) -> None:
        self.qualified_names = module.metadata.resolve(QualifiedNameProvider)
        self.scopes = module.metadata.resolve(ScopeProvider)
        self.parents = module.metadata.resolve(ParentNodeProvider)

    def names_of(self, node: libcst.CSTNode) -> set[str]:
        """
        :return: The qualified names *node* may have.
        """
        names = self.qualified_names.get(node, ())
        # libcst may store the names as a lazy value, which is called to obtain them.
        if callable(names):
            names = names()
        return {name.name for name in names or ()}

    def is_location(self, node: libcst.BaseExpression) -> bool:
        """
        :return: Whether *node* is a member of ``ProjectLocation``.
        """
        names = self.names_of(node) if isinstance(node, libcst.Attribute) else set()
        return bool(names) and all(LOCATION_NAME.fullmatch(name) for name in names)

    def assigned_value(self, name: libcst.Name) -> libcst.BaseExpression | None:
        """
        :return: The value of the variable *name* where it is assigned exactly once.
        """
        scope = self.scopes.get(name)
        assignments = list(scope[name.value]) if scope is not None else []
        if len(assignments) != 1:
            return None
        target = getattr(assignments[0], "node", None)
        if not isinstance(target, libcst.Name):
            return None
        statement = self.parents.get(target)
        if isinstance(statement, libcst.AssignTarget):
            statement = self.parents[statement]
        if isinstance(statement, (libcst.Assign, libcst.AnnAssign)):
            return statement.value
        return None

    def is_repository_path(self, node: libcst.BaseExpression) -> bool:
        """
        :return: Whether *node* is a path that starts at a member of ``ProjectLocation``.
        """
        start = start_of_path(node)
        if isinstance(start, libcst.Name):
            value = self.assigned_value(start)
            return value is not None and self.is_location(start_of_path(value))
        return self.is_location(start)

    def is_made_a_path(self, call: libcst.Call) -> bool:
        """
        :return: Whether *call* is an argument of a path class.
        """
        argument = self.parents.get(call)
        outer = self.parents.get(argument) if isinstance(argument, libcst.Arg) else None
        return isinstance(outer, libcst.Call) and bool(self.names_of(outer.func) & PATH_CLASSES)


class RepositoryPathAsPosixText(MatcherRule):
    """
    Corrects a path of ``ProjectLocation`` that becomes text with the separators of the
    platform: through ``str``, an f-string field or ``os.path.relpath``.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        names = ModuleNames(module)
        for field in matchers.findall(module.module, matchers.FormattedStringExpression()):
            yield from self.field_matches(field, names)
        for call in matchers.findall(
            module.module, matchers.Call(args=[PLAIN_ARGUMENT, matchers.ZeroOrMore()])
        ):
            called = names.names_of(call.func)
            if called == {"builtins.str"} and len(call.args) == 1:
                path = call.args[0].value
                if names.is_repository_path(path):
                    yield RewrittenNode(
                        node=call, replacement=posix_text(path), imports=(), kind="str of a path"
                    )
            elif called == {"os.fspath"} and names.is_repository_path(call.args[0].value):
                yield RefusedNode(
                    node=call, reason="os.fspath may be meant to give the platform's own path"
                )
            elif called == {"os.path.relpath"} and not names.is_made_a_path(call):
                yield from self.relative_path_matches(call, names)

    def field_matches(
        self, field: libcst.FormattedStringExpression, names: ModuleNames
    ) -> Iterator[RewrittenNode | RefusedNode]:
        """
        :return: The match for an f-string field that holds a repository path.
        """
        if not names.is_repository_path(field.expression):
            return
        if field.equal is not None or field.conversion not in (None, "s"):
            yield RefusedNode(node=field, reason="the field shows the path's representation")
            return
        yield RewrittenNode(
            node=field,
            replacement=field.with_changes(
                expression=posix_text(field.expression), conversion=None
            ),
            imports=(),
            kind="path in an f-string field",
        )

    def relative_path_matches(
        self, call: libcst.Call, names: ModuleNames
    ) -> Iterator[RewrittenNode | RefusedNode]:
        """
        :return: The match for a call of ``os.path.relpath`` that involves a repository path.
        """
        target = call.args[0].value
        if matchers.matches(target, POSIX_TEXT):
            target = target.func.value
        if names.is_repository_path(target):
            yield RewrittenNode(
                node=call,
                replacement=parse_template_expression("Path({call}).as_posix()", call=call),
                imports=("from pathlib import Path",),
                kind="relative path to a repository path",
            )
        elif any(names.is_repository_path(argument.value) for argument in call.args[1:]):
            yield RefusedNode(
                node=call, reason="only the start of the relative path is a repository path"
            )


RULE = RepositoryPathAsPosixText()
