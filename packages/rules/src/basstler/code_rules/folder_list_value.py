"""
Finds the text code gives to an environment variable listing folders, whose paths keep
the separators of the operating system.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator

import libcst
from libcst import matchers

from basstler.class_property import classproperty
from basstler.code_modification.patterns import CodePattern
from basstler.code_modification.positions import PositionedModule
from basstler.code_modification.references import ReferenceTo
from basstler.environment import FOLDER_LIST_VARIABLES

ASSIGNED_VALUE = "value"
"""
The name :class:`FolderListAssignment` saves the expression giving the value under.
"""

# %% the patterns


class FolderListVariableName(CodePattern):
    """
    The name of one of :data:`~basstler.environment.FOLDER_LIST_VARIABLES`, as a string
    or as the member holding it.

        >>> source = "from basstler.environment import PythonVariable as Variable\\n"
        >>> source += "'PATH', 'HOME', Variable.IMPORT_PATH, Variable.NO_BYTECODE"
        >>> FolderListVariableName.sources_in(source=source)
        ["'PATH'", 'Variable.IMPORT_PATH']
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        return matchers.OneOf(
            matchers.SimpleString(
                value=matchers.MatchIfTrue(
                    lambda text: ast.literal_eval(text) in FOLDER_LIST_VARIABLES
                )
            ),
            *(
                matchers.Attribute(
                    metadata=ReferenceTo(
                        qualified_name=f"{type(variable).__module__}."
                        f"{type(variable).__qualname__}.{variable.name}"
                    ).matcher
                )
                for variable in FOLDER_LIST_VARIABLES
            ),
        )


class FolderListAssignment(CodePattern):
    """
    A dictionary entry, keyword argument, item assignment or ``setenv`` call giving a
    variable listing folders its value.

        >>> source = "run({'PATH': a}, PATH=b); patch.setenv('PATH', c); environ['PATH'] = d"
        >>> FolderListAssignment.sources_in(source=source)
        ["'PATH': a", 'PATH=b', "patch.setenv('PATH', c)", "environ['PATH'] = d"]
        >>> FolderListAssignment.sources_in(source="{'HOME': a}; environ['PATH']; get('PATH', b)")
        []
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        name = FolderListVariableName.matcher
        value = matchers.SaveMatchedNode(matchers.DoNotCare(), ASSIGNED_VALUE)
        return matchers.OneOf(
            matchers.DictElement(key=name, value=value),
            matchers.Arg(
                keyword=matchers.Name(
                    matchers.MatchIfTrue(FOLDER_LIST_VARIABLES.__contains__)
                ),
                value=value,
            ),
            matchers.Assign(
                targets=[
                    matchers.AssignTarget(
                        matchers.Subscript(
                            slice=[matchers.SubscriptElement(matchers.Index(name))]
                        )
                    )
                ],
                value=value,
            ),
            matchers.Call(
                func=matchers.Attribute(attr=matchers.Name("setenv")),
                args=[
                    matchers.Arg(name),
                    matchers.Arg(value),
                    matchers.ZeroOrMore(),
                ],
            ),
        )

    @classmethod
    def text_nodes_in(cls, *, module: PositionedModule) -> frozenset[libcst.CSTNode]:
        """
        :return: Every node of *module* whose text certainly becomes part of the value
            of a variable listing folders.
        """
        return frozenset(
            text
            for assignment in cls.found_in(module=module)
            for text in cls.text_nodes_of(
                node=cls.captures(node=assignment.node, metadata=module.metadata)[
                    ASSIGNED_VALUE
                ]
            )
        )

    @classmethod
    def text_nodes_of(cls, *, node: libcst.CSTNode) -> Iterator[libcst.CSTNode]:
        """
        :param node: An expression giving text, or a field of an f-string.
        :return: It and every node in it whose text it certainly contains.
        """
        yield node
        parts: tuple[libcst.CSTNode, ...] = ()
        match node:
            case libcst.FormattedString():
                parts = tuple(node.parts)
            case libcst.FormattedStringExpression():
                parts = (node.expression,)
            case libcst.BinaryOperation(operator=libcst.Add()):
                parts = (node.left, node.right)
            case libcst.IfExp():
                parts = (node.body, node.orelse)
            case libcst.Call(
                func=libcst.Attribute(attr=libcst.Name(value=str.join.__name__)),
                args=[libcst.Arg(value=libcst.List() | libcst.Tuple() as joined)],
            ):
                parts = tuple(element.value for element in joined.elements)
        for part in parts:
            yield from cls.text_nodes_of(node=part)
