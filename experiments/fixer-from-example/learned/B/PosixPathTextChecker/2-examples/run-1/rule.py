"""
Writes a repository path into text with as_posix, not with str or a bare f-string field.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterator, Mapping

import libcst
from libcst import matchers
from libcst.metadata import QualifiedName, QualifiedNameProvider

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

QualifiedNames = Mapping[
    libcst.CSTNode, Collection[QualifiedName] | Callable[[], Collection[QualifiedName]]
]
"""
The names of each node, or a lazy value of libcst that gives them when it is called.
"""

PROJECT_LOCATION = "basstler.locations.ProjectLocation"

METHODS_KEEPING_A_REPOSITORY_PATH = frozenset({"joinpath", "with_name", "with_stem", "with_suffix"})

METHODS_LEAVING_THE_REPOSITORY = frozenset({"absolute", "relative_to", "resolve"})

STR_OF_ONE_VALUE = matchers.Call(
    func=matchers.Name("str"),
    args=[matchers.Arg(keyword=None, star="")],
)


def is_named(node: libcst.CSTNode, *, name: str, names: QualifiedNames) -> bool:
    """
    :return: Whether the node can only refer to the given qualified name.
    """
    found = names.get(node, ())
    qualified_names = found() if callable(found) else found
    return {qualified.name for qualified in qualified_names} == {name}


def is_repository_path(node: libcst.BaseExpression, *, names: QualifiedNames) -> bool:
    """
    :return: Whether the node is a member of ProjectLocation, or a path derived from one.
    """
    match node:
        case libcst.BinaryOperation(left=left, operator=libcst.Divide()):
            return is_repository_path(left, names=names)
        case libcst.Call(func=libcst.Attribute(value=value, attr=method)):
            return method.value in METHODS_KEEPING_A_REPOSITORY_PATH and is_repository_path(
                value, names=names
            )
        case libcst.Attribute(value=value, attr=libcst.Name(value="parent")):
            return is_repository_path(value, names=names)
        case libcst.Attribute(value=libcst.Name() | libcst.Attribute() as owner, attr=member):
            return member.value.isupper() and is_named(owner, name=PROJECT_LOCATION, names=names)
        case _:
            return False


def is_path_of_unclear_root(node: libcst.BaseExpression, *, names: QualifiedNames) -> bool:
    """
    :return: Whether the node uses a repository path to make one that may lie elsewhere.
    """
    match node:
        case libcst.BinaryOperation(operator=libcst.Divide(), right=right):
            return is_repository_path(right, names=names)
        case libcst.Call(func=libcst.Attribute(value=value, attr=method)):
            return method.value in METHODS_LEAVING_THE_REPOSITORY and is_repository_path(
                value, names=names
            )
        case _:
            return False


def as_posix_call(path: libcst.BaseExpression) -> libcst.Call:
    """
    :return: The call of as_posix on the path, which is parenthesized where it has to be.
    """
    spans_lines = bool(matchers.findall(path, matchers.ParenthesizedWhitespace()))
    if not path.lpar and (isinstance(path, libcst.BinaryOperation) or spans_lines):
        path = path.with_changes(lpar=[libcst.LeftParen()], rpar=[libcst.RightParen()])
    return libcst.Call(func=libcst.Attribute(value=path, attr=libcst.Name("as_posix")))


def comment_count(node: libcst.CSTNode) -> int:
    """
    :return: How many comments the node holds.
    """
    return len(matchers.findall(node, matchers.Comment()))


class RepositoryPathAsPosix(MatcherRule):
    """
    Turns a repository path into text with as_posix, which is the same on every platform.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        names = module.metadata.resolve(QualifiedNameProvider)

        for call in matchers.findall(module.module, STR_OF_ONE_VALUE):
            if not is_named(call.func, name="builtins.str", names=names):
                continue
            path = call.args[0].value
            if is_path_of_unclear_root(path, names=names):
                yield RefusedNode(node=call, reason="the path may lie outside the repository")
            elif not is_repository_path(path, names=names):
                continue
            elif comment_count(call) != comment_count(path):
                yield RefusedNode(node=call, reason="a comment inside str() would be lost")
            else:
                yield RewrittenNode(
                    node=call,
                    replacement=as_posix_call(path).with_changes(lpar=call.lpar, rpar=call.rpar),
                    imports=(),
                    kind="str of a repository path",
                )

        for field in matchers.findall(module.module, matchers.FormattedStringExpression()):
            path = field.expression
            if field.conversion not in (None, "s"):
                continue
            if is_path_of_unclear_root(path, names=names):
                yield RefusedNode(node=path, reason="the path may lie outside the repository")
            elif not is_repository_path(path, names=names):
                continue
            elif field.equal is not None or field.format_spec is not None:
                yield RefusedNode(node=path, reason="the field has '=' or a format specification")
            else:
                yield RewrittenNode(
                    node=path,
                    replacement=as_posix_call(path),
                    imports=(),
                    kind="repository path in an f-string field",
                )


RULE = RepositoryPathAsPosix()
