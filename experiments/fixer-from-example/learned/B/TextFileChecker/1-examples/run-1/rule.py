"""
Reads and writes UTF-8 text through `TextFile` rather than through the methods of `Path`.
"""

from __future__ import annotations

from collections.abc import Iterator

import libcst
from libcst import matchers
from libcst.helpers import parse_template_expression
from libcst.metadata import ParentNodeProvider, QualifiedNameProvider

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

PARAMETERS_BY_METHOD = {
    "read_text": ("encoding",),
    "write_text": ("data", "encoding"),
}
TEMPLATE_BY_METHOD = {
    "read_text": "TextFile(path={path}).read()",
    "write_text": "TextFile(path={path}).write(text={data})",
}
UTF_8_SPELLINGS = {"utf-8", "utf8", "UTF-8", "UTF8"}

# These have `read_text` or `write_text` too, but are not `pathlib.Path`.
OTHER_PATH_TYPES = {
    "anyio.Path",
    "importlib.abc.Traversable",
    "importlib.resources.abc.Traversable",
    "importlib.resources.files",
    "zipfile.Path",
}

TEXT_CALL = matchers.Call(
    func=matchers.Attribute(attr=matchers.Name("read_text") | matchers.Name("write_text"))
)
TEXT_FILE_CLASS = matchers.ClassDef(name=matchers.Name("TextFile"))
IS_OTHER_PATH_TYPE = matchers.MatchMetadataIfTrue(
    QualifiedNameProvider,
    lambda names: any(name.name in OTHER_PATH_TYPES for name in names),
)
OTHER_PATH_TYPE = matchers.OneOf(
    matchers.Name(metadata=IS_OTHER_PATH_TYPE),
    matchers.Attribute(metadata=IS_OTHER_PATH_TYPE),
)


class TextThroughTextFile(MatcherRule):
    """
    Replaces `path.read_text(encoding="utf-8")` with `TextFile(path=path).read()`, and
    `path.write_text(text, encoding="utf-8")` with `TextFile(path=path).write(text=text)`.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        calls = matchers.findall(module.module, TEXT_CALL)
        if not calls:
            return

        module_reason = self._reason_to_refuse_module(module=module)
        parents = module.metadata.resolve(ParentNodeProvider)
        for call in calls:
            method = call.func.attr.value
            arguments = self._arguments_by_name(call=call, parameters=PARAMETERS_BY_METHOD[method])
            if module_reason is not None:
                yield RefusedNode(node=call, reason=module_reason)
            elif set(arguments) != set(PARAMETERS_BY_METHOD[method]):
                yield RefusedNode(
                    node=call, reason="the arguments are not just the text and an encoding"
                )
            elif not self._is_utf_8(encoding=arguments["encoding"]):
                yield RefusedNode(node=call, reason="the encoding is not literally UTF-8")
            elif method == "write_text" and not isinstance(parents[call], libcst.Expr):
                yield RefusedNode(node=call, reason="the result of `write_text` is used")
            else:
                replacement = self._replacement(call=call, arguments=arguments)
                if self._comment_count(replacement) != self._comment_count(call):
                    yield RefusedNode(node=call, reason="a comment in the call would be lost")
                else:
                    yield RewrittenNode(
                        node=call,
                        replacement=replacement,
                        imports=("from basstler.text_file import TextFile",),
                        kind=f"{method} of a path",
                    )

    def _reason_to_refuse_module(self, *, module: PositionedModule) -> str | None:
        if matchers.findall(module.module, TEXT_FILE_CLASS):
            return "the module defines `TextFile` itself"
        if matchers.findall(module.module, OTHER_PATH_TYPE, metadata_resolver=module.metadata):
            return "the module uses paths that are not `pathlib.Path`"
        return None

    def _arguments_by_name(
        self, *, call: libcst.Call, parameters: tuple[str, ...]
    ) -> dict[str, libcst.BaseExpression]:
        """
        The arguments by parameter name; empty where they cannot be told apart.
        """
        arguments = {}
        for position, argument in enumerate(call.args):
            if argument.keyword is not None:
                arguments[argument.keyword.value] = argument.value
            elif argument.star or position >= len(parameters):
                return {}
            else:
                arguments[parameters[position]] = argument.value
        return arguments

    def _is_utf_8(self, *, encoding: libcst.BaseExpression) -> bool:
        return (
            isinstance(encoding, libcst.SimpleString)
            and encoding.evaluated_value in UTF_8_SPELLINGS
        )

    def _replacement(
        self, *, call: libcst.Call, arguments: dict[str, libcst.BaseExpression]
    ) -> libcst.BaseExpression:
        path = call.func.value
        if isinstance(path, libcst.BinaryOperation):
            path = path.with_changes(lpar=[], rpar=[])
        placeholders = {"path": path}
        if "data" in arguments:
            placeholders["data"] = arguments["data"]
        replacement = parse_template_expression(
            TEMPLATE_BY_METHOD[call.func.attr.value], **placeholders
        )
        return replacement.with_changes(lpar=call.lpar, rpar=call.rpar)

    def _comment_count(self, node: libcst.CSTNode) -> int:
        return len(matchers.findall(node, matchers.Comment()))


RULE = TextThroughTextFile()
