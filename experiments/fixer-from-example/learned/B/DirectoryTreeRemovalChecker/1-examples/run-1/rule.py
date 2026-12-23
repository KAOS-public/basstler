from __future__ import annotations

from collections.abc import Iterator

import libcst
from libcst import matchers
from libcst.metadata import QualifiedNameProvider

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

NEW_KEYWORDS = {"path": "root", "ignore_errors": "ignore_non_permission_errors"}
POSITIONAL_PARAMETERS = ("path", "ignore_errors")


def _refers_to(*qualified_names: str) -> matchers.MatchMetadataIfTrue:
    """
    Match a node that can only mean one of *qualified_names*.
    """
    return matchers.MatchMetadataIfTrue(
        QualifiedNameProvider,
        lambda found: bool(found) and {name.name for name in found} <= set(qualified_names),
    )


REMOVAL = matchers.Call(func=_refers_to("shutil.rmtree"))
STRING = matchers.OneOf(
    matchers.SimpleString(),
    matchers.FormattedString(),
    matchers.ConcatenatedString(),
    matchers.Call(
        func=_refers_to(
            "builtins.str",
            "os.fspath",
            "os.getcwd",
            "os.path.abspath",
            "os.path.dirname",
            "os.path.join",
            "os.path.realpath",
            "tempfile.mkdtemp",
        )
    ),
)
STRING_ANNOTATION = matchers.Annotation(annotation=matchers.Name("str"))
TEMPORARY_DIRECTORY = matchers.Call(func=_refers_to("tempfile.TemporaryDirectory"))


class RemoveWithDirectoryTree(MatcherRule):
    """
    Replaces `shutil.rmtree(path, ignore_errors=...)` with
    `DirectoryTree(root=path, ignore_non_permission_errors=...).remove()`.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        defines_tree = bool(
            matchers.findall(module.module, matchers.ClassDef(name=matchers.Name("DirectoryTree")))
        )
        for call in matchers.findall(module.module, REMOVAL, metadata_resolver=module.metadata):
            assert isinstance(call, libcst.Call)
            arguments = _arguments_by_parameter(call)
            if defines_tree:
                yield RefusedNode(node=call, reason="this module defines DirectoryTree itself")
            elif arguments is None:
                yield RefusedNode(
                    node=call, reason="an argument of rmtree has no known DirectoryTree equivalent"
                )
            elif _is_string(arguments["path"].value, module=module):
                yield RefusedNode(node=call, reason="the path is a string, not a Path")
            else:
                yield RewrittenNode(
                    node=call,
                    replacement=_tree_removal(call, arguments=arguments),
                    imports=("from basstler.directory_tree import DirectoryTree",),
                    kind=(
                        "rmtree with ignore_errors"
                        if "ignore_errors" in arguments
                        else "rmtree with default error handling"
                    ),
                )


def _arguments_by_parameter(call: libcst.Call) -> dict[str, libcst.Arg] | None:
    """
    Return the arguments by rmtree parameter, or None where one cannot be translated.
    """
    arguments: dict[str, libcst.Arg] = {}
    for position, argument in enumerate(call.args):
        if argument.star:
            return None
        if argument.keyword is not None:
            parameter = argument.keyword.value
        elif position < len(POSITIONAL_PARAMETERS):
            parameter = POSITIONAL_PARAMETERS[position]
        else:
            return None
        if parameter not in NEW_KEYWORDS:
            return None
        arguments[parameter] = argument
    return arguments if "path" in arguments else None


def _is_string(path: libcst.BaseExpression, *, module: PositionedModule) -> bool:
    """
    Tell whether *path* is visibly a string, or a name this module binds to one anywhere.
    """
    if matchers.matches(path, STRING, metadata_resolver=module.metadata):
        return True
    if not isinstance(path, libcst.Name):
        return False
    name = matchers.Name(path.value)
    string_binding = matchers.OneOf(
        matchers.Param(name=name, annotation=STRING_ANNOTATION),
        matchers.AnnAssign(target=name, annotation=STRING_ANNOTATION),
        matchers.Assign(targets=[matchers.AssignTarget(target=name)], value=STRING),
        matchers.WithItem(item=TEMPORARY_DIRECTORY, asname=matchers.AsName(name=name)),
    )
    return bool(
        matchers.findall(module.module, string_binding, metadata_resolver=module.metadata)
    )


def _tree_removal(call: libcst.Call, *, arguments: dict[str, libcst.Arg]) -> libcst.Call:
    """
    Build the DirectoryTree call, keeping the comments between the arguments.
    """
    new_arguments = [
        argument.with_changes(keyword=libcst.Name(NEW_KEYWORDS[parameter]))
        for parameter, argument in arguments.items()
    ]
    if "ignore_errors" not in arguments:
        # rmtree raises errors by default: say so rather than rely on DirectoryTree's default.
        new_arguments.append(
            libcst.Arg(
                keyword=libcst.Name(NEW_KEYWORDS["ignore_errors"]), value=libcst.Name("False")
            )
        )
    tree = call.with_changes(func=libcst.Name("DirectoryTree"), args=new_arguments)
    return libcst.Call(func=libcst.Attribute(value=tree, attr=libcst.Name("remove")))


RULE = RemoveWithDirectoryTree()
