"""
Names UTF-8 as the encoding wherever text would be read or written in the locale encoding.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping

import libcst
from libcst import matchers
from libcst.metadata import Assignment, ParentNodeProvider, QualifiedNameSource, ScopeProvider

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

OPEN_FUNCTIONS = {"builtins.open", "io.open"}
SUBPROCESS_FUNCTIONS = {
    f"subprocess.{name}" for name in ("run", "Popen", "call", "check_call", "check_output")
}
TEXT_SWITCHES = {"text", "universal_newlines"}

PATH_CLASSES = {"pathlib.Path", "pathlib.PosixPath", "pathlib.WindowsPath"}
PATH_MAKERS = PATH_CLASSES | {"pathlib.Path.cwd", "pathlib.Path.home"}
PATH_METHODS_GIVING_PATHS = {
    "absolute",
    "expanduser",
    "joinpath",
    "relative_to",
    "resolve",
    "with_name",
    "with_stem",
    "with_suffix",
}

# How many positional arguments come before the encoding, and the keywords besides it.
TEXT_METHODS = {
    "read_text": (0, {"errors", "newline"}),
    "write_text": (1, {"data", "errors", "newline"}),
}

ENCODING = libcst.Arg(
    keyword=libcst.Name("encoding"),
    value=libcst.SimpleString('"utf-8"'),
    equal=libcst.AssignEqual(
        whitespace_before=libcst.SimpleWhitespace(""),
        whitespace_after=libcst.SimpleWhitespace(""),
    ),
)


class Names:
    """
    What the names of a module stand for.
    """

    def __init__(self, module: PositionedModule) -> None:
        self.scopes: Mapping = module.metadata.resolve(ScopeProvider)
        self.parents: Mapping = module.metadata.resolve(ParentNodeProvider)

    def _qualified(self, node: libcst.CSTNode) -> set:
        scope = self.scopes.get(node)
        return set(scope.get_qualified_names_for(node)) if scope else set()

    def is_one_of(self, node: libcst.CSTNode, expected: set[str]) -> bool:
        names = {qualified.name for qualified in self._qualified(node)}
        return bool(names) and names <= expected

    def is_imported(self, node: libcst.CSTNode) -> bool:
        return any(name.source is QualifiedNameSource.IMPORT for name in self._qualified(node))

    def is_path(
        self, node: libcst.CSTNode, seen: frozenset[libcst.CSTNode] = frozenset()
    ) -> bool:
        """
        Whether the expression is certainly a `pathlib.Path`.
        """
        if isinstance(node, libcst.Call):
            if self.is_one_of(node.func, PATH_MAKERS):
                return True
            return (
                isinstance(node.func, libcst.Attribute)
                and node.func.attr.value in PATH_METHODS_GIVING_PATHS
                and self.is_path(node.func.value, seen)
            )
        if isinstance(node, libcst.BinaryOperation):
            return isinstance(node.operator, libcst.Divide) and (
                self.is_path(node.left, seen) or self.is_path(node.right, seen)
            )
        if isinstance(node, libcst.Attribute):
            return node.attr.value == "parent" and self.is_path(node.value, seen)
        if isinstance(node, libcst.Name):
            scope = self.scopes.get(node)
            assignments = set(scope[node.value]) if scope else set()
            return bool(assignments) and all(
                isinstance(assignment, Assignment) and self._binds_path(assignment.node, seen)
                for assignment in assignments
            )
        return False

    def _binds_path(self, target: libcst.CSTNode, seen: frozenset[libcst.CSTNode]) -> bool:
        if target in seen:
            return True  # `path = path / "name"`: the other assignments decide.
        binding = target if isinstance(target, libcst.Param) else self.parents.get(target)
        if isinstance(binding, (libcst.Param, libcst.AnnAssign)):
            return binding.annotation is not None and self.is_one_of(
                binding.annotation.annotation, PATH_CLASSES
            )
        if isinstance(binding, libcst.AssignTarget):
            assign = self.parents[binding]
            return self.is_path(assign.value, seen | {target})
        return False


def keyword_argument(call: libcst.Call, name: str) -> libcst.Arg | None:
    for arg in call.args:
        if arg.keyword is not None and arg.keyword.value == name:
            return arg
    return None


def positional_arguments(call: libcst.Call) -> list[libcst.Arg]:
    return [arg for arg in call.args if arg.keyword is None and not arg.star]


def has_unpacking(call: libcst.Call) -> bool:
    return any(arg.star for arg in call.args)


def mode_kind(call: libcst.Call, *, position: int) -> str:
    """
    Whether the file mode is "text", "binary", "unknown", or "invalid" for no mode at all.
    """
    positional = positional_arguments(call)
    mode = keyword_argument(call, "mode")
    if mode is None and len(positional) > position:
        mode = positional[position]
    if mode is None:
        return "text"
    if not isinstance(mode.value, libcst.SimpleString):
        return "unknown"
    value = mode.value.evaluated_value
    if not isinstance(value, str) or not value or not set(value) <= set("rwaxbt+U"):
        return "invalid"
    return "binary" if "b" in value else "text"


def with_encoding(call: libcst.Call, *, kind: str) -> RewrittenNode:
    args = list(call.args)
    encoding = ENCODING
    if args:
        # A trailing comma, and any comment after it, stays at the end.
        encoding = ENCODING.with_changes(comma=args[-1].comma)
        args[-1] = args[-1].with_changes(
            comma=libcst.Comma(whitespace_after=libcst.SimpleWhitespace(" "))
        )
    return RewrittenNode(
        node=call,
        replacement=call.with_changes(args=[*args, encoding]),
        imports=(),
        kind=kind,
    )


class NameTheEncoding(MatcherRule):
    """
    Passes `encoding="utf-8"` to calls that would use the locale encoding: `open`,
    `Path.open`, `read_text`, `write_text`, and `subprocess` calls with `text=True`.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        names = Names(module)
        for call in matchers.findall(module.module, matchers.Call()):
            if keyword_argument(call, "encoding") is not None:
                continue
            if names.is_one_of(call.func, SUBPROCESS_FUNCTIONS):
                yield from self._subprocess(call)
            elif names.is_one_of(call.func, OPEN_FUNCTIONS):
                yield from self._open(call, mode_position=1, kind="open")
            elif isinstance(call.func, libcst.Attribute):
                method = call.func.attr.value
                if method in TEXT_METHODS:
                    yield from self._text_method(call, method, names)
                elif method == "open":
                    yield from self._open_method(call, call.func.value, names)

    def _subprocess(self, call: libcst.Call) -> Iterator[RewrittenNode | RefusedNode]:
        switches = [
            arg for arg in call.args if arg.keyword and arg.keyword.value in TEXT_SWITCHES
        ]
        if all(matchers.matches(arg.value, matchers.Name("False") | matchers.Name("None"))
               for arg in switches):
            return
        if len(switches) > 1 or not matchers.matches(switches[0].value, matchers.Name("True")):
            yield RefusedNode(node=call, reason="whether the output is text is not plain")
        elif has_unpacking(call):
            yield RefusedNode(node=call, reason="unpacked arguments may hold the encoding")
        else:
            switch = switches[0]
            replacement = switch.with_changes(keyword=ENCODING.keyword, value=ENCODING.value)
            yield RewrittenNode(
                node=call,
                replacement=call.with_changes(
                    args=[replacement if arg is switch else arg for arg in call.args]
                ),
                imports=(),
                kind="subprocess in text mode",
            )

    def _open(
        self, call: libcst.Call, *, mode_position: int, kind: str
    ) -> Iterator[RewrittenNode | RefusedNode]:
        # The encoding comes two places after the mode, behind the buffering.
        if len(positional_arguments(call)) > mode_position + 2:
            return
        mode = mode_kind(call, position=mode_position)
        if mode == "binary":
            return
        if has_unpacking(call):
            yield RefusedNode(node=call, reason="unpacked arguments may hold mode or encoding")
        elif mode != "text":
            yield RefusedNode(node=call, reason="the mode may be binary")
        else:
            yield with_encoding(call, kind=kind)

    def _open_method(
        self, call: libcst.Call, receiver: libcst.BaseExpression, names: Names
    ) -> Iterator[RewrittenNode | RefusedNode]:
        if names.is_path(receiver):
            yield from self._open(call, mode_position=0, kind="Path.open")
        elif (
            not names.is_imported(receiver)
            and len(positional_arguments(call)) <= 2
            and mode_kind(call, position=0) == "text"
            and not has_unpacking(call)
            and all(
                arg.keyword is None or arg.keyword.value in {"mode", "buffering", "errors", "newline"}
                for arg in call.args
            )
        ):
            yield RefusedNode(node=call, reason="what is opened may not be a pathlib.Path")

    def _text_method(
        self, call: libcst.Call, method: str, names: Names
    ) -> Iterator[RewrittenNode | RefusedNode]:
        places_before_encoding, other_keywords = TEXT_METHODS[method]
        keywords = {arg.keyword.value for arg in call.args if arg.keyword is not None}
        positional_count = len(positional_arguments(call))
        if positional_count > places_before_encoding or not keywords <= other_keywords:
            return  # The encoding is given by position, or this is another method.
        if has_unpacking(call):
            yield RefusedNode(node=call, reason="unpacked arguments may hold the encoding")
            return
        if method == "write_text" and positional_count + ("data" in keywords) != 1:
            return
        receiver = call.func.value
        is_own_method = matchers.matches(
            receiver,
            matchers.Name("self")
            | matchers.Name("cls")
            | matchers.Call(func=matchers.Name("super")),
        )
        may_be_module = (
            isinstance(receiver, libcst.Name)
            and not receiver.value.isupper()
            and names.is_imported(receiver)
        )
        if is_own_method or may_be_module:
            yield RefusedNode(node=call, reason=f"{method} may not be that of pathlib.Path")
        else:
            yield with_encoding(call, kind=method)


RULE = NameTheEncoding()
