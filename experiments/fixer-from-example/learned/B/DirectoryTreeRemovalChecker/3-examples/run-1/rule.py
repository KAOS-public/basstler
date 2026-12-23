"""
Replaces :func:`shutil.rmtree` with ``DirectoryTree(root=...).remove()``.
"""

from __future__ import annotations

from collections.abc import Iterator

import libcst
from libcst import matchers
from libcst.metadata import (
    ParentNodeProvider,
    QualifiedName,
    QualifiedNameProvider,
    QualifiedNameSource,
)

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

RMTREE = {QualifiedName(name="shutil.rmtree", source=QualifiedNameSource.IMPORT)}
POSITIONAL_PARAMETERS = ("path", "ignore_errors")
NEW_KEYWORDS = {"path": "root", "ignore_errors": "ignore_non_permission_errors"}
STRING_FUNCTIONS = ("builtins.str", "os.fspath", "os.getcwd", "tempfile.mkdtemp")

IS_RMTREE = matchers.MatchMetadataIfTrue(QualifiedNameProvider, lambda names: names == RMTREE)
RETURNS_STRING = matchers.MatchMetadataIfTrue(
    QualifiedNameProvider,
    lambda names: any(
        name.name in STRING_FUNCTIONS or name.name.startswith("os.path.") for name in names
    ),
)
STRING_EXPRESSION = matchers.OneOf(
    matchers.SimpleString(),
    matchers.FormattedString(),
    matchers.ConcatenatedString(),
    matchers.BinaryOperation(operator=matchers.Add()),
    matchers.Attribute(attr=matchers.Name("name")),
    matchers.Call(func=matchers.Name(metadata=RETURNS_STRING)),
    matchers.Call(func=matchers.Attribute(metadata=RETURNS_STRING)),
)
STRING_ANNOTATION = matchers.Annotation(annotation=matchers.Name("str"))


class RemoveDirectoryTree(MatcherRule):
    """
    Corrects ``shutil.rmtree(path)`` to ``DirectoryTree(root=path).remove()``.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        references = matchers.findall(
            module.module,
            matchers.Name(metadata=IS_RMTREE) | matchers.Attribute(metadata=IS_RMTREE),
            metadata_resolver=module.metadata,
        )
        if not references:
            return
        parents = module.metadata.resolve(ParentNodeProvider)
        defines_directory_tree = bool(
            matchers.findall(module.module, matchers.ClassDef(name=matchers.Name("DirectoryTree")))
        )
        string_names = _names_of_strings(module)

        for reference in references:
            parent = parents[reference]
            if isinstance(parent, (libcst.ImportAlias, libcst.AsName, libcst.Attribute)):
                continue
            if not (isinstance(parent, libcst.Call) and parent.func is reference):
                yield RefusedNode(node=reference, reason="shutil.rmtree is not called here")
            elif defines_directory_tree:
                yield RefusedNode(node=parent, reason="this module defines DirectoryTree itself")
            else:
                yield _correction(call=parent, module=module, string_names=string_names)


def _correction(
    *, call: libcst.Call, module: PositionedModule, string_names: set[str]
) -> RewrittenNode | RefusedNode:
    """
    The correction of one call of :func:`shutil.rmtree`.
    """
    arguments: dict[str, libcst.Arg] = {}
    for index, argument in enumerate(call.args):
        if argument.star:
            return RefusedNode(node=call, reason="the arguments are unpacked")
        if argument.keyword is not None:
            parameter = argument.keyword.value
        elif index < len(POSITIONAL_PARAMETERS):
            parameter = POSITIONAL_PARAMETERS[index]
        else:
            parameter = "onerror"
        if parameter not in NEW_KEYWORDS:
            return RefusedNode(node=call, reason=f"no known counterpart of {parameter}")
        arguments[parameter] = argument

    if "path" not in arguments:
        return RefusedNode(node=call, reason="no path is given")
    path = arguments["path"].value
    if (isinstance(path, libcst.Name) and path.value in string_names) or matchers.matches(
        path, STRING_EXPRESSION, metadata_resolver=module.metadata
    ):
        return RefusedNode(node=call, reason="the path seems to be a string, not a Path")

    tree = call.with_changes(
        func=libcst.Name("DirectoryTree"),
        args=[
            argument.with_changes(
                keyword=libcst.Name(NEW_KEYWORDS[parameter]),
                equal=libcst.AssignEqual(
                    whitespace_before=libcst.SimpleWhitespace(""),
                    whitespace_after=libcst.SimpleWhitespace(""),
                ),
            )
            for parameter, argument in arguments.items()
        ],
    )
    return RewrittenNode(
        node=call,
        replacement=libcst.Call(func=libcst.Attribute(value=tree, attr=libcst.Name("remove"))),
        imports=("from basstler.directory_tree import DirectoryTree",),
        kind="rmtree with ignore_errors" if "ignore_errors" in arguments else "rmtree of a path",
    )


def _names_of_strings(module: PositionedModule) -> set[str]:
    """
    The names that are, anywhere in the module, annotated as or assigned a string.
    """
    name = matchers.SaveMatchedNode(matchers.Name(), "name")
    bindings = matchers.extractall(
        module.module,
        matchers.OneOf(
            matchers.Param(name=name, annotation=STRING_ANNOTATION),
            matchers.AnnAssign(target=name, annotation=STRING_ANNOTATION),
            matchers.Assign(
                targets=[matchers.AssignTarget(target=name)], value=STRING_EXPRESSION
            ),
        ),
        metadata_resolver=module.metadata,
    )
    return {
        binding["name"].value
        for binding in bindings
        if isinstance(binding["name"], libcst.Name)
    }


RULE = RemoveDirectoryTree()
