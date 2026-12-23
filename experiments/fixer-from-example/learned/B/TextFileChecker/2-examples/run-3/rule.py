from __future__ import annotations

from collections.abc import Iterator

import libcst
from libcst import matchers
from libcst.helpers import parse_template_expression
from libcst.metadata import ParentNodeProvider, QualifiedNameProvider

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

PARAMETERS_BY_METHOD = {
    "read_text": ("encoding", "errors", "newline"),
    "write_text": ("data", "encoding", "errors", "newline"),
}
TEMPLATE_BY_METHOD = {
    "read_text": "TextFile(path={path}).read()",
    "write_text": "TextFile(path={path}).write(text={data})",
}
TEXT_CALL = matchers.Call(
    func=matchers.Attribute(attr=matchers.Name("read_text") | matchers.Name("write_text"))
)
OTHER_READERS = ("importlib.metadata", "importlib.resources", "zipfile.Path")
FROM_OTHER_READER = matchers.MatchMetadataIfTrue(
    QualifiedNameProvider,
    lambda names: any(name.name.startswith(OTHER_READERS) for name in names),
)
OWN_OBJECT = (
    matchers.Name("self") | matchers.Name("cls") | matchers.Call(func=matchers.Name("super"))
)


class TextFileInsteadOfPathMethods(MatcherRule):
    """
    Reads and writes UTF-8 text through `TextFile` rather than `Path.read_text` and
    `Path.write_text`.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        calls = matchers.findall(module.module, TEXT_CALL)
        if not calls:
            return
        module_reason = reason_to_refuse_module(module)
        parents = module.metadata.resolve(ParentNodeProvider)
        for call in calls:
            method = call.func.attr.value
            arguments = arguments_by_name(call, parameters=PARAMETERS_BY_METHOD[method])
            reason = module_reason or reason_to_refuse_call(
                call, parent=parents[call], arguments=arguments
            )
            if reason is not None:
                yield RefusedNode(node=call, reason=reason)
                continue
            replacement = text_file_call(call, arguments=arguments)
            if comments_in(replacement) != comments_in(call):
                yield RefusedNode(node=call, reason="a comment in the call would be lost")
                continue
            yield RewrittenNode(
                node=call,
                replacement=replacement,
                imports=("from basstler.text_file import TextFile",),
                kind=f"{method} of a path",
            )


def reason_to_refuse_module(module: PositionedModule) -> str | None:
    if matchers.findall(module.module, matchers.ClassDef(name=matchers.Name("TextFile"))):
        return "the module defines TextFile itself"
    other_reader = matchers.Name(metadata=FROM_OTHER_READER) | matchers.Attribute(
        metadata=FROM_OTHER_READER
    )
    if matchers.findall(module.module, other_reader, metadata_resolver=module.metadata):
        return "the module uses objects with the same methods that are not a pathlib.Path"
    return None


def reason_to_refuse_call(
    call: libcst.Call,
    *,
    parent: libcst.CSTNode,
    arguments: dict[str, libcst.BaseExpression] | None,
) -> str | None:
    if matchers.matches(call.func.value, OWN_OBJECT):
        return "the method is called on the object itself, which may not be a plain path"
    if isinstance(parent, libcst.Await):
        return "the call is awaited, so the path is not a pathlib.Path"
    if arguments is None:
        return "the arguments cannot be told apart"
    if not arguments.keys() <= {"data", "encoding"}:
        return "TextFile is not known to take errors, newline or other arguments"
    if "encoding" in arguments and not is_utf_8(arguments["encoding"]):
        return "the encoding is not literally UTF-8"
    if call.func.attr.value == "write_text":
        if "data" not in arguments:
            return "the text to write is missing"
        if not isinstance(parent, libcst.Expr):
            return "the result of write_text may be used"
    elif "data" in arguments:
        return "read_text takes no data"
    return None


def arguments_by_name(
    call: libcst.Call, *, parameters: tuple[str, ...]
) -> dict[str, libcst.BaseExpression] | None:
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


def text_file_call(
    call: libcst.Call, *, arguments: dict[str, libcst.BaseExpression]
) -> libcst.BaseExpression:
    path = call.func.value
    if not isinstance(path, (libcst.NamedExpr, libcst.Yield, libcst.GeneratorExp)):
        path = path.with_changes(lpar=[], rpar=[])
    expressions = {"path": path}
    if "data" in arguments:
        expressions["data"] = arguments["data"]
    replacement = parse_template_expression(
        TEMPLATE_BY_METHOD[call.func.attr.value], **expressions
    )
    return replacement.with_changes(lpar=call.lpar, rpar=call.rpar)


def comments_in(node: libcst.CSTNode) -> list[str]:
    return [comment.value for comment in matchers.findall(node, matchers.Comment())]


RULE = TextFileInsteadOfPathMethods()
