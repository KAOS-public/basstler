"""
What looks the definitions of the sample project up.
"""

from __future__ import annotations

from dataclasses import dataclass

from basstler.code_catalogue.catalogue import CommitCatalogue
from basstler.code_catalogue.definitions import (
    AnyDefinition,
    Attribute,
    ClassDefinition,
    FunctionDefinition,
    Parameter,
)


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
