"""
What looks the definitions of the sample project up.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from basstler.code_catalogue.catalogue import CommitCatalogue
from basstler.code_catalogue.definitions import (
    AnyDefinition,
    Attribute,
    ClassDefinition,
    DefinitionKind,
    FunctionDefinition,
    Parameter,
)
from basstler.code_catalogue.document import ComparisonDocument
from basstler.git.commit_range import ChangedLines


@dataclass(frozen=True)
class CatalogueLookup:
    """
    Finds the definitions of one catalogue by qualified name.
    """

    catalogue: CommitCatalogue
    """
    The catalogue.
    """

    def every(self, qualified_name: str) -> tuple[AnyDefinition, ...]:
        """
        :param qualified_name: A qualified name.
        :return: Every definition of it.
        """
        return tuple(
            definition
            for definition in self.catalogue.definitions
            if definition.qualified_name == qualified_name
        )

    def one(self, qualified_name: str) -> AnyDefinition:
        """
        :param qualified_name: The qualified name of one definition.
        :return: That definition.
        """
        (definition,) = self.every(qualified_name)
        return definition

    def attribute(self, class_name: str, name: str) -> Attribute:
        """
        :param class_name: The qualified name of a class.
        :param name: The name of an attribute it declares.
        :return: That attribute.
        """
        definition = self.one(class_name)
        assert isinstance(definition, ClassDefinition)
        (attribute,) = [
            attribute for attribute in definition.attributes if attribute.name == name
        ]
        return attribute

    def parameters(self, function_name: str) -> tuple[Parameter, ...]:
        """
        :param function_name: The qualified name of a function.
        :return: Its parameters.
        """
        definition = self.one(function_name)
        assert isinstance(definition, FunctionDefinition)
        return definition.signature.parameters


@dataclass(frozen=True)
class LineAccount:
    """
    Where a comparison document places each line the two commits hold differently.
    """

    document: ComparisonDocument
    """
    The document.
    """

    def assert_adds_up_to(self, changed_lines: Sequence[ChangedLines]) -> None:
        """
        Assert that every changed line is either in a changed definition other than a
        module or among the lines left out, and none in both.

        :param changed_lines: The lines git finds changed.
        """
        for side in ("base", "head"):
            expected = {
                (changed.path, number)
                for changed in changed_lines
                for run in (changed.base if side == "base" else changed.head)
                for number in run
            }
            records = [
                change.base if side == "base" else change.head
                for change in self.document.changes
            ]
            covered = {
                (record.file, number)
                for record in records
                if record is not None and record.kind is not DefinitionKind.MODULE
                for number in record.lines.numbers
            }
            left_out = [
                (uncovered.file, number)
                for uncovered in self.document.uncovered
                for lines in (uncovered.base if side == "base" else uncovered.head)
                for number in lines.numbers
            ]
            assert sorted(left_out) == sorted(expected - covered)
            assert expected
