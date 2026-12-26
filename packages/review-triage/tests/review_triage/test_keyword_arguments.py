"""
Judging calls that pass positional arguments by keyword, and parameters made keyword-
only, against the base commit's definitions.
"""

from __future__ import annotations

import ast

import pytest

from basstler.review_triage.comparison import (
    FileNeedingReview,
    FileVerdict,
    JudgmentContext,
    MechanicalChange,
    MechanicalFile,
)
from basstler.review_triage.keyword_arguments import (
    ArgumentsPassedByKeyword,
    DefinitionDecorators,
    ParametersMadeKeywordOnly,
    KeywordChange,
    UnprovenBinding,
    UnprovenKeywordCall,
)
from basstler.review_triage.python_source import NameBindings, PythonSource
from basstler.review_triage.renames import RenameMap
from basstler.review_triage.tree_matching import (
    EqualValues,
    ListItems,
    NodeFields,
    TreeMatcher,
    ValueComparison,
)
from basstler.review_triage.triage import FileTriager

from .samples import FileSample

# %% verdicts


def triaged(sample: FileSample, renames: RenameMap) -> FileVerdict:
    """
    :param sample: A file in two versions.
    :param renames: The renames of the pull request.
    :return: The sample's verdict, its base version's definitions as the base commit's.
    """
    triager = FileTriager(
        context=JudgmentContext(
            renames=renames, base_definitions=sample.base_definitions()
        )
    )
    return triager.triage(change=sample.change())


@pytest.mark.parametrize(
    ("sample", "kinds"),
    [
        (FileSample.KEYWORD_ARGUMENTS_ADDED, {KeywordChange.KEYWORD_ARGUMENTS}),
        (FileSample.KEYWORD_ONLY_PARAMETERS, {KeywordChange.KEYWORD_ONLY}),
        (FileSample.IDENTITY_DECORATOR_ADDED, {KeywordChange.IDENTITY_DECORATORS}),
        (FileSample.CODE_REFORMATTED, {MechanicalChange.FORMATTING}),
    ],
)
def test_a_call_binding_as_before_is_mechanical(
    sample: FileSample, kinds: set[KeywordChange]
):
    """
    Keywords naming the parameters the base definitions bound the arguments to, keyword-
    only parameters and added identity decorators are mechanical.
    """
    assert triaged(sample, RenameMap()) == MechanicalFile(
        change=sample.change(), kinds=frozenset(kinds)
    )


@pytest.mark.parametrize(
    "sample",
    [
        FileSample.KEYWORD_ARGUMENTS_SWAPPED,
        FileSample.KEYWORD_ARGUMENTS_REORDERED,
        FileSample.KEYWORD_ARGUMENTS_UNKNOWN_CALLEE,
        FileSample.BEHAVIOUR_CHANGED,
    ],
)
def test_a_call_that_may_bind_differently_needs_review(sample: FileSample):
    """
    Keywords naming other parameters, arguments evaluated in another order and calls of
    a callee the base commit does not define need review.
    """
    assert triaged(sample, RenameMap()) == FileNeedingReview(change=sample.change())


def test_the_plain_comparison_verdicts_are_kept(old_name_renamed: RenameMap):
    """
    A change the plain Python comparison finds mechanical keeps its kinds.
    """
    assert triaged(FileSample.IDENTIFIER_RENAMED, old_name_renamed).kinds == {
        MechanicalChange.IMPORTS,
        MechanicalChange.RENAME,
    }


# %% receivers of inferred classes


@pytest.mark.parametrize(
    "sample", [FileSample.RECEIVER_TYPE_INFERRED, FileSample.RECEIVER_TYPE_FOLLOWED]
)
def test_a_method_of_a_receiver_whose_class_is_inferred_is_resolved(
    sample: FileSample,
):
    """
    Calls on an instance a class makes, an attribute declares, a function returns, a
    type variable binds or a container holds, through loops, comprehensions, ``next``
    and names bound alike several times, reach only that class's methods.
    """
    assert triaged(sample, RenameMap()) == MechanicalFile(
        change=sample.change(), kinds=frozenset({KeywordChange.KEYWORD_ARGUMENTS})
    )


@pytest.mark.parametrize(
    ("sample", "unproven"),
    [
        (
            FileSample.RECEIVER_TYPE_UNKNOWN,
            UnprovenKeywordCall(
                line=16, callee="plot", cause=UnprovenBinding.RECEIVER_CLASS_UNKNOWN
            ),
        ),
        (
            FileSample.RECEIVER_BINDS_DIFFERENTLY,
            UnprovenKeywordCall(
                line=14, callee="plot", cause=UnprovenBinding.BINDS_DIFFERENTLY
            ),
        ),
    ],
)
def test_a_call_not_shown_to_bind_as_before_is_the_reason_for_review(
    sample: FileSample, unproven: UnprovenKeywordCall
):
    """
    A file needing review names each call not shown to bind as before, and why.
    """
    assert triaged(sample, RenameMap()).reasons == (unproven,)


def test_a_name_bound_to_different_classes_leaves_the_receiver_unknown():
    """
    A name assigned instances of two classes, or bound by a lambda's parameter, a
    comprehension's loop or a ``match`` capture over an outer binding, gives the
    receiver no class.
    """
    reasons = triaged(FileSample.RECEIVER_TYPE_AMBIGUOUS, RenameMap()).reasons
    assert reasons == tuple(
        UnprovenKeywordCall(
            line=line, callee="plot", cause=UnprovenBinding.RECEIVER_CLASS_UNKNOWN
        )
        for line in (21, 25, 30, 38)
    )


# %% the comparison of trees


@pytest.mark.parametrize(
    ("value_type", "comparison"),
    [
        (ast.Call, ArgumentsPassedByKeyword),
        (ast.arguments, ParametersMadeKeywordOnly),
        (ast.FunctionDef, DefinitionDecorators),
        (ast.ClassDef, DefinitionDecorators),
        (ast.Name, NodeFields),
        (list, ListItems),
        (str, EqualValues),
    ],
)
def test_each_value_is_compared_by_the_most_specific_comparison_of_its_type(
    value_type: type, comparison: type[ValueComparison]
):
    """
    A node is compared by the rule naming its type, field by field when no rule names
    it; a list item by item, and any other value by equality.
    """
    assert ValueComparison.most_applicable(value_type=value_type) is comparison


def test_a_failed_attempt_keeps_no_findings():
    """
    Trying a match that fails drops the findings its inner calls recorded.
    """
    base = ast.parse("total(scale(1.0), 2.0)").body[0]
    head = ast.parse("total(scale(value=1.0), 3.0)").body[0]
    matcher = TreeMatcher(
        head_imports=NameBindings(bindings=(), readings=()),
    )
    assert (matcher.attempt(base=base, head=head), matcher.findings) == (False, [])


@pytest.mark.parametrize(
    ("function", "types"),
    [
        (
            "def f(shape: Shape, size: int | None, other): pass",
            {"shape": "Shape", "size": "int"},
        ),
        ("def f(shape: Shape):\n    shape = make()", {}),
        ("def f(items: list[Shape], maybe: Optional[Shape]): pass", {"maybe": "Shape"}),
    ],
)
def test_only_parameters_kept_as_annotated_have_a_class(function: str, types: dict):
    """
    A parameter has a class when its annotation allows one, ``None`` aside, and the
    function never assigns to it.
    """
    assert (
        PythonSource.annotated_parameters(function=ast.parse(function).body[0]) == types
    )
