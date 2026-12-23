"""
Names UTF-8 as the encoding where a path reads or writes text in the locale encoding.
"""

from __future__ import annotations

from collections.abc import Iterator

import libcst
from libcst import matchers
from libcst.metadata import ParentNodeProvider, ScopeProvider

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

# How many positional arguments each method takes before its encoding.
ARGUMENTS_BEFORE_ENCODING = {"read_text": 0, "write_text": 1}

PATH_CLASSES = {"pathlib.Path", "pathlib.PosixPath", "pathlib.WindowsPath"}
PATH_FACTORIES = PATH_CLASSES | {"pathlib.Path.cwd", "pathlib.Path.home"}
METHODS_GIVING_A_PATH = {
    "absolute",
    "expanduser",
    "joinpath",
    "relative_to",
    "resolve",
    "with_name",
    "with_stem",
    "with_suffix",
}
METHODS_GIVING_PATHS = {"glob", "iterdir", "rglob"}

TEXT_CALL = matchers.Call(
    func=matchers.Attribute(attr=matchers.Name("read_text") | matchers.Name("write_text"))
)


class PathEvidence:
    """
    Tells which expressions of a module are evidently paths.
    """

    def __init__(self, module: PositionedModule) -> None:
        self.scopes = module.metadata.resolve(ScopeProvider)
        self.parents = module.metadata.resolve(ParentNodeProvider)

    def is_path(
        self, node: libcst.BaseExpression, visited: frozenset[libcst.CSTNode] = frozenset()
    ) -> bool:
        if isinstance(node, libcst.BinaryOperation):
            # Only a path is both the result of a division and a reader or writer of text.
            return isinstance(node.operator, libcst.Divide)
        if isinstance(node, libcst.Attribute):
            return node.attr.value == "parent" and self.is_path(node.value, visited)
        if isinstance(node, libcst.Call):
            return self._is_named(node.func, PATH_FACTORIES) or (
                isinstance(node.func, libcst.Attribute)
                and node.func.attr.value in METHODS_GIVING_A_PATH
                and self.is_path(node.func.value, visited)
            )
        if isinstance(node, libcst.Name):
            return self._is_always_bound_to_a_path(node, visited)
        return False

    def _is_named(self, node: libcst.CSTNode, names: set[str]) -> bool:
        scope = self.scopes.get(node)
        if scope is None:
            return False
        return any(found.name in names for found in scope.get_qualified_names_for(node))

    def _is_always_bound_to_a_path(
        self, name: libcst.Name, visited: frozenset[libcst.CSTNode]
    ) -> bool:
        scope = self.scopes.get(name)
        if scope is None:
            return False
        bindings = [getattr(assignment, "node", None) for assignment in scope[name.value]]
        return bool(bindings) and all(
            binding is not None
            and (binding in visited or self._binds_a_path(binding, visited | {binding}))
            for binding in bindings
        )

    def _binds_a_path(
        self, binding: libcst.CSTNode, visited: frozenset[libcst.CSTNode]
    ) -> bool:
        statement = binding if isinstance(binding, libcst.Param) else self.parents.get(binding)
        if isinstance(statement, libcst.AssignTarget):
            statement = self.parents.get(statement)
        if isinstance(statement, libcst.Param):
            if statement.annotation is None:
                return statement.name.value == "tmp_path"  # The fixture of pytest.
            return self._is_path_annotation(statement.annotation.annotation)
        if isinstance(statement, libcst.AnnAssign):
            return self._is_path_annotation(statement.annotation.annotation)
        if isinstance(statement, (libcst.Assign, libcst.NamedExpr)):
            return self.is_path(statement.value, visited)
        if isinstance(statement, (libcst.For, libcst.CompFor)):
            return self._gives_paths(statement.iter, visited)
        return False

    def _is_path_annotation(self, annotation: libcst.BaseExpression) -> bool:
        if matchers.matches(
            annotation,
            matchers.BinaryOperation(operator=matchers.BitOr(), right=matchers.Name("None")),
        ):
            annotation = annotation.left
        return isinstance(
            annotation, (libcst.Name, libcst.Attribute)
        ) and self._is_named(annotation, PATH_CLASSES)

    def _gives_paths(
        self, iterable: libcst.BaseExpression, visited: frozenset[libcst.CSTNode]
    ) -> bool:
        if matchers.matches(iterable, matchers.Call(func=matchers.Name("sorted"))):
            return bool(iterable.args) and self._gives_paths(iterable.args[0].value, visited)
        return (
            isinstance(iterable, libcst.Call)
            and isinstance(iterable.func, libcst.Attribute)
            and iterable.func.attr.value in METHODS_GIVING_PATHS
            and self.is_path(iterable.func.value, visited)
        )


def may_lack_encoding(call: libcst.Call) -> bool:
    """
    Whether the arguments, as far as they are spelled out, leave the encoding out.
    """
    method = call.func.attr.value
    keywords = {argument.keyword.value for argument in call.args if argument.keyword}
    if "encoding" in keywords:
        return False
    if has_unpacked_arguments(call):
        return True
    positional_count = sum(argument.keyword is None for argument in call.args)
    if method == "write_text" and "data" in keywords:
        return positional_count == 0
    return positional_count == ARGUMENTS_BEFORE_ENCODING[method]


def has_unpacked_arguments(call: libcst.Call) -> bool:
    return any(argument.star for argument in call.args)


def with_utf8_encoding(call: libcst.Call) -> libcst.Call:
    encoding = libcst.Arg(
        keyword=libcst.Name("encoding"),
        value=libcst.SimpleString('"utf-8"'),
        equal=libcst.AssignEqual(
            whitespace_before=libcst.SimpleWhitespace(""),
            whitespace_after=libcst.SimpleWhitespace(""),
        ),
    )
    return call.with_changes(args=[*call.args, encoding])


class NameTheTextEncoding(MatcherRule):
    """
    Passes `encoding="utf-8"` to `Path.read_text` and `Path.write_text` calls without encoding.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        evidence = PathEvidence(module)
        for call in matchers.findall(module.module, TEXT_CALL):
            if not may_lack_encoding(call):
                continue
            method = call.func.attr.value
            if has_unpacked_arguments(call):
                yield RefusedNode(
                    node=call, reason="the unpacked arguments may already hold an encoding"
                )
            elif not evidence.is_path(call.func.value):
                yield RefusedNode(
                    node=call, reason=f"the object whose {method} is called may not be a path"
                )
            else:
                yield RewrittenNode(
                    node=call,
                    replacement=with_utf8_encoding(call),
                    imports=(),
                    kind=f"{method} without encoding",
                )


RULE = NameTheTextEncoding()
