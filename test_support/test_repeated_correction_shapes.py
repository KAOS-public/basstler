"""
Tests of which replacements are found between two versions and which share a shape.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass

import pytest
from replacements import FileComparison
from shapes import HoleChoice, LooseChoice, StrictChoice, WidestChoice


@dataclass(frozen=True, kw_only=True)
class CodeChange:
    """
    One line of code before and after.
    """

    old: str
    """
    The line before.
    """

    new: str
    """
    The line after.
    """

    def expressions(self) -> list[tuple[str, str]]:
        """
        :return: The old and the new expression of each replacement.
        """
        return [
            (
                ast.unparse(found.old),
                ast.unparse(found.new),
            )
            for found in self.comparison.small_replacements()
        ]

    def shape(self, *, choice: HoleChoice) -> str:
        """
        :return: The shape of the only replacement.
        """
        (found,) = self.comparison.small_replacements()
        return choice.shape(replacement=found)

    @property
    def comparison(self) -> FileComparison:
        """
        The comparison of the two lines.
        """
        return FileComparison(old=ast.parse(self.old), new=ast.parse(self.new))


# %% which replacements are found


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (
            CodeChange(old="a = str(path)", new="a = path.as_posix()"),
            [("str(path)", "path.as_posix()")],
        ),
        (
            CodeChange(old="f(str(a), str(b))", new="f(repr(a), repr(b))"),
            [("str", "repr"), ("str", "repr")],
        ),
        (
            CodeChange(old="a = run(b, check=True)", new="a = run(b, check=False)"),
            [("run(b, check=True)", "run(b, check=False)")],
        ),
        (CodeChange(old="a = 1", new="a = 2"), [("1", "2")]),
        (
            CodeChange(old="def f(a: str): ...", new="def f(a: Path): ..."),
            [("str", "Path")],
        ),
        (CodeChange(old="def f(a): ...", new="def f(a, b): ..."), []),
        (CodeChange(old="import a", new="import b"), []),
        (CodeChange(old="'one text'", new="'one test'"), []),
        (CodeChange(old="a = (b)  # c", new="a = b"), []),
        (CodeChange(old="return_value(a)", new="return_value(a); f(b)"), []),
    ],
)
def test_smallest_expression_holding_the_difference(
    change: CodeChange, expected: list[tuple[str, str]]
) -> None:
    """
    The replacement is as small as it can be, and what is no expression is left out.
    """
    assert change.expressions() == expected


# %% which replacements share a shape

TEXT_OF_PATH = CodeChange(old="a = str(path)", new="a = path.as_posix()")


@pytest.mark.parametrize(
    ("change", "same_choices"),
    [
        (
            CodeChange(old="b = str(folder)", new="b = folder.as_posix()"),
            {StrictChoice, LooseChoice, WidestChoice},
        ),
        (
            CodeChange(old="b = str(c.path)", new="b = c.path.as_posix()"),
            {LooseChoice, WidestChoice},
        ),
        (CodeChange(old="b = str(path)", new="b = path.as_uri()"), set()),
        (CodeChange(old="b = repr(path)", new="b = path.as_posix()"), set()),
    ],
)
def test_shape_shared_with_text_of_path(
    change: CodeChange, same_choices: set[type[HoleChoice]]
) -> None:
    """
    Each choice of holes tells the changes that are the same from those that are not.
    """
    assert {
        choice
        for choice in (StrictChoice, LooseChoice, WidestChoice)
        if change.shape(choice=choice()) == TEXT_OF_PATH.shape(choice=choice())
    } == same_choices


@pytest.mark.parametrize(
    ("choice", "expected"),
    [
        (StrictChoice(), "_0.read(_1)  ->  _0.read(_1, encoding='utf-8')"),
        (LooseChoice(), "_0._2(_1)  ->  _0._2(_1, encoding='utf-8')"),
        (WidestChoice(), "_0(_1)  ->  _0(_1, encoding='utf-8')"),
    ],
)
def test_shape_text(choice: HoleChoice, expected: str) -> None:
    """
    A shape shows its holes by number.
    """
    change = CodeChange(old="file.read(4)", new="file.read(4, encoding='utf-8')")
    assert change.shape(choice=choice) == expected
