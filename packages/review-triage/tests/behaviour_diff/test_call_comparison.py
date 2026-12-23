"""
Telling what a change makes a function do from what differs in every run.
"""

from __future__ import annotations

import pytest

from basstler.behaviour_diff.behaviour import FunctionFinding, ReplayedInputs
from basstler.behaviour_diff.behaviour_page import FunctionVerdict, SectionBuilder
from basstler.behaviour_diff.call_comparison import (
    CallSource,
    CallVerdict,
    ComparedCall,
    OutcomePart,
    RepeatedRuns,
    SideComparison,
    SourceFinding,
)
from basstler.behaviour_diff.functions import ComparedFunction
from basstler.behaviour_diff.probe.snapshot import NodeKey, NodeKind, Snapshotter
from basstler.behaviour_diff.value_difference import (
    ABSENT,
    RunText,
    RunTextRemover,
    ValueComparison,
    ValueDifference,
)
from basstler.behaviour_diff.value_text import (
    DifferenceText,
    DifferenceTexts,
    ValueText,
)

from .conftest import Replay

# %% the calls of both sides


def compared_calls(
    replay_sample: Replay, function: ComparedFunction, *inputs
) -> list[ComparedCall]:
    """
    :return: The calls of a function with *inputs* on both sides, each run twice.
    """
    name = function.head.qualified_name
    base, head = (
        RepeatedRuns(
            run=replay_sample(side, name, *inputs)[0],
            repetition=replay_sample(side, name, *inputs)[0],
        )
        for side in ("before", "after")
    )
    return list(
        SideComparison(function=function, base=base, head=head).compared_calls()
    )


BASKET = {
    NodeKey.KIND: NodeKind.OBJECT,
    NodeKey.TYPE: "sample:Basket",
    NodeKey.FIELDS: {
        "colour": {
            NodeKey.KIND: NodeKind.ENUM_MEMBER,
            NodeKey.TYPE: "sample:Colour",
            NodeKey.TEXT: "RED",
        },
        "fruits": {NodeKey.KIND: NodeKind.LIST, NodeKey.ITEMS: ["apple", "pear"]},
    },
}
"""
A basket of two fruits.
"""


def test_only_the_inputs_the_change_matters_for_show_a_difference(
    replay_sample: Replay, sample_functions
):
    """
    Calls are compared input by input, so an input the change does not matter for is the same.
    """
    limits = (1, 2, 3)
    calls = compared_calls(
        replay_sample,
        sample_functions["Basket.heavier_than"],
        *({"self": BASKET, "limit": limit} for limit in limits),
    )

    assert [(call.arguments["limit"], call.verdict) for call in calls] == [
        (1, CallVerdict.SAME),
        (2, CallVerdict.DIFFERENT),
        (3, CallVerdict.SAME),
    ]


def test_a_time_is_no_difference_but_a_changed_name_beside_it_is(
    replay_sample: Replay, sample_functions
):
    """
    What differs between two runs of the same code is hidden, and only that.
    """
    (call,) = compared_calls(
        replay_sample, sample_functions["stamped"], {"name": "ada"}
    )

    assert (
        [(each.path, each.before, each.after) for each in call.differences],
        [each.path for each in call.hidden_differences],
    ) == (
        [((OutcomePart.VALUE, "name"), "ada", "ada".upper())],
        [(OutcomePart.VALUE, "moment")],
    )


def test_a_call_made_on_importing_is_none_of_the_replayed(
    replay_sample: Replay, sample_functions
):
    """
    A module may call the function itself before the first replayed call.
    """
    function = sample_functions["doubled"]
    base, head = (
        RepeatedRuns(
            run=replay_sample(side, "doubled", {"number": 3})[0],
            repetition=replay_sample(side, "doubled", {"number": 3})[0],
        )
        for side in ("before", "after")
    )

    finding = ReplayedInputs(base=base, head=head, refusals={}).finding(
        function, CallSource.REPLAY
    )

    assert [call.arguments for call in finding.calls] == [{"number": 3}]


def test_a_call_another_replayed_function_makes_is_none_of_the_replayed(
    replay_sample: Replay, sample_functions
):
    """
    A replayed function may call another compared one, with inputs no recorded call of that
    one had.
    """
    base, head = (
        RepeatedRuns(
            run=replay_sample(side, "quadrupled", {"number": 3}, recorded="doubled")[0],
            repetition=replay_sample(
                side, "quadrupled", {"number": 3}, recorded="doubled"
            )[0],
        )
        for side in ("before", "after")
    )

    finding = ReplayedInputs(base=base, head=head, refusals={}).finding(
        sample_functions["doubled"], CallSource.REPLAY
    )

    assert finding.calls == ()


# %% the functions compared


def test_a_reformatted_function_is_listed_but_not_changed(sample_functions):
    """
    A function whose text alone differs is known, but not called changed.
    """
    assert {name: each.is_changed for name, each in sample_functions.items()} == {
        "Basket.heavier_than": True,
        "stamped": True,
        "doubled": True,
        "reformatted": False,
    }


def test_a_call_runs_the_change_when_a_changed_line_ran(
    replay_sample: Replay, sample_functions
):
    """
    A call that takes another way through the function does not run the change.
    """
    (call,) = compared_calls(
        replay_sample,
        sample_functions["Basket.heavier_than"],
        {"self": BASKET, "limit": 5},
    )

    assert call.runs_the_change


# %% differences of values


@pytest.mark.parametrize(
    ("before", "after", "expected"),
    [
        ([1, 2, 3], [1, 5, 3], [(("[1]",), 2, 5)]),
        ([1, 2, 3], [1, 3], [(("[1]",), 2, ABSENT)]),
        ({"a": 1}, {"a": 1, "b": 2}, [(("b",), ABSENT, 2)]),
        (1, True, [((), 1, True)]),
        ("same", "same", []),
    ],
)
def test_only_the_parts_that_differ_are_named(before, after, expected):
    """
    Of a large value only the smallest parts that differ are named.
    """
    differences = ValueComparison(
        before=Snapshotter().snapshot(before), after=Snapshotter().snapshot(after)
    ).differences()

    assert [(each.path, each.before, each.after) for each in differences] == expected


@pytest.mark.parametrize(
    ("difference", "noise", "expected"),
    [
        (("result", "moment"), ("result", "moment"), True),
        (("result", "moment", "[0]"), ("result", "moment"), True),
        (("result",), ("result", "moment"), False),
        (("result", "name"), ("result", "moment"), False),
    ],
)
def test_a_difference_is_noise_only_within_a_noisy_part(difference, noise, expected):
    """
    A value replaced as a whole is a difference, though a part of it is never the same.
    """
    shown, hidden = (
        ValueDifference(path=path, before=1, after=2) for path in (difference, noise)
    )

    assert shown.is_covered_by(hidden) == expected


def test_items_that_come_and_go_in_one_container_are_noise():
    """
    What is kept by the number of a process has another key in every run.
    """
    first, second = (
        ValueDifference(path=("result", key), before=ABSENT, after=1)
        for key in ("201", "202")
    )

    assert first.is_covered_by(second)


def test_what_belongs_to_a_run_is_replaced_in_text():
    """
    The folders and addresses of one run are replaced by a word.
    """
    remover = RunTextRemover(places=(("/work/run1", RunText.TEMPORARY_FOLDER),))

    assert [
        remover.text(text)
        for text in (
            "/work/run1/0/popen-gw1/test_x0/file",
            "<function f at 0x7f00aa11bb22>",
            "/elsewhere/file",
        )
    ] == [
        f"{RunText.TEMPORARY_FOLDER}/test_x0/file",
        f"<function f at {RunText.ADDRESS}>",
        "/elsewhere/file",
    ]


def test_an_enum_member_that_is_a_text_counts_as_the_text():
    """
    What receives such a member sees no difference to its text.
    """
    member = NodeKind.OBJECT

    cleaned = RunTextRemover(places=()).value(Snapshotter().snapshot(member))

    assert cleaned == member.value


def test_of_a_long_text_only_the_differing_lines_are_shown():
    """
    A long text is not repeated whole for one changed line.
    """
    (difference,) = ValueComparison(
        before="a\nb\nc", after="a\nB\nc", path=(OutcomePart.VALUE,)
    ).differences()

    text = DifferenceText.of(difference)

    assert (text.before, text.after) == ("b", "B")


@pytest.mark.parametrize(
    ("path", "before", "expected"),
    [
        (("result", "paths", "[3]"), ABSENT, "result paths, an item"),
        (("result", "paths", "[3]"), "a", "result paths[3]"),
        (("effects", "[0]", "printed"), "a", "printed"),
    ],
)
def test_a_part_is_named_so_that_like_differences_look_alike(path, before, expected):
    """
    Where an added item stands is no other way of differing.
    """
    difference = ValueDifference(path=path, before=before, after="b")

    assert DifferenceText.of(difference).part == expected


def test_what_a_call_does_besides_returning_is_shown_together():
    """
    Folders made and files removed are one difference, a line for each.
    """
    effects = [["os.mkdir", "new"], ["os.remove", "old"]]
    differences = tuple(
        ValueDifference(
            path=(OutcomePart.EFFECTS, f"[{number}]"),
            before=ABSENT,
            after={NodeKey.KIND: NodeKind.LIST, NodeKey.ITEMS: effect},
        )
        for number, effect in enumerate(effects)
    )

    (text,) = DifferenceTexts(differences=differences).texts()

    assert text.after == 'os.mkdir: "new"\nos.remove: "old"'


def test_a_value_is_written_much_as_python_writes_it():
    """
    A reader sees the expression that would make the value.
    """
    assert (
        ValueText().of(BASKET) == 'Basket(colour=Colour.RED, fruits=["apple", "pear"])'
    )


# %% the verdict on a function


@pytest.mark.parametrize(
    ("verdicts", "expected"),
    [
        ([CallVerdict.SAME] * 3, FunctionVerdict.SAME),
        ([CallVerdict.SAME] * 2, FunctionVerdict.FEW_CALLS),
        ([CallVerdict.SAME] * 3 + [CallVerdict.DIFFERENT], FunctionVerdict.DIFFERENT),
        ([CallVerdict.OTHER_INPUT] * 5, FunctionVerdict.NOT_COMPARED),
    ],
)
def test_a_function_is_the_same_only_on_enough_calls(
    sample_functions, verdicts, expected
):
    """
    One or two calls that did the same are not enough to call a function the same.
    """
    finding = FunctionFinding(
        function=sample_functions["stamped"],
        sources=(
            SourceFinding(
                source=CallSource.BOTH_RUNS,
                calls=tuple(
                    ComparedCall(test="", arguments={}, verdict=verdict)
                    for verdict in verdicts
                ),
            ),
        ),
    )

    assert SectionBuilder(finding=finding).section().verdict is expected
