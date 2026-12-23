"""
Corrects repository paths that are put into f-strings without `as_posix()`.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterator

import libcst
from libcst import matchers
from libcst.metadata import QualifiedName, QualifiedNameProvider

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

LOCATION_MEMBER_NAME = re.compile(r"basstler\.locations\.ProjectLocation\.[A-Z][A-Z0-9_]*")

METHODS_RETURNING_A_PATH = frozenset(
    {
        "absolute",
        "joinpath",
        "relative_to",
        "resolve",
        "with_name",
        "with_stem",
        "with_suffix",
    }
)


def _are_location_member_names(names: Collection[QualifiedName]) -> bool:
    """
    :return: Whether the names all mean a member of `ProjectLocation`.
    """
    return bool(names) and all(LOCATION_MEMBER_NAME.fullmatch(name.name) for name in names)


LOCATION_MEMBER = matchers.Attribute(
    metadata=matchers.MatchMetadataIfTrue(QualifiedNameProvider, _are_location_member_names)
)


def _is_repository_path(expression: libcst.BaseExpression, module: PositionedModule) -> bool:
    """
    :return: Whether the expression is a `ProjectLocation` member or a path derived from one.
    """
    if matchers.matches(expression, LOCATION_MEMBER, metadata_resolver=module.metadata):
        return True
    match expression:
        case libcst.Attribute(value=origin, attr=libcst.Name(value="parent")):
            return _is_repository_path(origin, module)
        case libcst.Subscript(
            value=libcst.Attribute(value=origin, attr=libcst.Name(value="parents")),
            slice=[libcst.SubscriptElement(slice=libcst.Index())],
        ):
            return _is_repository_path(origin, module)
        case libcst.BinaryOperation(left=origin, operator=libcst.Divide()):
            return _is_repository_path(origin, module)
        case libcst.Call(func=libcst.Attribute(value=origin, attr=libcst.Name(value=method))):
            return method in METHODS_RETURNING_A_PATH and _is_repository_path(origin, module)
    return False


def _as_posix(path: libcst.BaseExpression) -> libcst.Call:
    """
    :return: The call of `as_posix` on the path.
    """
    if isinstance(path, libcst.BinaryOperation) and not path.lpar:
        path = path.with_changes(lpar=[libcst.LeftParen()], rpar=[libcst.RightParen()])
    return libcst.Call(func=libcst.Attribute(value=path, attr=libcst.Name("as_posix")))


class RepositoryPathInFStringAsPosix(MatcherRule):
    """
    Writes a repository path in an f-string field with `as_posix()`, so that the text is the
    same on every platform.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        for field in matchers.findall(module.module, matchers.FormattedStringExpression()):
            path = libcst.ensure_type(field, libcst.FormattedStringExpression).expression
            if not _is_repository_path(path, module):
                continue
            if field.conversion or field.equal or field.format_spec:
                yield RefusedNode(
                    node=path,
                    reason="the field has a conversion, `=` or a format, "
                    "so `as_posix()` may change more than the separators",
                )
                continue
            yield RewrittenNode(
                node=path,
                replacement=_as_posix(path),
                imports=(),
                kind="repository path in an f-string field",
            )


RULE = RepositoryPathInFStringAsPosix()
