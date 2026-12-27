"""
Tests for what an annotation declares the values of a container to be.
"""

from __future__ import annotations

from krrood.class_diagrams.collection_kind import CollectionKind

from basstler.review_triage.python_source import (
    AnnotatedType,
    ContainerKind,
    ContainerMethod,
)

# %% krrood's collections


def test_every_collection_krrood_recognises_is_a_container_of_its_kind():
    """
    Each class of a krrood collection kind gives what it holds as the container kind of
    the same shape does.
    """
    element = AnnotatedType(class_name="Element")
    found = {
        collection_class.__name__: AnnotatedType(
            class_name=collection_class.__name__,
            arguments=(element,) * kind.type_argument_count,
        ).container_kind
        for collection, kind in (
            (CollectionKind.ELEMENT_SEQUENCE, ContainerKind.SEQUENCE),
            (CollectionKind.MAPPING, ContainerKind.MAPPING),
        )
        for collection_class in collection.value
    }

    assert found == {
        **dict.fromkeys(
            (cls.__name__ for cls in CollectionKind.ELEMENT_SEQUENCE.value),
            ContainerKind.SEQUENCE,
        ),
        **dict.fromkeys(
            (cls.__name__ for cls in CollectionKind.MAPPING.value),
            ContainerKind.MAPPING,
        ),
    }


def test_removing_an_item_of_a_sorted_set_gives_its_element():
    """
    A krrood sorted set's ``pop`` returns its one type argument.
    """
    element = AnnotatedType(class_name="Element")
    sorted_set = AnnotatedType(class_name="SortedSet", arguments=(element,))

    assert sorted_set.method_result(method=ContainerMethod.POP) == element
