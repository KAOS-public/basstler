"""
Names UTF-8 where text is read, written or decoded in the locale encoding.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

import libcst
from libcst import matchers
from libcst.metadata import Assignment, ParentNodeProvider, QualifiedNameProvider, ScopeProvider

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

OPEN_FUNCTIONS = {"builtins.open", "io.open"}
SUBPROCESS_FUNCTIONS = {
    f"subprocess.{name}" for name in ("run", "Popen", "call", "check_call", "check_output")
}
PATH_CONSTRUCTORS = {"pathlib.Path", "pathlib.Path.cwd", "pathlib.Path.home"}
PATH_METHODS = {
    "absolute",
    "expanduser",
    "joinpath",
    "resolve",
    "with_name",
    "with_stem",
    "with_suffix",
}
# The position of the encoding among the arguments of each method.
TEXT_METHODS = {"read_text": 0, "write_text": 1}

MODE = re.compile(r"[rwax][bt+]*")
OWN_OBJECT = (
    matchers.Name("self") | matchers.Name("cls") | matchers.Call(func=matchers.Name("super"))
)


def encoding_argument() -> libcst.Arg:
    return libcst.Arg(
        keyword=libcst.Name("encoding"),
        value=libcst.SimpleString('"utf-8"'),
        equal=libcst.AssignEqual(
            whitespace_before=libcst.SimpleWhitespace(""),
            whitespace_after=libcst.SimpleWhitespace(""),
        ),
    )


def find_argument(
    call: libcst.Call, keyword: str, position: int | None = None
) -> libcst.Arg | None:
    for index, argument in enumerate(call.args):
        if argument.star:
            continue
        if argument.keyword is None:
            if index == position:
                return argument
        elif argument.keyword.value == keyword:
            return argument
    return None


def literal_mode(argument: libcst.Arg) -> str | None:
    """The mode an argument spells out, or None if it is not a literal mode."""
    if isinstance(argument.value, libcst.SimpleString):
        value = argument.value.evaluated_value
        if isinstance(value, str) and MODE.fullmatch(value):
            return value
    return None


def add_encoding(
    call: libcst.Call, *, position: int, kind: str
) -> RewrittenNode | RefusedNode | None:
    encoding = find_argument(call, "encoding", position)
    if encoding is not None:
        if matchers.matches(encoding.value, matchers.Name("None")):
            return RefusedNode(node=call, reason="the locale encoding is asked for explicitly")
        return None
    if any(argument.star for argument in call.args):
        return RefusedNode(node=call, reason="unpacked arguments may hold the encoding")
    replacement = call.with_changes(args=[*call.args, encoding_argument()])
    return RewrittenNode(node=call, replacement=replacement, imports=(), kind=kind)


def correct_open_function(call: libcst.Call) -> RewrittenNode | RefusedNode | None:
    mode = find_argument(call, "mode", 1)
    if mode is not None:
        mode_value = literal_mode(mode)
        if mode_value is None:
            return RefusedNode(node=call, reason="the mode may be binary")
        if "b" in mode_value:
            return None
    return add_encoding(call, position=3, kind="open function")


def correct_subprocess(call: libcst.Call) -> RewrittenNode | RefusedNode | None:
    text = find_argument(call, "text") or find_argument(call, "universal_newlines")
    if text is None or matchers.matches(
        text.value, matchers.Name("False") | matchers.Name("None")
    ):
        return None
    encoding = find_argument(call, "encoding")
    if encoding is not None:
        if matchers.matches(encoding.value, matchers.Name("None")):
            return RefusedNode(node=call, reason="the locale encoding is asked for explicitly")
        return None
    if not matchers.matches(text.value, matchers.Name("True")):
        return RefusedNode(node=call, reason="the output may be binary")
    if any(argument.star == "**" for argument in call.args):
        return RefusedNode(node=call, reason="unpacked arguments may hold the encoding")
    named_encoding = text.with_changes(
        keyword=libcst.Name("encoding"), value=libcst.SimpleString('"utf-8"')
    )
    replacement = call.with_changes(
        args=[named_encoding if argument is text else argument for argument in call.args]
    )
    return RewrittenNode(node=call, replacement=replacement, imports=(), kind="subprocess text")


class Names:
    """
    What the names of a module stand for.
    """

    def __init__(self, module: PositionedModule) -> None:
        self.qualified_names = module.metadata.resolve(QualifiedNameProvider)
        self.scopes = module.metadata.resolve(ScopeProvider)
        self.parents = module.metadata.resolve(ParentNodeProvider)

    def is_one_of(self, node: libcst.CSTNode, expected: set[str]) -> bool:
        names = self.qualified_names.get(node, ())
        # The provider may defer its work: the mapping then holds a callable giving the names.
        if callable(names):
            names = names()
        found = {name.name for name in names or ()}
        return bool(found) and found <= expected

    def is_path(self, node: libcst.CSTNode, seen: frozenset[str] = frozenset()) -> bool:
        """Whether the code shows that an expression is a `pathlib.Path`."""
        if isinstance(node, libcst.BinaryOperation):
            return isinstance(node.operator, libcst.Divide) and self.is_path(node.left, seen)
        if isinstance(node, libcst.Attribute):
            return node.attr.value == "parent" and self.is_path(node.value, seen)
        if isinstance(node, libcst.Call):
            if isinstance(node.func, libcst.Attribute) and node.func.attr.value in PATH_METHODS:
                return self.is_path(node.func.value, seen)
            return self.is_one_of(node.func, PATH_CONSTRUCTORS)
        if isinstance(node, libcst.Name):
            # A name met again, as in `path = path / "x"`, rests on its other assignments.
            return node.value in seen or self._is_always_assigned_path(node, seen | {node.value})
        return False

    def _is_always_assigned_path(self, name: libcst.Name, seen: frozenset[str]) -> bool:
        scope = self.scopes.get(name)
        assignments = list(scope[name.value]) if scope is not None else []
        return bool(assignments) and all(
            isinstance(assignment, Assignment) and self._assigns_path(assignment.node, seen)
            for assignment in assignments
        )

    def _assigns_path(self, target: libcst.CSTNode, seen: frozenset[str]) -> bool:
        parent = self.parents.get(target)
        if isinstance(parent, (libcst.Param, libcst.AnnAssign)):
            return parent.annotation is not None and self.is_one_of(
                parent.annotation.annotation, {"pathlib.Path"}
            )
        if isinstance(parent, libcst.AssignTarget):
            assign = self.parents.get(parent)
            return isinstance(assign, libcst.Assign) and self.is_path(assign.value, seen)
        return False


def correct_open_method(
    call: libcst.Call, *, receiver: libcst.BaseExpression, names: Names
) -> RewrittenNode | RefusedNode | None:
    mode = find_argument(call, "mode", 0)
    mode_value = literal_mode(mode) if mode is not None else None
    if mode_value is not None and "b" in mode_value:
        return None
    if mode_value is None and not names.is_path(receiver):
        # With other arguments it is another `open`, such as that of an archive or an image.
        if call.args:
            return None
        return RefusedNode(node=call, reason="the object opened may not be a path")
    if mode is not None and mode_value is None:
        return RefusedNode(node=call, reason="the mode may be binary")
    return add_encoding(call, position=2, kind="open method")


def correct_method(
    call: libcst.Call, *, function: libcst.Attribute, names: Names
) -> RewrittenNode | RefusedNode | None:
    method = function.attr.value
    if method in TEXT_METHODS:
        match = add_encoding(call, position=TEXT_METHODS[method], kind=method)
    elif method == "open":
        match = correct_open_method(call, receiver=function.value, names=names)
    else:
        return None
    if isinstance(match, RewrittenNode) and matchers.matches(function.value, OWN_OBJECT):
        return RefusedNode(node=call, reason="the class's own method may take no encoding")
    return match


class NameTextEncoding(MatcherRule):
    """
    Passes `encoding="utf-8"` where text would be read, written or decoded in the locale encoding.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        names = Names(module)
        for call in matchers.findall(module.module, matchers.Call()):
            match = self._correct(call, names=names)
            if match is not None:
                yield match

    def _correct(
        self, call: libcst.Call, *, names: Names
    ) -> RewrittenNode | RefusedNode | None:
        function = call.func
        if not isinstance(function, (libcst.Name, libcst.Attribute)):
            return None
        if names.is_one_of(function, OPEN_FUNCTIONS):
            return correct_open_function(call)
        if names.is_one_of(function, SUBPROCESS_FUNCTIONS):
            return correct_subprocess(call)
        if isinstance(function, libcst.Attribute):
            return correct_method(call, function=function, names=names)
        return None


RULE = NameTextEncoding()
