from __future__ import annotations

from collections.abc import Iterator

import libcst
from libcst import matchers
from libcst.metadata import ParentNodeProvider, QualifiedNameProvider, ScopeProvider

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

BUILTIN_OPENS = {"builtins.open", "io.open"}
SUBPROCESS_CALLS = {
    f"subprocess.{name}" for name in ("run", "Popen", "call", "check_call", "check_output")
}
TEXT_FLAGS = {"text", "universal_newlines"}

# For each method of a path: the position of its encoding, and its other keywords.
TEXT_METHODS = {
    "read_text": (0, {"errors", "newline"}),
    "write_text": (1, {"data", "errors", "newline"}),
}

PATH_MAKERS = {"pathlib.Path", "pathlib.Path.cwd", "pathlib.Path.home"}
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

ENCODING = libcst.Arg(
    keyword=libcst.Name("encoding"),
    value=libcst.SimpleString('"utf-8"'),
    equal=libcst.AssignEqual(
        whitespace_before=libcst.SimpleWhitespace(""),
        whitespace_after=libcst.SimpleWhitespace(""),
    ),
)


def keywords_of(call: libcst.Call) -> dict[str, libcst.Arg]:
    return {arg.keyword.value: arg for arg in call.args if arg.keyword is not None}


def positionals_of(call: libcst.Call) -> list[libcst.BaseExpression]:
    return [arg.value for arg in call.args if arg.keyword is None and not arg.star]


def has_unpacking(call: libcst.Call) -> bool:
    return any(arg.star for arg in call.args)


def gives_encoding(call: libcst.Call, *, position: int) -> bool:
    return "encoding" in keywords_of(call) or len(positionals_of(call)) > position


def mode_of(call: libcst.Call, *, position: int) -> libcst.BaseExpression | None:
    if "mode" in keywords_of(call):
        return keywords_of(call)["mode"].value
    positionals = positionals_of(call)
    return positionals[position] if len(positionals) > position else None


def with_encoding(call: libcst.Call, *, kind: str) -> RewrittenNode:
    replacement = call.with_changes(args=[*call.args, ENCODING.deep_clone()])
    return RewrittenNode(node=call, replacement=replacement, imports=(), kind=kind)


class Names:
    """
    What the names of a module stand for.
    """

    def __init__(self, module: PositionedModule) -> None:
        self.qualified_names = module.metadata.resolve(QualifiedNameProvider)
        self.scopes = module.metadata.resolve(ScopeProvider)
        self.parents = module.metadata.resolve(ParentNodeProvider)

    def is_one_of(self, node: libcst.CSTNode, names: set[str]) -> bool:
        qualified_names = self.qualified_names.get(node, ())
        if callable(qualified_names):
            # libcst computes qualified names lazily: the mapping holds a function giving them.
            qualified_names = qualified_names()
        found = {qualified.name for qualified in qualified_names}
        return bool(found) and found <= names

    def is_path(
        self, node: libcst.CSTNode | None, seen: frozenset[libcst.CSTNode] = frozenset()
    ) -> bool:
        """
        Whether the code shows that an expression is a `pathlib.Path`.
        """
        if isinstance(node, libcst.Call):
            return self.is_one_of(node.func, PATH_MAKERS) or (
                isinstance(node.func, libcst.Attribute)
                and node.func.attr.value in METHODS_GIVING_A_PATH
                and self.is_path(node.func.value, seen)
            )
        if isinstance(node, libcst.BinaryOperation):
            # Only a path can be divided by a string.
            return isinstance(node.operator, libcst.Divide) and (
                isinstance(node.right, (libcst.SimpleString, libcst.FormattedString))
                or self.is_path(node.left, seen)
            )
        if isinstance(node, libcst.Attribute):
            return node.attr.value == "parent" and self.is_path(node.value, seen)
        if isinstance(node, libcst.Name):
            scope = self.scopes.get(node)
            assignments = scope[node.value] if scope is not None else ()
            return bool(assignments) and all(
                self.binds_path(getattr(assignment, "node", None), seen)
                for assignment in assignments
            )
        return False

    def binds_path(
        self, target: libcst.CSTNode | None, seen: frozenset[libcst.CSTNode]
    ) -> bool:
        if target is None:
            return False
        if target in seen:
            return True  # `path = path.parent`: the other assignments decide.
        seen = seen | {target}
        parent = self.parents.get(target)
        if isinstance(parent, (libcst.Param, libcst.AnnAssign)):
            return parent.annotation is not None and self.is_one_of(
                parent.annotation.annotation, {"pathlib.Path"}
            )
        if isinstance(parent, libcst.AssignTarget):
            return self.is_path(self.parents[parent].value, seen)
        if isinstance(parent, libcst.NamedExpr):
            return self.is_path(parent.value, seen)
        if isinstance(parent, libcst.AugAssign):
            return isinstance(parent.operator, libcst.DivideAssign)
        if isinstance(parent, (libcst.For, libcst.CompFor)):
            return (
                isinstance(parent.iter, libcst.Call)
                and isinstance(parent.iter.func, libcst.Attribute)
                and parent.iter.func.attr.value in METHODS_GIVING_PATHS
                and self.is_path(parent.iter.func.value, seen)
            )
        return False


class ExplicitTextEncoding(MatcherRule):
    """
    Reads, writes and decodes text as UTF-8 rather than in the locale encoding.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        names = Names(module)
        for call in matchers.findall(module.module, matchers.Call()):
            if names.is_one_of(call.func, SUBPROCESS_CALLS):
                yield from self.in_subprocess_call(call)
            elif names.is_one_of(call.func, BUILTIN_OPENS):
                yield from self.in_open(call, mode_position=1)
            elif isinstance(call.func, libcst.Attribute):
                if call.func.attr.value in TEXT_METHODS:
                    yield from self.in_text_method(call, names=names)
                elif call.func.attr.value == "open":
                    if names.is_path(call.func.value):
                        yield from self.in_open(call, mode_position=0)
                    else:
                        yield from self.in_open_of_unknown(call)

    def in_subprocess_call(self, call: libcst.Call) -> Iterator[RewrittenNode | RefusedNode]:
        keywords = keywords_of(call)
        flags = [arg for name, arg in keywords.items() if name in TEXT_FLAGS]
        if not flags or "encoding" in keywords:
            return
        if has_unpacking(call):
            yield RefusedNode(node=call, reason="unpacked arguments may give the encoding")
        elif len(flags) > 1:
            yield RefusedNode(node=call, reason="several arguments ask for text")
        elif not isinstance(flags[0].value, libcst.Name) or flags[0].value.value not in {
            "True",
            "False",
            "None",
        }:
            yield RefusedNode(node=call, reason="whether the output is text is not a literal")
        elif flags[0].value.value == "True":
            encoding = ENCODING.deep_clone().with_changes(
                comma=flags[0].comma,
                equal=flags[0].equal,
                whitespace_after_arg=flags[0].whitespace_after_arg,
            )
            args = [encoding if arg is flags[0] else arg for arg in call.args]
            yield RewrittenNode(
                node=call,
                replacement=call.with_changes(args=args),
                imports=(),
                kind="output of a subprocess",
            )

    def in_open(
        self, call: libcst.Call, *, mode_position: int
    ) -> Iterator[RewrittenNode | RefusedNode]:
        if gives_encoding(call, position=mode_position + 2):
            return
        mode = mode_of(call, position=mode_position)
        if has_unpacking(call):
            yield RefusedNode(node=call, reason="unpacked arguments may give mode or encoding")
        elif mode is not None and not isinstance(mode, libcst.SimpleString):
            yield RefusedNode(node=call, reason="the mode is not a literal, it may be binary")
        elif mode is None or "b" not in mode.evaluated_value:
            yield with_encoding(call, kind="open in text mode")

    def in_open_of_unknown(self, call: libcst.Call) -> Iterator[RefusedNode]:
        if gives_encoding(call, position=2):
            return
        mode = mode_of(call, position=0)
        opens_text = (
            isinstance(mode, libcst.SimpleString)
            and isinstance(mode.evaluated_value, str)
            and set(mode.evaluated_value) <= set("rwaxt+U")
        )
        if opens_text or not call.args:
            yield RefusedNode(node=call, reason="what is opened may not be a pathlib.Path")

    def in_text_method(
        self, call: libcst.Call, *, names: Names
    ) -> Iterator[RewrittenNode | RefusedNode]:
        method = call.func.attr.value
        encoding_position, other_keywords = TEXT_METHODS[method]
        if gives_encoding(call, position=encoding_position):
            return
        if not keywords_of(call).keys() <= other_keywords:
            return  # Not the method of a path.
        if has_unpacking(call):
            yield RefusedNode(node=call, reason="unpacked arguments may give the encoding")
        elif method == "write_text" and not call.args:
            return
        elif matchers.matches(
            call.func.value,
            matchers.Name("self") | matchers.Name("cls") | matchers.Call(matchers.Name("super")),
        ) and not names.is_path(call.func.value):
            yield RefusedNode(node=call, reason=f"a class's own {method} may take no encoding")
        else:
            yield with_encoding(call, kind=method)


RULE = ExplicitTextEncoding()
