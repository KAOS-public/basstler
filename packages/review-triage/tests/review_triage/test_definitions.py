"""
Reading the definitions of a Python file into records.
"""

from __future__ import annotations

from pathlib import Path

from basstler.review_triage.definitions import (
    AttributeType,
    ClassDefinition,
    DefinitionReader,
)
from basstler.review_triage.python_source import PythonSource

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
        AttributeType(name="name", class_name="str"),
        AttributeType(name="remote", class_name="str"),
        AttributeType(name="description", class_name="str"),
    )
