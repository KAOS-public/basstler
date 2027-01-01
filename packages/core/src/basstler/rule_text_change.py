"""
Whether a change to a module of code rules changes nothing but the rules' texts, decided
on the syntax trees of its two versions.
"""

from __future__ import annotations

import ast
import subprocess
import sys
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path, PurePosixPath

from basstler.bash import LocatedProgram
from basstler.class_property import classproperty
from basstler.environment import GitCheckoutVariable
from basstler.git_reference import SymbolicReference
from basstler.git_subcommand import GitSubcommand
from basstler.locations import WorkspaceLocation

# %% one version of a module of rules


@dataclass(frozen=True, kw_only=True)
class RuleSection:
    """
    A class listing rules, as its module's source defines it.
    """

    definition: ast.ClassDef
    """
    The class's definition.
    """

    @classproperty
    def base_class_name(cls) -> str:
        """
        The name of the class every section subclasses, and nothing else.
        """
        return "Section"

    @classmethod
    def is_defined_by(cls, *, statement: ast.stmt) -> bool:
        """
        :return: Whether *statement* defines a section.
        """
        return isinstance(statement, ast.ClassDef) and [
            ast.unparse(base) for base in statement.bases
        ] == [cls.base_class_name]

    @cached_property
    def rules(self) -> Mapping[str, ast.expr]:
        """
        What each rule's name is assigned.
        """
        return {
            statement.targets[0].id: statement.value
            for statement in self.definition.body
            if self.defines_rule(statement=statement)
        }

    @staticmethod
    def defines_rule(*, statement: ast.stmt) -> bool:
        """
        :return: Whether *statement* assigns one name in capitals.
        """
        return (
            isinstance(statement, ast.Assign)
            and len(statement.targets) == 1
            and isinstance(statement.targets[0], ast.Name)
            and statement.targets[0].id.isupper()
        )

    @classmethod
    def is_text(cls, *, expression: ast.expr) -> bool:
        """
        :return: Whether *expression* holds only texts written out: one, or a tuple.
        """
        if isinstance(expression, ast.Tuple):
            return all(cls.is_text(expression=element) for element in expression.elts)
        return isinstance(expression, ast.Constant) and isinstance(
            expression.value, str
        )

    @cached_property
    def method_shapes(self) -> frozenset[str]:
        """
        Each method without its docstring and the class it returns.
        """
        return frozenset(
            self.method_shape(method=statement)
            for statement in self.definition.body
            if isinstance(statement, ast.FunctionDef)
        )

    @staticmethod
    def method_shape(*, method: ast.FunctionDef) -> str:
        """
        :return: The syntax tree of *method* without its docstring and, where it returns
            one, the name it returns.
        """
        shape = deepcopy(method)
        if ast.get_docstring(shape) is not None:
            del shape.body[0]
        for statement in shape.body:
            if isinstance(statement, ast.Return) and isinstance(
                statement.value, ast.Name
            ):
                statement.value.id = ""
        return ast.dump(shape)

    def adds_only_texts(self, *, known_method_shapes: frozenset[str]) -> bool:
        """
        :param known_method_shapes: The methods sections already had.
        :return: Whether the section, being new, holds only texts and those methods.
        """
        if self.definition.decorator_list or self.definition.keywords:
            return False
        return all(
            (
                self.defines_rule(statement=statement)
                and self.is_text(expression=statement.value)
            )
            or (
                isinstance(statement, ast.Expr)
                and self.is_text(expression=statement.value)
            )
            or (
                isinstance(statement, ast.FunctionDef)
                and self.method_shape(method=statement) in known_method_shapes
            )
            for statement in self.definition.body
        )

    def without_texts(self, *, known_rules: Mapping[str, ast.expr]) -> ast.ClassDef:
        """
        :param known_rules: The rules the section already had.
        :return: The section with its rules' texts emptied, and without the rules
            holding only text that *known_rules* lacks.
        """
        definition = deepcopy(self.definition)
        definition.body = [
            statement
            for statement in definition.body
            if not self.defines_rule(statement=statement)
            or statement.targets[0].id in known_rules
            or not self.is_text(expression=statement.value)
        ]
        for statement in definition.body:
            if self.defines_rule(statement=statement):
                self.empty_texts(rule=statement.value)
        return definition

    @staticmethod
    def empty_texts(*, rule: ast.expr) -> None:
        """
        Empty the statement and the details of *rule*, leaving its checker and the code
        within an f-string as they are.
        """
        parts = rule.elts[:2] if isinstance(rule, ast.Tuple) else [rule]
        texts = [
            text
            for part in parts
            for element in (part.elts if isinstance(part, ast.Tuple) else [part])
            for text in (
                element.values if isinstance(element, ast.JoinedStr) else [element]
            )
        ]
        for text in texts:
            if isinstance(text, ast.Constant) and isinstance(text.value, str):
                text.value = ""


@dataclass(frozen=True, kw_only=True)
class RuleModuleSource:
    """
    One version of a module of rules.
    """

    text: str
    """
    The module's source.
    """

    @cached_property
    def parses(self) -> bool:
        """
        Whether the source is valid Python.
        """
        return not subprocess.run(
            (sys.executable, "-m", ast.__name__),
            input=self.text,
            capture_output=True,
            encoding="utf-8",
        ).returncode

    @cached_property
    def syntax_tree(self) -> ast.Module:
        """
        The source's syntax tree.
        """
        return ast.parse(self.text)

    @cached_property
    def sections(self) -> Mapping[str, RuleSection]:
        """
        Each section the module defines, by its name.
        """
        return {
            statement.name: RuleSection(definition=statement)
            for statement in self.syntax_tree.body
            if RuleSection.is_defined_by(statement=statement)
        }

    def without_texts(self, *, base: RuleModuleSource) -> str:
        """
        :param base: The version this one is compared with.
        :return: The syntax tree with the rules' texts emptied, and without the rules
            and sections that only add text to *base*.
        """
        known_method_shapes = frozenset().union(
            *(section.method_shapes for section in base.sections.values())
        )
        statements = []
        for statement in self.syntax_tree.body:
            if not RuleSection.is_defined_by(statement=statement):
                statements.append(statement)
                continue
            section = RuleSection(definition=statement)
            known = base.sections.get(statement.name)
            if known is not None:
                statements.append(section.without_texts(known_rules=known.rules))
            elif not section.adds_only_texts(known_method_shapes=known_method_shapes):
                statements.append(statement)
        return ast.dump(ast.Module(body=statements, type_ignores=[]))

    def changes_only_texts_of(self, *, base: RuleModuleSource) -> bool:
        """
        :return: Whether this version only rewords the rules of *base* and adds rules
            without a checker; not where either version does not parse.
        """
        return (
            base.parses
            and self.parses
            and self.without_texts(base=base) == base.without_texts(base=base)
        )


# %% the change of a repository's modules of rules


@dataclass(frozen=True, kw_only=True)
class RuleTextChange:
    """
    What changed in a repository's modules of rules since a revision's merge base with
    ``HEAD``.
    """

    revision: str
    """
    The revision.
    """

    root: Path
    """
    The repository's root.
    """

    def changes_only_texts(self, *, path: PurePosixPath) -> bool:
        """
        :param path: A changed file, relative to :attr:`root`.
        :return: Whether it is a module of rules both versions of which git can read,
            and nothing but the rules' texts changed in it.
        """
        if not path.is_relative_to(WorkspaceLocation.CODE_RULES.as_posix()):
            return False
        merge_base = self.git_output(
            GitSubcommand.MERGE_BASE, self.revision, SymbolicReference.HEAD
        )
        if merge_base is None:
            return False
        base = self.git_output(GitSubcommand.SHOW, f"{merge_base.strip()}:{path}")
        head = self.git_output(GitSubcommand.SHOW, f"{SymbolicReference.HEAD}:{path}")
        if base is None or head is None:
            return False
        return RuleModuleSource(text=head).changes_only_texts_of(
            base=RuleModuleSource(text=base)
        )

    def git_output(self, *words: str) -> str | None:
        """
        :param words: The words git is called with.
        :return: What git printed; none when it failed.
        """
        ended = subprocess.run(
            (LocatedProgram.GIT, *words),
            cwd=self.root,
            env=GitCheckoutVariable.environment_in(working_directory=self.root),
            capture_output=True,
            encoding="utf-8",
        )
        return None if ended.returncode else ended.stdout
