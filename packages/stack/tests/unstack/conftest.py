"""
The fixtures of the unstacking tests.
"""

from __future__ import annotations

import pytest

from basstler_testing.fork_checkout import ForkCheckout

from .opened_stack import OpenedStack, SampleBranch


@pytest.fixture
def opened_stack(fork_checkout: ForkCheckout) -> OpenedStack:
    """
    :param fork_checkout: A scratch repository.
    :return: It with the sample library on its default branch and no pull request.
    """
    stack = OpenedStack(checkout=fork_checkout)
    stack.write(branch=SampleBranch.MAIN)
    return stack
