"""
A local server that accepts connections and never answers, for tests of timeouts.
"""

from __future__ import annotations

import socket
from collections.abc import Iterator
from contextlib import contextmanager
from threading import Timer

from basstler_testing.slow_remote import SILENCE_PATIENCE


@contextmanager
def silent_server() -> Iterator[int]:
    """
    :return: The port of a local server that accepts connections and never answers,
        until the block ends.
    :raises AssertionError: If the block lasted :data:`SILENCE_PATIENCE`, where the server
        hung up.
    """
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        hang_up = Timer(SILENCE_PATIENCE.total_seconds(), listener.close)
        hang_up.daemon = True
        hang_up.start()
        yield listener.getsockname()[1]
        hang_up.cancel()
        assert listener.fileno() != -1, (
            "the silent server was waited for until it hung up"
        )
