"""
Names imported, no longer imported, or imported from another module.
"""

from __future__ import annotations

import ast
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property
from pathlib import PurePosixPath

from basstler.class_property import classproperty
from basstler.json_model import ValidatedJSONModel

from semantic_diff.action import (
    Action,
    ActionInPlaces,
    Effect,
    Family,
    Judgement,
    Recognition,
    Transition,
    files_text,
    grouped,
    quoted,
)
from semantic_diff.alignment import IMPORT_NODES, AlignedBlock
from semantic_diff.code_base import BlockPlace, CodeBase
from semantic_diff.source_file import CharacterEdit, CharacterSpan, code_of

MODULES_WITH_EFFECTS = frozenset({"antigravity", "this", "readline", "rlcompleter"})
"""
The modules of the standard library whose import does something.
"""

# %% imported names


def module_of(statement: ast.stmt) -> str | None:
    """
    :param statement: An import statement.
    :return: The module a ``from`` import takes names from, with its leading dots, empty
        for a plain import.
    """
    if isinstance(statement, ast.ImportFrom):
        return "." * statement.level + (statement.module or "")
    return ""


def alias_text(alias: ast.alias) -> str:
    """
    :param alias: One name of an import statement.
    :return: It as written, with its ``as`` name.
    """
    return f"{alias.name} as {alias.asname}" if alias.asname else alias.name


def import_text(module: str, names: tuple[str, ...]) -> str:
    """
    :param module: The module of a ``from`` import, empty for a plain one.
    :param names: The names as written.
    :return: The statement importing them.
    """
    listing = ", ".join(names)
    return f"from {module} import {listing}" if module else f"import {listing}"


@dataclass(frozen=True)
class ImportedNames:
    """
    The names the import statements of one block take from each module.
    """

    statements: list[ast.stmt]
    """
    The block's statements.
    """

    @cached_property
    def by_module(self) -> dict[str, dict[str, int]]:
        """
        For each module, the index of the statement importing each name as written.
        """
        found: dict[str, dict[str, int]] = {}
        for index, statement in enumerate(self.statements):
            if isinstance(statement, IMPORT_NODES):
                names = found.setdefault(module_of(statement), {})
                for alias in statement.names:
                    names.setdefault(alias_text(alias), index)
        return found


class ImportPlace(ValidatedJSONModel):
    """
    Where names are added to a block's imports.
    """

    block: BlockPlace
    """
    The statement the names join, or the place a new statement goes before.
    """

    positions: tuple[int, ...]
    """
    The index of each name in the statement they join, once those before it are added;
    empty for a new statement.
    """


# %% editing one block


@dataclass(frozen=True)
class ImportEditor:
    """
    Changes the import statements of some code.
    """

    code: CodeBase
    """
    The code.
    """

    def statement(self, place: BlockPlace) -> ast.Import | ast.ImportFrom | None:
        """
        :param place: The place before an import statement.
        :return: The statement, ``None`` when none is there.
        """
        block = self.code.block(place) if place.file in self.code.files else None
        if block is None or place.index >= len(block):
            return None
        statement = block[place.index]
        return statement if isinstance(statement, IMPORT_NODES) else None

    def removal(
        self, place: BlockPlace, names: tuple[str, ...]
    ) -> list[CharacterEdit] | None:
        """
        :param place: The place before an import statement.
        :param names: Names it imports, as written.
        :return: The edits taking them out, the whole statement when none is left.
        """
        statement = self.statement(place)
        if statement is None:
            return None
        written = [alias_text(one) for one in statement.names]
        if not set(names) <= set(written):
            return None
        source = self.code.files[place.file]
        if len(names) == len(written):
            return self.code.removal_edits(
                place.file, self.code.block(place), [statement]
            )
        kept = [index for index, name in enumerate(written) if name not in names]
        edits: list[CharacterEdit] = []
        for index, name in enumerate(written):
            if name not in names:
                continue
            if index > kept[-1]:
                start = source.span_of(statement.names[index - 1]).end
                end = source.span_of(statement.names[index]).end
            else:
                start = source.span_of(statement.names[index]).start
                end = source.span_of(statement.names[index + 1]).start
            edits.append(CharacterEdit(CharacterSpan(start, end), ""))
        return edits

    def addition(
        self, place: ImportPlace, module: str, names: tuple[str, ...]
    ) -> list[CharacterEdit] | None:
        """
        :param place: Where to add names.
        :param module: The module they come from.
        :param names: The names as written.
        :return: The edits adding them.
        """
        if place.block.file not in self.code.files:
            return None
        if not place.positions:
            indentation = self.code.indentation_in(place.block)
            if indentation is None:
                return None
            text = f"{' ' * indentation}{import_text(module, names)}\n"
            edit = self.code.insertion_edit(place.block, text)
            return None if edit is None else [edit]
        statement = self.statement(place.block)
        if statement is None or module_of(statement) != module:
            return None
        source = self.code.files[place.block.file]
        edits: list[CharacterEdit] = []
        for added, (position, name) in enumerate(
            zip(place.positions, names, strict=True)
        ):
            index = position - added
            if index < len(statement.names):
                start = source.span_of(statement.names[index]).start
                edits.append(CharacterEdit(CharacterSpan(start, start), f"{name}, "))
            else:
                end = source.span_of(statement.names[-1]).end
                edits.append(CharacterEdit(CharacterSpan(end, end), f", {name}"))
        return edits


# %% recognising


@dataclass(frozen=True)
class ImportChanges:
    """
    What one block imports in one version only.
    """

    block: AlignedBlock
    """
    The block in both versions.
    """

    @cached_property
    def before(self) -> ImportedNames:
        """
        What the state imports.
        """
        return ImportedNames(self.block.before)

    @cached_property
    def after(self) -> ImportedNames:
        """
        What the head imports.
        """
        return ImportedNames(self.block.after)

    def place_at(self, index: int) -> BlockPlace:
        """
        :param index: An index in the state's block.
        :return: The place before the statement there.
        """
        place = self.block.before_place
        return BlockPlace(place.file, place.address, place.steps, index)

    def removed(self) -> Iterator[tuple[str, tuple[str, ...], BlockPlace]]:
        """
        :return: The module, the names and the statement of what the head no longer
            imports, for each statement.
        """
        for module, names in self.before.by_module.items():
            kept = self.after.by_module.get(module, {})
            gone = ((index, name) for name, index in names.items() if name not in kept)
            for index, together in grouped(gone):
                yield module, together, self.place_at(index)

    def added(self) -> Iterator[tuple[str, tuple[str, ...], ImportPlace]]:
        """
        :return: The module, the names and the place of what only the head imports, for
            each statement.
        """
        for module, names in self.after.by_module.items():
            known = self.before.by_module.get(module, {})
            new = ((index, name) for name, index in names.items() if name not in known)
            for index, together in grouped(new):
                statement = self.block.after[index]
                written = [alias_text(one) for one in statement.names]
                partners = [known[name] for name in written if name in known]
                if partners:
                    joined = [
                        alias_text(one) for one in self.block.before[partners[0]].names
                    ]
                    yield (
                        module,
                        together,
                        ImportPlace(
                            self.place_at(partners[0]),
                            tuple(self.positions(joined, written, together)),
                        ),
                    )
                else:
                    place = self.block.insertion_place(index)
                    yield module, together, ImportPlace(place, ())

    @staticmethod
    def positions(
        joined: list[str], written: list[str], added: tuple[str, ...]
    ) -> Iterator[int]:
        """
        :param joined: The names of the state's statement.
        :param written: The names of the head's statement.
        :param added: The names to add, in the order of the head's statement.
        :return: The index each gets, right after the nearest name before it that is
            there.
        """
        names = list(joined)
        for name in added:
            before = [
                names.index(one)
                for one in written[: written.index(name)]
                if one in names
            ]
            index = max(before) + 1 if before else 0
            names.insert(index, name)
            yield index


# %% the kinds


class ImportAction(Action):
    """
    A change of what files import.
    """

    @classproperty
    def family(cls) -> Family:
        """
        Code goes elsewhere or is called otherwise.
        """
        return Family.REORGANISING

    @staticmethod
    def changes(recognition: Recognition) -> Iterator[ImportChanges]:
        """
        :param recognition: The state beside the head.
        :return: What each block of the code imports differently.
        """
        return (ImportChanges(block) for block in recognition.aligned.blocks)

    @staticmethod
    def edited(
        code: CodeBase,
        edits: list[tuple[PurePosixPath, list[CharacterEdit] | None]],
    ) -> CodeBase | None:
        """
        :param code: Some code.
        :param edits: Edits of its files, ``None`` for one that cannot be made.
        :return: The code with all of them made, ``None`` when one cannot be.
        """
        if any(one is None for _, one in edits):
            return None
        merged = {
            path: [edit for some in groups for edit in some]
            for path, groups in grouped(edits)
        }
        return code.edited(merged)

    @staticmethod
    def is_plain_library(module: str, names: tuple[str, ...]) -> bool:
        """
        :param module: The module of a ``from`` import, empty for a plain one.
        :param names: The names as written.
        :return: Whether importing them only loads modules of the standard library that do
            nothing else.
        """
        modules = [module] if module else [name.split(" as ")[0] for name in names]
        roots = {one.split(".")[0] for one in modules}
        return roots <= sys.stdlib_module_names - MODULES_WITH_EFFECTS and (
            "__future__" not in roots
        )

    @staticmethod
    def bound_names(names: tuple[str, ...]) -> set[str]:
        """
        :param names: Imported names as written.
        :return: What they are called in the file.
        """
        return {name.split(" as ")[-1].split(".")[0] for name in names}


class ChangeImportSource(ActionInPlaces, ImportAction):
    """
    Names imported from another module than before.
    """

    names: tuple[str, ...]
    """
    The names as written.
    """

    before: str
    """
    The module they came from.
    """

    after: str
    """
    The module they come from now.
    """

    places: tuple[tuple[BlockPlace, ImportPlace], ...]
    """
    For each file, the statement they leave and where they are imported now.
    """

    @classproperty
    def order(cls) -> int:
        return 40

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        found = []
        for changes in cls.changes(recognition):
            added = {
                names: (module, place)
                for module, names, place in changes.added()
                if module
            }
            for module, names, place in changes.removed():
                if module and names in added:
                    new_module, new_place = added[names]
                    found.append(((names, module, new_module), (place, new_place)))
        for (names, before, after), places in grouped(found):
            yield cls(names, before, after, places)

    def apply(self, code: CodeBase) -> CodeBase | None:
        editor = ImportEditor(code)
        edits = []
        for old, new in self.places:
            edits.append((old.file, editor.removal(old, self.names)))
            edits.append((new.block.file, editor.addition(new, self.after, self.names)))
        return self.edited(code, edits)

    @property
    def sentence(self) -> str:
        files = files_text(place.file for place, _ in self.places)
        return (
            f"Import {quoted(', '.join(self.names))} from {quoted(self.after)} instead "
            f"of {quoted(self.before)} in {files}"
        )

    def judge(self, transition: Transition) -> Judgement:
        return Judgement(
            Effect.UNKNOWN,
            "that both modules give the same thing, and load the same way, is not checked",
        )


class AddImport(ActionInPlaces, ImportAction):
    """
    Names newly imported.
    """

    module: str
    """
    The module they come from, empty for a plain import.
    """

    names: tuple[str, ...]
    """
    The names as written.
    """

    places: tuple[ImportPlace, ...]
    """
    Where, one for each block.
    """

    @classproperty
    def order(cls) -> int:
        return 41

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        added = (
            ((module, names), place)
            for changes in cls.changes(recognition)
            for module, names, place in changes.added()
        )
        for (module, names), places in grouped(added):
            yield cls(module, names, places)

    def apply(self, code: CodeBase) -> CodeBase | None:
        editor = ImportEditor(code)
        return self.edited(
            code,
            [
                (place.block.file, editor.addition(place, self.module, self.names))
                for place in self.places
            ],
        )

    @property
    def sentence(self) -> str:
        files = files_text(place.block.file for place in self.places)
        text = import_text(self.module, self.names)
        return f"Add {quoted(text)} to {files}"

    def judge(self, transition: Transition) -> Judgement:
        if not self.is_plain_library(self.module, self.names):
            return Judgement(Effect.UNKNOWN, "loading the module may do something")
        bound = self.bound_names(self.names)
        for place in self.places:
            table = transition.before.occurrences(place.block.file)
            if table is None or bound & table.by_name.keys():
                return Judgement(
                    Effect.UNKNOWN, "the file used such a name before the import"
                )
        return Judgement(
            Effect.KEEPS, "loading a module of the standard library does nothing else"
        )


class RemoveImport(ActionInPlaces, ImportAction):
    """
    Names no longer imported.
    """

    module: str
    """
    The module they came from, empty for a plain import.
    """

    names: tuple[str, ...]
    """
    The names as written.
    """

    places: tuple[BlockPlace, ...]
    """
    The statements importing them, one for each block.
    """

    @classproperty
    def order(cls) -> int:
        return 42

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        removed = (
            ((module, names), place)
            for changes in cls.changes(recognition)
            for module, names, place in changes.removed()
        )
        for (module, names), places in grouped(removed):
            yield cls(module, names, places)

    def apply(self, code: CodeBase) -> CodeBase | None:
        editor = ImportEditor(code)
        return self.edited(
            code,
            [(place.file, editor.removal(place, self.names)) for place in self.places],
        )

    @property
    def sentence(self) -> str:
        files = files_text(place.file for place in self.places)
        return f"Remove {quoted(import_text(self.module, self.names))} from {files}"

    def judge(self, transition: Transition) -> Judgement:
        if not self.is_plain_library(self.module, self.names):
            return Judgement(
                Effect.UNKNOWN, "loading the module may have done something"
            )
        bound = self.bound_names(self.names)
        for place in self.places:
            table = transition.head.occurrences(place.file)
            if table is None or bound & table.by_name.keys():
                return Judgement(Effect.UNKNOWN, "the file still uses such a name")
            if any(
                transition.repository.mentions_after(f"{place.file.stem}.{name}")
                or transition.repository.mentions_after(
                    f"{place.file.stem} import {name}"
                )
                for name in bound
            ):
                return Judgement(Effect.UNKNOWN, "other files take the name from here")
        return Judgement(
            Effect.KEEPS,
            "no other file takes the name from here, and loading a module of the standard "
            "library does nothing else",
        )


class ReorderImports(ImportAction):
    """
    The import statements of one block in another order.
    """

    place: BlockPlace
    """
    The block.
    """

    order_after: tuple[int, ...]
    """
    For each place of an import statement in the block, the index among them of the
    statement that stands there now.
    """

    @classproperty
    def order(cls) -> int:
        return 45

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        for block in recognition.aligned.blocks:
            before = [
                code_of(one) for one in block.before if isinstance(one, IMPORT_NODES)
            ]
            after = [
                code_of(one) for one in block.after if isinstance(one, IMPORT_NODES)
            ]
            if (
                before != after
                and sorted(before) == sorted(after)
                and len(before) == len(set(before))
            ):
                yield cls(
                    block.before_place, tuple(before.index(code) for code in after)
                )

    def apply(self, code: CodeBase) -> CodeBase | None:
        block = code.block(self.place)
        if block is None:
            return None
        imports = [one for one in block if isinstance(one, IMPORT_NODES)]
        if len(imports) != len(self.order_after):
            return None
        source = code.files[self.place.file]
        edits = [
            CharacterEdit(source.span_of(old), source.written(imports[index]))
            for old, index in zip(imports, self.order_after, strict=True)
        ]
        return code.edited({self.place.file: edits})

    @property
    def sentence(self) -> str:
        return f"Put the imports of {self.place.holder.label} in another order"

    def judge(self, transition: Transition) -> Judgement:
        block = transition.before.block(self.place)
        imports = [one for one in block if isinstance(one, IMPORT_NODES)]
        names = [
            (alias.asname or alias.name).split(".")[0]
            for one in imports
            for alias in one.names
        ]
        if len(names) != len(set(names)):
            return Judgement(Effect.UNKNOWN, "two imports bind the same name")
        moved = [
            one
            for one, index in zip(imports, self.order_after, strict=True)
            if imports[index] is not one
        ]
        if all(
            self.is_plain_library(module_of(one), tuple(map(alias_text, one.names)))
            for one in moved
        ):
            return Judgement(
                Effect.KEEPS,
                "loading a module of the standard library does nothing else",
            )
        return Judgement(Effect.UNKNOWN, "loading a module may do something")
