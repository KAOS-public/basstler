"""
New definitions that are copies of existing ones with a few words replaced.
"""

from __future__ import annotations

from collections.abc import Iterator

from basstler.class_property import classproperty
from basstler.json_model import ValidatedJSONModel

from semantic_diff.action import (
    Action,
    Effect,
    Judgement,
    Recognition,
    Transition,
    quoted,
)
from semantic_diff.code_base import BlockPlace, CodeBase, DefinitionPlace
from semantic_diff.definitions import Definition
from semantic_diff.kinds.moves import HeadPlaces
from semantic_diff.source_file import CharacterEdit, SourceFile, WrittenToken


class Substitution(ValidatedJSONModel):
    """
    A word or sign replaced everywhere in a copy.
    """

    before: str
    """
    The word or sign.
    """

    after: str
    """
    What replaces it.
    """


class CopyDefinition(Action):
    """
    A new function or class that is a copy of another one with a few words replaced.
    """

    source: DefinitionPlace
    """
    What is copied.
    """

    target: BlockPlace
    """
    Where the copy goes.
    """

    substitutions: tuple[Substitution, ...]
    """
    What is replaced in the copy, its name included.
    """

    @classproperty
    def order(cls) -> int:
        return 80

    @classproperty
    def most_substitutions(cls) -> int:
        """
        How many different words may be replaced.
        """
        return 4

    @classproperty
    def fewest_tokens(cls) -> int:
        """
        The fewest words and signs a copy must have.
        """
        return 20

    @staticmethod
    def signs(source: SourceFile, definition: Definition) -> tuple[WrittenToken, ...]:
        """
        :param source: A file.
        :param definition: A definition of it.
        :return: The words and signs of the definition with its decorators.
        """
        node = definition.node
        return source.signs_in(
            source.line_starts[source.first_line_of(node) - 1], source.span_of(node).end
        )

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        matcher = recognition.matcher
        known = set(matcher.after_by_before.values())
        places = HeadPlaces(recognition)
        by_size: dict[tuple[bool, int], list[DefinitionPlace]] = {}
        for place, definition in matcher.before_places.items():
            source = recognition.state.files[place.file]
            size = len(cls.signs(source, definition))
            if size >= cls.fewest_tokens:
                by_size.setdefault((definition.is_function, size), []).append(place)
        for place, definition in reversed(matcher.after_places.items()):
            if place in known:
                continue
            signs = cls.signs(recognition.head.files[place.file], definition)
            candidates = by_size.get((definition.is_function, len(signs)), ())
            found = [
                (len(substitutions), str(one), one, substitutions)
                for one in candidates
                if (
                    substitutions := cls.substitutions_between(
                        cls.signs(
                            recognition.state.files[one.file],
                            matcher.before_places[one],
                        ),
                        signs,
                    )
                )
                is not None
            ]
            target = places.place_of(place, definition.node)
            if found and target is not None:
                _, _, source_place, substitutions = min(found)
                yield cls(source_place, target, substitutions)

    @classmethod
    def substitutions_between(
        cls, before: tuple[WrittenToken, ...], after: tuple[WrittenToken, ...]
    ) -> tuple[Substitution, ...] | None:
        """
        :param before: The words and signs of a definition.
        :param after: As many of another one.
        :return: What to replace in the first everywhere to get the second, ``None`` when
            that is not possible or too much.
        """
        changed: dict[str, str] = {}
        for old, new in zip(before, after, strict=True):
            if changed.setdefault(old.text, new.text) != new.text:
                return None
        needed = {old: new for old, new in changed.items() if old != new}
        if len(needed) > cls.most_substitutions:
            return None
        return tuple(Substitution(old, new) for old, new in needed.items())

    def apply(self, code: CodeBase) -> CodeBase | None:
        definition = code.definition(self.source)
        if definition is None or self.target.file not in code.files:
            return None
        indentation = code.indentation_in(self.target)
        if indentation is None:
            return None
        source = code.files[self.source.file]
        wanted = {one.before: one.after for one in self.substitutions}
        edits = [
            CharacterEdit(sign.span, wanted[sign.text])
            for sign in self.signs(source, definition)
            if sign.text in wanted
        ]
        changed = code.with_file(source.edited(edits))
        if not changed.files[self.source.file].parses:
            return None
        table = changed.definitions(self.source.file)
        copied = next(
            (
                one
                for one in table.by_address.values()
                if one.node.lineno == definition.node.lineno
            ),
            None,
        )
        if copied is None:
            return None
        text = changed.lines_of(
            self.source.file, [copied.node], indentation - copied.node.col_offset
        )
        return code.with_definition(self.target, text)

    @property
    def sentence(self) -> str:
        old_name = self.source.address.rpartition(".")[2]
        new_name = next(
            (one.after for one in self.substitutions if one.before == old_name),
            old_name,
        )
        others = ", ".join(
            f"{quoted(one.after)} for {quoted(one.before)}"
            for one in self.substitutions
            if one.before != old_name
        )
        text = f"Add {quoted(new_name)}, a copy of {quoted(self.source.address)}"
        return f"{text} with {others}" if others else text

    def judge(self, transition: Transition) -> Judgement:
        return Judgement(Effect.UNKNOWN, "who calls the copy is not checked")
