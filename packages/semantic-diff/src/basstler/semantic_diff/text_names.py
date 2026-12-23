"""
Names a program reaches without writing them as names: through ``getattr``, a patched
attribute, a dotted path in a string, or a table of everything a file defines.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import PurePosixPath

from basstler.code_catalogue.module_paths import PythonFileName
from basstler.code_catalogue.python_source import ParsedSource
from basstler.code_catalogue.scopes import ImportedBinding
from basstler.locations import FileSuffix
from basstler.semantic_diff.project_version import (
    ProjectVersion,
    Referent,
    ReferentKind,
)
from basstler.text_file import UTF_8

# %% calls taking a name as text


class NameTakingCall(StrEnum):
    """
    The functions that take the name of an attribute, or a dotted path, as text.
    """

    GET = "getattr"
    """
    Reads an attribute.
    """

    SET = "setattr"
    """
    Assigns an attribute, as pytest's ``monkeypatch.setattr`` does for a while.
    """

    HAS = "hasattr"
    """
    Asks for an attribute.
    """

    DELETE = "delattr"
    """
    Deletes an attribute.
    """

    ATTRIBUTE_GETTER = "attrgetter"
    """
    Builds a function reading an attribute.
    """

    METHOD_CALLER = "methodcaller"
    """
    Builds a function calling a method.
    """

    PATCH = "patch"
    """
    Replaces what a dotted path leads to for a while.
    """

    PATCH_OBJECT = "object"
    """
    Replaces an attribute for a while, as ``patch.object``.
    """

    PATCH_SEVERAL = "multiple"
    """
    Replaces several attributes for a while, as ``patch.multiple``.
    """


class WholeFileReach(StrEnum):
    """
    The names through which code reaches everything a file defines.
    """

    GLOBALS = "globals"
    """
    The table of the file's names.
    """

    LOCALS = "locals"
    """
    The table of the names where it is called.
    """

    VARIABLES = "vars"
    """
    The table of an object's names.
    """

    EXECUTE = "exec"
    """
    Runs text as code.
    """

    EVALUATE = "eval"
    """
    Evaluates text as an expression.
    """

    MODULE_GETTER = "__getattr__"
    """
    A function of a file that answers for the names it lacks.
    """

    OWN_ENTRY = "modules"
    """
    The table of imported files, as ``sys.modules``.
    """


TABLE_ATTRIBUTE = "__dict__"
"""
The attribute holding everything a file or class defines.
"""

# %% tables of what a class holds


@dataclass(frozen=True)
class TableReading:
    """
    A place reading everything an object holds.
    """

    subject: ast.expr
    """
    The object.
    """

    use: ast.AST | None
    """
    What the table is used in.
    """

    @classmethod
    def any_in(cls, tree: ast.AST) -> bool:
        """
        :param tree: A file.
        :return: Whether the file goes through the table of what may be a class.
        """
        holders = {
            id(child): node
            for node in ast.walk(tree)
            for child in ast.iter_child_nodes(node)
        }
        instances = {
            argument.arg
            for node in ast.walk(tree)
            if isinstance(node, ast.arguments)
            for argument in (*node.posonlyargs, *node.args, *node.kwonlyargs)
            if argument.arg == "self"
        }
        return any(
            not (isinstance(subject, ast.Name) and subject.id in instances)
            and not cls(subject, holders.get(id(node))).asks_for_one_name
            for node in ast.walk(tree)
            if (subject := cls.subject_of(node)) is not None
        )

    @staticmethod
    def subject_of(node: ast.AST) -> ast.expr | None:
        """
        :param node: A part of the source.
        :return: The object whose table it gives, ``None`` when it gives none.
        """
        match node:
            case ast.Call(func=ast.Name(id=WholeFileReach.VARIABLES), args=[subject]):
                return subject
            case ast.Attribute(attr=attribute, value=subject) if (
                attribute == TABLE_ATTRIBUTE
            ):
                return subject
        return None

    @property
    def asks_for_one_name(self) -> bool:
        """
        Whether only the entry of one name is read.
        """
        return (
            isinstance(self.use, (ast.Subscript, ast.Compare))
            or isinstance(self.use, ast.Attribute)
            and self.use.attr == "get"
        )


# %% what a commit reaches through text


@dataclass(frozen=True)
class WordsInText:
    """
    The words of the text a commit holds outside its documentation.
    """

    texts: tuple[str, ...]
    """
    The texts.
    """

    def hold(self, wanted: str) -> bool:
        """
        :param wanted: A name or dotted path.
        :return: Whether a text holds it, not only as part of a longer name.
        """
        return any(
            self.holds_word(text, wanted) for text in self.texts if wanted in text
        )

    @staticmethod
    def holds_word(text: str, wanted: str) -> bool:
        """
        :param text: A text.
        :param wanted: A name or dotted path.
        :return: Whether the text holds it with no letter, digit or underscore next to
            it.
        """
        start = text.find(wanted)
        while start >= 0:
            before = text[start - 1 : start] if start else ""
            end = start + len(wanted)
            after = text[end : end + 1]
            if not (WordsInText.continues(before) or WordsInText.continues(after)):
                return True
            start = text.find(wanted, start + 1)
        return False

    @staticmethod
    def continues(character: str) -> bool:
        """
        :param character: A character beside a word, empty at the end of the text.
        :return: Whether the word goes on with it.
        """
        return character.isalnum() or character == "_"


@dataclass(frozen=True, eq=False)
class TextReach:
    """
    What one commit reaches through text.
    """

    version: ProjectVersion
    """
    The commit.
    """

    @cached_property
    def name_taking_calls(self) -> tuple[ast.Call, ...]:
        """
        Every call of a function of :class:`NameTakingCall`.
        """
        names = set(NameTakingCall)
        return tuple(
            node
            for module in self.version.modules.values()
            for node in ast.walk(module.source.tree)
            if isinstance(node, ast.Call)
            and ParsedSource.referenced_name(node.func) in names
        )

    @cached_property
    def reached_names(self) -> frozenset[str]:
        """
        Every name such a call is given as text, each part of a dotted path apart, and
        every attribute assigned on a file of the project or a library. When a call
        computes its name, every string of the project that is a name counts.
        """
        found: set[str] = set()
        for call in self.name_taking_calls:
            found |= self.names_passed(call)
        for file, module in self.version.modules.items():
            for node in ast.walk(module.source.tree):
                if isinstance(node, ast.Attribute) and not isinstance(
                    node.ctx, ast.Load
                ):
                    found |= self.names_assigned(file, node)
        if any(self.computed_names(call) for call in self.name_taking_calls):
            found |= {text for text in self.words.texts if text.isidentifier()}
        return frozenset(found)

    @cached_property
    def reached_fragments(self) -> frozenset[str]:
        """
        The texts such a call builds a name from.
        """
        return frozenset(
            constant.value
            for call in self.name_taking_calls
            for argument in self.computed_names(call)
            for constant in ast.walk(argument)
            if isinstance(constant, ast.Constant)
            and isinstance(constant.value, str)
            and constant.value.strip("_").isidentifier()
        )

    @staticmethod
    def computed_names(call: ast.Call) -> tuple[ast.expr, ...]:
        """
        :param call: A call of a function of :class:`NameTakingCall`.
        :return: The arguments that may be a name the source does not spell.
        """
        called = ParsedSource.referenced_name(call.func)
        first = (
            0
            if called
            in (
                NameTakingCall.ATTRIBUTE_GETTER,
                NameTakingCall.METHOD_CALLER,
                NameTakingCall.PATCH,
            )
            or len(call.args) == 1
            else 1
        )
        return tuple(
            argument
            for argument in call.args[first : first + 1]
            if not isinstance(argument, ast.Constant)
            and not TextReach.is_name_of_attribute(argument)
        )

    @staticmethod
    def is_name_of_attribute(argument: ast.expr) -> bool:
        """
        :param argument: What a call is given.
        :return: Whether it is the name of an attribute the source spells, as
            ``module.function.__name__``.
        """
        return (
            isinstance(argument, ast.Attribute)
            and argument.attr == "__name__"
            and isinstance(argument.value, ast.Attribute)
        )

    @staticmethod
    def names_passed(call: ast.Call) -> set[str]:
        """
        :param call: A call of a function of :class:`NameTakingCall`.
        :return: The names it is given as text.
        """
        texts = [
            argument.value
            for argument in ast.walk(call)
            if isinstance(argument, ast.Constant) and isinstance(argument.value, str)
        ]
        names = {part for text in texts for part in text.split(".")}
        names |= {
            argument.value.attr
            for argument in call.args
            if TextReach.is_name_of_attribute(argument)
        }
        return names | {
            keyword.arg for keyword in call.keywords if keyword.arg is not None
        }

    def names_assigned(self, file: PurePosixPath, node: ast.Attribute) -> set[str]:
        """
        :param file: A file.
        :param node: An attribute it assigns or deletes.
        :return: The attribute's name when it is one of a file or a library.
        """
        path = ParsedSource.dotted_path(node.value)
        if path is None:
            return set()
        kind = self.version.referent(file, path).kind
        if kind in (
            ReferentKind.MODULE,
            ReferentKind.LIBRARY,
            ReferentKind.UNFOLLOWED,
        ):
            return {node.attr}
        return set()

    @cached_property
    def words(self) -> WordsInText:
        """
        The strings of the commit's Python files other than documentation, and the text
        of its other files other than Markdown.
        """
        texts: list[str] = []
        for module in self.version.modules.values():
            documentation = {
                id(node.value)
                for node in ast.walk(module.source.tree)
                if isinstance(node, ast.Expr)
            }
            texts += [
                node.value
                for node in ast.walk(module.source.tree)
                if isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and id(node) not in documentation
            ]
        for path, file in self.version.reader.tree.committed_files.items():
            if path.suffix in (FileSuffix.PYTHON, FileSuffix.MARKDOWN):
                continue
            texts.append(file.content.decode(UTF_8, "ignore"))
        return WordsInText(tuple(dict.fromkeys(texts)))

    @cached_property
    def files_passed_around(self) -> frozenset[PurePosixPath]:
        """
        The project's files used as a value of their own, other than to patch an
        attribute the call spells.
        """
        found: set[PurePosixPath] = set()
        for file, module in self.version.modules.items():
            read_from = {
                id(node.value)
                for node in ast.walk(module.source.tree)
                if isinstance(node, ast.Attribute)
            }
            patched = {
                id(call.args[0])
                for call in ast.walk(module.source.tree)
                if isinstance(call, ast.Call)
                and call.args
                and ParsedSource.referenced_name(call.func) in set(NameTakingCall)
                and not self.computed_names(call)
            }
            for node in ast.walk(module.source.tree):
                if (
                    not isinstance(node, (ast.Name, ast.Attribute))
                    or id(node) in read_from
                    or id(node) in patched
                    or (path := ParsedSource.dotted_path(node)) is None
                    or not self.imports_name(file, path[0])
                ):
                    continue
                if path[-1] == TABLE_ATTRIBUTE:
                    path = path[:-1]
                referent = self.version.referent(file, path)
                if referent.kind is ReferentKind.MODULE:
                    found.add(referent.file)
                elif referent.kind is ReferentKind.UNFOLLOWED:
                    parts = tuple(referent.path.split("."))
                    found |= set(self.version.files_by_ending.get(parts, ()))
        return frozenset(found)

    @cached_property
    def lists_classes(self) -> bool:
        """
        Whether some code goes through a table of names that may be a class's.
        """
        return any(
            TableReading.any_in(module.source.tree)
            for module in self.version.modules.values()
        )

    def imports_name(self, file: PurePosixPath, name: str) -> bool:
        """
        :param file: A file.
        :param name: A name.
        :return: Whether its top level imports it.
        """
        return any(
            isinstance(binding, ImportedBinding)
            for binding in self.version.bindings(file, name)
        )

    def reaches_whole_file(self, file: PurePosixPath) -> bool:
        """
        :param file: A Python file of the commit.
        :return: Whether its own code reads its names from a table or runs text as code,
            or other code is handed the file itself or a package holding it.
        """
        packages = {
            directory / PythonFileName.PACKAGE_INITIALIZER for directory in file.parents
        }
        return not self.files_passed_around.isdisjoint({file, *packages}) or any(
            self.reads_own_table(file, node)
            for node in ast.walk(self.version.modules[file].source.tree)
        )

    def reads_own_table(self, file: PurePosixPath, node: ast.AST) -> bool:
        """
        :param file: A file.
        :param node: A part of it.
        :return: Whether it reads the file's names from a table, runs text as code or
            answers for names the file lacks.
        """
        match node:
            case ast.FunctionDef(name=WholeFileReach.MODULE_GETTER):
                return True
            case ast.Call(func=ast.Name(id=WholeFileReach.VARIABLES), args=[_, *_]):
                return False
            case ast.Call(func=ast.Name(id=name)):
                return name in set(WholeFileReach)
            case ast.Name() | ast.Attribute():
                path = ParsedSource.dotted_path(node)
                return path is not None and self.version.referent(file, path) == (
                    Referent(ReferentKind.LIBRARY, None, "sys.modules")
                )
        return False

    def names_place(self, file: PurePosixPath, name: str) -> bool:
        """
        :param file: A Python file of the commit.
        :param name: A name it defines.
        :return: Whether a text spells the path to it.
        """
        module = self.version.module_name(file)
        return any(
            self.words.hold(f"{module}{separator}{name}") for separator in (".", ":")
        )

    def any_reached(self, names: Iterable[str]) -> str | None:
        """
        :param names: Names.
        :return: The first of them the project reaches through text, ``None`` when it
            reaches none.
        """
        return next(
            (
                name
                for name in sorted(set(names))
                if name in self.reached_names
                or any(fragment in name for fragment in self.reached_fragments)
            ),
            None,
        )
