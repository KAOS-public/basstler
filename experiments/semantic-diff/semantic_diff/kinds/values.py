"""
Values a class or module gives a name: fields, constants and enum members.
"""

from __future__ import annotations

import ast
import builtins
from collections.abc import Iterator

from basstler.class_property import classproperty
from basstler.review_triage.name_scopes import NameScope

from semantic_diff.action import (
    Action,
    Effect,
    Judgement,
    Recognition,
    Transition,
    quoted,
)
from semantic_diff.alignment import AlignedBlock, assigned_name
from semantic_diff.code_base import BlockPlace, CodeBase
from semantic_diff.source_file import CharacterEdit, SourceFile


class ValueAction(Action):
    """
    A change of one name a class or module gives a value or a type.
    """

    @staticmethod
    def blocks(recognition: Recognition) -> Iterator[AlignedBlock]:
        """
        :param recognition: The state beside the head.
        :return: The blocks outside of functions.
        """
        for block in recognition.aligned.blocks:
            holder = recognition.state.definition(block.before_place.holder)
            if holder is None or not holder.is_function:
                yield block

    @staticmethod
    def is_bound(code: CodeBase, place: BlockPlace, name: str) -> bool:
        """
        :param code: One version of the code.
        :param place: A block of a class or module.
        :param name: A name.
        :return: Whether the class or module binds the name there, in any statement.
        """
        table = code.definitions(place.file)
        node = table.node_at(place.address) if table else None
        if node is None:
            return False
        return name in NameScope.opened_by(ast.Module(node.body, [])).bindings

    @staticmethod
    def text_of(source: SourceFile, statement: ast.stmt) -> str:
        """
        :param source: A file.
        :param statement: A statement of it.
        :return: It on one line.
        """
        text = source.written(statement)
        return ast.unparse(statement) if "\n" in text else text

    @staticmethod
    def noun(place: BlockPlace) -> str:
        """
        :param place: Where the value stands.
        :return: What a sentence calls it.
        """
        return "field" if place.address else "value"

    @staticmethod
    def place_at(block: AlignedBlock, index: int) -> BlockPlace:
        """
        :param block: A block of both versions.
        :param index: The index of a statement of the state's.
        :return: The place before it.
        """
        place = block.before_place
        return BlockPlace(place.file, place.address, place.steps, index)

    @staticmethod
    def statement_at(code: CodeBase, place: BlockPlace, text: str) -> ast.stmt | None:
        """
        :param code: Some code.
        :param place: A place in it.
        :param text: The code a statement there must have.
        :return: The statement, ``None`` when it is another one.
        """
        block = code.block(place)
        if not block or place.index >= len(block):
            return None
        found = block[place.index]
        return found if ast.unparse(found) == ast.unparse(ast.parse(text)) else None


class ChangeValue(ValueAction):
    """
    Another value or type of a field or constant.
    """

    place: BlockPlace
    """
    The place before its statement.
    """

    before: str
    """
    The statement as it was.
    """

    after: str
    """
    The statement as it is.
    """

    @classproperty
    def order(cls) -> int:
        return 68

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        for block in cls.blocks(recognition):
            for first, second in block.pairs:
                old, new = block.before[first], block.after[second]
                name = assigned_name(old)
                if name is None or name != assigned_name(new):
                    continue
                if ast.dump(old) != ast.dump(new):
                    yield cls(
                        cls.place_at(block, first),
                        cls.text_of(
                            recognition.state.files[block.before_place.file], old
                        ),
                        cls.text_of(
                            recognition.head.files[block.after_place.file], new
                        ),
                    )

    def apply(self, code: CodeBase) -> CodeBase | None:
        statement = self.statement_at(code, self.place, self.before)
        if statement is None:
            return None
        span = code.files[self.place.file].span_of(statement)
        return code.edited({self.place.file: [CharacterEdit(span, self.after)]})

    @property
    def sentence(self) -> str:
        return (
            f"Change {quoted(self.before)} to {quoted(self.after)} in "
            f"{self.place.holder.label}"
        )

    def judge(self, transition: Transition) -> Judgement:
        old, new = (ast.parse(text).body[0] for text in (self.before, self.after))
        if (old.value is None) == (new.value is None) and (
            old.value is None or ast.dump(old.value) == ast.dump(new.value)
        ):
            return Judgement(Effect.UNKNOWN, "something may read the type")
        return Judgement(Effect.CHANGES, "whoever reads it gets another value")


class AddValue(ValueAction):
    """
    A new field or constant.
    """

    place: BlockPlace
    """
    Where it goes.
    """

    text: str
    """
    Its statement.
    """

    @classproperty
    def order(cls) -> int:
        return 58

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        for block in cls.blocks(recognition):
            for index in reversed(block.only_after):
                statement = block.after[index]
                name = assigned_name(statement)
                if name is not None and not cls.is_bound(
                    recognition.state, block.before_place, name
                ):
                    source = recognition.head.files[block.after_place.file]
                    yield cls(
                        block.insertion_place(index), cls.text_of(source, statement)
                    )

    def apply(self, code: CodeBase) -> CodeBase | None:
        if self.place.file not in code.files:
            return None
        indentation = code.indentation_in(self.place)
        if indentation is None:
            return None
        edit = code.insertion_edit(self.place, f"{' ' * indentation}{self.text}\n")
        return code.edited({self.place.file: [edit]}) if edit else None

    @property
    def sentence(self) -> str:
        return (
            f"Add {self.noun(self.place)} {quoted(self.text)} to "
            f"{self.place.holder.label}"
        )

    def judge(self, transition: Transition) -> Judgement:
        statement = ast.parse(self.text).body[0]
        name = assigned_name(statement)
        if self.place.address:
            return Judgement(Effect.UNKNOWN, "something may go through the fields")
        table = transition.before.definitions(self.place.file)
        if (
            isinstance(statement.value, ast.Constant)
            and len(self.place.steps) == 1
            and not name.startswith("__")
            and name not in dir(builtins)
            and not NameScope.opened_by(table.source.tree).imports_everything
            and not transition.repository.mentions_before(name)
        ):
            return Judgement(
                Effect.KEEPS,
                "nothing used the name before, and no tool looks for a value called so",
            )
        return Judgement(
            Effect.UNKNOWN, "computing it may do something, or the name was used before"
        )


class RemoveValue(ValueAction):
    """
    A field or constant taken out.
    """

    place: BlockPlace
    """
    The place before its statement.
    """

    text: str
    """
    Its statement.
    """

    @classproperty
    def order(cls) -> int:
        return 59

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        for block in cls.blocks(recognition):
            for index in reversed(block.only_before):
                statement = block.before[index]
                name = assigned_name(statement)
                if name is not None and not cls.is_bound(
                    recognition.head, block.after_place, name
                ):
                    source = recognition.state.files[block.before_place.file]
                    yield cls(
                        cls.place_at(block, index), cls.text_of(source, statement)
                    )

    def apply(self, code: CodeBase) -> CodeBase | None:
        statement = self.statement_at(code, self.place, self.text)
        if statement is None:
            return None
        edits = code.removal_edits(self.place.file, code.block(self.place), [statement])
        return code.edited({self.place.file: edits}) if edits else None

    @property
    def sentence(self) -> str:
        return (
            f"Remove {self.noun(self.place)} {quoted(self.text)} from "
            f"{self.place.holder.label}"
        )

    def judge(self, transition: Transition) -> Judgement:
        name = assigned_name(ast.parse(self.text).body[0])
        if transition.repository.mentions_after(name):
            return Judgement(Effect.CHANGES, f"{quoted(name)} is still mentioned")
        return Judgement(Effect.UNKNOWN, "nothing left mentions it by name")
