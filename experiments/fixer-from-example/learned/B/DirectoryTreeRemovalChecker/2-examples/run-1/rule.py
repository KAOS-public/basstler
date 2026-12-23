from __future__ import annotations

from collections.abc import Iterator

import libcst
from libcst import matchers
from libcst.helpers import parse_template_expression
from libcst.metadata import QualifiedName, QualifiedNameProvider, QualifiedNameSource

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

RMTREE_NAMES = {QualifiedName(name="shutil.rmtree", source=QualifiedNameSource.IMPORT)}

# The parameters of `shutil.rmtree` that `DirectoryTree` has too, in their positional order.
TREE_KEYWORDS = {"path": "root", "ignore_errors": "ignore_non_permission_errors"}

IS_RMTREE = matchers.MatchMetadataIfTrue(
    QualifiedNameProvider, lambda names: set(names) == RMTREE_NAMES
)
RMTREE_REFERENCE = matchers.Name(metadata=IS_RMTREE) | matchers.Attribute(metadata=IS_RMTREE)
RMTREE_CALL = matchers.Call(func=RMTREE_REFERENCE)
RMTREE_AS_ARGUMENT = matchers.Arg(value=RMTREE_REFERENCE)

TREE_CLASS = matchers.ClassDef(name=matchers.Name("DirectoryTree"))
STRING_ROOT = matchers.Arg(
    keyword=matchers.Name("root"),
    value=matchers.SimpleString()
    | matchers.FormattedString()
    | matchers.ConcatenatedString()
    | matchers.Call(func=matchers.Name("str")),
)


def tree_argument(*, position: int, argument: libcst.Arg) -> libcst.Arg | None:
    """
    The argument of `DirectoryTree` for one of `shutil.rmtree`, or None if there is none.
    """
    if argument.star:
        return None
    if argument.keyword is not None:
        name = argument.keyword.value
    elif position < len(TREE_KEYWORDS):
        name = tuple(TREE_KEYWORDS)[position]
    else:
        return None
    if name not in TREE_KEYWORDS:
        return None
    return argument.with_changes(
        keyword=libcst.Name(TREE_KEYWORDS[name]),
        equal=libcst.AssignEqual(
            whitespace_before=libcst.SimpleWhitespace(""),
            whitespace_after=libcst.SimpleWhitespace(""),
        ),
    )


class RemoveDirectoryWithDirectoryTree(MatcherRule):
    """
    Replaces `shutil.rmtree(path)` with `DirectoryTree(root=path).remove()`.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        defines_tree = bool(matchers.findall(module.module, TREE_CLASS))

        for call in matchers.findall(
            module.module, RMTREE_CALL, metadata_resolver=module.metadata
        ):
            if defines_tree:
                yield RefusedNode(
                    node=call, reason="this module defines DirectoryTree, which may need rmtree"
                )
            else:
                yield self._corrected(call=call)

        for argument in matchers.findall(
            module.module, RMTREE_AS_ARGUMENT, metadata_resolver=module.metadata
        ):
            yield RefusedNode(
                node=argument.value, reason="rmtree is passed as a function, not called"
            )

    def _corrected(self, *, call: libcst.Call) -> RewrittenNode | RefusedNode:
        arguments = [
            tree_argument(position=position, argument=argument)
            for position, argument in enumerate(call.args)
        ]
        if not arguments or None in arguments:
            return RefusedNode(
                node=call, reason="the arguments of rmtree have no equivalent in DirectoryTree"
            )
        if any(matchers.matches(argument, STRING_ROOT) for argument in arguments):
            return RefusedNode(
                node=call, reason="the directory is a string, and DirectoryTree is given a Path"
            )
        tree = call.with_changes(func=libcst.Name("DirectoryTree"), args=arguments)
        return RewrittenNode(
            node=call,
            replacement=parse_template_expression("{tree}.remove()", tree=tree),
            imports=("from basstler.directory_tree import DirectoryTree",),
            kind="call of shutil.rmtree",
        )


RULE = RemoveDirectoryWithDirectoryTree()
