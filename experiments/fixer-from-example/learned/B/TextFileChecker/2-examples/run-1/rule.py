"""
Corrects text read and written through the methods of a path, to go through `TextFile`.
"""

from __future__ import annotations

from collections.abc import Iterator

import libcst
from libcst import matchers
from libcst.helpers import get_full_name_for_node, parse_template_expression
from libcst.metadata import ParentNodeProvider

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

TEXT_FILE_IMPORT = "from basstler.text_file import TextFile"

# The parameters `TextFile` can stand in for, in the order `pathlib.Path` takes them.
PARAMETERS = {"read_text": ("encoding",), "write_text": ("data", "encoding")}

# Modules whose objects have a `read_text` too, but are not a `pathlib.Path`.
OTHER_PATH_MODULES = (
    "aiopath",
    "anyio",
    "importlib.metadata",
    "importlib.resources",
    "importlib_metadata",
    "importlib_resources",
    "trio",
    "upath",
    "zipfile",
)

TEXT_CALL = matchers.Call(
    func=matchers.Attribute(attr=matchers.Name("read_text") | matchers.Name("write_text"))
)
OWN_OBJECT = (
    matchers.Name("self") | matchers.Name("cls") | matchers.Call(func=matchers.Name("super"))
)


class TextThroughTextFile(MatcherRule):
    """
    `path.read_text()` becomes `TextFile(path=path).read()`, and `path.write_text(text)` becomes
    `TextFile(path=path).write(text=text)`, where the encoding is UTF-8 or is not given.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        calls = matchers.findall(module.module, TEXT_CALL)
        if not calls:
            return
        module_reason = reason_to_leave_module(module.module)
        parents = module.metadata.resolve(ParentNodeProvider)
        for call in calls:
            reason = module_reason or reason_to_leave_call(call, parent=parents[call])
            if reason is not None:
                yield RefusedNode(node=call, reason=reason)
                continue
            replacement = through_text_file(call)
            if comment_count(replacement) != comment_count(call):
                yield RefusedNode(node=call, reason="a comment inside the call would be lost")
                continue
            yield RewrittenNode(
                node=call,
                replacement=replacement,
                imports=(TEXT_FILE_IMPORT,),
                kind=call.func.attr.value,
            )


def reason_to_leave_module(module: libcst.Module) -> str | None:
    if matchers.findall(module, matchers.ClassDef(name=matchers.Name("TextFile"))):
        return "the module defines `TextFile` itself"
    for name in imported_names(module):
        if any(name == other or name.startswith(f"{other}.") for other in OTHER_PATH_MODULES):
            return f"the module imports `{name}`, so this may not be a `pathlib.Path`"
    return None


def imported_names(module: libcst.Module) -> Iterator[str]:
    for statement in matchers.findall(module, matchers.Import() | matchers.ImportFrom()):
        prefix = ""
        if isinstance(statement, libcst.ImportFrom):
            if statement.relative or statement.module is None:
                continue
            prefix = f"{get_full_name_for_node(statement.module)}."
        if isinstance(statement.names, libcst.ImportStar):
            yield f"{prefix}*"
            continue
        for alias in statement.names:
            yield f"{prefix}{get_full_name_for_node(alias.name)}"


def reason_to_leave_call(call: libcst.Call, *, parent: libcst.CSTNode) -> str | None:
    method = call.func.attr.value
    arguments = arguments_by_name(call)
    if arguments is None or not set(arguments) <= set(PARAMETERS[method]):
        return "`TextFile` has no counterpart for these arguments"
    if "encoding" in arguments and not is_utf_8(arguments["encoding"]):
        return "the encoding is not known to be UTF-8"
    if matchers.matches(call.func.value, OWN_OBJECT):
        return "the method may be the class's own"
    if isinstance(parent, libcst.Await):
        return "the call is awaited, so this is not a `pathlib.Path`"
    if method == "write_text":
        if "data" not in arguments:
            return "the text to write is not given"
        if not isinstance(parent, libcst.Expr):
            return "the result of `write_text` may be used"
    return None


def arguments_by_name(call: libcst.Call) -> dict[str, libcst.BaseExpression] | None:
    """
    The arguments by the name of their parameter, or None where that cannot be told.
    """
    parameters = PARAMETERS[call.func.attr.value]
    arguments = {}
    for position, argument in enumerate(call.args):
        if argument.star:
            return None
        if argument.keyword is not None:
            arguments[argument.keyword.value] = argument.value
        elif position < len(parameters):
            arguments[parameters[position]] = argument.value
        else:
            return None
    return arguments


def is_utf_8(encoding: libcst.BaseExpression) -> bool:
    if not isinstance(encoding, libcst.SimpleString):
        return False
    value = encoding.evaluated_value
    return isinstance(value, str) and value.lower().replace("_", "-") in {"utf-8", "utf8"}


def through_text_file(call: libcst.Call) -> libcst.BaseExpression:
    path = call.func.value
    if isinstance(path, libcst.BinaryOperation):
        path = path.with_changes(lpar=[], rpar=[])
    if call.func.attr.value == "read_text":
        replacement = parse_template_expression("TextFile(path={path}).read()", path=path)
    else:
        replacement = parse_template_expression(
            "TextFile(path={path}).write(text={text})",
            path=path,
            text=arguments_by_name(call)["data"],
        )
    return replacement.with_changes(lpar=call.lpar, rpar=call.rpar)


def comment_count(node: libcst.CSTNode) -> int:
    return len(matchers.findall(node, matchers.Comment()))


RULE = TextThroughTextFile()
