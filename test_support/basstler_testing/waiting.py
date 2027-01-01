"""
Waiting for what another process or thread is certain to do.
"""

from __future__ import annotations

import time
from collections.abc import Callable

PATIENCE_SECONDS = 120
"""
How long a test waits for what is certain to happen, so a slow computer fails none.
"""


def wait_until(condition: Callable[[], bool]) -> None:
    """
    :param condition: What to wait for, for at most :data:`PATIENCE_SECONDS`.
    """
    give_up = time.monotonic() + PATIENCE_SECONDS
    while not condition():
        assert time.monotonic() < give_up
        time.sleep(0.05)
