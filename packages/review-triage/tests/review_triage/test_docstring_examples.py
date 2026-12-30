"""
Splitting a docstring into its python code examples and the prose around them.
"""

from __future__ import annotations

import pytest

from basstler.review_triage.docstring_examples import SplitDocstring
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation

# %% the docstring


@pytest.fixture
def documented() -> str:
    """
    A docstring with three python code blocks, the first with a directive option, the
    last not valid Python.
    """
    path = DatasetLocation.REVIEW_TRIAGE / "docstring-examples" / "documented.txt"
    return TextFile(path=path).read()


# %% splitting


def test_each_python_code_block_is_an_example_below_the_lines_above_it(
    documented: str,
):
    """
    Each directive's block of valid Python, options and the blank line after them aside,
    is an example, dedented, standing below as many lines as the docstring has above it.
    """
    examples = SplitDocstring.from_text(text=documented).examples
    assert [example.source.text for example in examples] == [
        'loader = FileLoader()\nif loader:\n    loader.load(name="a")\n',
        "print(1)\n",
    ]
    lines = documented.split("\n")
    assert [lines[example.lines_above] for example in examples] == [
        "    loader = FileLoader()",
        "    print(1)",
    ]


def test_the_prose_keeps_everything_but_the_code(documented: str):
    """
    The prose keeps the directives, their options, the text around the examples and code
    that is not valid Python, a placeholder standing for each example's code.
    """
    placeholder = SplitDocstring.example_placeholder
    expected = documented.replace(
        '    loader = FileLoader()\n    if loader:\n        loader.load(name="a")',
        placeholder,
    ).replace("    print(1)", placeholder)
    assert SplitDocstring.from_text(text=documented).prose == expected
