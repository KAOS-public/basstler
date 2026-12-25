"""
Finds names that spell a word by a few of its letters.
"""

from __future__ import annotations

import inspect
import json
import string
import typing
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Annotated, override

import libcst
from libcst.metadata import (
    Assignment,
    ClassScope,
    FunctionScope,
    GlobalScope,
    ImportAssignment,
    Scope,
    ScopeProvider,
)
from pydantic import ConfigDict, Field, StringConstraints

from basstler.class_name import ClassNameWords
from basstler.class_property import classproperty
from basstler.code_modification.positions import PositionedModule
from basstler.code_rules.checker import CodeRuleViolation
from basstler.code_rules.docstring_presence import ImportedModule
from basstler.code_rules.locations import (
    CodeRulesPackageLocation,
    CodeRulesProjectLocation,
)
from basstler.code_rules.syntax_tree_checker import SyntaxTreeChecker
from basstler.json_model import ValidatedJSONModel
from basstler.playbook.playbook import PlaybookFile
from basstler.text_file import TextFile

# %% the list

LowerCaseWord = Annotated[str, StringConstraints(to_lower=True)]
"""
A word of a list, read in lower case however the file writes it.
"""


class AbbreviationList(ValidatedJSONModel, config=ConfigDict(extra="forbid")):
    """
    Abbreviations no name may use, as basstler or a project lists them.
    """

    abbreviations: dict[LowerCaseWord, LowerCaseWord] = Field(default_factory=dict)
    """
    The word each abbreviation stands for.
    """

    allowed: tuple[LowerCaseWord, ...] = ()
    """
    Abbreviations listed elsewhere that names may use after all.
    """

    @classmethod
    def from_file(cls, *, path: Path) -> AbbreviationList:
        """
        :param path: A JSON file holding a list.
        :return: The list.
        """
        return cls.from_json(data=json.loads(TextFile(path=path).read()))

    def changed_by(self, *, project_list: AbbreviationList) -> AbbreviationList:
        """
        :param project_list: A project's additions and allowances.
        :return: This list with them applied.
        """
        return AbbreviationList(
            abbreviations={
                abbreviation: word
                for abbreviation, word in {
                    **self.abbreviations,
                    **project_list.abbreviations,
                }.items()
                if abbreviation not in project_list.allowed
            }
        )

    def used_in(self, *, identifier: str) -> Mapping[str, str]:
        """
        :param identifier: A name in snake, camel or upper case.
        :return: The word each listed abbreviation in the name stands for, in the
            name's order; digits ending a part of the name are not part of it.

        >>> words = AbbreviationList(abbreviations={"msg": "message"})
        >>> words.used_in(identifier="LastMSG_msg2")
        {'msg': 'message'}
        >>> words.used_in(identifier="msgpack")
        {}
        """
        parts = (
            word.rstrip(string.digits).lower()
            for part in identifier.split("_")
            if part
            for word in ClassNameWords.split(name=part[0].upper() + part[1:])
        )
        return {
            part: self.abbreviations[part]
            for part in parts
            if part in self.abbreviations
        }


# %% the files left alone


class WordForTests(StrEnum):
    """
    The words in the name of a file or directory that say it is for tests.
    """

    TEST = "test"
    """
    One test.
    """

    TESTS = "tests"
    """
    Several tests.
    """

    TESTING = "testing"
    """
    Code that helps tests.
    """

    CONFTEST = "conftest"
    """
    The file pytest is configured in.
    """

    @classmethod
    def appears_in(cls, *, path: Path) -> bool:
        """
        :param path: A file's path within its repository.
        :return: Whether a directory's name holds one of the words, the file's name
            starts with one, or it ends as pytest names a test file.
        """
        stem_words = path.stem.lower().split("_")
        words = {stem_words[0]}
        if stem_words[-1] in (cls.TEST, cls.CONFTEST):
            words.add(stem_words[-1])
        for directory_name in path.parts[:-1]:
            words.update(directory_name.lower().replace("-", "_").split("_"))
        return not words.isdisjoint(cls)


# %% the names a module chooses


@dataclass(frozen=True, kw_only=True)
class ChosenName:
    """
    A name one of a module's scopes binds.
    """

    assignment: Assignment | ImportAssignment
    """
    Where the scope first binds the name.
    """

    imported: ImportedModule
    """
    The module as Python imports it, which knows the base classes.
    """

    @property
    def syntax(self) -> libcst.CSTNode:
        """
        The syntax of the name itself.
        """
        if isinstance(self.assignment, ImportAssignment):
            return self.assignment.as_name
        node = self.assignment.node
        if isinstance(node, libcst.FunctionDef | libcst.ClassDef | libcst.Param):
            return node.name
        return node

    @property
    def is_dictated_elsewhere(self) -> bool:
        """
        Whether this module did not choose the name: it is imported without an alias,
        declared by a base class or a payload, fixed by a protocol of Python, or the
        name of ``*args`` or ``**kwargs``.
        """
        binding = self.assignment.node
        if isinstance(self.assignment, ImportAssignment):
            return not any(
                alias.asname is not None and alias.asname.name is self.syntax
                for alias in binding.names
            )
        if isinstance(binding, libcst.Param):
            return bool(binding.star) or self.is_parameter_of_a_contract
        scope = self.assignment.scope
        return isinstance(scope, ClassScope) and (
            self.is_declared_by_a_base(
                class_scope=scope, member_name=self.assignment.name
            )
            or self.is_payload_key(class_scope=scope)
        )

    @property
    def is_parameter_of_a_contract(self) -> bool:
        """
        Whether it is a parameter of a method Python calls by protocol, or one a base
        class's method of the same name already has.
        """
        scope = self.assignment.scope
        if not (
            isinstance(scope, FunctionScope)
            and isinstance(scope.node, libcst.FunctionDef)
            and isinstance(scope.parent, ClassScope)
        ):
            return False
        method_name = scope.node.name.value
        if method_name.startswith("__") and method_name != "__init__":
            return True
        if not scope.parent.node.bases:
            return False
        definition = self.definition_of(class_scope=scope.parent)
        if definition is None:
            return True
        methods = (
            inspect.unwrap(vars(base).get(method_name))
            for base in definition.__mro__[1:]
            if base is not object
        )
        return any(
            inspect.isfunction(method)
            and self.assignment.name in inspect.signature(method).parameters
            for method in methods
        )

    def is_declared_by_a_base(
        self, *, class_scope: ClassScope, member_name: str
    ) -> bool:
        """
        :param class_scope: The body of a class.
        :param member_name: The name of a member of the class.
        :return: Whether a base class declares it; also true where the class has bases
            and cannot be looked up.
        """
        if not class_scope.node.bases:
            return False
        definition = self.definition_of(class_scope=class_scope)
        return definition is None or any(
            member_name in vars(base) or member_name in inspect.get_annotations(base)
            for base in definition.__mro__[1:]
            if base is not object
        )

    def is_payload_key(self, *, class_scope: ClassScope) -> bool:
        """
        :param class_scope: The class body choosing the name.
        :return: Whether the name is a key of a typed dictionary, or a field of a
            pydantic model spelled as the key it reads, having no alias.
        """
        definition = self.definition_of(class_scope=class_scope)
        if definition is None:
            return False
        if typing.is_typeddict(definition):
            return True
        field_info = (
            vars(definition).get("__pydantic_fields__", {}).get(self.assignment.name)
        )
        return field_info is not None and field_info.validation_alias is None

    def definition_of(self, *, class_scope: ClassScope) -> type | None:
        """
        :param class_scope: The body of a class.
        :return: The class as Python imports it; none where it cannot be looked up.
        """
        names: list[str] = []
        scope: Scope = class_scope
        while isinstance(scope, ClassScope):
            names.insert(0, scope.name)
            scope = scope.parent
        return self.imported.class_named(
            scope=tuple(names) if isinstance(scope, GlobalScope) else None
        )


# %% the check


@dataclass(frozen=True, kw_only=True)
class AbbreviatedNameChecker(SyntaxTreeChecker):
    """
    Finds the functions, classes, fields, parameters and variables outside the tests
    whose names hold a listed abbreviation, once in the scope that chooses the name.
    """

    @classproperty
    def shipped_list(cls) -> AbbreviationList:
        """
        The abbreviations every project starts from.
        """
        return AbbreviationList.from_file(path=CodeRulesPackageLocation.ABBREVIATIONS)

    def list_for(self, *, repository_root: Path | None) -> AbbreviationList:
        """
        :param repository_root: The root of the checked file's repository, if any.
        :return: The shipped list, changed by the project's own where it has one.
        """
        if repository_root is None:
            return self.shipped_list
        project_file = repository_root / CodeRulesProjectLocation.ABBREVIATIONS
        if not project_file.is_file():
            return self.shipped_list
        return self.shipped_list.changed_by(
            project_list=AbbreviationList.from_file(path=project_file)
        )

    @override
    def violations_of_module(
        self, *, path: Path, module: PositionedModule
    ) -> Iterator[CodeRuleViolation]:
        root = PlaybookFile.repository_root_above(directory=path.parent)
        if WordForTests.appears_in(
            path=Path(path.name)
            if root is None
            else (path.parent.resolve() / path.name).relative_to(root)
        ):
            return
        abbreviation_list = self.list_for(repository_root=root)
        for chosen in self.names_in(module=module, path=path):
            used = abbreviation_list.used_in(identifier=chosen.assignment.name)
            if not used or chosen.is_dictated_elsewhere:
                continue
            line = module.positions[chosen.syntax].start.line
            words = ", ".join(
                f"`{word}` as `{abbreviation}`" for abbreviation, word in used.items()
            )
            yield CodeRuleViolation(
                path=path,
                first_line=line,
                last_line=line,
                description=f"`{chosen.assignment.name}` abbreviates {words}; "
                "spell it out",
            )

    def names_in(self, *, module: PositionedModule, path: Path) -> list[ChosenName]:
        """
        :param module: The module of *path*.
        :param path: The file.
        :return: Each name each of its scopes binds, where it first does so, in the
            order of the source.
        """
        imported = ImportedModule(path=path)
        scopes = set(module.metadata.resolve(ScopeProvider).values()) - {None}
        names = sorted(
            (
                ChosenName(assignment=assignment, imported=imported)
                for scope in scopes
                for assignment in scope.assignments
                if isinstance(assignment, Assignment | ImportAssignment)
            ),
            key=lambda chosen: (
                module.positions[chosen.syntax].start.line,
                module.positions[chosen.syntax].start.column,
            ),
        )
        first_in_scope: dict[tuple[Scope, str], ChosenName] = {}
        for chosen in names:
            first_in_scope.setdefault(
                (chosen.assignment.scope, chosen.assignment.name), chosen
            )
        return list(first_in_scope.values())
