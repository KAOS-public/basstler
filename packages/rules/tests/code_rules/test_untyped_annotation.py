"""
Tests for :mod:`basstler.code_rules.untyped_annotation`: finding annotations that leave
a type out.
"""

from __future__ import annotations

from basstler.code_rules.untyped_annotation import (
    FixedKeyDictionaryChecker,
    UntypedAnnotationChecker,
)

from basstler_testing.constants.paths import UntypedAnnotationSnippet

from .marked_snippet import MarkedSnippet

# %% finding them


def test_every_annotation_leaving_a_type_out_is_reported():
    """
    Fields, parameters and return values are reported, however deep the untyped part.
    """
    snippet = MarkedSnippet(UntypedAnnotationSnippet.UNTYPED_ANNOTATIONS)
    assert (
        sorted(snippet.reported_lines(UntypedAnnotationChecker()))
        == snippet.marked_lines
    )


def test_quoted_and_older_annotations_are_read_as_their_modern_form():
    """
    The older spelling of a dictionary counts as the builtin one, quoted or not.
    """
    snippet = MarkedSnippet(UntypedAnnotationSnippet.OLDER_ANNOTATIONS)
    assert (
        sorted(snippet.reported_lines(UntypedAnnotationChecker()))
        == snippet.marked_lines
    )


def test_typed_payload_and_inherited_annotations_are_not_reported():
    """
    Pass-through arguments and signatures a base decides are left alone.
    """
    snippet = MarkedSnippet(UntypedAnnotationSnippet.TYPED_ANNOTATIONS)
    assert snippet.reported_lines(UntypedAnnotationChecker()) == []


def test_a_finding_shows_the_source_text_it_is_about():
    """
    The reader sees the offending code without opening the file.
    """
    descriptions = [
        violation.description
        for violation in UntypedAnnotationChecker().violations(
            UntypedAnnotationSnippet.UNTYPED_ANNOTATIONS
        )
    ]
    assert any(
        "`payload: dict[str, Any]`" in description for description in descriptions
    )


# %% dictionaries read by fixed keys


def test_every_dictionary_read_by_a_fixed_key_is_reported():
    """
    The read may go through a local name, an element, or a key an enum names.
    """
    snippet = MarkedSnippet(UntypedAnnotationSnippet.DICTIONARIES_READ_BY_FIXED_KEYS)
    assert (
        sorted(snippet.reported_lines(FixedKeyDictionaryChecker()))
        == snippet.marked_lines
    )


def test_a_dictionary_no_fixed_key_is_read_from_is_not_reported():
    """
    A mapping by arbitrary names, one only written, and a plain value are left alone.
    """
    snippet = MarkedSnippet(UntypedAnnotationSnippet.DICTIONARIES_OF_ANY_KEYS)
    assert snippet.reported_lines(FixedKeyDictionaryChecker()) == []
