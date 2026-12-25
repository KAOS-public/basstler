"""
Tests for basstler.markdown_code_block: the fence a code block is put between.
"""

from __future__ import annotations

import pytest

from basstler.markdown_code_block import MAXIMUM_FENCE_LENGTH, CodeFenceMark


@pytest.mark.parametrize("run_length", [6, MAXIMUM_FENCE_LENGTH - 1])
def test_a_fence_is_one_longer_than_the_longest_run_it_encloses(run_length: int):
    """
    A run as long as the fence would close the block.
    """
    backtick = CodeFenceMark.BACKTICKS[0]

    fence = CodeFenceMark.BACKTICKS.enclosing(content=backtick * run_length)

    assert fence == backtick * (run_length + 1)
