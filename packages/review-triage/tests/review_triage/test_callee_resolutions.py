"""
Choosing what a call reaches its callee through from how the call spells the callee.
"""

from __future__ import annotations

import ast

import pytest

from basstler.review_triage.call_scope import CallScope
from basstler.review_triage.callee_resolutions import (
    AttributeMethod,
    CalleeResolution,
    InferredReceiverMethod,
    InstanceMethod,
    NamedCallee,
    OwnClass,
    ParameterMethod,
    ParentMethod,
    UnprovenCallee,
)
from basstler.text_file import TextFile

from .samples import ReviewTriageDataset

# %% fixtures


@pytest.fixture
def called_expressions() -> dict[str, ast.expr]:
    """
    :return: The called expression of each call of the callees module, by its source.
    """
    module = ast.parse(TextFile(path=ReviewTriageDataset.CALLS).read())
    return {
        ast.unparse(node): node.func
        for node in ast.walk(module)
        if isinstance(node, ast.Call)
    }


@pytest.fixture
def method_scope() -> CallScope:
    """
    :return: What the method making the calls tells, its ``self`` annotated too.
    """
    return CallScope(
        enclosing_class="Shelf", parameter_types={"self": "Shelf", "book": "Book"}
    )


# %% the most specific resolution


@pytest.mark.parametrize(
    ("call", "resolution"),
    [
        ("cls(1)", OwnClass),
        ("self.sort(2)", InstanceMethod),
        ("super().sort(3)", ParentMethod),
        ("self.label.print(4)", AttributeMethod),
        ("book.open(5)", ParameterMethod),
        ("box.open(6)", InferredReceiverMethod),
        ("sort(7)", NamedCallee),
        ("(box or book)(8)", UnprovenCallee),
    ],
)
def test_each_callee_is_resolved_the_most_specific_way(
    called_expressions: dict[str, ast.expr],
    method_scope: CallScope,
    call: str,
    resolution: type[CalleeResolution],
):
    """
    One way of reaching a callee decides for each call, an annotated ``self`` staying
    the enclosing class's instance.
    """
    assert (
        CalleeResolution.most_applicable(
            function=called_expressions[call], scope=method_scope
        )
        is resolution
    )
