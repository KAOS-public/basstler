"""
Corrects :func:`shutil.rmtree` calls to ``DirectoryTree(root=...).remove()``.
"""

from __future__ import annotations

from collections.abc import Iterator

import libcst
from libcst import matchers
from libcst.metadata import (
    Assignment,
    MetadataWrapper,
    ParentNodeProvider,
    QualifiedName,
    QualifiedNameProvider,
    QualifiedNameSource,
    ScopeProvider,
)

from basstler.code_learning.rules import MatcherRule, RefusedNode, RewrittenNode
from basstler.code_modification.positions import PositionedModule

RMTREE = QualifiedName(name="shutil.rmtree", source=QualifiedNameSource.IMPORT)
RMTREE_POSITIONAL_PARAMETERS = ("path", "ignore_errors")
TREE_KEYWORDS = {"path": "root", "ignore_errors": "ignore_non_permission_errors"}

TEXT_FUNCTIONS = {
    "builtins.str",
    "os.fspath",
    "os.getcwd",
    "os.path.abspath",
    "os.path.dirname",
    "os.path.expanduser",
    "os.path.join",
    "os.path.realpath",
    "tempfile.mkdtemp",
}
TEXT_EXPRESSION = (
    matchers.SimpleString()
    | matchers.FormattedString()
    | matchers.ConcatenatedString()
    | matchers.BinaryOperation(operator=matchers.Add())
)
TEXT_ANNOTATION = matchers.Annotation(annotation=matchers.Name("str"))


class RemoveDirectoryTree(MatcherRule):
    """
    Replaces ``shutil.rmtree(path)`` with ``DirectoryTree(root=path).remove()``.
    """

    def matches_in(self, *, module: PositionedModule) -> Iterator[RewrittenNode | RefusedNode]:
        parents = module.metadata.resolve(ParentNodeProvider)
        defines_tree = bool(
            matchers.findall(module.module, matchers.ClassDef(name=matchers.Name("DirectoryTree")))
        )

        for reference in matchers.findall(module.module, matchers.Name() | matchers.Attribute()):
            qualified_names = _qualified_names(reference, metadata=module.metadata)
            if RMTREE not in qualified_names:
                continue
            parent = parents.get(reference)
            if isinstance(parent, (libcst.ImportAlias, libcst.AsName)):
                continue

            if not (isinstance(parent, libcst.Call) and parent.func is reference):
                yield RefusedNode(node=reference, reason="rmtree is referred to, not called")
            elif qualified_names != {RMTREE}:
                yield RefusedNode(node=parent, reason="the name may not be shutil.rmtree")
            elif defines_tree:
                yield RefusedNode(node=parent, reason="this module defines DirectoryTree itself")
            else:
                yield _corrected(parent, metadata=module.metadata)


def _qualified_names(node: libcst.CSTNode, *, metadata: MetadataWrapper) -> set[QualifiedName]:
    """
    The qualified names of *node*, which libcst may hold as a value still to be computed.
    """
    names = metadata.resolve(QualifiedNameProvider).get(node, ())
    return set(names() if callable(names) else names)


def _corrected(call: libcst.Call, *, metadata: MetadataWrapper) -> RewrittenNode | RefusedNode:
    """
    The correction of one call of ``shutil.rmtree``.
    """
    arguments = _arguments_by_parameter(call)
    if arguments is None:
        return RefusedNode(node=call, reason="an argument has no counterpart in DirectoryTree")
    if "path" not in arguments:
        return RefusedNode(node=call, reason="the call gives no path")
    if _is_text(arguments["path"].value, metadata=metadata):
        return RefusedNode(node=call, reason="the path is a string, not a Path")

    tree = call.with_changes(
        func=libcst.Name("DirectoryTree"),
        args=[
            _with_keyword(argument, keyword=TREE_KEYWORDS[parameter])
            for parameter, argument in arguments.items()
        ],
        lpar=[],
        rpar=[],
    )
    return RewrittenNode(
        node=call,
        replacement=libcst.Call(
            func=libcst.Attribute(value=tree, attr=libcst.Name("remove")),
            lpar=call.lpar,
            rpar=call.rpar,
        ),
        imports=("from basstler.directory_tree import DirectoryTree",),
        kind="rmtree with ignore_errors" if "ignore_errors" in arguments else "rmtree",
    )


def _arguments_by_parameter(call: libcst.Call) -> dict[str, libcst.Arg] | None:
    """
    The arguments in their written order, or None if one cannot be carried over.
    """
    arguments: dict[str, libcst.Arg] = {}
    for position, argument in enumerate(call.args):
        if argument.star:
            return None
        if argument.keyword is not None:
            parameter = argument.keyword.value
        elif position < len(RMTREE_POSITIONAL_PARAMETERS):
            parameter = RMTREE_POSITIONAL_PARAMETERS[position]
        else:
            return None
        if parameter not in TREE_KEYWORDS or parameter in arguments:
            return None
        arguments[parameter] = argument
    return arguments


def _with_keyword(argument: libcst.Arg, *, keyword: str) -> libcst.Arg:
    """
    The same argument, passed as *keyword*.
    """
    return argument.with_changes(
        keyword=libcst.Name(keyword),
        equal=libcst.AssignEqual(
            whitespace_before=libcst.SimpleWhitespace(""),
            whitespace_after=libcst.SimpleWhitespace(""),
        ),
    )


def _is_text(expression: libcst.BaseExpression, *, metadata: MetadataWrapper) -> bool:
    """
    Whether *expression* is visibly a string, directly or where its name is bound.
    """
    if _is_text_value(expression, metadata=metadata):
        return True
    scope = metadata.resolve(ScopeProvider).get(expression)
    if not isinstance(expression, libcst.Name) or scope is None:
        return False

    parents = metadata.resolve(ParentNodeProvider)
    for assignment in scope[expression.value]:
        if not isinstance(assignment, Assignment):
            continue
        binding = parents.get(assignment.node)
        if isinstance(binding, libcst.AssignTarget):
            binding = parents.get(binding)
        if isinstance(binding, libcst.Assign) and _is_text_value(binding.value, metadata=metadata):
            return True
        if isinstance(binding, (libcst.Param, libcst.AnnAssign)) and matchers.matches(
            binding,
            matchers.OneOf(
                matchers.Param(annotation=TEXT_ANNOTATION),
                matchers.AnnAssign(annotation=TEXT_ANNOTATION),
            ),
        ):
            return True
    return False


def _is_text_value(expression: libcst.BaseExpression, *, metadata: MetadataWrapper) -> bool:
    """
    Whether *expression* is itself a string or a call that returns one.
    """
    if matchers.matches(expression, TEXT_EXPRESSION):
        return True
    if not isinstance(expression, libcst.Call):
        return False
    names = _qualified_names(expression.func, metadata=metadata)
    return any(name.name in TEXT_FUNCTIONS for name in names)


RULE = RemoveDirectoryTree()
