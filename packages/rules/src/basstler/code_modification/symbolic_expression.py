"""
Code written as the Python expression it stands for, which builds its syntax tree.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import ModuleType

import libcst

from basstler.code_modification.syntax import CallSyntax, ExpressionSyntax

# %% the expression


@dataclass(frozen=True, kw_only=True)
class SymbolicExpression:
    """
    An expression that is written, not evaluated: reading an attribute of it or calling
    it gives the expression that does so.

        >>> path = SymbolicExpression(syntax_tree=libcst.parse_expression("root / name"))
        >>> path.as_posix().source
        '(root / name).as_posix()'
    """

    syntax_tree: libcst.BaseExpression
    """
    The syntax tree of the expression.
    """

    @classmethod
    def naming(cls, *, named: type | ModuleType) -> SymbolicExpression:
        """
        :param named: A class or module, which the code has to import.
        :return: The expression that is its name.
        """
        return cls(syntax_tree=libcst.parse_expression(named.__name__))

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
            syntax_tree=libcst.Attribute(
                ExpressionSyntax(expression=self.syntax_tree).operand,
                libcst.Name(attribute_name),
            )
        )

    def __call__(
        self,
        *arguments: libcst.BaseExpression | libcst.Arg,
        **keyword_arguments: libcst.BaseExpression,
    ) -> SymbolicExpression:
        """
        :param arguments: The arguments passed, each an expression passed by position or
            an argument as another call passes it.
        :param keyword_arguments: The expressions passed by keyword, after *arguments*.
        :return: The expression calling this one with them.
        """
        return self.called_as_in(
            call=libcst.Call(
                self.syntax_tree,
                [
                    *(
                        argument
                        if isinstance(argument, libcst.Arg)
                        else libcst.Arg(argument)
                        for argument in arguments
                    ),
                    *(
                        CallSyntax.keyword_argument(
                            keyword=keyword,
                            value=ExpressionSyntax(expression=value).argument,
                        )
                        for keyword, value in keyword_arguments.items()
                    ),
                ],
            )
        )

    def called_as_in(self, *, call: libcst.Call) -> SymbolicExpression:
        """
        :param call: A call of anything.
        :return: The expression calling this one with the arguments and layout of *call*.
        """
        return SymbolicExpression(
            syntax_tree=call.with_changes(
                func=ExpressionSyntax(expression=self.syntax_tree).operand
            )
        )
