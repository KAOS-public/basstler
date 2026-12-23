"""
The fixtures of the open pull request tests.
"""

from __future__ import annotations

import pytest

from basstler_testing.fork_checkout import ForkCheckout

from .opened_pile import OpenedPile


@pytest.fixture
def opened_pile(fork_checkout: ForkCheckout) -> OpenedPile:
    """
    :param fork_checkout: A scratch fork.
    :return: It without any open pull request.
    """
    return OpenedPile(checkout=fork_checkout)
