"""
Reading the parameters a call may pass positionally from the definitions of a commit.
"""

from __future__ import annotations

import pytest

from basstler.git.base_and_head import BaseAndHead
from basstler.text_file import TextFile

from basstler.review_triage.call_targets import (
    AttributeMethodTarget,
    ClassTarget,
    MethodTarget,
    NamedTarget,
)
from basstler.review_triage.definitions import DefinitionIndex, SourceDefinitions
from basstler.review_triage.keyword_arguments import KeywordConversion
from basstler.review_triage.renames import RenameMap
from basstler.review_triage.signatures import Signature, SignatureReader
from basstler.review_triage.tree_matching import ProofEvidence

from .samples import ReviewTriageDataset

# %% signatures


@pytest.fixture
def reader() -> SignatureReader:
    """
    :return: Reads the signatures of the sample definitions.
    """
    return SignatureReader(
        definitions=DefinitionIndex(
            search=SourceDefinitions(
                texts=(TextFile(path=ReviewTriageDataset.SIGNATURE_DEFINITIONS).read(),)
            )
        )
    )


@pytest.mark.parametrize(
    ("name", "signature"),
    [
        ("Base", Signature(parameters=("identifier",))),
        ("Derived", Signature(parameters=("identifier", "label"))),
        ("Plain", Signature(parameters=("first", "second"), positional_only=1)),
        ("Inheriting", Signature(parameters=("first", "second"), positional_only=1)),
        ("gather", Signature(parameters=(), variadic=True)),
        ("combine", Signature(parameters=("left", "right"))),
        ("size", None),
    ],
)
def test_the_positional_parameters_are_read_from_the_definition(
    reader: SignatureReader, name: str, signature: Signature | None
):
    """
    Dataclass fields follow their bases' and skip class variables, uninitialized and
    keyword-only fields; methods drop their instance, but static ones; a property cannot
    be read.
    """
    assert reader.agreed_signature(name=name) == signature


@pytest.mark.parametrize(
    ("conversion", "binds"),
    [
        (
            KeywordConversion(
                target=NamedTarget(callee="Derived"),
                first_position=1,
                keywords=("label",),
                callee="Derived",
                line=1,
                calls_method=False,
            ),
            True,
        ),
        (
            KeywordConversion(
                target=NamedTarget(callee="Derived"),
                first_position=0,
                keywords=("label", "identifier"),
                callee="Derived",
                line=1,
                calls_method=False,
            ),
            False,
        ),
        (
            KeywordConversion(
                target=NamedTarget(callee="Plain"),
                first_position=0,
                keywords=("first", "second"),
                callee="Plain",
                line=1,
                calls_method=False,
            ),
            False,
        ),
        (
            KeywordConversion(
                target=NamedTarget(callee="gather"),
                first_position=0,
                keywords=("items",),
                callee="gather",
                line=1,
                calls_method=False,
            ),
            False,
        ),
        (
            KeywordConversion(
                target=NamedTarget(callee="read"),
                first_position=0,
                keywords=("path",),
                callee="read",
                line=1,
                calls_method=False,
            ),
            False,
        ),
        (
            KeywordConversion(
                target=MethodTarget(callee="read", class_name="FastReader"),
                first_position=0,
                keywords=("path",),
                callee="read",
                line=1,
                calls_method=True,
            ),
            True,
        ),
        (
            KeywordConversion(
                target=ClassTarget(class_name="Derived"),
                first_position=1,
                keywords=("label",),
                callee="Derived",
                line=1,
                calls_method=False,
            ),
            True,
        ),
        (
            KeywordConversion(
                target=AttributeMethodTarget(
                    callee="read", owner_class="Library", attribute="reader"
                ),
                first_position=0,
                keywords=("path",),
                callee="read",
                line=1,
                calls_method=True,
            ),
            True,
        ),
        (
            KeywordConversion(
                target=AttributeMethodTarget(
                    callee="read", owner_class="Library", attribute="fallback"
                ),
                first_position=0,
                keywords=("path",),
                callee="read",
                line=1,
                calls_method=True,
            ),
            True,
        ),
        (
            KeywordConversion(
                target=AttributeMethodTarget(
                    callee="read", owner_class="Library", attribute="parser"
                ),
                first_position=0,
                keywords=("text",),
                callee="read",
                line=1,
                calls_method=True,
            ),
            True,
        ),
        (
            KeywordConversion(
                target=AttributeMethodTarget(
                    callee="read", owner_class="Library", attribute="undeclared"
                ),
                first_position=0,
                keywords=("path",),
                callee="read",
                line=1,
                calls_method=True,
            ),
            False,
        ),
    ],
)
def test_a_keyword_binds_only_where_the_parameter_takes_it(
    reader: SignatureReader, conversion: KeywordConversion, binds: bool
):
    """
    A keyword binds as before only when it names the parameter at its position in every
    definition the call may reach: by name anywhere, through the class hierarchy, or
    through the class an attribute is declared to hold, by name where none is declared.
    """
    assert (
        conversion.unproven_reason(
            evidence=ProofEvidence(
                signatures=BaseAndHead(base=reader, head=reader), renames=RenameMap()
            )
        )
        is None
    ) is binds
