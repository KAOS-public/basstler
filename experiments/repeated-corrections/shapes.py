"""
The shape of a replacement: its two expressions with holes for what may vary.
"""

from __future__ import annotations

import ast
from abc import ABC, abstractmethod
from copy import deepcopy
from dataclasses import dataclass, field

from replacements import Replacement

# %% which parts may vary


def part_text(*, node: ast.AST) -> str:
    """
    :return: The same text for equal expressions, whether they are read or assigned.
    """
    return ast.dump(node).replace("Store()", "Load()")


def called_name(*, function: ast.expr) -> str:
    """
    :param function: What a call calls.
    :return: Text naming the function or method, whatever it is called on.
    """
    match function:
        case ast.Attribute(attr=name) | ast.Name(id=name):
            return f"called {name}"
    return part_text(node=function)


class HoleChoice(ABC):
    """
    The choice of the parts of an expression that may vary when both sides hold them.
    """

    def shape(self, *, replacement: Replacement) -> str:
        """
        :return: The same text for the replacements that differ only in what may vary.
        """
        filler = HoleFiller(
            open_parts=self.open_parts(old=replacement.old, new=replacement.new)
        )
        old, new = (
            ast.unparse(filler.visit(deepcopy(side)))
            for side in (replacement.old, replacement.new)
        )
        return f"{old}  ->  {new}"

    @abstractmethod
    def open_parts(self, *, old: ast.expr, new: ast.expr) -> set[str]:
        """
        :return: The parts that may vary, as :func:`part_text` and :func:`called_name`
            write them.
        """


class StrictChoice(HoleChoice):
    """
    Variable names and literals may vary.
    """

    def open_parts(self, *, old: ast.expr, new: ast.expr) -> set[str]:
        return self.variables_and_literals(old) & self.variables_and_literals(new)

    @staticmethod
    def variables_and_literals(side: ast.expr) -> set[str]:
        """
        :return: The names that are not called, and the literals.
        """
        called = {
            id(node.func) for node in ast.walk(side) if isinstance(node, ast.Call)
        }
        return {
            part_text(node=node)
            for node in ast.walk(side)
            if isinstance(node, ast.Name | ast.Constant) and id(node) not in called
        }


class WidestChoice(HoleChoice):
    """
    Every expression may vary.
    """

    def open_parts(self, *, old: ast.expr, new: ast.expr) -> set[str]:
        return self.expressions(old) & self.expressions(new)

    @staticmethod
    def expressions(side: ast.expr) -> set[str]:
        """
        :return: Every expression in one side, a called function's name as such.
        """
        return {
            part_text(node=node)
            for node in ast.walk(side)
            if isinstance(node, ast.expr)
        } | {
            called_name(function=node.func)
            for node in ast.walk(side)
            if isinstance(node, ast.Call)
        }


class LooseChoice(StrictChoice):
    """
    What stands before a dot and the names of called functions may vary too.
    """

    def open_parts(self, *, old: ast.expr, new: ast.expr) -> set[str]:
        """
        Adds receivers and called names to :meth:`StrictChoice.open_parts`.
        """
        loose = {
            part
            for side in (old, new)
            for node in ast.walk(side)
            for part in (
                [part_text(node=node.value)]
                if isinstance(node, ast.Attribute)
                else [called_name(function=node.func)]
                if isinstance(node, ast.Call)
                else []
            )
        }
        return super().open_parts(old=old, new=new) | (
            loose & WidestChoice().open_parts(old=old, new=new)
        )


# %% writing the holes


@dataclass(kw_only=True)
class HoleFiller(ast.NodeTransformer):
    """
    Puts numbered holes in expressions, the same hole for the same part.
    """

    open_parts: set[str]
    """
    The parts to put a hole for.
    """

    numbers: dict[str, int] = field(default_factory=dict)
    """
    The number of each hole so far, by its part.
    """

    def hole(self, *, part: str) -> str:
        """
        :return: The name written for a part.
        """
        return f"_{self.numbers.setdefault(part, len(self.numbers))}"

    def visit(self, node: ast.AST) -> ast.AST:
        """
        :return: The node with its holes, the outermost first.
        """
        part = part_text(node=node)
        if isinstance(node, ast.expr) and part in self.open_parts:
            return ast.Name(id=self.hole(part=part), ctx=ast.Load())
        return super().visit(node)

    def visit_Call(self, node: ast.Call) -> ast.Call:
        """
        :return: The call, its function's name a hole when it may vary.
        """
        function = node.func
        name = called_name(function=function)
        if isinstance(function, ast.Name):
            if name in self.open_parts:
                function.id = self.hole(part=name)
            node.args = [self.visit(argument) for argument in node.args]
            node.keywords = [self.visit(keyword) for keyword in node.keywords]
            return node
        node = self.generic_visit(node)
        if name in self.open_parts and isinstance(node.func, ast.Attribute):
            node.func.attr = self.hole(part=name)
        return node

    def visit_JoinedStr(self, node: ast.JoinedStr) -> ast.JoinedStr:
        """
        :return: The f-string, whose text pieces stay texts when they are holes.
        """
        node.values = [
            ast.Constant(value=f"<{self.hole(part=part_text(node=value))}>")
            if isinstance(value, ast.Constant)
            and part_text(node=value) in self.open_parts
            else self.generic_visit(value)
            for value in node.values
        ]
        return node

    def visit_arg(self, node: ast.arg) -> ast.arg:
        """
        :return: The parameter of a ``lambda``, a hole when the variable it names is.
        """
        part = part_text(node=ast.Name(id=node.arg, ctx=ast.Load()))
        if part in self.open_parts:
            node.arg = self.hole(part=part)
        return node
