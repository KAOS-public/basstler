"""
Tests for the questions about what functions do.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator

import pytest

from basstler.code_catalogue.definitions import StaticTruth
from basstler.code_catalogue.effects.facts import FactsOfCommit, FunctionFacts
from basstler.code_questions.condition_text import ConditionText
from basstler.code_questions.conditions import FunctionCondition
from basstler.code_questions.exceptions import (
    ConditionNotUnderstood,
    FunctionNotInCommit,
    SubjectNotUnderstood,
)
from basstler.code_questions.function_questions import (
    DescriptionQuestion,
    FunctionAnswer,
    FunctionQuestion,
    JudgedFunction,
)

from basstler_testing.code_catalogue_sample import SampleCommits
from basstler_testing.constants.paths import CodeCatalogueSample

# %% the sample


@pytest.fixture(scope="module")
def facts(tmp_path_factory: pytest.TempPathFactory) -> FactsOfCommit:
    """
    :return: What the sample functions do.
    """
    return FactsOfCommit.from_reader(
        SampleCommits.reader_of(
            tmp_path_factory.mktemp("questions"), CodeCatalogueSample.QUESTIONS
        )
    )


def stated_judgements(function: FunctionFacts) -> Iterator[tuple[str, StaticTruth]]:
    """
    :param function: A sample function.
    :return: Each condition its docstring states, with whether it holds.
    """
    if isinstance(function.unit.node, ast.Lambda):
        return
    for line in (ast.get_docstring(function.unit.node) or "").splitlines():
        truth, separator, conditions = line.partition(": ")
        if separator:
            for condition in conditions.split(", "):
                yield condition, StaticTruth(truth)


def names(functions: tuple[JudgedFunction, ...]) -> set[str]:
    """
    :param functions: Functions in an answer.
    :return: Their names in the sample's module.
    """
    return {
        one.function.key.place.qualified_name.removeprefix("asking.")
        for one in functions
    }


# %% one condition


def test_conditions_hold_as_the_docstrings_state(facts: FactsOfCommit):
    """
    Each docstring beside the code states conditions of every kind.
    """
    stated = {
        (function.key.place.qualified_name, condition): truth
        for function in facts.functions.values()
        for condition, truth in stated_judgements(function)
    }
    found = {
        (name, text): ConditionText(facts, text)
        .condition.parts[0]
        .judgement(facts.named(name)[0])
        .truth
        for name, text in stated
    }
    assert found == stated


def test_the_sample_states_every_condition(facts: FactsOfCommit):
    """
    A condition added later is stated too.
    """
    stated = {
        condition.partition("(")[0]
        for function in facts.functions.values()
        for condition, _truth in stated_judgements(function)
    }
    assert stated == {kind.word for kind in FunctionCondition.kinds()}


# %% several conditions


@pytest.mark.parametrize(
    ("text", "found", "undecided"),
    [
        (
            "raises(Exception) and not changes(anything)",
            {"refuses"},
            {"looks_up", "calls_something", "runs"},
        ),
        (
            "within(asking.runs) or within(asking.refuses)",
            {"runs", "refuses"},
            set(),
        ),
        (
            "not (reads(outside) or not within(asking.writes))",
            {"writes"},
            set(),
        ),
        (
            "within(asking.runs) and not reaches(asking.keeps)",
            set(),
            {"runs"},
        ),
        (
            "within(asking.runs) and (reaches(asking.keeps) or changes(asking.NAMES))",
            set(),
            {"runs"},
        ),
    ],
)
def test_conditions_combine(
    facts: FactsOfCommit, text: str, found: set[str], undecided: set[str]
):
    """
    What is undecided stays so when negated, and disappears only where another condition
    settles the question.
    """
    answer = FunctionQuestion(facts, text).answer()
    assert names(answer.found) == found
    assert names(answer.undecided) >= undecided
    assert len(answer.found) + len(answer.undecided) + answer.excluded == len(
        facts.functions
    )


def test_what_is_undecided_is_shown_up_to_a_number_and_then_counted(
    facts: FactsOfCommit,
):
    """
    So a long answer never looks like a complete one.
    """
    question = FunctionQuestion(facts, "changes(anything)", undecided_shown=1)
    answer = question.answer()
    assert isinstance(answer, FunctionAnswer)
    hidden = len(answer.undecided) - 1
    assert (
        f"  {hidden} more, shown with --undecided {len(answer.undecided)}"
        in answer.lines
    )


# %% refusals


@pytest.mark.parametrize(
    ("text", "refusal"),
    [
        ("changes(nonsense)", SubjectNotUnderstood),
        ("deletes(files)", ConditionNotUnderstood),
        ("changes(files, network)", ConditionNotUnderstood),
        ("-changes(files)", ConditionNotUnderstood),
        ("raises(asking.Unheard)", FunctionNotInCommit),
        ("reaches(asking.unheard)", FunctionNotInCommit),
    ],
)
def test_a_question_that_means_nothing_is_refused(
    facts: FactsOfCommit, text: str, refusal: type[Exception]
):
    """
    An empty answer would read as though no function did it.
    """
    with pytest.raises(refusal):
        FunctionQuestion(facts, text).answer()


def test_a_class_is_no_function_and_its_methods_are_suggested(facts: FactsOfCommit):
    """
    A call of it runs the method that creates its instances.
    """
    with pytest.raises(FunctionNotInCommit) as raised:
        DescriptionQuestion(facts, "asking.Special").answer()
    assert raised.value.similar_names == ("asking.Special.clear",)
