"""
Finds definitions nothing uses, functions written more than once, errors that name no
next step and references to what does not exist.
"""

from __future__ import annotations

import ast
import builtins
import re
import sys
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from typing import override

from basstler.class_property import classproperty
from basstler.regular_expression import (
    CharacterClass,
    CharacterSet,
    RegularExpression,
)
from basstler.work_finding.finding import Finding, WorkFinder
from basstler.work_finding.project_source import (
    Definition,
    NameUses,
    ProjectSource,
    TextSuffix,
)

# %% what nothing uses


class NeutralDecorator(StrEnum):
    """
    The decorators that do not hand a definition to something that calls it.
    """

    CACHE = "cache"
    CACHED_PROPERTY = "cached_property"
    CLASS_METHOD = "classmethod"
    CLASS_PROPERTY = "classproperty"
    DATACLASS = "dataclass"
    PROPERTY = "property"
    STATIC_METHOD = "staticmethod"


class NeutralBase(StrEnum):
    """
    The base classes from outside a project that call no method a project adds.
    """

    ABSTRACT = "ABC"
    ENUM = "Enum"
    INTEGER_ENUM = "IntEnum"
    TEXT_ENUM = "StrEnum"
    EXCEPTION = "DataclassException"
    PARSED_DATA = "ValidatedJSONModel"


@dataclass(frozen=True, kw_only=True)
class UnusedNames:
    """
    The names a project's shipped files define and do not use.
    """

    project: ProjectSource
    """
    The project searched.
    """

    shipped: Counter[str]
    """
    How often the shipped files use each name, documents left out.
    """

    documented: Counter[str]
    """
    How often the documents and the docstrings' examples name each name.
    """

    tested: Counter[str]
    """
    How often the tests use each name.
    """

    @classmethod
    def from_project(cls, *, project: ProjectSource) -> UnusedNames:
        """
        :param project: The project to search.
        :return: How often its shipped files, its documents and its tests use each name.
        """
        shipped: Counter[str] = Counter()
        documented: Counter[str] = Counter()
        tested: Counter[str] = Counter()
        for path, text in project.texts.items():
            uses = shipped if path in project.shipped_texts else tested
            if path in project.modules:
                uses.update(NameUses.in_module(module=project.modules[path]))
                documented.update(NameUses.in_examples(text=text))
            elif path.suffix == TextSuffix.MARKDOWN:
                documented.update(NameUses.words_in(text=text))
            elif path.suffix != TextSuffix.PYTHON:
                uses.update(NameUses.words_in(text=text))
        return cls(
            project=project, shipped=shipped, documented=documented, tested=tested
        )

    def definitions(self) -> Iterator[Definition]:
        """
        :return: Every definition whose name no shipped file uses and that nothing can
            use without naming it.
        """
        for definition in self.project.definitions:
            if (
                self.project.is_used_module(path=definition.path)
                and not definition.is_special
                and not self.shipped[definition.defined_name]
                and set(definition.decorators) <= set(NeutralDecorator)
                and not self.may_be_used_unnamed(definition=definition)
            ):
                yield definition

    def may_be_used_unnamed(self, *, definition: Definition) -> bool:
        """
        :param definition: A definition whose name no shipped file uses.
        :return: Whether a base class or a search for subclasses can still use it.
        """
        bases = (
            definition.node.bases
            if isinstance(definition.node, ast.ClassDef)
            else [base for owner in definition.owners[-1:] for base in owner.bases]
        )
        names = {ast.unparse(base).partition("[")[0] for base in bases}
        if isinstance(definition.node, ast.ClassDef):
            return bool(names & self.project.classes.keys() - set(NeutralBase))
        return not names <= {*NeutralBase, *self.project.classes}


class UnreadSettingFinder(WorkFinder):
    """
    Finds the settings and payload fields a project parses and never reads.
    """

    @override
    def findings(self, *, project: ProjectSource) -> Iterator[Finding]:
        unused = UnusedNames.from_project(project=project)
        for definition in unused.definitions():
            if not isinstance(definition.node, ast.AnnAssign) or not definition.owners:
                continue
            owner = definition.owners[-1]
            if unused.shipped[owner.name] == 0 or self.is_built_here(
                class_name=owner.name, project=project
            ):
                continue
            yield Finding(
                finder_name=self.finder_name,
                path=definition.path,
                subject=definition.qualified_name,
                line=definition.node.lineno,
                task=(
                    f"Use the parsed field `{definition.qualified_name}`, or stop "
                    "accepting it"
                ),
                evidence=(
                    f"no code outside tests names `{definition.defined_name}`, so its "
                    "value has no effect"
                ),
            )

    @staticmethod
    def is_built_here(*, class_name: str, project: ProjectSource) -> bool:
        """
        :param class_name: A class with fields.
        :param project: The project defining it.
        :return: Whether the project's code calls the class, so its fields are written
            for someone else to read.
        """
        return any(
            isinstance(node, ast.Call)
            and ast.unparse(node.func).rpartition(".")[2] == class_name
            for module in project.shipped_modules.values()
            for node in ast.walk(module)
        )


class UnusedDefinitionFinder(WorkFinder):
    """
    Finds the classes and functions no code but tests uses.
    """

    @override
    def findings(self, *, project: ProjectSource) -> Iterator[Finding]:
        unused = UnusedNames.from_project(project=project)
        for definition in unused.definitions():
            if (
                isinstance(definition.node, ast.AnnAssign)
                or unused.documented[definition.defined_name]
            ):
                continue
            uses_in_tests = unused.tested[definition.defined_name]
            yield Finding(
                finder_name=self.finder_name,
                path=definition.path,
                subject=definition.qualified_name,
                line=definition.node.lineno,
                task=f"Remove `{definition.qualified_name}`, which only tests use"
                if uses_in_tests
                else f"Remove `{definition.qualified_name}`, which nothing uses",
                evidence=(
                    f"no code outside tests names `{definition.defined_name}`; tests "
                    f"name it {uses_in_tests} times"
                ),
            )


# %% functions written more than once


class LocalNameNumbering(ast.NodeTransformer):
    """
    Replaces each name a function binds itself by its position, so functions that differ
    only in those names become equal.
    """

    def __init__(self, *, function: ast.FunctionDef) -> None:
        """
        :param function: The function whose own names are replaced.
        """
        bound = [
            *(node.arg for node in ast.walk(function) if isinstance(node, ast.arg)),
            *(
                node.id
                for node in ast.walk(function)
                if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
            ),
        ]
        self.positions = {name: str(place) for place, name in enumerate(bound)}
        """
        The position each name is replaced by.
        """

    @override
    def visit_Name(self, node: ast.Name) -> ast.Name:
        """
        :return: The name, replaced by its position when the function binds it.
        """
        return ast.Name(id=self.positions.get(node.id, node.id), ctx=node.ctx)


@dataclass(frozen=True, kw_only=True)
class RepeatedFunctionFinder(WorkFinder):
    """
    Finds the functions whose bodies are the same but for the names they bind.
    """

    minimum_node_count: int = 30
    """
    The fewest syntax tree nodes a body holds to count as repeated.
    """

    @override
    def findings(self, *, project: ProjectSource) -> Iterator[Finding]:
        same_body: dict[str, list[Definition]] = {}
        for definition in project.definitions:
            if isinstance(definition.node, ast.FunctionDef):
                body = self.comparable_body(definition=definition)
                same_body.setdefault(body, []).append(definition)
        for first, *others in same_body.values():
            node_count = sum(1 for part in first.statements for _ in ast.walk(part))
            if not others or node_count < self.minimum_node_count:
                continue
            places = ", ".join(
                f"{other.path}:{other.node.lineno} `{other.qualified_name}`"
                for other in others
            )
            yield Finding(
                finder_name=self.finder_name,
                path=first.path,
                subject=first.qualified_name,
                line=first.node.lineno,
                task=(
                    f"Write the body of `{first.qualified_name}` once instead of "
                    f"{len(others) + 1} times"
                ),
                evidence=f"the same statements are the body of {places}",
            )

    @staticmethod
    def comparable_body(*, definition: Definition) -> str:
        """
        :param definition: A function.
        :return: Its body as text that is equal for functions differing only in the names
            they bind.
        """
        numbering = LocalNameNumbering(function=definition.node)
        copied = ast.parse(
            "\n".join(ast.unparse(part) for part in definition.statements)
        )
        return ast.dump(numbering.visit(copied))


# %% errors


class ErrorWithoutNextStepFinder(WorkFinder):
    """
    Finds the errors a project raises that tell their reader no next step.
    """

    @override
    def findings(self, *, project: ProjectSource) -> Iterator[Finding]:
        raised = {
            ast.unparse(node.exc.func).rpartition(".")[2]
            for module in project.shipped_modules.values()
            for node in ast.walk(module)
            if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call)
        }
        for definition in project.definitions:
            if definition.defined_name not in raised or definition.owners:
                continue
            if not self.says_nothing(node=definition.node, project=project):
                continue
            yield Finding(
                finder_name=self.finder_name,
                path=definition.path,
                subject=definition.qualified_name,
                line=definition.node.lineno,
                task=f"Tell the reader of `{definition.qualified_name}` what to do next",
                evidence=(
                    "it is raised, and its `suggest_correction` returns an empty text"
                ),
            )

    @classmethod
    def says_nothing(cls, *, node: ast.ClassDef, project: ProjectSource) -> bool:
        """
        :param node: An error's class.
        :param project: The project defining it.
        :return: Whether the ``suggest_correction`` it has or inherits returns only an
            empty text.
        """
        for statement in node.body:
            if isinstance(statement, ast.FunctionDef) and (
                statement.name == "suggest_correction"
            ):
                return ast.unparse(statement.body[-1]) == "return ''"
        return any(
            cls.says_nothing(node=base, project=project)
            for name in node.bases
            for base in project.classes.get(ast.unparse(name), [])
        )


# %% references


class ReferenceGroup(StrEnum):
    """
    The part of a reference read back from its match.
    """

    TARGET = "target"
    """
    The dotted name referred to.
    """


class BrokenReferenceFinder(WorkFinder):
    """
    Finds the Sphinx roles in docstrings and comments that name nothing.
    """

    @classproperty
    def role(cls) -> re.Pattern[str]:
        """
        A role naming code, capturing the name.

        >>> BrokenReferenceFinder.role.findall("see :meth:`~Plan.read` and `x`")
        ['Plan.read']
        """
        return RegularExpression.sequence(
            ":",
            RegularExpression.either("class", "func", "meth", "attr", "data", "exc"),
            ":`",
            CharacterSet.any_of("~!").optional(),
            CharacterSet.any_of(CharacterClass.WORD_CHARACTER, ".")
            .one_or_more()
            .captured_as(group=ReferenceGroup.TARGET),
            "`",
        ).compiled()

    @override
    def findings(self, *, project: ProjectSource) -> Iterator[Finding]:
        known = self.known_names(project=project) | self.imported_names(project=project)
        for path in project.shipped_modules:
            text = project.shipped_texts[path]
            for match in self.role.finditer(text):
                target = match[ReferenceGroup.TARGET]
                if self.names_something(target=target, known=known, project=project):
                    continue
                yield Finding(
                    finder_name=self.finder_name,
                    path=path,
                    subject=target,
                    line=text.count("\n", 0, match.start()) + 1,
                    task=f"Correct the reference to `{target}`",
                    evidence=f"nothing the project defines or imports is `{target}`",
                )

    @staticmethod
    def known_names(*, project: ProjectSource) -> set[str]:
        """
        :param project: The project to read.
        :return: Every name its shipped modules bind, wherever they bind it, and the
            built-in ones.
        """
        bound = set(dir(builtins)) | {
            part
            for path in project.shipped_modules
            for part in path.with_suffix("").parts
        }
        for module in project.shipped_modules.values():
            for node in ast.walk(module):
                match node:
                    case (
                        ast.ClassDef(name=name)
                        | ast.FunctionDef(name=name)
                        | ast.Name(id=name, ctx=ast.Store())
                        | ast.Attribute(attr=name, ctx=ast.Store())
                        | ast.arg(arg=name)
                    ):
                        bound.add(name)
        return bound

    @staticmethod
    def imported_names(*, project: ProjectSource) -> set[str]:
        """
        :param project: The project to read.
        :return: The names its modules import from outside it, and the standard library's
            modules.
        """
        return set(sys.stdlib_module_names).union(
            (alias.asname or alias.name).partition(".")[0]
            for module in project.modules.values()
            for node in ast.walk(module)
            if isinstance(node, ast.Import | ast.ImportFrom)
            for alias in node.names
            if alias.name not in project.classes
        )

    @classmethod
    def names_something(
        cls, *, target: str, known: set[str], project: ProjectSource
    ) -> bool:
        """
        :param target: The dotted name a role refers to.
        :param known: Every name bound where the role stands.
        :param project: The project the role stands in.
        :return: Whether the name can be followed to something; a member of a project's
            class has to be one it or its bases define.
        """
        *qualifiers, last = target.strip(".").split(".")
        if not qualifiers:
            return last in known
        owners = project.classes.get(qualifiers[-1], [])
        if not owners:
            return last in known or qualifiers[0] in known - project.classes.keys()
        return any(
            cls.defines_member(node=owner, name=last, project=project)
            for owner in owners
        )

    @classmethod
    def defines_member(
        cls, *, node: ast.ClassDef, name: str, project: ProjectSource
    ) -> bool:
        """
        :param node: A class of the project.
        :param name: The member referred to.
        :param project: The project defining the class.
        :return: Whether the class or a base of it binds the name, or a base from
            outside the project might.
        """
        bound = {
            name_node.id
            for name_node in ast.walk(node)
            if isinstance(name_node, ast.Name) and isinstance(name_node.ctx, ast.Store)
        } | {
            attribute.attr
            for attribute in ast.walk(node)
            if isinstance(attribute, ast.Attribute)
            and isinstance(attribute.ctx, ast.Store)
        }
        methods = {
            method.name
            for method in node.body
            if isinstance(method, ast.FunctionDef | ast.ClassDef)
        }
        if name in bound | methods:
            return True
        bases = [ast.unparse(base).partition("[")[0] for base in node.bases]
        return any(
            base not in project.classes
            and base not in set(NeutralBase)
            or any(
                cls.defines_member(node=node, name=name, project=project)
                for node in project.classes.get(base, [])
            )
            for base in bases
        )
