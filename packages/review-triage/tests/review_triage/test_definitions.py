"""
Reading the definitions of a Python file into records.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from basstler.review_triage.definitions import (
    AttributeType,
    ClassDefinition,
    DefinitionReader,
)
from basstler.review_triage.python_source import AnnotatedType, PythonSource

from .samples import SubclassSubstitutionSample

# %% attribute types


def test_a_class_declares_the_class_of_its_fields_and_properties() -> None:
    """
    A class declares the class its fields and the return of its properties hold.
    """
    source = PythonSource(
        text=SubclassSubstitutionSample.BASE_TREE.files()[Path("package/branch.py")]
    )
    (branch,) = (
        definition
        for definition in DefinitionReader(source=source).definitions()
        if isinstance(definition, ClassDefinition)
    )
    assert branch.attribute_types == (
        AttributeType(name="name", declared_type=AnnotatedType(class_name="str")),
        AttributeType(name="remote", declared_type=AnnotatedType(class_name="str")),
        AttributeType(
            name="description", declared_type=AnnotatedType(class_name="str")
        ),
    )


# %% the name an expression refers to


@pytest.mark.parametrize(
    ("expression", "name"),
    [
        ("Branch", "Branch"),
        ("package.Branch", "Branch"),
        ("tuple[Branch, ...]", "tuple"),
        ("field(default=None)", "field"),
        ('"package.Branch"', "Branch"),
        ('"tuple[Branch, ...]"', "tuple"),
        ('"Branch | None"', None),
        ('"not an annotation ("', None),
    ],
)
def test_an_expression_refers_to_its_last_name(expression: str, name: str | None):
    """
    A string annotation is read as the expression it holds, and refers to no single name
    when it is a union or no expression at all.
    """
    (statement,) = ast.parse(expression).body
    assert PythonSource.referenced_name(expression=statement.value) == name
