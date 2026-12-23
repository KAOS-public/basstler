from __future__ import annotations

import re
from collections.abc import Collection, Iterator

import libcst
from libcst import matchers
from libcst.metadata import (
    ParentNodeProvider,
    QualifiedName,
    QualifiedNameProvider,
    QualifiedNameSource,
    ScopeProvider,
)

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

OPEN_FUNCTIONS = {"builtins.open", "io.open"}
OPEN_PARAMETERS = ("file", "mode", "buffering", "encoding", "errors", "newline", "closefd", "opener")

PATH_METHOD_PARAMETERS = {
    "read_text": ("encoding", "errors", "newline"),
    "write_text": ("data", "encoding", "errors", "newline"),
    "open": ("mode", "buffering", "encoding", "errors", "newline"),
}

SUBPROCESS_FUNCTIONS = {
    f"subprocess.{name}" for name in ("run", "Popen", "call", "check_call", "check_output")
}

PATH_CONSTRUCTORS = {"pathlib.Path", "pathlib.Path.cwd", "pathlib.Path.home"}
METHODS_RETURNING_PATHS = {
    "absolute",
    "expanduser",
    "joinpath",
    "relative_to",
    "resolve",
    "with_name",
    "with_stem",
    "with_suffix",
}

FILE_MODE = re.compile(r"[rwaxbt+]{1,4}")

OWN_OBJECT = matchers.Name("self") | matchers.Name("cls") | matchers.Call(func=matchers.Name("super"))


def encoding_argument() -> libcst.Arg:
    call = libcst.ensure_type(libcst.parse_expression('call(encoding="utf-8")'), libcst.Call)
    return call.args[0]


def with_encoding(call: libcst.Call) -> libcst.Call:
    return call.with_changes(args=[*call.args, encoding_argument()])


def has_unpacking(call: libcst.Call) -> bool:
    return any(argument.star for argument in call.args)


def bound_arguments(
    call: libcst.Call, parameters: tuple[str, ...]
) -> dict[str, libcst.BaseExpression] | None:
    """
    The arguments by parameter name, or None where the call does not fit the parameters.
    """
    bound: dict[str, libcst.BaseExpression] = {}
    for position, argument in enumerate(call.args):
        if argument.keyword is not None:
            name = argument.keyword.value
        elif position < len(parameters):
            name = parameters[position]
        else:
            return None
        if name not in parameters or name in bound:
            return None
        bound[name] = argument.value
    return bound


def literal_text(node: libcst.BaseExpression | None) -> str | None:
    if isinstance(node, libcst.SimpleString) and isinstance(node.evaluated_value, str):
        return node.evaluated_value
    return None


class Names:
    """
    What the names of a module stand for.
    """

    def __init__(self, module: PositionedModule) -> None:
        self.qualified_names = module.metadata.resolve(QualifiedNameProvider)
        self.scopes = module.metadata.resolve(ScopeProvider)
        self.parents = module.metadata.resolve(ParentNodeProvider)

    def qualified_names_of(self, node: libcst.CSTNode) -> Collection[QualifiedName]:
        """
        The qualified names of a node, which the provider may store as a value to be called.
        """
        found = self.qualified_names.get(node, ())
        return found() if callable(found) else found

    def is_one_of(self, node: libcst.CSTNode, expected: set[str]) -> bool:
        names = {qualified.name for qualified in self.qualified_names_of(node)}
        return bool(names) and names <= expected

    def is_imported(self, node: libcst.CSTNode) -> bool:
        return isinstance(node, (libcst.Name, libcst.Attribute)) and any(
            qualified.source is QualifiedNameSource.IMPORT
            for qualified in self.qualified_names_of(node)
        )

    def is_path(self, node: libcst.BaseExpression, pending: frozenset[str] = frozenset()) -> bool:
        """
        Whether the code shows that the expression is a `pathlib.Path`.
        """
        if isinstance(node, libcst.Call):
            if self.is_one_of(node.func, PATH_CONSTRUCTORS):
                return True
            return (
                isinstance(node.func, libcst.Attribute)
                and node.func.attr.value in METHODS_RETURNING_PATHS
                and self.is_path(node.func.value, pending)
            )
        if isinstance(node, libcst.BinaryOperation):
            return isinstance(node.operator, libcst.Divide) and (
                self.is_path(node.left, pending) or self.is_path(node.right, pending)
            )
        if isinstance(node, libcst.Attribute):
            return node.attr.value == "parent" and self.is_path(node.value, pending)
        if isinstance(node, libcst.Name):
            return node.value in pending or self._is_always_bound_to_path(node, pending)
        return False

    def _is_always_bound_to_path(self, name: libcst.Name, pending: frozenset[str]) -> bool:
        scope = self.scopes.get(name)
        assignments = scope[name.value] if scope is not None else ()
        return bool(assignments) and all(
            self._binds_path(getattr(assignment, "node", None), pending | {name.value})
            for assignment in assignments
        )

    def _binds_path(self, target: libcst.CSTNode | None, pending: frozenset[str]) -> bool:
        binding = target if isinstance(target, libcst.Param) else self.parents.get(target)
        if isinstance(binding, libcst.AssignTarget):
            binding = self.parents.get(binding)
        if isinstance(binding, (libcst.Param, libcst.AnnAssign)):
            annotation = binding.annotation
            return annotation is not None and self.is_one_of(annotation.annotation, {"pathlib.Path"})
        if isinstance(binding, (libcst.Assign, libcst.NamedExpr)):
            return self.is_path(binding.value, pending)
        return False


class ExplicitTextEncoding(MatcherRule):
    """
    Names UTF-8 where text is read, written or decoded in the locale encoding.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        names = Names(module)
        for call in matchers.findall(module.module, matchers.Call()):
            if names.is_one_of(call.func, SUBPROCESS_FUNCTIONS):
                yield from self._in_subprocess_call(call)
            elif names.is_one_of(call.func, OPEN_FUNCTIONS):
                yield from self._in_open_function(call)
            elif isinstance(call.func, libcst.Attribute):
                method = call.func.attr.value
                if method == "open":
                    yield from self._in_open_method(call, call.func.value, names)
                elif method in PATH_METHOD_PARAMETERS:
                    yield from self._in_text_method(call, call.func.value, method, names)

    def _in_subprocess_call(self, call: libcst.Call) -> Iterator[RewrittenNode | RefusedNode]:
        keywords = {argument.keyword.value for argument in call.args if argument.keyword}
        if "encoding" in keywords:
            return
        for index, argument in enumerate(call.args):
            if not matchers.matches(
                argument,
                matchers.Arg(keyword=matchers.Name("text") | matchers.Name("universal_newlines")),
            ):
                continue
            if matchers.matches(argument.value, matchers.Name("False") | matchers.Name("None")):
                continue
            if not matchers.matches(argument.value, matchers.Name("True")):
                yield RefusedNode(node=call, reason="whether the output is text is not a literal")
            elif has_unpacking(call):
                yield RefusedNode(node=call, reason="unpacked arguments may name the encoding")
            else:
                encoding = encoding_argument()
                replaced = argument.with_changes(keyword=encoding.keyword, value=encoding.value)
                yield RewrittenNode(
                    node=call,
                    replacement=call.with_changes(
                        args=[*call.args[:index], replaced, *call.args[index + 1 :]]
                    ),
                    imports=(),
                    kind="subprocess output",
                )
            return

    def _in_open_function(self, call: libcst.Call) -> Iterator[RewrittenNode | RefusedNode]:
        if has_unpacking(call):
            yield RefusedNode(node=call, reason="unpacked arguments may name the mode or encoding")
            return
        bound = bound_arguments(call, OPEN_PARAMETERS)
        if bound is not None and "file" in bound:
            yield from self._in_opening(call, bound, kind="open function")

    def _in_open_method(
        self, call: libcst.Call, receiver: libcst.BaseExpression, names: Names
    ) -> Iterator[RewrittenNode | RefusedNode]:
        is_path = names.is_path(receiver)
        if has_unpacking(call):
            if is_path:
                yield RefusedNode(node=call, reason="unpacked arguments may name the mode or encoding")
            return
        bound = bound_arguments(call, PATH_METHOD_PARAMETERS["open"])
        if bound is None:
            return
        if not is_path:
            mode = literal_text(bound.get("mode"))
            has_file_mode = mode is not None and FILE_MODE.fullmatch(mode) is not None
            if bound and not has_file_mode:
                return
            if "encoding" in bound or "b" in (mode or ""):
                return
            if (
                not has_file_mode
                or names.is_imported(receiver)
                or matchers.matches(receiver, OWN_OBJECT)
            ):
                yield RefusedNode(node=call, reason="the opened object may not be a path")
                return
        yield from self._in_opening(call, bound, kind="open method")

    def _in_opening(
        self, call: libcst.Call, bound: dict[str, libcst.BaseExpression], *, kind: str
    ) -> Iterator[RewrittenNode | RefusedNode]:
        if "encoding" in bound:
            return
        mode = literal_text(bound["mode"]) if "mode" in bound else "r"
        if mode is None:
            yield RefusedNode(node=call, reason="the mode is not a literal, it may be binary")
        elif "b" not in mode:
            yield RewrittenNode(node=call, replacement=with_encoding(call), imports=(), kind=kind)

    def _in_text_method(
        self, call: libcst.Call, receiver: libcst.BaseExpression, method: str, names: Names
    ) -> Iterator[RewrittenNode | RefusedNode]:
        if has_unpacking(call):
            yield RefusedNode(node=call, reason="unpacked arguments may name the encoding")
            return
        bound = bound_arguments(call, PATH_METHOD_PARAMETERS[method])
        if bound is None or "encoding" in bound:
            return
        if method == "write_text" and "data" not in bound:
            return
        if not names.is_path(receiver) and (
            names.is_imported(receiver) or matchers.matches(receiver, OWN_OBJECT)
        ):
            yield RefusedNode(node=call, reason=f"the object of {method} may not be a path")
            return
        yield RewrittenNode(node=call, replacement=with_encoding(call), imports=(), kind=method)


RULE = ExplicitTextEncoding()
