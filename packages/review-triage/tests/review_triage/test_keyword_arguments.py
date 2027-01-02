"""
Judging calls that pass positional arguments by keyword, and parameters made keyword-
only, against the base commit's definitions.
"""

from __future__ import annotations

import ast

import pytest

from basstler.git.base_and_head import BaseAndHead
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
    UnprovenDecorator,
    UnprovenKeywordCall,
)
from basstler.review_triage.definitions import DefinitionIndex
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
            renames=renames,
            definitions=BaseAndHead(
                base=sample.base_definitions(), head=DefinitionIndex()
            ),
        )
    )
    return triager.triage(change=sample.change())


@pytest.mark.parametrize(
    ("sample", "kinds"),
    [
        (FileSample.KEYWORD_ARGUMENTS_ADDED, {KeywordChange.KEYWORD_ARGUMENTS}),
        (
            FileSample.KEYWORD_ARGUMENTS_ADDED_THROUGH_IMPORT_ALIAS,
            {KeywordChange.KEYWORD_ARGUMENTS},
        ),
        (
            FileSample.DOCSTRING_EXAMPLE_KEYWORD_ARGUMENTS,
            {KeywordChange.KEYWORD_ARGUMENTS},
        ),
        (
            FileSample.KEYWORD_ARGUMENTS_FORWARDED_BY_RAISES,
            {KeywordChange.KEYWORD_ARGUMENTS},
        ),
        (
            FileSample.KEYWORD_ARGUMENTS_TO_IDENTITY_DECORATED,
            {KeywordChange.KEYWORD_ARGUMENTS},
        ),
        (
            FileSample.KEYWORD_ARGUMENTS_TO_FORWARDING_DECORATED,
            {KeywordChange.KEYWORD_ARGUMENTS},
        ),
        (FileSample.KEYWORD_ONLY_PARAMETERS, {KeywordChange.KEYWORD_ONLY}),
        (FileSample.IDENTITY_DECORATOR_ADDED, {KeywordChange.IDENTITY_DECORATORS}),
        (
            FileSample.IDENTITY_DECORATOR_IMPORTED,
            {KeywordChange.IDENTITY_DECORATORS, MechanicalChange.IMPORTS},
        ),
        (FileSample.CODE_REFORMATTED, {MechanicalChange.FORMATTING}),
    ],
)
def test_a_call_binding_as_before_is_mechanical(
    sample: FileSample, kinds: set[KeywordChange]
):
    """
    Keywords naming the parameters the base definitions bound the arguments to, keyword-
    only parameters and added identity decorators, imported or not, are mechanical.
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
        FileSample.KEYWORD_ARGUMENTS_TO_WRAPPING_DECORATED,
        FileSample.KEYWORD_ARGUMENTS_TO_FORWARDING_DECORATED_RENAMING,
        FileSample.KEYWORD_ARGUMENTS_TO_FORWARDING_DECORATED_REBINDING,
        FileSample.KEYWORD_ARGUMENTS_TO_FORWARDING_DECORATED_INSPECTING,
        FileSample.BEHAVIOUR_CHANGED,
    ],
)
def test_a_call_that_may_bind_differently_needs_review(sample: FileSample):
    """
    Keywords naming other parameters, arguments evaluated in another order and calls of
    a callee the base commit does not define, or decorates with a wrapper changing,
    inspecting, rebinding or renaming its arguments, need review.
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


def test_keywords_raises_passes_on_are_checked_against_the_callable():
    """
    Keywords :func:`pytest.raises` passes on to its callable that bind other parameters
    of the callable are the reason for review, for the same cause as in a direct call.
    """
    (direct,) = triaged(FileSample.KEYWORD_ARGUMENTS_SWAPPED, RenameMap()).reasons
    sample = FileSample.KEYWORD_ARGUMENTS_FORWARDED_BY_RAISES_SWAPPED
    assert triaged(sample, RenameMap()).reasons == (
        UnprovenKeywordCall(
            line=sample.head_line(
                'pytest.raises(ValueError, parse, base="z", text=10)'
            ),
            callee="parse",
            cause=direct.cause,
            unproven_definitions=("parse",),
        ),
    )


def test_an_imported_decorator_not_returning_what_it_decorates_needs_review():
    """
    An added decorator the head imports is the reason for review when its definition
    does not return what it decorates.
    """
    sample = FileSample.IMPORTED_DECORATOR_NOT_IDENTITY
    assert triaged(sample, RenameMap()) == FileNeedingReview(change=sample.change())
    assert triaged(sample, RenameMap()).reasons == (
        UnprovenDecorator(
            line=sample.head_line("@called_positionally"),
            decorator="called_positionally",
        ),
    )


@pytest.mark.parametrize(
    ("sample", "names"),
    [
        (FileSample.IDENTITY_DECORATOR_IMPORTED, {"called_positionally"}),
        (FileSample.IMPORTED_DECORATOR_ALSO_READ, set()),
    ],
)
def test_a_name_the_code_also_reads_elsewhere_is_no_decorator_only_name(
    sample: FileSample, names: set[str]
):
    """
    A name counts as read for a decorator only while the code reads it nowhere else.
    """
    head = PythonSource.from_text(text=sample.change().texts.head)
    assert head.decorator_only_names == names


@pytest.mark.parametrize(
    ("sample", "unproven"),
    [
        (
            FileSample.RECEIVER_TYPE_UNKNOWN,
            UnprovenKeywordCall(
                line=16,
                callee="plot",
                cause=UnprovenBinding.RECEIVER_CLASS_UNKNOWN,
                unproven_definitions=("GoalPlotter.plot",),
            ),
        ),
        (
            FileSample.RECEIVER_BINDS_DIFFERENTLY,
            UnprovenKeywordCall(
                line=14,
                callee="plot",
                cause=UnprovenBinding.BINDS_DIFFERENTLY,
                unproven_definitions=("GoalPlotter.plot",),
            ),
        ),
        (
            FileSample.RECEIVER_OVERRIDES_INCOMPATIBLE,
            UnprovenKeywordCall(
                line=20,
                callee="plot",
                cause=UnprovenBinding.INCOMPATIBLE_OVERRIDES,
                unproven_definitions=("GoalPlotter.plot",),
            ),
        ),
    ],
)
def test_a_call_not_shown_to_bind_as_before_is_the_reason_for_review(
    sample: FileSample, unproven: UnprovenKeywordCall
):
    """
    A file needing review names each call not shown to bind as before, why, and the
    definitions it may reach that bind the arguments otherwise.
    """
    assert triaged(sample, RenameMap()).reasons == (unproven,)


def test_the_reason_for_review_names_the_line_below_the_module_documentation():
    """
    The line a reason names counts the lines of the module's documentation, which the
    comparison leaves out.
    """
    sample = FileSample.DOCUMENTED_RECEIVER_BINDS_DIFFERENTLY
    assert triaged(sample, RenameMap()).reasons == (
        UnprovenKeywordCall(
            line=sample.head_line("plotter.plot(file_name=3)"),
            callee="plot",
            cause=UnprovenBinding.BINDS_DIFFERENTLY,
            unproven_definitions=("GoalPlotter.plot",),
        ),
    )


def test_a_callee_the_source_does_not_prove_is_the_reason_for_review():
    """
    A call of what an expression gives reaches no definition the source proves, and is
    named as the code spells it.
    """
    sample = FileSample.KEYWORD_ARGUMENTS_UNPROVEN_CALLEE
    assert triaged(sample, RenameMap()).reasons == (
        UnprovenKeywordCall(
            line=sample.head_line("return (chosen or fallback)(person=person)"),
            callee="chosen or fallback",
            cause=UnprovenBinding.NO_DEFINITION,
            unproven_definitions=(),
        ),
    )


def test_the_explanation_names_the_definitions_binding_otherwise():
    """
    The explanation of a call not shown to bind as before lists the definitions that
    bind its arguments otherwise.
    """
    cause = UnprovenBinding.BINDS_DIFFERENTLY
    reason = UnprovenKeywordCall(
        line=1,
        callee="plot",
        cause=cause,
        unproven_definitions=("FirstPlotter.plot", "Plotter.plot"),
    )
    assert reason.explanation == (
        f"`plot` - {cause}: `FirstPlotter.plot`, `Plotter.plot`"
    )


def test_a_name_bound_to_different_classes_leaves_the_receiver_unknown():
    """
    A name assigned instances of two classes, or bound by a lambda's parameter, a
    comprehension's loop or a ``match`` capture over an outer binding, gives the
    receiver no class.
    """
    reasons = triaged(FileSample.RECEIVER_TYPE_AMBIGUOUS, RenameMap()).reasons
    assert reasons == tuple(
        UnprovenKeywordCall(
            line=line,
            callee="plot",
            cause=UnprovenBinding.RECEIVER_CLASS_UNKNOWN,
            unproven_definitions=("TrajectoryPlotter.plot",),
        )
        for line in (21, 25, 30, 38)
    )


# %% receivers rebound in order


def test_a_receiver_reassigned_has_the_class_of_its_last_assignment():
    """
    A name reassigned has, at a call, the class of the assignment that last ran before
    it, through branches that do not rebind it and calls of the name itself.
    """
    sample = FileSample.RECEIVER_TYPE_REASSIGNED
    assert triaged(sample, RenameMap()) == MechanicalFile(
        change=sample.change(), kinds=frozenset({KeywordChange.KEYWORD_ARGUMENTS})
    )


def test_a_parameter_reassigned_from_its_own_call_has_its_annotated_class():
    """
    A parameter the call's own assignment rebinds has, at the call, the class it is
    annotated with.
    """
    sample = FileSample.RECEIVER_PARAMETER_REASSIGNED
    assert triaged(sample, RenameMap()) == MechanicalFile(
        change=sample.change(), kinds=frozenset({KeywordChange.KEYWORD_ARGUMENTS})
    )


def test_a_parameter_a_loop_rebinds_has_no_class():
    """
    A parameter a loop around the call rebinds gives the receiver no class.
    """
    sample = FileSample.RECEIVER_PARAMETER_REBOUND_IN_LOOP
    assert triaged(sample, RenameMap()).reasons == (
        UnprovenKeywordCall(
            line=sample.head_line("current.dot(other=table)"),
            callee="dot",
            cause=UnprovenBinding.RECEIVER_CLASS_UNKNOWN,
            unproven_definitions=("ProbabilityTable.dot",),
        ),
    )


def test_a_receiver_that_may_be_rebound_before_the_call_has_no_class():
    """
    A name a loop, a closure, a ``try`` body or a condition may rebind before the call
    gives the receiver no class.
    """
    reasons = triaged(FileSample.RECEIVER_REBOUND_OUT_OF_ORDER, RenameMap()).reasons
    assert reasons == tuple(
        UnprovenKeywordCall(
            line=line,
            callee="plot",
            cause=UnprovenBinding.RECEIVER_CLASS_UNKNOWN,
            unproven_definitions=("GoalPlotter.plot",),
        )
        for line in (17, 28, 38, 44)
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
    assert (
        matcher.attempt(values=BaseAndHead(base=base, head=head)),
        matcher.findings,
    ) == (False, [])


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
