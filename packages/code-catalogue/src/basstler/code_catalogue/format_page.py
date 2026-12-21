"""
The documentation page describing every field of the documents, read from the records'
own source by the catalogue's reader.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import Path, PurePosixPath

from basstler.class_property import classproperty
from basstler.code_catalogue.command_names import CodeCatalogueCommand
from basstler.code_catalogue.definitions import (
    AnyDefinition,
    Attribute,
    AttributePlace,
    ClassDefinition,
    ValueDefinition,
)
from basstler.code_catalogue.document import FORMAT_NAME, FORMAT_VERSION
from basstler.code_catalogue.locations import CatalogueProjectLocation, RecordModule
from basstler.code_catalogue.module_paths import ModulePath
from basstler.code_catalogue.python_source import ParsedSource
from basstler.code_catalogue.reader import DefinitionReader
from basstler.generated_file import GeneratedFile
from basstler.json_model import ValidatedJSONModel
from basstler.regular_expression import (
    CharacterClass,
    CharacterSet,
    RegularExpression,
)
from basstler.render_common import TemplatePage
from basstler.text_file import TextFile

# %% reStructuredText to Markdown


class InlineMarkupGroup(StrEnum):
    """
    The groups the pattern of an inline role or literal captures.
    """

    CONTENT = "content"
    """
    The text between the backticks.
    """


@dataclass(frozen=True)
class DocumentationText:
    """
    A docstring's text, written as Markdown.
    """

    text: str
    """
    The docstring, in reStructuredText.
    """

    @classproperty
    def inline_code_pattern(cls) -> re.Pattern[str]:
        """
        A literal, or a role with what it refers to.

        >>> pattern = DocumentationText.inline_code_pattern
        >>> pattern.sub(r"\\g<content>", "``None`` or :attr:`text`")
        'None or text'
        """
        content = CharacterSet.any_except("`").one_or_more()
        role = RegularExpression.sequence(
            ":", CharacterClass.WORD_CHARACTER.one_or_more(), ":"
        )
        return RegularExpression.sequence(
            RegularExpression.either(role, "`"),
            "`",
            RegularExpression.literal("~").optional(),
            content.captured_as(InlineMarkupGroup.CONTENT),
            "`",
            RegularExpression.literal("`").optional(),
        ).compiled()

    @property
    def markdown(self) -> str:
        """
        The text on one line, each literal and role as inline code.
        """
        return self.inline_code_pattern.sub(
            rf"`\g<{InlineMarkupGroup.CONTENT}>`", " ".join(self.text.split())
        )


# %% what the page describes


@dataclass(frozen=True)
class DescribedEntry:
    """
    A field of a record, or a value of a set of values.
    """

    name: str
    """
    The field's key, or the value as written in a document.
    """

    declared_type: str
    """
    What a field holds, as Python annotates it; empty for a value.
    """

    meaning: str
    """
    What it means, in Markdown.
    """


@dataclass(frozen=True)
class DescribedClass:
    """
    A record, or a set of values, of the documents.
    """

    name: str
    """
    The class's name.
    """

    meaning: str
    """
    What it stands for, in Markdown.
    """

    entries: tuple[DescribedEntry, ...]
    """
    Its fields or values, in the order they are written.
    """


@dataclass(frozen=True)
class DocumentRecords:
    """
    The records the documents are made of, read from the source declaring them.
    """

    @cached_property
    def definitions(self) -> tuple[AnyDefinition, ...]:
        """
        Every definition of the modules declaring the records.
        """
        return tuple(
            definition
            for module in RecordModule
            for definition in DefinitionReader(
                ParsedSource(TextFile(module).read()),
                PurePosixPath(module.name),
                ModulePath(module.stem, None),
            ).definitions()
        )

    @cached_property
    def classes(self) -> dict[str, ClassDefinition]:
        """
        Every class of those modules, by name.
        """
        return {
            definition.name: definition
            for definition in self.definitions
            if isinstance(definition, ClassDefinition)
        }

    @property
    def records(self) -> tuple[DescribedClass, ...]:
        """
        Every record a document holds as such, with the fields it inherits first.
        """
        extended = {base.name for one in self.classes.values() for base in one.bases}
        return tuple(
            DescribedClass(
                one.name,
                DocumentationText(one.docstring).markdown,
                tuple(
                    DescribedEntry(
                        attribute.name,
                        attribute.declared_type.text,
                        DocumentationText(attribute.docstring).markdown,
                    )
                    for attribute in self.fields_of(one)
                ),
            )
            for one in self.classes.values()
            if one.name not in extended and self.is_record(one)
        )

    @property
    def value_sets(self) -> tuple[DescribedClass, ...]:
        """
        Every set of values a field takes one of.
        """
        return tuple(
            DescribedClass(
                one.name,
                DocumentationText(one.docstring).markdown,
                tuple(
                    DescribedEntry(
                        attribute.value.strip("'"),
                        "",
                        DocumentationText(attribute.docstring).markdown,
                    )
                    for attribute in one.attributes
                ),
            )
            for one in self.classes.values()
            if StrEnum.__name__ in {base.name for base in one.bases}
        )

    @property
    def alternatives(self) -> tuple[DescribedEntry, ...]:
        """
        Every name a field's type uses for a choice of records.
        """
        return tuple(
            DescribedEntry(
                one.name, one.value, DocumentationText(one.docstring).markdown
            )
            for one in self.definitions
            if isinstance(one, ValueDefinition)
            and any(name in one.value for name in self.classes)
        )

    def is_record(self, definition: ClassDefinition) -> bool:
        """
        :param definition: A class of the modules.
        :return: Whether it, or a class of the modules it extends, is a JSON model.
        """
        return any(
            base.name == ValidatedJSONModel.__name__
            or (base.name in self.classes and self.is_record(self.classes[base.name]))
            for base in definition.bases
        )

    def fields_of(self, definition: ClassDefinition) -> Iterator[Attribute]:
        """
        :param definition: A record.
        :return: Its fields, those it inherits first.
        """
        for base in definition.bases:
            if base.name in self.classes:
                yield from self.fields_of(self.classes[base.name])
        for attribute in definition.attributes:
            if attribute.place is AttributePlace.CLASS_BODY:
                yield attribute


# %% the page


@dataclass(frozen=True)
class FormatPage(TemplatePage, GeneratedFile):
    """
    The documentation page describing the documents.
    """

    repository_root: Path
    """
    The root of basstler's repository.
    """

    @classproperty
    def template(cls) -> str:
        return "code_catalogue_format.md.jinja"

    @property
    def path(self) -> Path:
        return self.repository_root / CatalogueProjectLocation.FORMAT_PAGE

    @property
    def text(self) -> str:
        records = DocumentRecords()
        return self.render_template(
            format_name=FORMAT_NAME,
            format_version=FORMAT_VERSION,
            commands=CodeCatalogueCommand,
            records=records,
        )
