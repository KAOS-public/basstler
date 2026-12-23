from __future__ import annotations

from collections.abc import Iterator

import libcst
from libcst import matchers
from libcst.metadata import QualifiedNameProvider

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

POSITIONAL_PARAMETERS = ("path", "ignore_errors")
NEW_KEYWORDS = {"path": "root", "ignore_errors": "ignore_non_permission_errors"}


def _named(*qualified_names: str) -> matchers.MatchMetadataIfTrue:
    """
    Match a node that can only refer to one of *qualified_names*.
    """
    return matchers.MatchMetadataIfTrue(
        QualifiedNameProvider,
        lambda found: bool(found) and all(each.name in qualified_names for each in found),
    )


IS_RMTREE = _named("shutil.rmtree")
RMTREE_CALL = matchers.Call(metadata=IS_RMTREE)
RMTREE_AS_ARGUMENT = matchers.Arg(
    value=matchers.Name(metadata=IS_RMTREE) | matchers.Attribute(metadata=IS_RMTREE)
)
DIRECTORY_TREE_CLASS = matchers.ClassDef(name=matchers.Name("DirectoryTree"))

STRING = (
    matchers.SimpleString()
    | matchers.FormattedString()
    | matchers.ConcatenatedString()
    | matchers.Attribute(attr=matchers.Name("name"))
    | matchers.Call(
        metadata=_named(
            "builtins.str",
            "os.fspath",
            "os.path.abspath",
            "os.path.dirname",
            "os.path.join",
            "tempfile.mkdtemp",
        )
    )
)
SAVED_NAME = matchers.SaveMatchedNode(matchers.Name(), "name")
STRING_ANNOTATION = matchers.Annotation(annotation=matchers.Name("str"))
STRING_BINDING = (
    matchers.Assign(targets=[matchers.AssignTarget(target=SAVED_NAME)], value=STRING)
    | matchers.AnnAssign(target=SAVED_NAME, annotation=STRING_ANNOTATION)
    | matchers.Param(name=SAVED_NAME, annotation=STRING_ANNOTATION)
    | matchers.WithItem(
        item=matchers.Call(metadata=_named("tempfile.TemporaryDirectory")),
        asname=matchers.AsName(name=SAVED_NAME),
    )
)


class RemoveDirectoryTree(MatcherRule):
    """
    Replaces ``shutil.rmtree(path)`` with ``DirectoryTree(root=path).remove()``.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        tree, metadata = module.module, module.metadata

        for argument in matchers.findall(tree, RMTREE_AS_ARGUMENT, metadata_resolver=metadata):
            yield RefusedNode(node=argument.value, reason="rmtree is passed on, not called")

        defines_directory_tree = bool(matchers.findall(tree, DIRECTORY_TREE_CLASS))
        string_names = {
            binding["name"].value
            for binding in matchers.extractall(tree, STRING_BINDING, metadata_resolver=metadata)
        }

        for call in matchers.findall(tree, RMTREE_CALL, metadata_resolver=metadata):
            if defines_directory_tree:
                yield RefusedNode(node=call, reason="this module defines DirectoryTree itself")
                continue
            arguments = _arguments_by_parameter(call)
            if arguments is None:
                yield RefusedNode(
                    node=call, reason="has arguments that DirectoryTree has no known equivalent for"
                )
                continue
            path = arguments["path"].value
            is_string_name = isinstance(path, libcst.Name) and path.value in string_names
            if is_string_name or matchers.matches(path, STRING, metadata_resolver=metadata):
                yield RefusedNode(node=call, reason="the path seems to be a string, not a Path")
                continue
            yield RewrittenNode(
                node=call,
                replacement=_removal(call, arguments),
                imports=("from basstler.directory_tree import DirectoryTree",),
                kind="rmtree with ignore_errors" if "ignore_errors" in arguments else "plain rmtree",
            )


def _arguments_by_parameter(call: libcst.Call) -> dict[str, libcst.Arg] | None:
    """
    Give the arguments by parameter of ``rmtree``, or None if one of them cannot be translated.
    """
    arguments = {}
    for index, argument in enumerate(call.args):
        if argument.keyword is not None:
            parameter = argument.keyword.value
        elif not argument.star and index < len(POSITIONAL_PARAMETERS):
            parameter = POSITIONAL_PARAMETERS[index]
        else:
            return None
        if parameter not in NEW_KEYWORDS:
            return None
        arguments[parameter] = argument
    return arguments if "path" in arguments else None


def _removal(call: libcst.Call, arguments: dict[str, libcst.Arg]) -> libcst.Call:
    """
    Build ``DirectoryTree(...).remove()``, keeping the layout and comments of *call*.
    """
    no_space = libcst.SimpleWhitespace("")
    directory_tree = call.with_changes(
        func=libcst.Name("DirectoryTree"),
        args=[
            argument.with_changes(
                keyword=libcst.Name(NEW_KEYWORDS[parameter]),
                equal=libcst.AssignEqual(
                    whitespace_before=no_space,
                    whitespace_after=no_space,
                ),
            )
            for parameter, argument in arguments.items()
        ],
    )
    return libcst.Call(
        func=libcst.Attribute(value=directory_tree, attr=libcst.Name("remove"))
    )


RULE = RemoveDirectoryTree()
