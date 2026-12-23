"""
Text is read, written and decoded as UTF-8, not in the encoding of the locale.
"""

from __future__ import annotations

from collections.abc import Iterator

import libcst
from libcst import matchers
from libcst.metadata import QualifiedNameProvider

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

SUBPROCESS_CALLS = {
    f"subprocess.{name}" for name in ("run", "Popen", "call", "check_call", "check_output")
}
TEXT_FLAGS = ("text", "universal_newlines")

# Function: position of its mode, position of its encoding, default mode.
OPENERS = {
    "builtins.open": (1, 3, "r"),
    "io.open": (1, 3, "r"),
    "os.fdopen": (1, 3, "r"),
    "tempfile.NamedTemporaryFile": (0, 2, "w+b"),
    "tempfile.TemporaryFile": (0, 2, "w+b"),
}

# Method of a path: number of positional arguments before its encoding, its other keywords.
PATH_TEXT_METHODS = {
    "read_text": (0, {"errors", "newline"}),
    "write_text": (1, {"data", "errors", "newline"}),
}

OWN_OBJECT = matchers.OneOf(
    matchers.Name("self"),
    matchers.Name("cls"),
    matchers.Call(func=matchers.Name("super")),
)

Match = RewrittenNode | RefusedNode | None


def _positional(call: libcst.Call) -> list[libcst.BaseExpression]:
    return [arg.value for arg in call.args if arg.keyword is None and not arg.star]


def _keywords(call: libcst.Call) -> dict[str, libcst.BaseExpression]:
    return {arg.keyword.value: arg.value for arg in call.args if arg.keyword is not None}


def _is_unpacking(call: libcst.Call) -> bool:
    return any(arg.star for arg in call.args)


def _literal_mode(node: libcst.BaseExpression) -> str | None:
    """
    The file mode a string literal spells, if it spells one.
    """
    value = node.evaluated_value if isinstance(node, libcst.SimpleString) else None
    if isinstance(value, str) and value and set(value) <= set("rwaxbt+U"):
        return value
    return None


def _with_encoding(call: libcst.Call, *, kind: str) -> RewrittenNode:
    encoding = libcst.Arg(
        keyword=libcst.Name("encoding"),
        value=libcst.SimpleString('"utf-8"'),
        equal=libcst.AssignEqual(
            whitespace_before=libcst.SimpleWhitespace(""),
            whitespace_after=libcst.SimpleWhitespace(""),
        ),
    )
    replacement = call.with_changes(args=[*call.args, encoding])
    return RewrittenNode(node=call, replacement=replacement, imports=(), kind=kind)


def _match_subprocess(call: libcst.Call) -> Match:
    keywords = _keywords(call)
    if "encoding" in keywords:
        return None
    flags = [arg for arg in call.args if arg.keyword and arg.keyword.value in TEXT_FLAGS]
    if not flags and "errors" not in keywords:
        return None
    if any(arg.star == "**" for arg in call.args):
        return RefusedNode(node=call, reason="the unpacked arguments may hold an encoding")
    for flag in flags:
        if matchers.matches(flag.value, matchers.Name("True")):
            encoding = flag.with_changes(
                keyword=libcst.Name("encoding"), value=libcst.SimpleString('"utf-8"')
            )
            args = [encoding if arg is flag else arg for arg in call.args]
            return RewrittenNode(
                node=call,
                replacement=call.with_changes(args=args),
                imports=(),
                kind="text flag of a subprocess",
            )
        if not matchers.matches(flag.value, matchers.Name("False") | matchers.Name("None")):
            return RefusedNode(node=call, reason="whether the output is text is not a literal")
    return None


def _match_opener(call: libcst.Call, *, opener: str) -> Match:
    mode_position, encoding_position, default_mode = OPENERS[opener]
    positional, keywords = _positional(call), _keywords(call)
    if "encoding" in keywords or len(positional) > encoding_position:
        return None
    if _is_unpacking(call):
        return RefusedNode(node=call, reason="the unpacked arguments may hold a mode or encoding")
    mode_node = keywords.get("mode")
    if mode_node is None and len(positional) > mode_position:
        mode_node = positional[mode_position]
    mode = default_mode if mode_node is None else _literal_mode(mode_node)
    if mode is None:
        return RefusedNode(node=call, reason="the mode is not a literal, it may be binary")
    return None if "b" in mode else _with_encoding(call, kind="file opened as text")


def _match_open_method(call: libcst.Call, *, is_path: bool, is_own: bool) -> Match:
    positional, keywords = _positional(call), _keywords(call)
    if "encoding" in keywords or len(positional) > 2 or _is_unpacking(call):
        return None
    if not call.args:
        if is_path:
            return _with_encoding(call, kind="path opened as text")
        return RefusedNode(node=call, reason="the object opened may not be a path")
    if positional and "mode" in keywords:
        return None  # The first argument names a member, as in an archive.
    mode_node = positional[0] if positional else keywords.get("mode")
    if mode_node is None:
        return None
    mode = _literal_mode(mode_node)
    if mode is None:
        if positional:
            return None  # The first argument is not known to be a mode.
        return RefusedNode(node=call, reason="the mode is not a literal, it may be binary")
    if "b" in mode:
        return None
    if is_own and not is_path:
        return RefusedNode(node=call, reason="the method may be one of the repository's own")
    return _with_encoding(call, kind="path opened as text")


def _match_text_method(call: libcst.Call, *, method: str, is_path: bool, is_own: bool) -> Match:
    encoding_position, other_keywords = PATH_TEXT_METHODS[method]
    if len(_positional(call)) > encoding_position or not _keywords(call).keys() <= other_keywords:
        return None
    if _is_unpacking(call):
        return RefusedNode(node=call, reason="the unpacked arguments may hold an encoding")
    if is_own and not is_path:
        return RefusedNode(node=call, reason="the method may be one of the repository's own")
    return _with_encoding(call, kind=f"{method} of a path")


class Utf8Encoding(MatcherRule):
    """
    Names UTF-8 as the encoding wherever text is read, written or decoded without one.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        qualified_names = module.metadata.resolve(QualifiedNameProvider)
        defined_functions = {
            function.name.value
            for function in matchers.findall(module.module, matchers.FunctionDef())
        }
        for call in matchers.findall(module.module, matchers.Call()):
            found = qualified_names.get(call.func, ())
            # libcst may compute qualified names lazily.
            names = {name.name for name in (found() if callable(found) else found)}
            opener = next((name for name in OPENERS if name in names), None)
            match: Match = None
            if names & SUBPROCESS_CALLS:
                match = _match_subprocess(call)
            elif opener is not None:
                match = _match_opener(call, opener=opener)
            elif isinstance(call.func, libcst.Attribute):
                method = call.func.attr.value
                is_path = f"pathlib.Path.{method}" in names
                is_own = method in defined_functions or matchers.matches(
                    call.func.value, OWN_OBJECT
                )
                if method == "open":
                    match = _match_open_method(call, is_path=is_path, is_own=is_own)
                elif method in PATH_TEXT_METHODS:
                    match = _match_text_method(
                        call, method=method, is_path=is_path, is_own=is_own
                    )
            if match is not None:
                yield match


RULE = Utf8Encoding()
