"""
Code written as the Python expression it stands for, which builds its syntax tree.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import ModuleType

import libcst

from basstler.code_modification.syntax import ExpressionSyntax

# %% the expression


@dataclass(frozen=True)
class SymbolicExpression:
    """
    An expression that is written, not evaluated: reading an attribute of it or calling
    it gives the expression that does so.

        >>> path = SymbolicExpression(libcst.parse_expression("root / name"))
        >>> path.as_posix().source
        '(root / name).as_posix()'
    """

    syntax_tree: libcst.BaseExpression
    """
    The syntax tree of the expression.
    """

    @classmethod
    def naming(cls, named: type | ModuleType) -> SymbolicExpression:
        """
        :param named: A class or module, which the code has to import.
        :return: The expression that is its name.
        """
        return cls(libcst.parse_expression(named.__name__))

    @property
    def source(self) -> str:
        """
        The expression as source text.
        """
        return libcst.Module([]).code_for_node(self.syntax_tree)

    def __getattr__(self, attribute_name: str) -> SymbolicExpression:
        """
        :param attribute_name: Any name but a special method's, which Python looks up on
            its own account.
        :return: The expression reading that attribute.
        """
        if attribute_name.startswith("__"):
            raise AttributeError(attribute_name)
        return SymbolicExpression(
            libcst.Attribute(
                ExpressionSyntax(self.syntax_tree).as_operand,
                libcst.Name(attribute_name),
            )
        )

    def __call__(
        self, *arguments: libcst.BaseExpression | libcst.Arg
    ) -> SymbolicExpression:
        """
        :param arguments: The arguments passed, each an expression passed by position or
            an argument as another call passes it.
        :return: The expression calling this one with them.
        """
        return self.called_as_in(
            libcst.Call(
                self.syntax_tree,
                [
                    argument
                    if isinstance(argument, libcst.Arg)
                    else libcst.Arg(argument)
                    for argument in arguments
                ],
            )
        )

    def called_as_in(self, call: libcst.Call) -> SymbolicExpression:
        """
        :param call: A call of anything.
        :return: The expression calling this one with the arguments and layout of *call*.
        """
        return SymbolicExpression(
            call.with_changes(func=ExpressionSyntax(self.syntax_tree).as_operand)
        )
