"""
A local server that accepts connections and never answers, for tests of timeouts.
"""

from __future__ import annotations

import select
import socket
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Timer

from basstler_testing.slow_remote import SILENCE_PATIENCE


@dataclass(frozen=True, kw_only=True)
class SilentServer:
    """
    A local server that accepts connections and never answers.
    """

    listener: socket.socket
    """
    The socket it listens on.
    """

    @property
    def port(self) -> int:
        """
        :return: The port it listens on.
        """
        return self.listener.getsockname()[1]

    def count_new_connections(self) -> int:
        """
        :return: How many connections were made since it was last asked.
        """
        count = 0
        while select.select([self.listener], [], [], 0)[0]:
            self.listener.accept()[0].close()
            count += 1
        return count


@contextmanager
def silent_server_counting_connections() -> Iterator[SilentServer]:
    """
    :return: A server that stays silent until the block ends.
    :raises AssertionError: If the block lasted :data:`SILENCE_PATIENCE`, where the server
        hung up.
    """
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        hang_up = Timer(SILENCE_PATIENCE.total_seconds(), listener.close)
        hang_up.daemon = True
        hang_up.start()
        yield SilentServer(listener=listener)
        hang_up.cancel()
        assert listener.fileno() != -1, (
            "the silent server was waited for until it hung up"
        )


@contextmanager
def silent_server() -> Iterator[int]:
    """
    :return: The port of such a server, for a test that does not count its connections.
    """
    with silent_server_counting_connections() as server:
        yield server.port
