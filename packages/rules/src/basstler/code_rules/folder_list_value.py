"""
Finds the text code gives to an environment variable listing folders, whose paths keep
the separators of the operating system.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass

import libcst
from krrood.patterns.specificity_ranking import concrete_subclasses
from libcst import matchers

from basstler.class_property import classproperty
from basstler.code_modification.patterns import CodePattern
from basstler.code_modification.positions import PositionedModule
from basstler.code_rules.variable_setting import SettingPart, VariableSetting
from basstler.environment import FOLDER_LIST_VARIABLES

# %% the variables


class FolderListVariableName(CodePattern):
    """
    The name of one of :data:`~basstler.environment.FOLDER_LIST_VARIABLES`: its text, or
    a member of any class named as the member holding it is.

        >>> source = "'PATH', 'HOME', PATH, AnyClass.IMPORT_PATH, AnyClass.NO_BYTECODE"
        >>> FolderListVariableName.sources_in(source=source)
        ["'PATH'", 'PATH', 'AnyClass.IMPORT_PATH']
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        member_names = {variable.name for variable in FOLDER_LIST_VARIABLES}
        return matchers.OneOf(
            matchers.SimpleString(
                matchers.MatchIfTrue(
                    lambda text: ast.literal_eval(text) in FOLDER_LIST_VARIABLES
                )
            ),
            matchers.Name(matchers.MatchIfTrue(FOLDER_LIST_VARIABLES.__contains__)),
            matchers.Attribute(
                attr=matchers.Name(matchers.MatchIfTrue(member_names.__contains__))
            ),
        )


# %% the text


@dataclass(frozen=True, kw_only=True)
class FolderListTextFinder:
    """
    Finds the text that certainly becomes part of the value of a variable listing
    folders.
    """

    module: PositionedModule
    """
    The module searched.
    """

    def text_nodes(self) -> Iterator[libcst.CSTNode]:
        """
        :return: Every node of :attr:`module` giving such text.
        """
        for shape in concrete_subclasses(VariableSetting):
            for setting in shape.found_in(module=self.module):
                parts = shape.captures(node=setting.node)
                if FolderListVariableName.matches(node=parts[SettingPart.VARIABLE]):
                    yield from self.text_nodes_of(node=parts[SettingPart.VALUE])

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
