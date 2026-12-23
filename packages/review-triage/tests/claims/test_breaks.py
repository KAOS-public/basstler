"""
Tests of the breaks made of changed lines.
"""

from __future__ import annotations

from pathlib import PurePosixPath

import pytest

from basstler.claims.break_trial import ChosenBreak
from basstler.claims.breaks import BreakChoice, BreakKind, CodeBreak
from basstler.claims.document import BreakVerdict
from basstler.claims.source_change import ChangedCode, CodeText
from basstler.text_file import TextFile
from basstler_testing.constants.paths import DatasetLocation

# %% the changed file


@pytest.fixture
def code() -> ChangedCode:
    """
    The sample project's changed file.
    """
    return ChangedCode(
        path=PurePosixPath("src/prices.py"),
        base=CodeText(
            text=TextFile(path=DatasetLocation.CLAIMS / "base/src/prices.py").read()
        ),
        head=CodeText(
            text=TextFile(path=DatasetLocation.CLAIMS / "head/src/prices.py").read()
        ),
    )


def breaks_of(
    *, code: ChangedCode, way: BreakChoice, function: str
) -> set[tuple[BreakKind, str, str]]:
    """
    :return: Each break of *function*, with the code replaced and what replaces it.
    """
    return {
        (one.kind, one.original.strip(), one.replacement.strip())
        for one in way.breaks_of(code=code)
        if one.function == function
    }


# %% the breaks


def test_a_changed_condition_is_forced_both_ways(code: ChangedCode) -> None:
    """
    A condition may be wrong in either direction, so both are tried.
    """
    found = breaks_of(code=code, way=BreakChoice.CHOSEN, function="first")
    assert {
        (BreakKind.CONDITION_TRUE, "not prices", "True"),
        (BreakKind.CONDITION_FALSE, "not prices", "False"),
    } <= found


def test_a_changed_line_is_put_back_as_the_base_had_it(code: ChangedCode) -> None:
    """
    Undoing an edit is the only chosen break of a plain result.
    """
    assert breaks_of(code=code, way=BreakChoice.CHOSEN, function="total") == {
        (
            BreakKind.UNDONE,
            "return sum(prices) - discount",
            "return sum(prices) + discount",
        )
    }


def test_the_usual_breaks_swap_operators_and_results(code: ChangedCode) -> None:
    """
    The usual way has no undoing but replaces operators and results.
    """
    assert breaks_of(code=code, way=BreakChoice.USUAL, function="total") == {
        (
            BreakKind.OPERATOR_SWAPPED,
            "sum(prices) - discount",
            "(sum(prices) + discount)",
        ),
        (BreakKind.RESULT_NONE, "sum(prices) - discount", "None"),
    }


@pytest.mark.parametrize("way", BreakChoice)
def test_every_break_leaves_a_valid_file_that_means_something_else(
    code: ChangedCode, way: BreakChoice
) -> None:
    """
    A break that does not compile or changes only layout would prove nothing.
    """

    def means_something_else(one: CodeBreak) -> bool:
        """
        :return: Whether the file with the break is valid and not the same code.
        """
        broken = CodeText(text=one.broken_text(text=code.head.text))
        return broken.is_valid and broken.meaning != code.head.meaning

    assert all(map(means_something_else, way.breaks_of(code=code)))


def test_an_unchanged_file_has_no_break(code: ChangedCode) -> None:
    """
    Only changed lines are broken.
    """
    unchanged = ChangedCode(path=code.path, base=code.head, head=code.head)
    assert BreakChoice.USUAL.breaks_of(code=unchanged) == ()


@pytest.mark.parametrize("way", BreakChoice)
def test_what_shows_nowhere_is_never_broken(way: BreakChoice) -> None:
    """
    ``strict``, ``encoding`` and a dataclass's options change nothing of correct code.
    """
    text = TextFile(path=DatasetLocation.CLAIMS / "silent_arguments.py").read()
    code = ChangedCode(
        path=PurePosixPath("src/pairs.py"), base=None, head=CodeText(text=text)
    )
    assert "strict=True" in text and "encoding=" in text and "frozen=True" in text
    assert not [
        one.original
        for one in way.breaks_of(code=code)
        if one.kind in (BreakKind.ARGUMENT_DROPPED, BreakKind.FLAG_FLIPPED)
    ]


@pytest.mark.parametrize(
    ("way", "kinds"),
    [
        (BreakChoice.CHOSEN, {BreakKind.FLAG_FLIPPED}),
        (BreakChoice.USUAL, {BreakKind.FLAG_FLIPPED, BreakKind.ARGUMENT_DROPPED}),
    ],
)
def test_the_chosen_way_flips_a_flag_without_also_dropping_it(
    way: BreakChoice, kinds: set[BreakKind]
) -> None:
    """
    A dropped flag is often the default, so its break would change nothing.
    """
    text = TextFile(path=DatasetLocation.CLAIMS / "flag_argument.py").read()
    code = ChangedCode(
        path=PurePosixPath("src/order.py"), base=None, head=CodeText(text=text)
    )
    argument_kinds = {BreakKind.FLAG_FLIPPED, BreakKind.ARGUMENT_DROPPED}
    assert {one.kind for one in way.breaks_of(code=code)} & argument_kinds == kinds


def test_an_edit_undone_unnoticed_is_told_apart_from_a_break(code: ChangedCode) -> None:
    """
    The old code may be as right as the new one, a deliberate break never is.
    """
    verdicts = {
        one.code_break.kind: one.verdict(is_noticed=False, is_every_test=True)
        for one in ChosenBreak.all_of(files=[code], ways=[BreakChoice.CHOSEN])
    }
    assert verdicts.pop(BreakKind.UNDONE) is BreakVerdict.OLD_CODE_PASSES
    assert set(verdicts.values()) == {BreakVerdict.UNNOTICED}


def test_edits_are_undone_after_every_other_break(code: ChangedCode) -> None:
    """
    Time may run out, and an undone edit says the least.
    """
    kinds = [
        one.code_break.kind
        for one in ChosenBreak.all_of(files=[code], ways=[BreakChoice.CHOSEN])
    ]
    undone = kinds.count(BreakKind.UNDONE)
    assert kinds[-undone:] == [BreakKind.UNDONE] * undone


@pytest.fixture
def branching_code() -> ChangedCode:
    """
    A new file with a branch and a constant.
    """
    return ChangedCode(
        path=PurePosixPath("src/shipping.py"),
        base=None,
        head=CodeText(
            text=TextFile(path=DatasetLocation.CLAIMS / "shipping.py").read()
        ),
    )


def test_a_condition_never_holding_shows_only_where_its_branch_runs(
    branching_code: ChangedCode,
) -> None:
    """
    A branch no test takes is not run, rather than broken unnoticed.
    """
    found = next(
        one
        for one in BreakChoice.CHOSEN.breaks_of(code=branching_code)
        if one.kind is BreakKind.CONDITION_FALSE
    )
    lines = branching_code.head.text.splitlines()
    assert [lines[number - 1].strip() for number in found.lines] == ["return 0"]


@pytest.mark.parametrize(
    ("way", "numbers"),
    [(BreakChoice.CHOSEN, {"0"}), (BreakChoice.USUAL, {"0", "50"})],
)
def test_only_the_usual_way_changes_the_number_of_a_constant(
    branching_code: ChangedCode, way: BreakChoice, numbers: set[str]
) -> None:
    """
    Tests name a constant rather than repeat its number, so they cannot notice.
    """
    assert {
        one.original
        for one in way.breaks_of(code=branching_code)
        if one.kind is BreakKind.NUMBER_CHANGED
    } == numbers
