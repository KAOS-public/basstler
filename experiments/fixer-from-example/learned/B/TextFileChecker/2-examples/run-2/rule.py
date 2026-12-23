from __future__ import annotations

from collections.abc import Iterator

import libcst
from libcst import matchers
from libcst.helpers import parse_template_expression
from libcst.metadata import ParentNodeProvider, QualifiedName, QualifiedNameProvider

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

TEXT_FILE_IMPORT = "from basstler.text_file import TextFile"

PARAMETERS_BY_METHOD = {
    "read_text": ("encoding", "errors", "newline"),
    "write_text": ("data", "encoding", "errors", "newline"),
}

# What these return has `read_text` too, but is not a `pathlib.Path`.
LOOKALIKE_FACTORIES = {
    "anyio.Path",
    "importlib.metadata.distribution",
    "importlib.metadata.Distribution.from_name",
    "importlib.resources.files",
    "importlib_metadata.distribution",
    "importlib_resources.files",
    "trio.Path",
    "zipfile.Path",
}

TEXT_METHOD_CALL = matchers.Call(
    func=matchers.Attribute(attr=matchers.Name("read_text") | matchers.Name("write_text"))
)
OWN_OBJECT = (
    matchers.Name("self") | matchers.Name("cls") | matchers.Call(func=matchers.Name("super"))
)


class PathTextThroughTextFile(MatcherRule):
    """
    Reads and writes the text of a path through `TextFile` rather than `Path.read_text` and
    `Path.write_text`.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        parents = module.metadata.resolve(ParentNodeProvider)
        module_reason = reason_to_refuse_module(module=module)
        for call in matchers.findall(module.module, TEXT_METHOD_CALL):
            arguments = arguments_by_name(call=call)
            reason = module_reason or reason_to_refuse_call(
                call=call, arguments=arguments, parent=parents[call]
            )
            if reason is not None:
                yield RefusedNode(node=call, reason=reason)
                continue
            replacement = text_file_call(call=call, arguments=arguments)
            if comment_count(replacement) != comment_count(call):
                yield RefusedNode(node=call, reason="a comment inside the call would be lost")
                continue
            yield RewrittenNode(
                node=call,
                replacement=replacement,
                imports=(TEXT_FILE_IMPORT,),
                kind=f"{call.func.attr.value} of a path",
            )


def reason_to_refuse_module(*, module: PositionedModule) -> str | None:
    if matchers.findall(module.module, matchers.ClassDef(name=matchers.Name("TextFile"))):
        return "the module defines a TextFile itself"
    lookalike_call = matchers.Call(
        func=matchers.MatchMetadataIfTrue(QualifiedNameProvider, names_a_lookalike)
    )
    if matchers.findall(module.module, lookalike_call, metadata_resolver=module.metadata):
        return "the module makes objects that have read_text but are not a pathlib.Path"
    return None


def names_a_lookalike(names: set[QualifiedName]) -> bool:
    return any(name.name in LOOKALIKE_FACTORIES for name in names)


def reason_to_refuse_call(
    *,
    call: libcst.Call,
    arguments: dict[str, libcst.BaseExpression] | None,
    parent: libcst.CSTNode,
) -> str | None:
    is_write = call.func.attr.value == "write_text"
    if matchers.matches(call.func.value, OWN_OBJECT):
        return "the method is called on the object's own class, not on a plain path"
    if isinstance(parent, libcst.Await):
        return "the call is awaited, so the path is not a pathlib.Path"
    if arguments is None:
        return "the arguments cannot be matched to the parameters of the method"
    if arguments.keys() - {"data", "encoding"}:
        return "TextFile is not known to take errors, newline or other arguments"
    if "encoding" in arguments and not is_utf_8(arguments["encoding"]):
        return "the encoding is not literally UTF-8"
    if is_write and "data" not in arguments:
        return "the text to write is not given"
    if is_write and matchers.matches(arguments["data"], matchers.NamedExpr(lpar=[])):
        return "the text is a bare assignment expression"
    if is_write and not isinstance(parent, libcst.Expr):
        return "the result of write_text is used"
    return None


def arguments_by_name(*, call: libcst.Call) -> dict[str, libcst.BaseExpression] | None:
    """
    The arguments by parameter name, or None where they cannot be told from the code.
    """
    parameters = PARAMETERS_BY_METHOD[call.func.attr.value]
    if len(call.args) > len(parameters) or any(argument.star for argument in call.args):
        return None
    return {
        argument.keyword.value if argument.keyword else parameter: argument.value
        for argument, parameter in zip(call.args, parameters)
    }


def is_utf_8(encoding: libcst.BaseExpression) -> bool:
    if not isinstance(encoding, libcst.SimpleString):
        return False
    value = encoding.evaluated_value
    return isinstance(value, str) and value.lower().replace("_", "-") in {"utf-8", "utf8"}


def text_file_call(
    *, call: libcst.Call, arguments: dict[str, libcst.BaseExpression]
) -> libcst.BaseExpression:
    path = call.func.value
    if isinstance(path, libcst.BinaryOperation):
        path = path.with_changes(lpar=[], rpar=[])
    if call.func.attr.value == "read_text":
        replacement = parse_template_expression("TextFile(path={path}).read()", path=path)
    else:
        replacement = parse_template_expression(
            "TextFile(path={path}).write(text={text})", path=path, text=arguments["data"]
        )
    return replacement.with_changes(lpar=call.lpar, rpar=call.rpar)


def comment_count(node: libcst.CSTNode) -> int:
    return len(matchers.findall(node, matchers.Comment()))


RULE = PathTextThroughTextFile()
