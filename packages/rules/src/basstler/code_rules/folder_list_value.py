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
from basstler.code_rules.environment_variable_setting import (
    EnvironmentSettingPart,
    EnvironmentVariableSetting,
)
from basstler.environment import EnvironmentVariable

# %% the variables


@dataclass(frozen=True, kw_only=True)
class FolderListVariableName(CodePattern):
    """
    An expression naming one of
    :attr:`~basstler.environment.EnvironmentVariable.holding_folder_lists`: its text, a
    bare name spelled the same, or an attribute spelled as its enumeration member, with
    or without ``.value``. The class of the attribute is not looked at.

        >>> FolderListVariableName.sources_in(source="'PATH', PATH, AnyClass.IMPORT_PATH")
        ["'PATH'", 'PATH', 'AnyClass.IMPORT_PATH']
        >>> FolderListVariableName.sources_in(source="AnyClass.IMPORT_PATH.value")
        ['AnyClass.IMPORT_PATH.value', 'AnyClass.IMPORT_PATH']
        >>> FolderListVariableName.sources_in(source="'HOME', AnyClass.NO_BYTECODE")
        []
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        variables = EnvironmentVariable.holding_folder_lists
        member_names = {variable.name for variable in variables}
        member = matchers.Attribute(
            attr=matchers.Name(matchers.MatchIfTrue(member_names.__contains__))
        )
        return matchers.OneOf(
            matchers.SimpleString(
                matchers.MatchIfTrue(lambda text: ast.literal_eval(text) in variables)
            ),
            matchers.Name(matchers.MatchIfTrue(variables.__contains__)),
            member,
            matchers.Attribute(value=member, attr=matchers.Name("value")),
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
        for shape in concrete_subclasses(EnvironmentVariableSetting):
            for setting in shape.found_in(module=self.module):
                parts = shape.captures(node=setting.node)
                if FolderListVariableName.matches(
                    node=parts[EnvironmentSettingPart.VARIABLE]
                ):
                    yield from self.text_nodes_of(
                        node=parts[EnvironmentSettingPart.VALUE]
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
