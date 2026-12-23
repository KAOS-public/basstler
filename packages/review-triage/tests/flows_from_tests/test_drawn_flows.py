"""
Tests for comparing a flow before and after a change, and for folding and wording it.
"""

from __future__ import annotations

import json

import pytest

from basstler.flows_from_tests.call_recorder import StepKind
from basstler.flows_from_tests.call_tree import RecordedTest
from basstler.flows_from_tests.flows_document import DocumentWriter, FlowsPage
from basstler.flows_from_tests.folding import (
    DrawnFold,
    PathAndNeighbours,
    PathOnly,
    ShownChanges,
)
from basstler.flows_from_tests.pull_request_flows import ComparedFlow, Observation
from basstler.flows_from_tests.tree_comparison import StepMark, TreeComparison

from .shop import (
    BASE,
    HEAD,
    ShopFunction,
    shop_catalog,
    shop_change,
    step,
)

COMPARISON = TreeComparison(changed_functions=shop_change().functions)

# %% the comparison


def marks_below(compared):
    """
    :return: The name and the marks of each step directly below *compared*.
    """
    return [(child.step.name, child.marks) for child in compared.children]


def test_added_removed_and_edited_steps_are_marked_in_place(tmp_path):
    """
    Two recorded sales are compared step by step.
    """
    (tmp_path / "base").mkdir()
    (tmp_path / "head").mkdir()
    compared = COMPARISON.compared(
        base=BASE.record(tmp_path / "base"), head=HEAD.record(tmp_path / "head")
    )

    sell = compared.children[0]
    assert sell.marks == (StepMark.EDITED,)
    assert dict(marks_below(sell))[ShopFunction.PRINT] == (StepMark.REMOVED,)
    assert dict(marks_below(sell))[ShopFunction.VOUCHER] == (StepMark.ADDED,)


def test_steps_that_change_places_are_marked():
    """
    Only the step that moved past the others is marked.
    """
    compared = COMPARISON.compared(
        base=step("x", step("a"), step("b"), step("c")),
        head=step("x", step("b"), step("c"), step("a")),
    )

    assert marks_below(compared) == [
        ("b", ()),
        ("c", ()),
        ("a", (StepMark.MOVED,)),
    ]


def test_a_removed_step_stands_where_the_base_took_it():
    """
    A removed step keeps its place between its neighbours.
    """
    compared = COMPARISON.compared(
        base=step("x", step("a"), step("gone"), step("b")),
        head=step("x", step("a"), step("b")),
    )

    assert [name for name, _ in marks_below(compared)] == ["a", "gone", "b"]


def test_a_test_the_base_lacks_marks_changed_functions_alone():
    """
    A new test does not make every step it takes an added one.
    """
    compared = COMPARISON.compared(
        base=None,
        head=step("x", step(ShopFunction.SUM_UP), step(ShopFunction.VOUCHER)),
    )

    assert marks_below(compared) == [
        (ShopFunction.SUM_UP, ()),
        (ShopFunction.VOUCHER, (StepMark.ADDED,)),
    ]


# %% the folding


@pytest.mark.parametrize(
    ("folding", "expected"),
    [
        (PathOnly(), [3, ShopFunction.VOUCHER, "d"]),
        (PathAndNeighbours(), [2, "c", ShopFunction.VOUCHER, "d"]),
    ],
)
def test_unchanged_steps_are_folded(folding, expected):
    """
    Each folding hides the steps it finds of no interest.
    """
    compared = COMPARISON.compared(
        base=None,
        head=step(
            "x", step("a"), step("b"), step("c"), step(ShopFunction.VOUCHER), step("d")
        ),
    )
    drawn = folding.drawn(
        step=compared,
        changes=ShownChanges(changed_functions=shop_change().functions),
    )

    assert [
        len(line.lines) if isinstance(line, DrawnFold) else line.compared.step.name
        for line in drawn.lines
    ] == expected


def test_a_changed_step_is_opened_the_first_time_only():
    """
    The way to a change already shown stays closed.
    """
    compared = COMPARISON.compared(
        base=None,
        head=step(
            "x",
            step("a", step(ShopFunction.VOUCHER)),
            step("b", step(ShopFunction.VOUCHER)),
        ),
    )
    drawn = PathAndNeighbours().drawn(
        step=compared,
        changes=ShownChanges(changed_functions=shop_change().functions),
    )

    assert [line.is_open for line in drawn.lines] == [True, False]


# %% the document


@pytest.fixture
def shop_document_of():
    """
    :return: What writes the document of one flow from its steps on base and head.
    """

    def document_of(base, head):
        """
        :return: The document of the flow taking *base* and *head*.
        """
        base_tree, head_tree = (
            None if entry is None else step("python", entry, kind=StepKind.PROGRAM)
            for entry in (base, head)
        )
        survey = (
            RecordedTest(
                identifier="tests/test_shop.py::test_a_sale[two]",
                outcome="passed",
                seconds=0,
                tree=head_tree,
            ),
        )
        observation = Observation(
            change=shop_change(),
            head_survey=survey,
            base_survey=(),
            catalog=shop_catalog(HEAD),
            base_catalog=shop_catalog(BASE),
        )
        flow = ComparedFlow(
            test=survey[0].identifier,
            base=base_tree,
            head=head_tree,
            comparison=COMPARISON.compared(base=base_tree, head=head_tree),
        )
        return DocumentWriter(observation=observation).document(
            base="0" * 40, head="1" * 40, flows=(flow,)
        )

    return document_of


@pytest.fixture
def shop_document(shop_document_of):
    """
    :return: The document of a sale only the head records.
    """
    return shop_document_of(
        None,
        step(ShopFunction.SELL, step(ShopFunction.SUM_UP, step(ShopFunction.PRICE))),
    )


def test_a_changed_function_no_test_runs_is_listed(shop_document):
    """
    A changed function without a flow is not hidden.
    """
    assert [change.code_name for change in shop_document.not_run] == [
        "Till.give_voucher"
    ]


def test_steps_are_named_by_their_documentation_or_their_name(shop_document):
    """
    A step without a docstring is worded from its name.
    """
    sell = shop_document.flows[0].lines[0]
    sum_up = sell.lines[0]

    assert [sell.title, sum_up.title, sum_up.lines[0].title] == [
        "Sell every article a customer brought",
        "Gives the sum of the prices",
        "Price with tax of Till",
    ]


def test_a_changed_step_says_what_was_seen_to_call_it(shop_document):
    """
    The callers come from every test tried.
    """
    price = shop_document.flows[0].lines[0].lines[0].lines[0]

    assert [caller.code_name for caller in price.change.callers] == ["Till.sum_up"]


def test_a_removed_call_the_base_names_is_not_indirect(shop_document_of):
    """
    The caller's text before the change counts too.
    """
    base = step(ShopFunction.SELL, step(ShopFunction.PRINT))
    document = shop_document_of(base, step(ShopFunction.SELL))
    removed = document.flows[0].lines[0].lines[0]

    assert removed.marks == (StepMark.REMOVED,)
    assert not removed.is_indirect


def test_the_page_holds_every_changed_function(shop_document):
    """
    The page and the JSON document tell of the same changes.
    """
    page = FlowsPage(document=shop_document, title="A sale").html()

    for function in shop_change().functions.values():
        assert function.qualified_name in page
    assert json.loads(shop_document.json_text())["changed_count"] == 3
