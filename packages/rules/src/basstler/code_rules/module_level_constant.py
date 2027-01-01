"""
Finds constants declared at module level.

Moved from krrood's development tools :cite:`krrood`.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import override

from basstler.code_rules.checker import CodeRuleChecker, CodeRuleViolation
from basstler.locations import ProjectLocation
from basstler.playbook.playbook import PlaybookFileVariable
from basstler.python_source_file import PythonSourceFile

# %% what has to be declared at module level


class TypeDeclaration(StrEnum):
    """
    The names from ``typing`` whose use shows that a module declares a type, which has
    to happen at module level, instead of a constant.
    """

    TYPE_VARIABLE = "TypeVar"
    """
    Makes a type variable.
    """

    TYPE_VARIABLE_TUPLE = "TypeVarTuple"
    """
    Makes a type variable standing for several types.
    """

    PARAMETER_SPECIFICATION = "ParamSpec"
    """
    Makes a type variable standing for a callable's parameters.
    """

    NEW_TYPE = "NewType"
    """
    Makes a type distinct from the one it is based on.
    """

    TYPE_ALIAS = "TypeAlias"
    """
    Annotates another name of a type.
    """

    @classmethod
    def declares_type(cls, *, statement: ast.Assign | ast.AnnAssign) -> bool:
        """
        :param statement: An assignment.
        :return: Whether what it assigns is a type.
        """
        if isinstance(statement, ast.AnnAssign) and cls.is_named_by(
            expression=statement.annotation
        ):
            return True
        return isinstance(statement.value, ast.Call) and cls.is_named_by(
            expression=statement.value.func
        )

    @classmethod
    def is_named_by(cls, *, expression: ast.expr) -> bool:
        """
        :param expression: An expression.
        :return: Whether it is one of the names, on its own or after its module's.
        """
        name = ast.unparse(expression).rpartition(".")[2]
        return name in {declaration.value for declaration in cls}


# %% the check


@dataclass(frozen=True, kw_only=True)
class ModuleLevelConstantChecker(CodeRuleChecker):
    """
    Finds every assignment at module level to a name in capitals, the way constants are
    named, except those declaring a type as :class:`TypeDeclaration` lists them and the
    one declaring a project's playbook.
    """

    @override
    def violations(self, *, path: Path) -> Iterator[CodeRuleViolation]:
        module = PythonSourceFile(path=path).syntax_tree()
        for statement in self.module_level_statements(module=module):
            if not isinstance(statement, ast.Assign | ast.AnnAssign):
                continue
            names = [
                name
                for name in self.constant_names(statement=statement)
                if not self.declares_playbook(path=path, name=name)
            ]
            if not names or TypeDeclaration.declares_type(statement=statement):
                continue
            listed = ", ".join(f"`{name}`" for name in names)
            yield CodeRuleViolation(
                path=path,
                first_line=statement.lineno,
                last_line=statement.end_lineno,
                description=f"{listed} declared at module level; make it an enum member, "
                "a class property, a field or a parameter",
            )

    @staticmethod
    def declares_playbook(*, path: Path, name: str) -> bool:
        """
        :param path: The file assigning *name* at module level.
        :param name: A name in capitals.
        :return: Whether basstler reads a project's playbook under that name there.
        """
        return (
            path.name == ProjectLocation.PLAYBOOK.name
            and name == PlaybookFileVariable.PLAYBOOK
        )

    @staticmethod
    def module_level_statements(*, module: ast.Module) -> Iterator[ast.stmt]:
        """
        :param module: A module's syntax tree.
        :return: The statements whose names the module binds, those in the branches of
            its conditions, loops and other blocks included, top to bottom.
        """
        pending: list[ast.AST] = [module]
        while pending:
            node = pending.pop()
            if isinstance(node, ast.stmt):
                yield node
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                continue
            pending.extend(
                child
                for child in reversed(list(ast.iter_child_nodes(node)))
                if not isinstance(child, ast.expr)
            )

    @staticmethod
    def constant_names(*, statement: ast.Assign | ast.AnnAssign) -> list[str]:
        """
        :param statement: An assignment.
        :return: The names in capitals it assigns to.
        """
        targets = (
            statement.targets
            if isinstance(statement, ast.Assign)
            else [statement.target]
        )
        return [
            node.id
            for target in targets
            for node in ast.walk(target)
            if isinstance(node, ast.Name)
            and isinstance(node.ctx, ast.Store)
            and node.id.isupper()
        ]
